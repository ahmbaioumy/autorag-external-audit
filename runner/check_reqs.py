"""Refuse a requirement file of the app that holds anything but pinned names and their hashes.

An option line (another index, --no-binary, -r, -e) or a direct address could make pip run code during the install.
"""
import re
import sys

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9._,-]+\])?==[A-Za-z0-9.!+]+"
                  r"( *; *[A-Za-z0-9_ .<>=!'\"()]+)?")
HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}")


def check(path):
    with open(path, encoding="utf-8") as f:
        text = f.read().replace("\\\r\n", " ").replace("\\\n", " ")
    for line in text.splitlines():
        line = re.sub(r"(^|\s)#.*", "", line).strip()
        if not line:
            continue
        rest = HASH.sub("", line).strip()
        if not NAME.fullmatch(rest):
            sys.exit("requirement file refused")


if __name__ == "__main__":
    for one in sys.argv[1:]:
        check(one)
