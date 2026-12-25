"""Open a result file: decrypt_results.py PRIVATEKEYFILE IN.bin OUT"""
import os
import sys

from nacl.exceptions import CryptoError
from nacl.public import PrivateKey, SealedBox

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "runner"))
from box import read_b64, write_atomic  # noqa: E402

key_path, in_path, out_path = sys.argv[1:]
with open(in_path, "rb") as f:
    data = f.read()
try:
    plain = SealedBox(PrivateKey(read_b64(key_path))).decrypt(data)
except CryptoError:
    sys.exit("refused: file changed or wrong key")
write_atomic(out_path, plain)
print("decrypted")
