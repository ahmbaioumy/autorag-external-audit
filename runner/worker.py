"""Child process: decrypt in memory, ask, keep results encrypted.

All of its output goes to a private file. Only the progress file is read by the
parent, and only lines of the form "number seconds" reach the public log.
"""
import base64
import json
import os
import sys
import time
import traceback

from nacl.secret import SecretBox

from adapters import ADAPTERS
from box import seal_to_file


def main(input_path, pubkey_path, out_dir, work):
    key = base64.b64decode(sys.stdin.readline().strip(), validate=True)
    with open(input_path, "rb") as f:
        bundle = json.loads(SecretBox(key).decrypt(f.read()))
    del key

    results = {"complete": False, "items": []}

    def save():
        seal_to_file(os.path.join(out_dir, "results.bin"), pubkey_path,
                     json.dumps(results).encode())

    save()
    adapter = ADAPTERS[bundle["target"]]()
    try:
        adapter.start(bundle["setup"], work)
        with open(os.path.join(work, "progress.txt"), "w") as progress:
            for n, item in enumerate(bundle["items"], 1):
                began = time.monotonic()
                try:
                    row = {"ok": True, "reply": adapter.ask(item["q"])}
                except Exception:
                    row = {"ok": False, "error": traceback.format_exc()}
                row.update(n=n, id=item["id"], seconds=round(time.monotonic() - began, 1))
                results["items"].append(row)
                save()
                progress.write("%d %.1f\n" % (n, row["seconds"]))
                progress.flush()
        results["complete"] = True
        save()
    finally:
        adapter.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
