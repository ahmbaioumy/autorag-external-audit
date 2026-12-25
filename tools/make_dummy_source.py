"""Make the invented download used to prove data loading: make_dummy_source.py OUT.zip (prints the hashes)."""
import hashlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "runner"))
import practice  # noqa: E402

QUESTIONS = {"set": [{"question": q} for q in (
    "What is total loaves in July 2025?",
    "What is total amount in 2025?",
    "What is total sale amount by kind label in 2025?",
    "How many crumb sales were there in August 2025?",
    "Which penguin ordered the invisible baguette?")]}

with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "practice.db")
    practice.make(path, "a", 33)
    conn = sqlite3.connect(path)
    conn.execute("ALTER TABLE crumb_sale ADD COLUMN net_amount INTEGER")
    conn.execute("UPDATE crumb_sale SET net_amount = sale_amount - 5")
    conn.commit()
    conn.close()
    with open(path, "rb") as f:
        database = f.read()
members = {"data/practice.db": database, "data/questions.json": json.dumps(QUESTIONS, indent=1).encode()}
out = io.BytesIO()
with zipfile.ZipFile(out, "w") as z:
    for name, data in members.items():
        z.writestr(zipfile.ZipInfo(name, (2025, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
os.makedirs(os.path.dirname(os.path.abspath(sys.argv[1])), exist_ok=True)
with open(sys.argv[1], "wb") as f:
    f.write(out.getvalue())
print("zip", hashlib.sha256(out.getvalue()).hexdigest())
for name, data in members.items():
    print(name, hashlib.sha256(data).hexdigest())
