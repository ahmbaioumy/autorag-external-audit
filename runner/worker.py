"""Child process: decrypt in memory, drive the app, keep results encrypted.

It is started only after the protections were proven. All of its output goes to a private file. Only the progress
file is read by the parent, and only lines of the form "number seconds" reach the public log.
"""
import base64
import json
import os
import shutil
import sys
import time

from nacl.secret import SecretBox

import driver
import fetch
import practice
from box import seal_to_file


CONFIRM_WORD = "MEASURE"


def select(bundle, mode, number):
    """The job's database entry. In a supplement run: the listed database, its listed items and its change sets."""
    if mode != "supplement":
        return dict(bundle["databases"][number - 1])
    plan = bundle["supplement"][number - 1]
    entry = dict(bundle["databases"][plan["database"] - 1])
    by_number = {item.get("n", position): item for position, item in enumerate(entry["items"], 1)}
    entry["items"] = [by_number[n] for n in plan["items"]]
    entry["update"] = plan["update"]
    return entry


def only(entry, places):
    """A repeat: the job's items at the given places (1 = first), each keeping its item number and its place."""
    chosen = []
    for place in places:
        item = dict(entry["items"][place - 1])
        item.update(n=item.get("n", place), place=place)
        chosen.append(item)
    return {**entry, "items": chosen}


def load_check(bundle, number, work, name_server):
    """Download, decrypt and check every hash. No app. The database stays in the runner's own folder. Counts only."""
    entry = bundle["databases"][number - 1]
    items = [dict(item) for item in entry["items"]]
    plans = [p for p in bundle.get("supplement", []) if p["database"] == number]
    counts = {"questions": len(items), "files_checked": 0, "databases_checked": 0, "texts_checked": 0,
              "texts_from_source": 0, "download_attempts": 0, "supplement_questions": 0, "statements_run": 0,
              "statements": sum(len(step["sql"]) for p in plans for step in p["update"]), "faults": 0}
    began = time.monotonic()
    database = os.path.join(work, "check.db")
    try:
        if entry.get("source"):
            record = fetch.load(entry["source"], items, database, work, name_server)
            counts.update(files_checked=record["files"], databases_checked=record["databases"],
                          texts_checked=record["texts_checked"], texts_from_source=record["texts_from_source"],
                          download_attempts=record["attempts"])
        else:
            practice.make(database, entry["theme"], entry["seed"])
            counts["texts_checked"] = fetch.texts(items, None, {})
        for plan in plans:
            numbers = {item.get("n", position) for position, item in enumerate(entry["items"], 1)}
            counts["supplement_questions"] += sum(n in numbers for n in plan["items"])
            copy = os.path.join(work, "check-copy.db")
            shutil.copyfile(database, copy)
            counts["statements_run"] += fetch.try_sets(copy, plan["update"])
    except Exception:
        counts["faults"] = 1
    counts["seconds"] = round(time.monotonic() - began)
    data = os.path.join(driver.ROOT, "data")
    counts["files_in_app_data_folder"] = len(os.listdir(data)) if os.path.isdir(data) else 0
    return counts


def main(input_path, pubkey_path, out_dir, work):
    start = json.loads(sys.stdin.readline())
    with open(input_path, "rb") as f:
        bundle = json.loads(SecretBox(base64.b64decode(start.pop("key"), validate=True)).decrypt(f.read()))
    mode = start["mode"]
    results = {"complete": False, "job": start["job"], "mode": mode, "app_commit": start["commit"]}

    def save():
        seal_to_file(os.path.join(out_dir, "results.bin"), pubkey_path, json.dumps(results).encode())

    with open(os.path.join(work, "progress.txt"), "w") as progress_file:
        def progress(number, seconds):
            progress_file.write("%d %.1f\n" % (number, seconds))
            progress_file.flush()

        if mode == "load":
            counts = results["counts"] = load_check(bundle, start["job"], work, start["name_server"])
            results["complete"] = not counts["faults"] and counts["texts_checked"] >= counts["texts_from_source"] \
                and counts["statements_run"] == counts["statements"] and not counts["files_in_app_data_folder"]
            progress(start["job"], counts["seconds"])
        else:
            # a second guard beside the workflow's: a real measurement needs the typed word
            if bundle.get("kind") != "sample" and start["confirm"] != CONFIRM_WORD:
                sys.exit(1)
            entry = select(bundle, mode, start["job"])
            places = [int(p) for p in start["repeat"].split(",") if p]
            if places:
                entry = only(entry, places)
                results["repeat"] = {"places": places, "item_numbers": [i["n"] for i in entry["items"]]}
            # extra steps are for practice only, never part of a measurement; all but "learn" are of the links mode
            extra = tuple(e for e in start.get("extra", "").split(",") if e)
            if extra and (bundle.get("kind") != "sample" or mode != "links" and set(extra) != {"learn"}):
                sys.exit(1)
            if extra:
                results["extra"] = list(extra)
            results.update(admin_steps=[], admin_counts={"clicks": 0, "typed": 0, "ticks": 0},
                           user_counts={"clicks": 0, "typed": 0, "ticks": 0}, proposals=[], decisions=[], build_seconds=None,
                           items=[], secret_hashes=[])
            save()
            results["complete"] = driver.drive(entry, start["user"], start["password"], results, save, progress,
                                               start["fault"], work, start["name_server"],
                                               bundle.get("daily_after_minutes", 10), start["ai"], extra)
    save()
    if not results["complete"]:
        sys.exit(1)


if __name__ == "__main__":
    main(*sys.argv[1:])
