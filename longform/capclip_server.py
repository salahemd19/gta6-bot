"""Local-only server for a CapClip montage session (127.0.0.1).

GET  /                 -> C:\\Users\\salah\\CapClip (capclip.html)
GET  /media/<file>     -> the project's render folder (read-only), e.g. /media/lf002_final.mp4
GET  /loader.js        -> longform/capclip_load.js, which loads r/cc_project.json into the open editor
POST /save?name=x.mp4  -> writes the CapClip export to long-form/exports/<name> (plain file name only);
                          &part=0, 1, 2... saves a large file in pieces, in order;
                          sheet_<n>.jpg (contact sheets) goes to the render folder

Run:  python longform/capclip_server.py <project-id> [port]
"""
import http.server
import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
CAPCLIP = Path(os.environ.get("CAPCLIP_DIR", r"C:\Users\salah\CapClip"))
PID = sys.argv[1] if len(sys.argv) > 1 else "lf002"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8790
MEDIA = ROOT / "db" / "longform" / "projects" / PID / "r"
EXPORTS = ROOT.parent / "long-form" / "exports"


class H(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # keep-alive: closing after each reply made Windows reset the socket mid-page

    def translate_path(self, path):
        p = unquote(urlparse(path).path)
        if p.startswith("/media/"):
            name = Path(p[len("/media/"):]).name
            return str(MEDIA / name)
        if p == "/loader.js":
            return str(ROOT / "longform" / "capclip_load.js")
        return str(CAPCLIP / (Path(p.lstrip("/")).name or "capclip.html"))

    def do_POST(self):
        q = parse_qs(urlparse(self.path).query)
        name = (q.get("name") or ["capclip_export.mp4"])[0]
        if urlparse(self.path).path != "/save" or not re.fullmatch(r"[\w\- .]+\.(mp4|webm)|sheet_\d+\.jpg", name):
            self.send_error(400)
            return
        n = int(self.headers.get("Content-Length", 0))
        EXPORTS.mkdir(parents=True, exist_ok=True)
        out = (MEDIA if name.endswith(".jpg") else EXPORTS) / name   # sheets go next to the project
        part = int((q.get("part") or ["0"])[0])   # a browser refuses one very large POST: parts 1, 2... are appended
        with open(out, "ab" if part else "wb") as f:
            left = n
            while left:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        msg = f"saved {out} ({n} bytes)".encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(msg)))
        self.end_headers()
        self.wfile.write(msg)


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
