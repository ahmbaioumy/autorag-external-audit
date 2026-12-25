"""Parent process. The only code that writes to the public log."""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

LINE = re.compile(rb"[0-9]{1,4} [0-9]{1,5}\.[0-9]\n")
HERE = os.path.dirname(os.path.abspath(__file__))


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
            print(line.decode().strip(), flush=True)
        done += 1
    return done


def run(args):
    from box import seal_to_file
    from jobkill import kill_job, new_job

    key = os.environ.pop("JOB_KEY", "")
    out = os.path.abspath(args.out)
    pubkey = os.path.abspath(args.pubkey)
    os.makedirs(out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="job-w-", dir=os.environ.get("RUNNER_TEMP"))
    log_path = os.path.join(work, "output.log")
    progress = os.path.join(work, "progress.txt")
    ok = False
    try:
        # The target gets no key, no GitHub files and keeps temp files in work.
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("GITHUB_", "ACTIONS_", "RUNNER_"))}
        env.update(TEMP=work, TMP=work, PYTHONDONTWRITEBYTECODE="1")
        with open(log_path, "wb") as log:
            child = subprocess.Popen(
                [sys.executable, os.path.join(HERE, "worker.py"),
                 os.path.abspath(args.input), pubkey, out, work],
                stdin=subprocess.PIPE, stdout=log, stderr=log, env=env)
            job = None
            try:
                job = new_job(child)
                child.stdin.write((key + "\n").encode())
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
    finally:
        try:  # keep the target's output for diagnosis, encrypted only
            with open(log_path, "rb") as f:
                seal_to_file(os.path.join(out, "diag.bin"), pubkey, f.read()[-2_000_000:])
        finally:
            for _ in range(20):
                shutil.rmtree(work, ignore_errors=True)
                if not os.path.exists(work):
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
    parser.add_argument("--max-seconds", type=int, default=1500)
    args = parser.parse_args()
    try:
        ok = run(args)
    except BaseException:
        ok = False
    if not ok:
        print("run failed", flush=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
