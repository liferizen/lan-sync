import http.server
import os
import secrets
import socket
import sys
import threading

from node import SyncServer, pull_from_peer
from store import SyncStore
from web_ui import make_web_handler


def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def main():
    if len(sys.argv) < 2:
        print("команды:")
        print("  python main.py serve <folder> [pin] [tcp_port] [web_port]")
        print("  python main.py pull <host:port> <pin> <dest_folder>")
        return 1

    cmd = sys.argv[1]
    if cmd == "serve":
        folder = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "shared")
        pin = sys.argv[3] if len(sys.argv) > 3 else str(secrets.randbelow(9000) + 1000)
        tcp_port = int(sys.argv[4]) if len(sys.argv) > 4 else 9444
        web_port = int(sys.argv[5]) if len(sys.argv) > 5 else 8095

        os.makedirs(folder, exist_ok=True)
        store = SyncStore(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sync.db"))
        tcp_srv = SyncServer(folder, pin, host="0.0.0.0", port=tcp_port, store=store)
        tcp_srv.start()
        t = threading.Thread(target=tcp_srv.serve_forever, daemon=True)
        t.start()

        ip = get_lan_ip()
        web_srv = http.server.ThreadingHTTPServer(("0.0.0.0", web_port), make_web_handler(folder, pin, tcp_srv.port, ip, store))
        print(f"sync folder: {os.path.abspath(folder)}")
        print(f"tcp node:    {ip}:{tcp_srv.port} (pin={pin})")
        print(f"web ui:      http://{ip}:{web_srv.server_address[1]}")
        try:
            web_srv.serve_forever()
        except KeyboardInterrupt:
            tcp_srv.stop()
            web_srv.shutdown()
            web_srv.server_close()
        return 0

    if cmd == "pull" and len(sys.argv) >= 5:
        host_port, pin, dest = sys.argv[2], sys.argv[3], sys.argv[4]
        host, port_s = host_port.rsplit(":", 1)
        store = SyncStore(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sync.db"))
        res = pull_from_peer(host, int(port_s), pin, dest, store=store)
        print(res)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
