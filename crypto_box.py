import hashlib
import hmac
import secrets


def derive_session_key(pin, nonce_a, nonce_b):
    salt = nonce_a + nonce_b
    return hashlib.scrypt(pin.encode("utf-8"), salt=salt, n=2**13, r=8, p=1, dklen=32)


def make_nonce():
    return secrets.token_bytes(16)


def sign_frame(key, msg_type, payload):
    return hmac.new(key, bytes([msg_type]) + payload, hashlib.sha256).digest()


def verify_frame(key, msg_type, payload, tag):
    expected = sign_frame(key, msg_type, payload)
    return hmac.compare_digest(expected, tag)
