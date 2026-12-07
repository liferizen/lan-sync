import http.server
import json
import os
import urllib.parse

from chunker import build_manifest
from node import safe_rel_path


UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


def make_web_handler(root_dir, pin, tcp_port, lan_addr, store):
    class Handler(http.server.BaseHTTPRequestHandler):
        def _send_json(self, obj, code=200):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_ui(self, name, ctype):
            path = os.path.join(UI_DIR, name)
            if not os.path.isfile(path):
                self.send_error(404)
                return
            with open(path, "rb") as f:
                raw = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/":
                self._send_ui("index.html", "text/html; charset=utf-8")
            elif parsed.path == "/style.css":
                self._send_ui("style.css", "text/css; charset=utf-8")
            elif parsed.path == "/app.js":
                self._send_ui("app.js", "application/javascript; charset=utf-8")
            elif parsed.path == "/api/state":
                files = [
                    {"path": m["path"], "size": m["size"], "chunks": len(m["chunks"]), "hash": m["hash"][:12]}
                    for m in build_manifest(root_dir)
                ]
                self._send_json({
                    "lan_ip": lan_addr,
                    "tcp_port": tcp_port,
                    "pin": pin,
                    "files": files,
                    "events": store.recent_events(25) if store else [],
                })
            elif parsed.path.startswith("/dl/"):
                rel = urllib.parse.unquote(parsed.path[4:])
                try:
                    fp = safe_rel_path(root_dir, rel)
                except ValueError:
                    self.send_error(403)
                    return
                if not os.path.isfile(fp):
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(os.path.getsize(fp)))
                self.end_headers()
                with open(fp, "rb") as f:
                    while True:
                        chunk = f.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            else:
                self.send_error(404)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/upload":
                clen = int(self.headers.get("Content-Length") or 0)
                raw_name = self.headers.get("X-File-Name", "upload.bin")
                safe_base = os.path.basename(urllib.parse.unquote(raw_name).replace("\\", "/")).strip() or "upload.bin"
                dest = safe_rel_path(root_dir, safe_base)
                with open(dest, "wb") as f:
                    rem = clen
                    while rem > 0:
                        chunk = self.rfile.read(min(65536, rem))
                        if not chunk:
                            break
                        f.write(chunk)
                        rem -= len(chunk)
                self._send_json({"ok": True, "file": safe_base, "size": os.path.getsize(dest)})
                return
            self.send_error(404)

        def log_message(self, *args):
            pass

    return Handler
