"""Encryption helpers (PyNaCl / libsodium)."""
import base64
import os

from nacl.public import PublicKey, SealedBox


def read_b64(path):
    with open(path, "rb") as f:
        return base64.b64decode(f.read().strip(), validate=True)


def write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def seal_to_file(path, pubkey_path, data):
    write_atomic(path, SealedBox(PublicKey(read_b64(pubkey_path))).encrypt(data))
