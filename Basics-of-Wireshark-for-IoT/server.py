from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from datetime import datetime

folder = Path("captures")
folder.mkdir(exist_ok=True)


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/upload":
            self.send_error(404)
            return

        if self.headers.get("Content-Type") != "image/jpeg":
            self.send_error(415)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400)
            return

        if not 0 < length <= 2_000_000:
            self.send_error(400)
            return

        self.connection.settimeout(10)
        try:
            data = self.rfile.read(length)
        except (TimeoutError, OSError):
            self.send_error(408, "Upload timed out")
            return

        if (len(data) != length
                or not data.startswith(b"\xff\xd8")
                or not data.endswith(b"\xff\xd9")):
            self.send_error(400, "Invalid JPEG")
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = folder / f"capture_{timestamp}.jpg"
        filename.write_bytes(data)

        print(f"[+] Received {len(data)} bytes from {self.client_address[0]}", flush=True)
        print(f"[+] Saved: {filename}", flush=True)

        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")


if __name__ == "__main__":
    print("IoT Camera Receiver", flush=True)
    print("Listening on port 5000", flush=True)
    HTTPServer(("0.0.0.0", 5000), Receiver).serve_forever()
