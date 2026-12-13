"""Job-scoped message authentication over the private, directional slot volumes."""

import hmac
import json


def signature(key, name, payload):
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    return hmac.digest(bytes.fromhex(key), name.encode() + b"\0" + raw, "sha256").hex()


def sign(key, name, payload):
    return dict(payload, mac=signature(key, name, payload))


def verify(key, name, data):
    payload = dict(data)
    mac = payload.pop("mac", "")
    if not hmac.compare_digest(mac, signature(key, name, payload)):
        raise ValueError("Invalid job message")
    return payload
