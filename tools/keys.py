"""Make keys into a folder outside the repository. Prints no key material."""
import base64
import os
import sys

from nacl.public import PrivateKey
from nacl.secret import SecretBox
from nacl.utils import random

folder = sys.argv[1]
private = PrivateKey.generate()
os.makedirs(folder, exist_ok=True)
for name, raw in (("job.key", random(SecretBox.KEY_SIZE)),
                  ("results.key", bytes(private)),
                  ("results.pub", bytes(private.public_key))):
    with open(os.path.join(folder, name), "xb") as f:  # never overwrites
        f.write(base64.b64encode(raw))
print("keys written")
