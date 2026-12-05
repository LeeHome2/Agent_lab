import json
from datetime import datetime
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from time import sleep
from urllib.parse import urlsplit

from app.worker_messages import ClaimRequest, ClaimResponse, FinishRequest, HeartbeatRequest, HeartbeatResponse
from app.worker_queue import Claim, LeaseExpired, QueueUnavailable, RunCancelled


class HttpWorkerQueue:
    worker_path = "/worker"

    def __init__(self, base_url: str, token: str):
        url = urlsplit(base_url)
        if (
            url.scheme not in {"http", "https"} or not url.hostname
            or url.username is not None or url.query or url.fragment
        ):
            raise ValueError("WORKER_API_URL must be an HTTP or HTTPS base URL.")
        if not token or not token.isascii() or any(char.isspace() for char in token):
            raise ValueError("WORKER_API_TOKEN must be a nonempty ASCII token without whitespace.")

        self.connect = HTTPSConnection if url.scheme == "https" else HTTPConnection
        self.host = url.hostname
        self.port = url.port
        self.prefix = url.path.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def claim(self, worker_id: str, *, renewable: bool = True) -> Claim | None:
        request = ClaimRequest(worker_id=worker_id, renewable_lease=renewable)
        status, body = self._request("POST", f"{self.worker_path}/claim", request.model_dump_json(exclude_defaults=True))
        if status == 204:
            return None
        if status != 200:
            raise RuntimeError(f"Worker claim returned HTTP {status}")
        response = ClaimResponse.model_validate_json(body)
        return Claim(response.task_id, response.run_id, response.payload, response.lease_token)

    def renew(self, claim: Claim) -> datetime:
        if claim.lease_token is None:
            raise ValueError("Claim does not have a renewable lease.")
        request = HeartbeatRequest(task_id=claim.task_id, lease_token=claim.lease_token)
        status, body = self._request(
            "POST", f"{self.worker_path}/runs/{claim.run_id}/heartbeat", request.model_dump_json()
        )
        if status != 200:
            self._raise_claim_error("heartbeat", status, body)
        return HeartbeatResponse.model_validate_json(body).lease_expires_at

    def is_cancelled(self, claim: Claim) -> bool:
        path = f"{self.worker_path}/runs/{claim.run_id}/cancellation?task_id={claim.task_id}"
        status, body = self._request("GET", path)
        if status != 200:
            raise RuntimeError(f"Worker cancellation check returned HTTP {status}")
        return json.loads(body)["cancelled"]

    def finish(
        self, claim: Claim, *, result: dict | None = None, error: str | None = None
    ) -> None:
        request = FinishRequest(task_id=claim.task_id, lease_token=claim.lease_token, result=result, error=error)
        for attempt in range(3):
            try:
                status, body = self._request(
                    "POST", f"{self.worker_path}/runs/{claim.run_id}/finish", request.model_dump_json(exclude_none=True)
                )
                break
            except QueueUnavailable:
                if attempt == 2:
                    raise
                sleep(0.25)
        if status == 204:
            return
        self._raise_claim_error("finish", status, body)

    @staticmethod
    def _raise_claim_error(operation: str, status: int, body: bytes) -> None:
        if status == 409:
            detail = json.loads(body).get("detail")
            if detail == "lease_expired":
                raise LeaseExpired("Worker execution lease expired")
            if detail == "run_cancelled":
                raise RunCancelled("Worker execution was cancelled")
        raise RuntimeError(f"Worker {operation} returned HTTP {status}")

    def _request(self, method: str, path: str, body: str | None = None) -> tuple[int, bytes]:
        connection = self.connect(self.host, self.port, timeout=2)
        try:
            data = body.encode() if body is not None else None
            connection.request(method, self.prefix + path, data, self.headers)
            response = connection.getresponse()
            content = response.read()
        except (OSError, HTTPException) as exc:
            raise QueueUnavailable("Worker API connection failed") from exc
        finally:
            connection.close()
        if response.status >= 500:
            raise QueueUnavailable(f"Worker API returned HTTP {response.status}")
        return response.status, content
