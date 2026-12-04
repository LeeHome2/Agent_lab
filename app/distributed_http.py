import json
from datetime import datetime
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID, uuid4

from app.worker_identity_client import WorkerGatewayClient
from app.worker_queue import Claim, LeaseExpired, QueueUnavailable, RunCancelled


class DistributedHttpQueue:
    def __init__(self, url: str, credential: Path, ca: Path):
        self.client = WorkerGatewayClient(url, credential, ca)
        self.instance_id = uuid4()
        self.request_id = uuid4()
        self.next_presence = 0.0

    def _post(self, path: str, data: dict) -> tuple[int, dict]:
        status, raw = self.client.request("POST", "/worker/v2" + path, data)
        if status == 409:
            reason = json.loads(raw).get("detail")
            if reason == "lease_expired":
                raise LeaseExpired("Worker execution lease expired")
            if reason == "run_cancelled":
                raise RunCancelled("Worker execution was cancelled")
        if status not in (200, 204):
            raise RuntimeError(f"Worker gateway returned HTTP {status}.")
        return status, json.loads(raw) if raw else {}

    def claim(self, worker_id: str, *, renewable: bool = True) -> Claim | None:
        if not renewable:
            raise ValueError("A distributed claim requires a renewable lease.")
        if monotonic() >= self.next_presence:
            self._post("/presence", {})
            self.next_presence = monotonic() + 15
        status, data = self._post("/claim", {"instance_id": self.instance_id, "request_id": self.request_id})
        self.request_id = uuid4()
        if status == 204:
            return None
        return Claim(UUID(data["task_id"]), UUID(data["run_id"]), data["payload"], UUID(data["lease_token"]))

    def _run_post(self, claim: Claim, operation: str, **data) -> dict:
        return self._post(f"/runs/{claim.run_id}/{operation}", {
            "task_id": claim.task_id, "lease_token": claim.lease_token, "instance_id": self.instance_id, **data,
        })[1]

    def renew(self, claim: Claim) -> datetime:
        return datetime.fromisoformat(self._run_post(claim, "heartbeat")["lease_expires_at"])

    def is_cancelled(self, claim: Claim) -> bool:
        return self._run_post(claim, "status")["cancelled"]

    def finish(self, claim: Claim, *, result: dict | None = None, error: str | None = None) -> None:
        for attempt in range(3):
            try:
                self._run_post(claim, "finish", result=result, error=error)
                return
            except QueueUnavailable:
                if attempt == 2:
                    raise
                sleep(0.25)
