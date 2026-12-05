"""Verify the pinned Claude Code command against loopback fixtures in an offline container."""

import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from app.provider_contract import claude_confirmation, verify_output
from tools.claude_subscription_canary import canary_command

NONCE = "test-nonce"


class OfflineStub(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(self.path.partition("?")[0])
        self.server.tools_enabled |= bool(request.get("tools"))
        if self.server.text is None:
            status = 503
            content_type = "application/json"
            body = b'{"type":"error","error":{"type":"overloaded_error","message":"offline test"}}'
        else:
            status = 200
            content_type = "text/event-stream"
            body = stream_reply(request["model"], self.server.text)

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def stream_reply(model: str, text: str) -> bytes:
    usage = {"input_tokens": 10, "output_tokens": 2}
    message = {
        "type": "message", "role": "assistant", "id": "msg_fixture", "model": model,
        "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage,
    }
    events = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": usage},
        {"type": "message_stop"},
    ]
    return "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events).encode()


def check_fixture(retries: int, text: str | None = None, *, expected_failure: str | None = None) -> bool:
    with ThreadingHTTPServer(("127.0.0.1", 0), OfflineStub) as server:
        server.requests = []
        server.tools_enabled = False
        server.text = text
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = subprocess.run(
                canary_command(Path("/fixture/claude"), NONCE),
                env={
                    "HOME": "/work", "CLAUDE_CONFIG_DIR": "/work/.claude",
                    "ANTHROPIC_API_KEY": "offline-fixture-only",
                    "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}",
                    "CLAUDE_CODE_MAX_RETRIES": str(retries),
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                },
                cwd="/work", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=45,
            )
        finally:
            server.shutdown()
            thread.join()

    model_posts = server.requests.count("/v1/messages")
    expected_posts = retries + 1 if text is None else 1
    failure = verify_output("claude", result.stdout, result.returncode, NONCE,
                            synthetic=True, claude_text_result=True).failure
    print(json.dumps({
        "http_status": 503 if text is None else 200, "retries": retries,
        "model_posts": model_posts, "tools_enabled": server.tools_enabled, "failure": failure,
    }))
    return (
        server.requests == ["/v1/messages"] * expected_posts
        and not server.tools_enabled
        and failure == expected_failure
        and (result.returncode > 0 if text is None else result.returncode == 0)
    )


def main() -> int:
    if {interface.name for interface in Path("/sys/class/net").iterdir()} != {"lo"}:
        raise SystemExit("Run this fixture in Docker with --network none.")
    results = (
        check_fixture(0, expected_failure="process_error"),
        check_fixture(1, expected_failure="process_error"),
        check_fixture(0, claude_confirmation(NONCE)),
        check_fixture(0, "unexpected confirmation", expected_failure="verification_failed"),
    )
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
