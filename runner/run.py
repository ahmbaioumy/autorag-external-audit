"""Parent process. The only code that writes to the public log."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

LINE = re.compile(rb"[0-9]{1,4} [0-9]{1,5}\.[0-9]\n")
HERE = os.path.dirname(os.path.abspath(__file__))


def say(text):
    print(text, flush=True)


def relay(path, done):
    """Print new, well-formed progress lines; drop everything else."""
    try:
        with open(path, "rb") as f:
            lines = f.readlines()
    except OSError:
        return done
    for line in lines[done:]:
        if not line.endswith(b"\n"):
            break
        if LINE.fullmatch(line.replace(b"\r\n", b"\n")):
            say(line.decode().strip())
        done += 1
    return done


def tail(path, size=600_000):
    try:
        with open(path, "rb") as f:
            return f.read()[-size:].decode("utf-8", "replace")
    except OSError:
        return ""


def run(args):
    import protect
    from box import seal_to_file
    from jobkill import kill_job, new_job

    key = os.environ.pop("JOB_KEY", "")
    out = os.path.abspath(args.out)
    pubkey = os.path.abspath(args.pubkey)
    os.makedirs(out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="job-w-", dir=os.environ.get("RUNNER_TEMP"))
    log_path = os.path.join(work, "output.log")
    progress = os.path.join(work, "progress.txt")
    canary = os.path.join(work, "canary.txt")
    with open(canary, "w") as f:
        f.write("canary")
    notes, ok, guard = [], False, None
    try:
        guard = protect.Guard(args.disable, notes)
        runner_pid = int(protect.ps("(Get-Process Runner.Worker | Select-Object -First 1).Id"))
        protected, report = guard.apply_and_check(
            {"question_file": os.path.abspath(args.input), "results_folder": out, "work_folder": canary},
            {"key_holder_memory": os.getpid(), "runner_memory": runner_pid})
        report["decrypted_before_check"] = False
        seal_to_file(os.path.join(out, "protection.bin"), pubkey, json.dumps(report).encode())
        if not protected:
            say("protection check failed")
            return False
        say("protection ok")
        # Only now is the key handed on. The child gets no GitHub files and keeps temp files in work.
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("GITHUB_", "ACTIONS_", "RUNNER_"))}
        env.update(TEMP=work, TMP=work, PYTHONDONTWRITEBYTECODE="1")
        with open(log_path, "wb") as log:
            child = subprocess.Popen(
                [sys.executable, os.path.join(HERE, "worker.py"), os.path.abspath(args.input), pubkey, out, work],
                stdin=subprocess.PIPE, stdout=log, stderr=log, env=env)
            job = None
            try:
                job = new_job(child)
                start = {"key": key, "job": args.job, "fault": args.fault,
                         "user": guard.user, "password": guard.password, "name_server": guard.upstream,
                         "mode": args.mode, "commit": args.commit, "ai": args.ai, "repeat": args.repeat, "extra": args.extra, "confirm": os.environ.get("CONFIRM", "")}
                child.stdin.write((json.dumps(start) + "\n").encode())
                child.stdin.close()
                done = 0
                end = time.monotonic() + args.max_seconds
                while child.poll() is None and time.monotonic() < end:
                    done = relay(progress, done)
                    time.sleep(0.5)
                relay(progress, done)
                ok = child.poll() == 0
            finally:
                if job:
                    kill_job(job)
                child.kill()
                child.wait()
    except BaseException:
        notes.append(traceback.format_exc())
        raise
    finally:
        try:
            if guard:
                guard.restore()
        except BaseException:
            notes.append(traceback.format_exc())
            ok = False
        if args.mode == "load" and ok:  # a passed load check leaves counts only
            notes, log_path = None, None
        try:  # keep all other output for diagnosis, encrypted only
            if notes is not None:
                diag = "\n".join(notes) + "\n--- driver\n" + tail(log_path) + \
                    "\n--- app\n" + tail(os.path.join(protect.ROOT, "io", "app.log"))
                seal_to_file(os.path.join(out, "diag.bin"), pubkey, diag.encode())
        finally:
            for folder in (work, os.path.join(protect.ROOT, "data"), os.path.join(protect.ROOT, "io"),
                           os.path.join("C:\\Users", protect.USER, "AppData", "Local", "AutoRAG")):
                for _ in range(20):
                    shutil.rmtree(folder, ignore_errors=True)
                    if not os.path.exists(folder):
                        break
                    time.sleep(0.5)
                else:
                    ok = False
    return ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--pubkey", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--job", type=int, required=True)
    parser.add_argument("--mode", choices=("load", "main", "supplement", "links"), required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--disable", choices=("none", "user", "private", "network"), default="none")
    parser.add_argument("--fault", action="store_true")
    parser.add_argument("--ai", choices=("off", "on"), default="off")
    parser.add_argument("--repeat", default="")
    parser.add_argument("--extra", default="")
    parser.add_argument("--max-seconds", type=int, default=19800)
    args = parser.parse_args()
    try:
        ok = run(args)
    except BaseException:
        ok = False
    if not ok:
        say("run failed")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
