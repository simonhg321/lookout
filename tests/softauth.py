"""Test-only software authenticator. Emits what a browser's credential.toJSON() would."""
import hashlib
import json
import os
import struct

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

UP, UV, AT = 0x01, 0x04, 0x40


class SoftAuth:
    def __init__(self, rp_id="localhost", origin="http://localhost"):
        self.rp_id = rp_id
        self.origin = origin
        self.uv = True          # set False to clear the UV flag
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(32)
        self.counter = 0

    def _flags(self, extra=0):
        return UP | (UV if self.uv else 0) | extra

    def _client_data(self, typ, options):
        return json.dumps({
            "type": typ,
            "challenge": options["challenge"],
            "origin": self.origin,
            "crossOrigin": False,
        }).encode()

    def create(self, options_json):
        opts = json.loads(options_json)
        nums = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1,
                            -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")})
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest()
                     + bytes([self._flags(AT)]) + struct.pack(">I", self.counter)
                     + b"\x00" * 16 + struct.pack(">H", len(self.cred_id)) + self.cred_id + cose)
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        cid = bytes_to_base64url(self.cred_id)
        return {
            "id": cid, "rawId": cid, "type": "public-key",
            "authenticatorAttachment": "platform",
            "clientExtensionResults": {},
            "response": {
                "clientDataJSON": bytes_to_base64url(self._client_data("webauthn.create", opts)),
                "attestationObject": bytes_to_base64url(att),
                "transports": ["internal"],
            },
        }

    def get(self, options_json):
        opts = json.loads(options_json)
        self.counter += 1
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest()
                     + bytes([self._flags()]) + struct.pack(">I", self.counter))
        cdj = self._client_data("webauthn.get", opts)
        sig = self.key.sign(auth_data + hashlib.sha256(cdj).digest(), ec.ECDSA(hashes.SHA256()))
        cid = bytes_to_base64url(self.cred_id)
        return {
            "id": cid, "rawId": cid, "type": "public-key",
            "authenticatorAttachment": "platform",
            "clientExtensionResults": {},
            "response": {
                "clientDataJSON": bytes_to_base64url(cdj),
                "authenticatorData": bytes_to_base64url(auth_data),
                "signature": bytes_to_base64url(sig),
                "userHandle": bytes_to_base64url(b"simon"),
            },
        }
