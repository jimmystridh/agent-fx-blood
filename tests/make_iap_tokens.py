"""Writes iap_tokens.json: sign-in tokens like Google's, signed with throwaway keys. They expire in 2100.

    uv run --with cryptography --with pyjwt tests/make_iap_tokens.py
"""
import base64, json, pathlib
from cryptography.hazmat.primitives.asymmetric import ec
import jwt

AUDIENCE = "/projects/1/locations/test/services/agents"
encode = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
key, stranger = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))

def token(signer=key, kid="known", **changes):
    claims = {"iss": "https://cloud.google.com/iap", "aud": AUDIENCE, "sub": "accounts.google.com:1", "email": "ada@example.com", "exp": 4102444800} | changes
    return jwt.encode(claims, signer, algorithm="ES256", headers={"kid": kid})

header, claims, signature = token().split(".")
other_user = encode(json.dumps(json.loads(base64.urlsafe_b64decode(claims + "==")) | {"sub": "accounts.google.com:2"}).encode())
numbers = key.public_key().public_numbers()
json.dump({
    "audience": AUDIENCE,
    "keys": {"keys": [{"alg": "ES256", "crv": "P-256", "kid": "known", "kty": "EC", "use": "sig", "x": encode(numbers.x.to_bytes(32, "big")), "y": encode(numbers.y.to_bytes(32, "big"))}]},
    "good": [token(n=n) for n in range(40)],
    "bad": {
        "signed by a stranger": token(stranger), "unknown key": token(stranger, kid="unknown"), "changed user": f"{header}.{other_user}.{signature}",
        "another service": token(aud="/projects/1/locations/test/services/other"), "another issuer": token(iss="https://accounts.google.com"), "expired": token(exp=1700000000),
        "no signature": encode(b'{"alg":"none","kid":"known"}') + f".{claims}.", "zero signature": f"{header}.{claims}.{encode(bytes(64))}", "not a token": "garbage", "empty": "",
    },
}, open(pathlib.Path(__file__).parent / "iap_tokens.json", "w"), indent=1)
