"""Fake Ollama server for tests (port 11434): lists one model and echoes chats."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class H(BaseHTTPRequestHandler):
    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"models": [{"name": "llama-prueba:latest", "size": 1000}]})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._send({"message": {"role": "assistant", "content": "Hola desde el modelo local: " + req["messages"][-1]["content"][-40:]}})


HTTPServer(("127.0.0.1", 11434), H).serve_forever()
