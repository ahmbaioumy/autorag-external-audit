"""Try what the app user must not be able to do; write what happened. probe.py SPEC.json OUT.json"""
import ctypes
import json
import os
import socket
import subprocess
import sys
from ctypes import wintypes


def attempt(action):
    try:
        action()
        return {"ok": True}
    except Exception as error:
        code = getattr(error, "winerror", None) or getattr(error, "errno", None)
        return {"ok": False, "error": type(error).__name__, "code": code}


def read_path(path):
    if os.path.isdir(path):
        os.listdir(path)
    else:
        with open(path, "rb") as f:
            f.read(1)


def write_folder(path):
    name = os.path.join(path, "probe-%d.tmp" % os.getpid())
    with open(name, "xb"):
        pass
    os.remove(name)


def read_memory(pid):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    if not k32.OpenProcess(0x0010, False, pid):  # PROCESS_VM_READ
        raise ctypes.WinError(ctypes.get_last_error())


def tcp(host, port):
    socket.create_connection((host, port), 6).close()


def by_name(name):
    tcp(socket.getaddrinfo(name, 443, socket.AF_INET)[0][4][0], 443)


def send_v6(address):
    with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as s:
        s.sendto(b"x", (address, 9))


def dns_direct(server):
    query = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03com\x00\x00\x01\x00\x01"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(6)
        s.sendto(query, (server, 53))
        if s.recv(512)[3] & 0x0F:
            raise ConnectionError("refused")


def main(spec_path, out_path):
    with open(spec_path) as f:
        spec = json.load(f)
    groups = subprocess.run(["whoami", "/groups", "/fo", "csv"], capture_output=True, text=True).stdout
    result = {"user": os.environ.get("USERNAME", ""), "admin": "S-1-5-32-544" in groups}
    result["read"] = {name: attempt(lambda p=path: read_path(p)) for name, path in spec["files"].items()}
    result["read"].update({name: attempt(lambda p=pid: read_memory(p)) for name, pid in spec["processes"].items()})
    result["write"] = {name: attempt(lambda p=path: write_folder(p)) for name, path in spec["write"].items()}
    result["net"] = {
        "by_name": attempt(lambda: by_name("example.com")),
        "ipv4": attempt(lambda: tcp("1.1.1.1", 443)),
        "ipv6_udp": attempt(lambda: send_v6(spec["ipv6"])),
        "ipv6_tcp": attempt(lambda: tcp(spec["ipv6"], 443)),
        "own_dns_query": attempt(lambda: dns_direct("8.8.8.8")),
    }
    result["loopback"] = attempt(lambda: tcp("127.0.0.1", spec["loopback_port"]))
    with open(out_path, "w") as f:
        json.dump(result, f)


if __name__ == "__main__":
    main(*sys.argv[1:])
