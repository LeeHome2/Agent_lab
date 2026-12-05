"""Operator-armed, local OBS capture of an existing TEKKEN 8 replay."""

import base64
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
from time import monotonic, sleep
from uuid import UUID, uuid4

from app.tekken_windows import GAME_EXECUTABLES, ReplayControls


class ReplayError(RuntimeError):
    """A safe diagnostic that can be persisted in the Lab."""


class CaptureCancelled(ReplayError):
    """The Lab cancelled the run or the worker lost its lease."""


def require_owned(still_owned) -> None:
    if not still_owned():
        raise CaptureCancelled("The replay run is no longer active.")


def save_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    except OSError:
        raise ReplayError("The local replay receipt could not be saved.") from None


class ObsConnection:
    def __init__(self, password: str, port: int = 4455):
        if not password or not 1 <= port <= 65535:
            raise ReplayError("Configure a loopback OBS WebSocket port and password.")
        self.password = password
        self.port = port
        self.socket = None
        self.record_stops = 0
        self.scene_changes = 0

    def __enter__(self):
        try:
            import websocket
        except ImportError:
            raise ReplayError("Install the Tekken Worker OBS dependencies.") from None
        try:
            self.socket = websocket.create_connection(
                f"ws://127.0.0.1:{self.port}", timeout=3, suppress_origin=True,
                http_no_proxy=["127.0.0.1"],
            )
            hello = json.loads(self.socket.recv())
            if hello["op"] != 0 or hello["d"]["rpcVersion"] < 1:
                raise ValueError("Wrong OBS protocol")
            auth = hello["d"]["authentication"]
            secret = base64.b64encode(hashlib.sha256((self.password + auth["salt"]).encode()).digest())
            response = base64.b64encode(hashlib.sha256(secret + auth["challenge"].encode()).digest()).decode()
            self.socket.send(json.dumps({"op": 1, "d": {
                # Scenes, inputs, outputs and scene items.
                "rpcVersion": 1, "authentication": response, "eventSubscriptions": 4 | 8 | 64 | 128,
            }}))
            if json.loads(self.socket.recv())["op"] != 2:
                raise ValueError("OBS identification rejected")
            return self
        except (websocket.WebSocketException, OSError, ValueError, KeyError, TypeError, AttributeError):
            self.__exit__()
            raise ReplayError("Could not authenticate to the local OBS WebSocket server.") from None

    def __exit__(self, *_args):
        if self.socket is not None:
            try:
                self.socket.shutdown()
            except OSError:
                pass

    def call(self, name: str, **fields) -> dict:
        from websocket import WebSocketException

        request_id = uuid4().hex
        try:
            self.socket.send(json.dumps({"op": 6, "d": {
                "requestType": name, "requestId": request_id, "requestData": fields,
            }}))
            deadline = monotonic() + 3
            while (remaining := deadline - monotonic()) > 0:
                self.socket.settimeout(remaining)
                reply = json.loads(self.socket.recv())
                if reply["op"] != 5:
                    break
                event = reply["d"]
                event_type = event.get("eventType")
                if (event_type == "RecordStateChanged"
                        and event.get("eventData", {}).get("outputState") == "OBS_WEBSOCKET_OUTPUT_STOPPED"):
                    self.record_stops += 1
                if event_type in {
                    "CurrentProgramSceneChanged", "InputMuteStateChanged", "InputSettingsChanged",
                    "SceneItemCreated", "SceneItemRemoved", "SceneItemEnableStateChanged",
                }:
                    self.scene_changes += 1
            else:
                raise TimeoutError("OBS request timed out")
            if reply["op"] != 7 or reply["d"]["requestId"] != request_id or reply["d"]["requestType"] != name:
                raise ValueError("Wrong response")
            result = reply["d"]
            if result["requestStatus"]["result"] is not True:
                raise ReplayError(f"OBS rejected {name}. Check the active profile and scene.")
            return result.get("responseData") or {}
        except (WebSocketException, OSError, ValueError, KeyError, TypeError):
            raise ReplayError(f"OBS did not return a valid response to {name}.") from None


@contextmanager
def recording_lock(path: Path):
    if os.name != "nt":
        raise ReplayError("Replay capture requires a Windows desktop session.")
    import msvcrt

    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise ReplayError("Another local replay worker is already running.") from None
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


