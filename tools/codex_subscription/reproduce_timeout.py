"""Replay independent catalog and model connections with the old transport limit."""

import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread


class OldGate(BaseHTTPRequestHandler):
    accepted = 0
    admitted = []

    def handle_request(self):
        if not self.__class__.accepted:
            self.__class__.accepted = 1
            self.__class__.admitted.append((self.command, self.path))
            self.send_response(204)
        else:
            self.send_response(409)
        self.end_headers()

    do_GET = do_POST = handle_request

    def log_message(self, *_):
        pass


def main():
    with HTTPServer(("127.0.0.1", 0), OldGate) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            checks = []
            for method, path in (
                ("GET", "/backend-api/codex/models"),
                ("POST", "/backend-api/codex/responses"),
            ):
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                try:
                    connection.request(method, path)
                    checks.append(connection.getresponse().status)
                finally:
                    connection.close()
        finally:
            server.shutdown()
            thread.join()
    assert checks == [204, 409]
    assert OldGate.admitted == [("GET", "/backend-api/codex/models")]
    print("Old gate: a startup GET consumes the connection; the later Responses POST cannot pass.")


if __name__ == "__main__":
    main()
