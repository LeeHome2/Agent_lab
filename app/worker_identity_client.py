import argparse
import json
import ssl
from contextlib import closing
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID


def verify_identity(base_url: str, node_id: UUID, credential_file: Path, ca_file: Path) -> dict:
    url = urlsplit(base_url)
    if (url.scheme != "https" or not url.hostname or url.path not in ("", "/")
            or url.username is not None or url.query or url.fragment):
        raise ValueError("Use a Worker gateway HTTPS origin.")
    with credential_file.open(encoding="ascii") as file:
        credential = file.read(256).strip()
    if not credential or any(char.isspace() for char in credential):
        raise ValueError("Invalid credential file.")
    context = ssl.create_default_context(cafile=str(ca_file))
    with closing(HTTPSConnection(url.hostname, url.port, context=context, timeout=5)) as connection:
        connection.request("GET", f"/worker/v2/nodes/{node_id}/identity",
                           headers={"Authorization": f"Bearer {credential}"})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Worker gateway returned HTTP {response.status}.")
        data = json.loads(response.read(4096))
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
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
