import base64, json, time
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
import jwt
AUD = "/projects/123/locations/europe-north1/services/agents"
def make(key, **over):
    now = int(time.time())
    c = {"iss": "https://cloud.google.com/iap", "aud": AUD, "sub": "sts.google.com:abc123", "email": "a@example.com", "iat": now, "exp": now + 600} | over
    return jwt.encode(c, key, algorithm="ES256", headers={"kid": "k1"})
key, other = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
point = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()
good = [make(key, n=i) for i in range(40)]
h, p, s = good[0].split(".")
forged = json.loads(base64.urlsafe_b64decode(p + "==")) | {"sub": "sts.google.com:admin"}
none = b(b'{"alg":"none","kid":"k1"}') + "." + p + "."
json.dump({"point": b(point), "good": good, "bad": [make(other), h + "." + b(json.dumps(forged).encode()) + "." + s, make(key, aud="/projects/123/other"), make(key, iss="https://evil"), make(key, exp=int(time.time()) - 60), none, h + "." + p + "." + b(b"\0" * 64), "garbage"]}, open("cases.json", "w"))
