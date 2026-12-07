import json
import struct

from crypto_box import sign_frame, verify_frame


MSG_HELLO = 1
MSG_AUTH_OK = 2
MSG_MANIFEST_REQ = 3
MSG_MANIFEST = 4
MSG_CHUNK_REQ = 5
MSG_CHUNK_DATA = 6
MSG_ERR = 7
MSG_BYE = 8


def _recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("socket closed")
        buf.extend(chunk)
    return bytes(buf)


def send_plain(sock, msg_type, payload):
    hdr = struct.pack(">BI", msg_type, len(payload))
    sock.sendall(hdr + payload)


def recv_plain(sock, max_len=16 * 1024 * 1024):
    hdr = _recv_exact(sock, 5)
    msg_type, size = struct.unpack(">BI", hdr)
    if size > max_len:
        raise ValueError("frame too large")
    payload = _recv_exact(sock, size) if size else b""
    return msg_type, payload


def send_signed(sock, key, msg_type, obj_or_bytes):
    raw = obj_or_bytes if isinstance(obj_or_bytes, (bytes, bytearray)) else json.dumps(obj_or_bytes).encode("utf-8")
    tag = sign_frame(key, msg_type, raw)
    hdr = struct.pack(">BI", msg_type, len(raw))
    sock.sendall(hdr + tag + raw)


def recv_signed(sock, key, max_len=16 * 1024 * 1024):
    hdr = _recv_exact(sock, 5)
    msg_type, size = struct.unpack(">BI", hdr)
    if size > max_len:
        raise ValueError("frame too large")
    tag = _recv_exact(sock, 32)
    payload = _recv_exact(sock, size) if size else b""
    if not verify_frame(key, msg_type, payload, tag):
        raise PermissionError("bad hmac or wrong pin")
    return msg_type, payload
