import hmac
import hashlib

def verify_hmac_signature(raw_body: bytes, received_signature: str, secret: str) -> bool:
    if not received_signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received_signature)
