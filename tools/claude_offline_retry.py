"""Verify Claude Code's 503 retry behavior using a loopback stub in an offline container."""

import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread


class OfflineStub(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append(self.path.partition("?")[0])
        body = b'{"type":"error","error":{"type":"overloaded_error","message":"offline test"}}'
        self.send_response(503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def check_retries(retries: int) -> bool:
    with ThreadingHTTPServer(("127.0.0.1", 0), OfflineStub) as server:
        server.requests = []
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = subprocess.run(
                [
                    "/fixture/claude", "--print", "--output-format", "json", "--safe-mode", "--restricted",
                    "--no-session-persistence", "--no-chrome", "--permission-prompts", "none", "--tools", "",
                    "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--max-turns", "1",
                    "--model", "claude-haiku-4-5", "Return the word offline.",
                ],
                env={
                    "HOME": "/work", "CLAUDE_CONFIG_DIR": "/work/.claude",
                    "ANTHROPIC_API_KEY": "offline-fixture-only",
                    "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}",
                    "CLAUDE_CODE_MAX_RETRIES": str(retries),
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                },
                cwd="/work",
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=45,
            )
        finally:
            server.shutdown()
            thread.join()

    expected = ["/v1/messages"] * (retries + 1)
    model_posts = server.requests.count("/v1/messages")
    print(json.dumps({"retries": retries, "model_posts": model_posts, "exit": result.returncode}))
    return result.returncode > 0 and server.requests == expected


def main() -> int:
    if {interface.name for interface in Path("/sys/class/net").iterdir()} != {"lo"}:
        raise SystemExit("Run this fixture in Docker with --network none.")
    no_retry = check_retries(0)
    one_retry = check_retries(1)
    return 0 if no_retry and one_retry else 1


if __name__ == "__main__":
    raise SystemExit(main())
