"""Load a real data source named in the encrypted setup. Runner side only; the app's account never runs this.

The download is treated as data: two SHA-256 checks, at most one named member of a zip for the database (and one for
the questions), no extraction of anything else. It runs after the protections: the machine's name server is filtered
then, so this process asks the runner's original name server itself. The app's account stays blocked.
"""
import hashlib
import json
import os
import secrets
import socket
import sqlite3
import struct
import time
import urllib.request
import zipfile

MAX_DOWNLOAD = 1_000_000_000
MAX_MEMBER = 2_000_000_000
PAUSES = (5, 10, 20, 40, 60)  # seconds before each retry


class SourceFault(Exception):
    """The source could not be loaded. A fault of the test, not of the app."""


def resolve(name, server):
    """One IPv4 address for `name`, asked directly at `server`."""
    ident = secrets.token_bytes(2)
    labels = b"".join(bytes([len(p)]) + p.encode("idna") for p in name.rstrip(".").split("."))
    query = ident + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + labels + b"\x00\x00\x01\x00\x01"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(10)
        s.sendto(query, (server, 53))
        reply = s.recv(4096)

    def skip(at):
        while reply[at]:
            if reply[at] >= 0xC0:
                return at + 2
            at += reply[at] + 1
        return at + 1

    if reply[:2] != ident:
        raise SourceFault("name reply")
    questions, answers = struct.unpack(">HH", reply[4:8])
    at = 12
    for _ in range(questions):
        at = skip(at) + 4
    for _ in range(answers):
        at = skip(at)
        kind, _, _, length = struct.unpack(">HHIH", reply[at:at + 10])
        at += 10
        if kind == 1 and length == 4:
            return socket.inet_ntoa(reply[at:at + 4])
        at += length
    raise SourceFault("name not found")


def download(url, sha256, path, server):
    """At most six attempts, each pause longer. The file is kept only when its hash matches."""
    original = socket.getaddrinfo

    def direct(host, *args, **kwargs):
        return original(resolve(host, server) if server else host, *args, **kwargs)

    error = None
    socket.getaddrinfo = direct
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for attempt in range(len(PAUSES) + 1):
            try:
                if not url.startswith("https://"):
                    raise SourceFault("address")
                digest, size = hashlib.sha256(), 0
                with opener.open(url, timeout=60) as response, open(path, "wb") as f:
                    for block in iter(lambda: response.read(1 << 20), b""):
                        size += len(block)
                        if size > MAX_DOWNLOAD:
                            raise SourceFault("too large")
                        digest.update(block)
                        f.write(block)
                if digest.hexdigest() != sha256.lower():
                    raise SourceFault("wrong hash")
                return attempt + 1
            except Exception as caught:
                error = caught
                if attempt < len(PAUSES):
                    time.sleep(PAUSES[attempt])
    finally:
        socket.getaddrinfo = original
    if os.path.exists(path):
        os.remove(path)
    raise SourceFault("download failed: %r" % error)


def member(archive, name, sha256, limit=MAX_MEMBER):
    """The bytes of exactly the named member, checked. Nothing is written to a path taken from the archive."""
    with zipfile.ZipFile(archive) as z:
        if z.getinfo(name).file_size > limit:
            raise SourceFault("member too large")
        with z.open(name) as f:
            data = f.read(limit + 1)
    if len(data) > limit or hashlib.sha256(data).hexdigest() != sha256.lower():
        raise SourceFault("wrong member hash")
    return data


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def edited(text, edits):
    """Apply character edits [position, characters removed, characters put in], positions in the unchanged text."""
    for at, removed, added in sorted(edits, reverse=True):
        text = text[:at] + added + text[at + removed:]
    return text


def texts(items, listed, about):
    """Fill in and check every question text. Returns the number of texts that matched their hash."""
    checked = 0
    for item in items:
        if "at" in item:
            text = listed[item["at"]][about.get("field", "question")]
            if not isinstance(text, str) or not text.strip():
                raise SourceFault("no question at that position")
        else:
            text = item["q"]
        if "sha256" in item:
            if text_hash(text) != item["sha256"]:
                raise SourceFault("wrong question hash")
        if "edits" in item:
            text = edited(text, item["edits"])
            if text_hash(text) != item["final"]:
                raise SourceFault("wrong edited question hash")
        checked += "sha256" in item
        item["q"] = text
    return checked


def load(source, items, database, work, server):
    """Put the database at `database`, fill in question texts named by position and check all hashes."""
    path = os.path.join(work, "source.download")
    try:
        record = {"attempts": download(source["url"], source["sha256"], path, server), "files": 1}
        if "member" in source:
            data = member(path, source["member"], source["member_sha256"])
            record["files"] += 1
        else:
            with open(path, "rb") as f:
                data = f.read()
        with open(database, "wb") as f:
            f.write(data)
        with open(database, "rb") as f:
            written = hashlib.sha256(f.read()).hexdigest()
        if written != source.get("member_sha256", source["sha256"]).lower():
            raise SourceFault("wrong database hash")
        record["databases"] = 1
        listed, about = None, source.get("questions", {})
        if any("at" in item for item in items):
            listed = json.loads(member(path, about["member"], about["sha256"], 200_000_000).decode("utf-8-sig"))
            record["files"] += 1
            for key in about.get("list", []):
                listed = listed[key]
        record["texts_checked"] = texts(items, listed, about)
        record["texts_from_source"] = sum("at" in item for item in items)
        return record
    except SourceFault:
        raise
    except Exception as error:
        raise SourceFault("source: %r" % error)
    finally:
        if os.path.exists(path):
            os.remove(path)


def try_sets(database, steps):
    """Run the change sets, in order, on a throw-away copy. Returns the number of statements that ran."""
    ran = 0
    conn = sqlite3.connect(database)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        for step in steps:
            with conn:
                for sql in step["sql"]:
                    conn.execute(sql)
                    ran += 1
    finally:
        conn.close()
    return ran
