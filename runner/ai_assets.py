"""The model file and the server program for ai=on, fetched on the GitHub machine before any protection or decryption.

`ai_assets.py fetch` downloads both from their public addresses and checks each against the SHA-256 written here (the
same values the app project pins for its own check, at the app commit). The driver later puts the model where the app
looks for it. Self-contained: the workflow runs it with `python -I`.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile

MODEL = {"name": "Qwen3-4B-Q4_K_M.gguf", "licence": "apache-2.0", "size": 2497280256,
         "url": "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/"
                "bc640142c66e1fdd12af0bd68f40445458f3869b/Qwen3-4B-Q4_K_M.gguf",
         "sha256": "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"}
SERVER = {"name": "llama-b13269-bin-win-cpu-x64.zip", "licence": "MIT", "size": 27236400,
          "url": "https://github.com/ggml-org/llama.cpp/releases/download/b13269/llama-b13269-bin-win-cpu-x64.zip",
          "sha256": "a3e2427a5b3ad338328836e5a1567b3b93a0ac03a80551a3dc129255c45e5a8a"}
MODEL_FOLDER = "C:\\ar\\model"
SERVER_FOLDER = "C:\\ar\\app\\autorag_staging\\llama_cpp"  # where the app's own settings look for the server


def download(asset, path):
    """At most four attempts. The file is kept only when its hash matches."""
    error = None
    for attempt in range(4):
        try:
            digest, size = hashlib.sha256(), 0
            with urllib.request.urlopen(asset["url"], timeout=120) as source, open(path, "wb") as out:
                for block in iter(lambda: source.read(1 << 20), b""):
                    size += len(block)
                    if size > asset["size"]:
                        raise RuntimeError("larger than expected")
                    digest.update(block)
                    out.write(block)
            if digest.hexdigest() != asset["sha256"]:
                raise RuntimeError("wrong hash")
            return
        except Exception as caught:
            error = caught
            time.sleep(20 * (attempt + 1))
    if os.path.exists(path):
        os.remove(path)
    raise RuntimeError("download failed: %r" % error)


def fetch():
    began = time.monotonic()
    os.makedirs(MODEL_FOLDER, exist_ok=True)
    download(MODEL, os.path.join(MODEL_FOLDER, MODEL["name"]))
    with tempfile.TemporaryDirectory() as work:
        archive, out = os.path.join(work, SERVER["name"]), os.path.join(work, "out")
        download(SERVER, archive)
        with zipfile.ZipFile(archive) as packed:
            packed.extractall(out)
        found = [folder for folder, _, files in os.walk(out) if "llama-server.exe" in files]
        if len(found) != 1:
            raise RuntimeError("the server program is not there once")
        shutil.copytree(found[0], SERVER_FOLDER)
    with open(os.path.join(MODEL_FOLDER, "assets.json"), "w") as f:
        json.dump({"model": MODEL, "server": SERVER, "fetch_seconds": round(time.monotonic() - began, 1)}, f)
    print("assets ok")


def place(user):
    """Move the model into the app user's model folder. Returns what was fetched, for the results."""
    target = os.path.join("C:\\Users", user, "AppData", "Local", "AutoRAG", "models")
    with open(os.path.join(MODEL_FOLDER, "assets.json")) as f:
        record = json.load(f)
    os.makedirs(target, exist_ok=True)
    os.replace(os.path.join(MODEL_FOLDER, MODEL["name"]), os.path.join(target, MODEL["name"]))
    return record


if __name__ == "__main__":
    if sys.argv[1:] != ["fetch"] or os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("only on a GitHub runner: ai_assets.py fetch")
    fetch()
