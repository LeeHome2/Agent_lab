import argparse
import json
import ssl
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from app.worker_queue import QueueUnavailable


class WorkerGatewayClient:
    def __init__(self, base_url: str, credential_file: Path, ca_file: Path):
        url = urlsplit(base_url)
        if (url.scheme != "https" or not url.hostname or url.path not in ("", "/")
                or url.username is not None or url.query or url.fragment):
            raise ValueError("Use a Worker gateway HTTPS origin.")
        self.host = url.hostname
        self.port = url.port
        self.credential_file = credential_file
        self.context = ssl.create_default_context(cafile=str(ca_file))

    def request(self, method: str, path: str, body: dict | None = None) -> tuple[int, bytes]:
        with self.credential_file.open(encoding="ascii") as file:
            credential = file.read(256).strip()
        if not credential or any(char.isspace() for char in credential):
            raise ValueError("Invalid credential file.")
        headers = {"Authorization": f"Bearer {credential}", "Content-Type": "application/json"}
        try:
            with closing(HTTPSConnection(self.host, self.port, context=self.context, timeout=5)) as connection:
                connection.request(method, path, json.dumps(body, default=str) if body is not None else None, headers)
                response = connection.getresponse()
                status, data = response.status, response.read()
        except ssl.SSLCertVerificationError:
            raise
        except (OSError, HTTPException) as exc:
            raise QueueUnavailable("Worker gateway connection unavailable.") from exc
        if status >= 500:
            raise QueueUnavailable(f"Worker gateway returned HTTP {status}.")
        return status, data


def verify_identity(base_url: str, node_id: UUID, credential_file: Path, ca_file: Path) -> dict:
    client = WorkerGatewayClient(base_url, credential_file, ca_file)
    status, raw = client.request("GET", f"/worker/v2/nodes/{node_id}/identity")
    if status != 200:
        raise RuntimeError(f"Worker gateway returned HTTP {status}.")
    data = json.loads(raw)
    if data["node_id"] != str(node_id):
        raise RuntimeError("Worker gateway returned another node identity.")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify a Mock Worker identity over TLS.")
    parser.add_argument("--url", required=True)
    parser.add_argument("--node", required=True, type=UUID)
    parser.add_argument("--credential-file", required=True, type=Path)
    parser.add_argument("--ca-file", required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify_identity(args.url, args.node, args.credential_file, args.ca_file)))
    except (OSError, ValueError, RuntimeError, QueueUnavailable) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
