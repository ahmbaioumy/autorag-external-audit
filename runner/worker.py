"""Child process: decrypt in memory, drive the app, keep results encrypted.

It is started only after the protections were proven. All of its output goes to a private file. Only the progress
file is read by the parent, and only lines of the form "number seconds" reach the public log.
"""
import base64
import json
import os
import sys

from nacl.secret import SecretBox

import driver
from box import seal_to_file


def main(input_path, pubkey_path, out_dir, work):
    start = json.loads(sys.stdin.readline())
    with open(input_path, "rb") as f:
        bundle = json.loads(SecretBox(base64.b64decode(start.pop("key"), validate=True)).decrypt(f.read()))
    entry = bundle["databases"][start["job"] - 1]

    results = {"complete": False, "job": start["job"], "app_commit": bundle.get("app_commit"), "admin_steps": [],
               "admin_counts": {"clicks": 0, "typed": 0}, "user_counts": {"clicks": 0, "typed": 0},
               "proposals": [], "decisions": [], "build_seconds": None, "items": [], "secret_hashes": []}

    def save():
        seal_to_file(os.path.join(out_dir, "results.bin"), pubkey_path, json.dumps(results).encode())

    save()
    with open(os.path.join(work, "progress.txt"), "w") as progress_file:
        def progress(number, seconds):
            progress_file.write("%d %.1f\n" % (number, seconds))
            progress_file.flush()

        results["complete"] = driver.drive(entry, start["user"], start["password"], results, save, progress,
                                           start["fault"], work, start["name_server"])
    save()
    if not results["complete"]:
        sys.exit(1)


if __name__ == "__main__":
    main(*sys.argv[1:])
