import base64
import hashlib
import json
import sys
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import tekken_capture
from app.tekken_capture import ReplayCapture, ReplayError
from app.tekken_youtube import PrivateYouTube


class FixtureObs:
    def __init__(self, root):
        self.root = root
        self.active = False
        self.record_stops = 0
        self.scene_changes = 0
        self.requests = []
        self.kind = "game_capture"

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def call(self, name, **fields):
        self.requests.append(name)
        match name:
            case "GetCurrentProgramScene":
                return {"currentProgramSceneName": "Tekken"}
            case "GetSceneItemList":
                return {"sceneItems": [{"sceneItemEnabled": True, "inputKind": self.kind, "sourceName": "Game"}]}
            case "GetInputSettings":
                return {"inputSettings": {"capture_mode": "window", "window": "TEKKEN 8:UnrealWindow:Polaris-Win64-Shipping.exe"}}
            case "GetSpecialInputs":
                return {"desktop1": "Desktop", "mic1": None}
            case "GetInputMute":
                return {"inputMuted": True}
            case "GetRecordDirectory":
                return {"recordDirectory": str(self.root)}
            case "GetRecordStatus":
                return {"outputActive": self.active, "outputDuration": int(self.active)}
            case "StartRecord":
                self.active = True
                return {}
            case "StopRecord":
                self.active = False
                output = self.root / "match.mp4"
                output.write_bytes(b"fixture")
                return {"outputPath": str(output)}
        raise AssertionError(name)


@pytest.fixture
def replay(tmp_path, monkeypatch):
    obs = FixtureObs(tmp_path)
    monkeypatch.setattr(tekken_capture, "ObsConnection", lambda *_args: obs)
    monkeypatch.setattr(tekken_capture, "recording_lock", lambda _path: nullcontext())
    monkeypatch.setattr(tekken_capture, "ReplayControls", object)
    monkeypatch.setattr(ReplayCapture, "_wait_for_arm", lambda *_args: None)
    return ReplayCapture(tmp_path, "Tekken", "fixture"), obs


def test_recording_is_reused_and_upload_is_not_duplicated(replay, monkeypatch):
    capture, obs = replay

    class Controls:
        foreground_is_tekken = staticmethod(lambda: True)
        samples = iter((False, True))

        @classmethod
        def stop_down(cls):
            return next(cls.samples)

    monkeypatch.setattr(tekken_capture, "ReplayControls", Controls)
    task = uuid4()
    assert capture.run(task, 60, "Replay", False, lambda: True) == {
        "kind": "tekken_replay", "recording": "match.mp4",
    }
    uploads = []

    def upload(file, title, still_owned):
        assert still_owned() and file.name == "match.mp4" and title == "Replay"
        uploads.append(file)
        return "abcDEF123_-"

    result = capture.run(task, 60, "Replay", True, lambda: True, uploader=upload)
    assert result["privacy"] == "private" and result["youtube_video_id"] == "abcDEF123_-"
    assert capture.run(task, 60, "Replay", True, lambda: True, uploader=upload) == result
    assert obs.requests.count("StartRecord") == obs.requests.count("StopRecord") == len(uploads) == 1


def test_indeterminate_upload_receipt_blocks_retry(replay, tmp_path):
    capture, _ = replay
    task = uuid4()
    receipts = tmp_path / ".agent-lab-tekken"
    receipts.mkdir()
    (tmp_path / "match.mp4").write_bytes(b"fixture")
    tekken_capture.save_json(receipts / f"{task}.json", {"state": "recorded", "recording": "match.mp4"})
    calls = []

    def upload(*_args):
        calls.append(1)
        raise ReplayError("Uncertain upload")

    with pytest.raises(ReplayError, match="Uncertain upload"):
        capture.run(task, 60, "Replay", True, lambda: True, uploader=upload)
    with pytest.raises(ReplayError, match="may already have started"):
        capture.run(task, 60, "Replay", True, lambda: True, uploader=upload)
    assert calls == [1]


def test_rejects_existing_recording_desktop_sources_and_nonlocal_files(replay, tmp_path):
    capture, obs = replay
    obs.active = True
    with pytest.raises(ReplayError, match="already recording"):
        capture.check()
    assert "StopRecord" not in obs.requests
    obs.active = False
    obs.kind = "monitor_capture"
    with pytest.raises(ReplayError, match="Game Capture"):
        capture.check()
    nested = tmp_path / "subdir"
    nested.mkdir()
    file = nested / "private.mp4"
    file.write_bytes(b"fixture")
    with pytest.raises(ReplayError, match="capture directory"):
        capture._recording(str(file))


def test_youtube_upload_is_private_resumable_and_verifies_receipt(tmp_path):
    captured = {}

    class FixtureRequest:
        def next_chunk(self, *, num_retries):
            assert num_retries == 0
            return None, {"id": "abcDEF123_-", "status": {"privacyStatus": "private"}}

    class FixtureService:
        def videos(self):
            return self

        def insert(self, **fields):
            captured.update(fields)
            return FixtureRequest()

    client = PrivateYouTube.__new__(PrivateYouTube)
    client.service = FixtureService()
    client.media_file = lambda file, **options: {"file": file, **options}
    assert client(tmp_path / "match.mp4", "Name", lambda: True) == "abcDEF123_-"
    assert captured["body"]["status"] == {"privacyStatus": "private"}
    assert captured["notifySubscribers"] is False
    assert captured["media_body"]["resumable"] is True


def test_obs_rpc_uses_password_challenge_and_detects_external_record_stop(monkeypatch):
    calls = []

    class Socket:
        def __init__(self):
            self.pending = [
                {"op": 0, "d": {"rpcVersion": 1, "authentication": {"salt": "salt", "challenge": "challenge"}}},
                {"op": 2},
            ]

        def recv(self):
            return json.dumps(self.pending.pop(0))

        def send(self, raw):
            request = json.loads(raw)
            calls.append(request)
            if request["op"] == 6:
                self.pending.extend([
                    {"op": 5, "d": {"eventType": "RecordStateChanged",
                                    "eventData": {"outputState": "OBS_WEBSOCKET_OUTPUT_STOPPED"}}},
                    {"op": 7, "d": {**request["d"], "requestStatus": {"result": True},
                                    "responseData": {"outputActive": False}}},
                ])

        def settimeout(self, _timeout):
            pass

        def shutdown(self):
            pass

    def connect(url, **_options):
        assert url == "ws://127.0.0.1:4455"
        return Socket()

    monkeypatch.setitem(sys.modules, "websocket", SimpleNamespace(
        create_connection=connect, WebSocketException=ConnectionError,
    ))
    with tekken_capture.ObsConnection("fixture") as obs:
        assert obs.call("GetRecordStatus") == {"outputActive": False}
        assert obs.record_stops == 1
    secret = base64.b64encode(hashlib.sha256(b"fixturesalt").digest())
    assert calls[0]["d"]["authentication"] == base64.b64encode(
        hashlib.sha256(secret + b"challenge").digest()
    ).decode()
