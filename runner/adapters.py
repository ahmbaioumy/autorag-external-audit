"""Target adapters. An adapter drives one target: start, ask, close.

The real app's browser adapter is added here later (subclass Adapter, register
it in ADAPTERS). Rules for any adapter:
- it may print or raise anything: the parent process keeps that out of the log;
- every file it creates goes under workdir (deleted after the run);
- ask() must enforce its own time limit and start a fresh conversation.
"""
import json
import os
import subprocess
import sys
import traceback
import urllib.error
import urllib.request

TIMEOUT = 120
HERE = os.path.dirname(os.path.abspath(__file__))


class Adapter:
    def start(self, setup, workdir):
        raise NotImplementedError

    def ask(self, question):
        """Return a JSON-serialisable dict with what the user was shown."""
        raise NotImplementedError

    def close(self):
        pass


class DummyWebAdapter(Adapter):
    """A tiny local web page in its own process."""

    proc = None

    def start(self, setup, workdir):
        try:  # stands in for a benchmark download; a dummy address always fails
            urllib.request.urlopen(setup["source_url"], timeout=10)
        except Exception:
            traceback.print_exc()
            print(setup["source_url"], file=sys.stderr, flush=True)
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(HERE, "dummy_target.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=workdir)
        self.proc.stdin.write((json.dumps(setup["replies"]) + "\n").encode())
        self.proc.stdin.flush()
        self.url = "http://127.0.0.1:%d/ask" % int(self.proc.stdout.readline())

    def ask(self, question):
        body = json.dumps({"q": question}).encode()
        try:
            with urllib.request.urlopen(self.url, body, timeout=TIMEOUT) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(e.read().decode()) from None

    def close(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()


ADAPTERS = {"dummy-web": DummyWebAdapter}
