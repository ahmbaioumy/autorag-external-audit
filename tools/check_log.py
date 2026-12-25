"""Search raw run logs for test content: check_log.py PLAIN_BUNDLE.json LOGDIR RESULT.json...

Prints counts only. LOGDIR holds the raw log files; RESULT.json are the decrypted results of the same run.
"""
import base64
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "runner"))
from practice import THEMES  # noqa: E402

bundle_path, log_dir, *result_paths = sys.argv[1:]
with open(bundle_path, "rb") as f:
    bundle = json.load(f)
logs = []
for folder, _, names in os.walk(log_dir):
    for name in names:
        with open(os.path.join(folder, name), "rb") as f:
            logs.append(f.read().decode("utf-8", "replace"))
text = "\n".join(logs).lower()
words = {token for log in logs for token in re.findall(r"[A-Za-z0-9_\-]+", log)}

groups = {
    "questions": [i["q"] for d in bundle["databases"] for i in d["items"]],
    "database names": [d["admin"]["name"] for d in bundle["databases"]],
    "table names": [t for theme in THEMES.values() for t in (theme[0], theme[2], theme[4], theme[7])],
    "addresses": ["http://127.0.0.1", "127.0.0.1:8765", ".db"],
}
hashes = set()
answers = set()
for path in result_paths:
    with open(path, "rb") as f:
        result = json.load(f)
    hashes |= set(result.get("secret_hashes", []))
    for item in result.get("items", []):
        shown = (item.get("answer") or {}).get("shown", "").strip()
        if len(shown) > 5:
            answers.add(shown)
groups["answers"] = sorted(answers)
for name, values in groups.items():
    hits = sum(1 for v in values if v.lower() in text)
    print("%s: searched %d, found %d" % (name, len(values), hits))
found = sum(1 for w in words if hashlib.sha256(w.encode()).hexdigest() in hashes)
print("sign-ins: searched %d (by hash), found %d" % (len(hashes), found))
keys = [a for a in os.environ.get("KEY_FILES", "").split(os.pathsep) if a]
hits = 0
for path in keys:
    with open(path, "rb") as f:
        key = f.read().strip().decode()
    hits += key.lower() in text or base64.b64decode(key).hex() in text
print("keys: searched %d, found %d" % (len(keys), hits))
print("log files: %d, bytes: %d" % (len(logs), sum(map(len, logs))))
