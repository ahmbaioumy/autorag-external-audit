"""Encrypt a question file: encrypt_questions.py KEYFILE PLAIN.json OUT.bin"""
import json
import os
import sys

from nacl.secret import SecretBox

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "runner"))
from box import read_b64, write_atomic  # noqa: E402

key_path, plain_path, out_path = sys.argv[1:]
with open(plain_path, "rb") as f:
    bundle = json.load(f)
write_atomic(out_path, bytes(SecretBox(read_b64(key_path)).encrypt(json.dumps(bundle).encode())))
print("encrypted")
