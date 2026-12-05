"""Run the OBS replay Worker from the interactive Windows desktop."""

import argparse
import os
import socket
from pathlib import Path
from time import sleep
from urllib.parse import urlsplit

from pydantic import ValidationError

from app.http_queue import HttpWorkerQueue
from app.probe_lease import ProbeLease
from app.tekken_contract import TekkenPayload
from app.worker_queue import LeaseExpired, QueueUnavailable, RunCancelled


class TekkenHttpQueue(HttpWorkerQueue):
    worker_path = "/worker/tekken"

    def __init__(self, base_url: str, token: str):
        origin = urlsplit(base_url)
        if origin.hostname not in {"127.0.0.1", "::1", "localhost"} or origin.path not in {"", "/"}:
            raise ValueError("The replay Worker requires a loopback Agent Lab URL.")
        super().__init__(base_url, token)


def run_once(queue: TekkenHttpQueue, recorder, worker_id: str, uploader=None) -> str:
    from app.tekken_capture import CaptureCancelled, ReplayError

    claim = queue.claim(worker_id)
    if claim is None:
        return "idle"
    lease = ProbeLease(queue, claim)
    with lease.supervised() as ready:
        if not ready:
            return "stopped"
        result, error = None, None
        try:
            job = TekkenPayload.model_validate(claim.payload)
            if job.upload and uploader is None:
                raise ReplayError("YouTube upload is not enabled on this Windows Worker.")
            print("Replay task claimed. Select a saved replay and follow the recording prompt.", flush=True)
            result = recorder.run(
                claim.task_id, job.duration_seconds, job.video_title, job.upload, lease.active, uploader=uploader,
            )
        except CaptureCancelled:
            return "stopped"
        except ValidationError:
            error = "Invalid replay task settings."
        except ReplayError as exc:
            error = str(exc)
        if not lease.active():
            return "stopped"
        try:
            queue.finish(claim, result=result, error=error)
        except (LeaseExpired, RunCancelled):
            return "stopped"
    return "failed" if error else "completed"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    auth = commands.add_parser("authorize", help="Open Google OAuth for this PC.")
    auth.add_argument("--client", type=Path, required=True)
    auth.add_argument("--token-file", type=Path, required=True)
    run = commands.add_parser("run", help="Claim replay tasks from the loopback Lab.")
    run.add_argument("--lab", default="http://127.0.0.1:18009")
    run.add_argument("--scene", default="Tekken 8 Replay")
    run.add_argument("--recordings", type=Path, required=True)
    run.add_argument("--obs-port", type=int, default=4455)
    run.add_argument("--check", action="store_true", help="Validate OBS setup without claiming or recording.")
    run.add_argument("--watch", action="store_true")
    run.add_argument("--youtube-token-file", type=Path, help="Enable private upload from this Worker.")
    args = parser.parse_args()
    if args.command == "authorize":
        from app.tekken_youtube import authorize

        authorize(args.client, args.token_file)
        print("YouTube authorization saved on this computer.")
        return 0
    if os.name != "nt":
        parser.error("Start the recording Worker in an interactive Windows session.")
    if not 1 <= args.obs_port <= 65535:
        parser.error("The OBS port must be between 1 and 65535.")
    token = os.getenv("TEKKEN_WORKER_TOKEN")
    password = os.getenv("TEKKEN_OBS_PASSWORD")
    if not password or not (token or args.check):
        parser.error("Set TEKKEN_WORKER_TOKEN and TEKKEN_OBS_PASSWORD in this PowerShell session.")

    from app.tekken_capture import ReplayCapture, ReplayError
    from app.tekken_youtube import PrivateYouTube

    try:
        recorder = ReplayCapture(args.recordings, args.scene, password, port=args.obs_port)
        if args.check:
            recorder.check()
            print("OBS is ready. No task was claimed and no video was recorded.")
            return 0
        uploader = PrivateYouTube(args.youtube_token_file) if args.youtube_token_file else None
        queue = TekkenHttpQueue(args.lab, token)
        worker_id = f"{socket.gethostname()}:{os.getpid()}"
        while True:
            try:
                status = run_once(queue, recorder, worker_id, uploader)
            except QueueUnavailable:
                status = "queue unavailable"
            if status != "idle" or not args.watch:
                print("Tekken Worker: " + status, flush=True)
            if not args.watch:
                return int(status not in {"idle", "completed"})
            sleep(2)
    except KeyboardInterrupt:
        return 0
    except ReplayError as exc:
        parser.exit(1, str(exc) + "\n")
    except (OSError, RuntimeError, ValueError):
        parser.exit(1, "Tekken Worker could not start. Check the Lab URL, recording folder and local credentials.\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