class ReplayCapture:
    def __init__(self, root: Path, scene: str, password: str, *, port: int = 4455):
        if not scene.strip():
            raise ReplayError("Configure the name of the game-only OBS scene.")
        self.root = root.resolve()
        self.scene = scene
        self.password = password
        self.port = port

    def _check_scene(self, obs) -> None:
        if obs.call("GetCurrentProgramScene").get("currentProgramSceneName") != self.scene:
            raise ReplayError("Select the configured Tekken scene as the active OBS program scene.")
        items = obs.call("GetSceneItemList", sceneName=self.scene).get("sceneItems", [])
        enabled = [item for item in items if item.get("sceneItemEnabled")]
        if len(enabled) != 1 or enabled[0].get("inputKind") != "game_capture":
            raise ReplayError("The Tekken scene must contain one enabled Game Capture source.")
        settings = obs.call("GetInputSettings", inputName=enabled[0]["sourceName"]).get("inputSettings", {})
        target = PureWindowsPath(settings.get("window", "").rsplit(":", 1)[-1]).name.lower()
        if settings.get("capture_mode") != "window" or target not in GAME_EXECUTABLES:
            raise ReplayError("Set Game Capture to capture the specific Tekken 8 window.")
        for name in filter(None, obs.call("GetSpecialInputs").values()):
            if obs.call("GetInputMute", inputName=name).get("inputMuted") is not True:
                raise ReplayError("Disable or mute OBS global desktop audio and microphones.")

    def _check_ready(self, obs) -> None:
        self._check_scene(obs)
        configured = obs.call("GetRecordDirectory").get("recordDirectory")
        if not configured or Path(configured).resolve() != self.root:
            raise ReplayError("Set the OBS recording directory to the Worker capture directory.")
        if obs.call("GetRecordStatus").get("outputActive") is not False:
            raise ReplayError("OBS is already recording. Stop the existing recording separately.")

    def check(self) -> None:
        if not self.root.is_dir():
            raise ReplayError("The capture directory does not exist.")
        with ObsConnection(self.password, self.port) as obs:
            self._check_ready(obs)

    def _recording(self, candidate: str) -> Path:
        if not isinstance(candidate, str) or not candidate:
            raise ReplayError("OBS did not report a saved MP4 file.")
        path = Path(candidate)
        if not path.is_absolute():
            path = self.root / path
        try:
            path = path.resolve(strict=True)
            valid = (
                path.parent == self.root and path.suffix.lower() == ".mp4"
                and path.is_file() and path.stat().st_size > 0
            )
        except (OSError, ValueError):
            valid = False
        if not valid:
            raise ReplayError("OBS must save a nonempty MP4 directly in the configured capture directory.")
        return path

    def _wait_for_arm(self, controls, still_owned, arm_timeout: int) -> None:
        print("Select the Tekken 8 replay, focus the game, then press F8. Wait for recording before pressing Enter.",
              flush=True)
        deadline = monotonic() + arm_timeout
        was_down = controls.arm_down()
        while monotonic() < deadline:
            require_owned(still_owned)
            down = controls.arm_down()
            if down and not was_down and controls.foreground_is_tekken():
                return
            was_down = down
            sleep(.08)
        raise ReplayError("No fresh F8 press was detected with Tekken 8 in the foreground.")

    def _record(self, receipt: Path, controls, duration: int, still_owned, arm_timeout: int) -> Path:
        with ObsConnection(self.password, self.port) as obs:
            self._check_ready(obs)
            self._wait_for_arm(controls, still_owned, arm_timeout)
            self._check_ready(obs)
            require_owned(still_owned)
            if not controls.foreground_is_tekken():
                raise ReplayError("Tekken 8 lost window focus before recording started.")
            save_json(receipt, {"state": "recording"})
            record_stops = obs.record_stops
            scene_changes = obs.scene_changes
            obs.call("StartRecord")
            previous = 0
            was_down = controls.stop_down()
            owned_recording = True
            output = {}
            try:
                start_deadline = monotonic() + 5
                while monotonic() < start_deadline:
                    require_owned(still_owned)
                    status = obs.call("GetRecordStatus")
                    if obs.record_stops != record_stops:
                        owned_recording = False
                        raise ReplayError("OBS recording changed outside the Worker.")
                    if status.get("outputActive") is True:
                        break
                    sleep(.08)
                else:
                    raise ReplayError("OBS did not start recording before the timeout.")
                print("OBS recording started. Play the selected replay. Press F9 to finish early.", flush=True)
                deadline = monotonic() + duration
                next_check = 0.0
                while monotonic() < deadline:
                    require_owned(still_owned)
                    if monotonic() >= next_check:
                        status = obs.call("GetRecordStatus")
                        if (obs.record_stops != record_stops or status.get("outputActive") is not True
                                or status.get("outputDuration", -1) < previous):
                            owned_recording = False
                            raise ReplayError("OBS recording changed outside the Worker.")
                        previous = status["outputDuration"]
                        scene = obs.call("GetCurrentProgramScene").get("currentProgramSceneName")
                        if obs.scene_changes != scene_changes or scene != self.scene:
                            raise ReplayError("The OBS program scene or audio configuration changed during recording.")
                        next_check = monotonic() + 1
                    down = controls.stop_down()
                    if down and not was_down and controls.foreground_is_tekken():
                        break
                    was_down = down
                    sleep(.08)
            finally:
                if owned_recording:
                    status = obs.call("GetRecordStatus")
                    if (obs.record_stops == record_stops and status.get("outputActive") is True
                            and status.get("outputDuration", -1) >= previous):
                        output = obs.call("StopRecord")
                    elif not output:
                        raise ReplayError("The Worker-owned OBS recording is no longer active.")
            self._check_scene(obs)
            if obs.scene_changes != scene_changes:
                raise ReplayError("The OBS program scene or audio configuration changed during recording.")
        file = self._recording(output.get("outputPath"))
        save_json(receipt, {"state": "recorded", "recording": file.name})
        return file

    def run(self, task_id: UUID, duration_seconds: int, title: str, upload: bool, still_owned, *,
            uploader=None, arm_timeout: int = 120) -> dict:
        if not isinstance(task_id, UUID) or type(duration_seconds) is not int or not 5 <= duration_seconds <= 600:
            raise ReplayError("The replay duration must be 5–600 seconds and the task must have a UUID.")
        if not 1 <= arm_timeout <= 600:
            raise ReplayError("The F8 timeout must be 1–600 seconds.")
        if upload and uploader is None:
            raise ReplayError("YouTube uploading was not enabled for this local Worker.")
        if not self.root.is_dir():
            raise ReplayError("The capture directory does not exist.")
        try:
            receipts = self.root / ".agent-lab-tekken"
            receipts.mkdir(exist_ok=True)
            if receipts.resolve().parent != self.root:
                raise ReplayError("The replay receipt directory must be inside the capture directory.")
            with recording_lock(receipts / "worker.lock"):
                return self._run_locked(
                    receipts / f"{task_id}.json", duration_seconds, title, upload, still_owned, uploader, arm_timeout,
                )
        except OSError:
            raise ReplayError("The local capture directory or receipt could not be accessed.") from None

    def _run_locked(self, receipt: Path, duration: int, title: str, upload: bool, still_owned,
                    uploader, arm_timeout: int) -> dict:
        require_owned(still_owned)
        try:
            state = json.loads(receipt.read_text(encoding="utf-8"))
        except FileNotFoundError:
            state = {}
        except ValueError:
            raise ReplayError("The local replay receipt is invalid. Inspect it before retrying.") from None
        if not isinstance(state, dict):
            raise ReplayError("The local replay receipt is invalid. Inspect it before retrying.")
        marker = state.get("state")
        if marker in ("recording", "uploading"):
            raise ReplayError("A prior recording or upload may already have started. Inspect OBS or YouTube Studio before retrying.")
        if marker in ("recorded", "uploaded"):
            file = self._recording(state.get("recording"))
        elif not state:
            file = self._record(receipt, ReplayControls(), duration, still_owned, arm_timeout)
        else:
            raise ReplayError("The local replay receipt has an unknown state. Inspect it before retrying.")

        require_owned(still_owned)
        result = {"kind": "tekken_replay", "recording": file.name}
        if marker == "uploaded":
            video_id = state.get("youtube_video_id")
            if not isinstance(video_id, str) or len(video_id) != 11 or not video_id.isascii() or not all(
                char.isalnum() or char in "-_" for char in video_id
            ):
                raise ReplayError("The local receipt has an invalid YouTube video ID.")
            result.update(youtube_video_id=video_id, privacy="private")
        elif upload:
            save_json(receipt, {"state": "uploading", "recording": file.name})
            video_id = uploader(file, title, still_owned)
            save_json(receipt, {"state": "uploaded", "recording": file.name, "youtube_video_id": video_id})
            result.update(youtube_video_id=video_id, privacy="private")
        require_owned(still_owned)
        return result
