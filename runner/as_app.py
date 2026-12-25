"""Runs as the app user.

`app LOG APPDIR`: start the app as `python -m autorag.app_main`.
`read IN OUT`: copy a file of the app user (the first-run setup code), as the user would open it.
"""
import os
import runpy
import sys

mode = sys.argv[1]
if mode == "app":
    log, folder = sys.argv[2:4]
    handle = open(log, "ab", buffering=0)
    os.dup2(handle.fileno(), 1)
    os.dup2(handle.fileno(), 2)
    sys.stdout = sys.stderr = open(1, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)
    os.chdir(folder)
    sys.path[0] = folder
    sys.argv = ["autorag.app_main"]
    runpy.run_module("autorag.app_main", run_name="__main__", alter_sys=True)
else:
    with open(os.path.expandvars(sys.argv[2]), "rb") as source, open(sys.argv[3], "wb") as target:
        target.write(source.read())
