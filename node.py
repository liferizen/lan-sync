import json
import os
import socket
import struct
import threading
import time

from chunker import build_manifest, file_chunks, index_local_chunks, read_chunk
from crypto_box import derive_session_key, make_nonce
from proto import (
    MSG_AUTH_OK,
    MSG_BYE,
    MSG_CHUNK_DATA,
    MSG_CHUNK_REQ,
    MSG_ERR,
    MSG_HELLO,
    MSG_MANIFEST,
    MSG_MANIFEST_REQ,
    recv_plain,
    recv_signed,
    send_plain,
    send_signed,
)


def safe_rel_path(root, rel_path):
    clean = rel_path.replace("\\", "/").lstrip("/")
    joined = os.path.abspath(os.path.join(root, *clean.split("/")))
    root_abs = os.path.abspath(root)
    if not (joined == root_abs or joined.startswith(root_abs + os.sep)):
        raise ValueError(f"path escape blocked: {rel_path}")
    return joined


class SyncServer:
    def __init__(self, root_dir, pin, host="0.0.0.0", port=9444, store=None):
        self.root_dir = os.path.abspath(root_dir)
        self.pin = pin
        self.host = host
        self.port = port
        self.store = store
        self.sock = None
        self.running = False
        os.makedirs(self.root_dir, exist_ok=True)

    def start(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((self.host, self.port))
        self.sock.listen(32)
        self.sock.settimeout(0.5)
        self.port = self.sock.getsockname()[1]
        self.running = True

    def serve_forever(self):
        if not self.running:
            self.start()
        while self.running:
            try:
                conn, addr = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            t = threading.Thread(target=self._handle_client, args=(conn, addr), daemon=True)
            t.start()

    def stop(self):
        self.running = False
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass

    def _handle_client(self, conn, addr):
        t0 = time.monotonic()
        bytes_sent = 0
        files_touched = set()
        try:
            conn.settimeout(15.0)
            mtype, nonce_c = recv_plain(conn, max_len=64)
            if mtype != MSG_HELLO or len(nonce_c) != 16:
                return
            nonce_s = make_nonce()
            send_plain(conn, MSG_HELLO, nonce_s)
            key = derive_session_key(self.pin, nonce_c, nonce_s)

            mtype, _ = recv_signed(conn, key)
            if mtype != MSG_AUTH_OK:
                return
            send_signed(conn, key, MSG_AUTH_OK, b"ok")

            while True:
                mtype, payload = recv_signed(conn, key)
                if mtype == MSG_BYE:
                    break
                if mtype == MSG_MANIFEST_REQ:
                    manifest = build_manifest(self.root_dir)
                    send_signed(conn, key, MSG_MANIFEST, manifest)
                elif mtype == MSG_CHUNK_REQ:
                    req = json.loads(payload.decode("utf-8"))
                    target = safe_rel_path(self.root_dir, req["path"])
                    idx = int(req["idx"])
                    raw = read_chunk(target, idx) if os.path.isfile(target) else b""
                    meta = struct.pack(">I", idx) + raw
                    send_signed(conn, key, MSG_CHUNK_DATA, meta)
                    bytes_sent += len(raw)
                    files_touched.add(req["path"])
        except Exception:
            try:
                send_plain(conn, MSG_ERR, b"sync error")
            except OSError:
                pass
        finally:
            conn.close()
            if self.store and bytes_sent > 0:
                self.store.add_event("serve", f"{addr[0]}:{addr[1]}", len(files_touched), bytes_sent, 0, (time.monotonic() - t0) * 1000)


def pull_from_peer(host, port, pin, dest_dir, store=None):
    t0 = time.monotonic()
    os.makedirs(dest_dir, exist_ok=True)
    local_pool = index_local_chunks(dest_dir)
    bytes_net = 0
    bytes_reused = 0
    files_synced = 0

    with socket.create_connection((host, port), timeout=15.0) as sock:
        nonce_c = make_nonce()
        send_plain(sock, MSG_HELLO, nonce_c)
        mtype, nonce_s = recv_plain(sock, max_len=64)
        if mtype != MSG_HELLO:
            raise RuntimeError("handshake failed")
        key = derive_session_key(pin, nonce_c, nonce_s)

        send_signed(sock, key, MSG_AUTH_OK, b"auth")
        mtype, _ = recv_signed(sock, key)
        if mtype != MSG_AUTH_OK:
            raise PermissionError("auth rejected")

        send_signed(sock, key, MSG_MANIFEST_REQ, b"")
        mtype, raw_man = recv_signed(sock, key)
        if mtype != MSG_MANIFEST:
            raise RuntimeError("expected manifest")
        manifest = json.loads(raw_man.decode("utf-8"))

        for entry in manifest:
            rel = entry["path"]
            dest_path = safe_rel_path(dest_dir, rel)
            if os.path.isfile(dest_path):
                cur_hash, _ = file_chunks(dest_path)
                if cur_hash == entry["hash"]:
                    continue

            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            tmp_path = dest_path + ".part"
            with open(tmp_path, "wb") as out:
                for idx, ch_hash, _sz in entry["chunks"]:
                    if ch_hash in local_pool:
                        src_file, src_idx = local_pool[ch_hash]
                        data = read_chunk(src_file, src_idx)
                        bytes_reused += len(data)
                    else:
                        send_signed(sock, key, MSG_CHUNK_REQ, {"path": rel, "idx": idx})
                        rtype, rpayload = recv_signed(sock, key)
                        if rtype != MSG_CHUNK_DATA:
                            raise RuntimeError("expected chunk")
                        data = rpayload[4:]
                        bytes_net += len(data)
                    out.write(data)
            os.replace(tmp_path, dest_path)
            files_synced += 1

        send_signed(sock, key, MSG_BYE, b"")

    elapsed_ms = (time.monotonic() - t0) * 1000.0
    if store:
        store.add_event("pull", f"{host}:{port}", files_synced, bytes_net, bytes_reused, elapsed_ms)
    return {
        "files_synced": files_synced,
        "bytes_net": bytes_net,
        "bytes_reused": bytes_reused,
        "duration_ms": round(elapsed_ms, 1),
    }
