"""Prove the driver's answer paths on the app's own open-questions page code: prove_paths.py APP_FOLDER APP_PYTHON

The real driver (runner/driver.py, runner/screens.py) answers the page served by paths_page.py from invented entries.
NOT the running app: the app's page code and answer handlers over an invented layer. Prints pass or FAIL per path.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "runner"))
from playwright.sync_api import sync_playwright  # noqa: E402

import driver  # noqa: E402
import screens  # noqa: E402

PORT = 8791
BASE = "http://127.0.0.1:%d" % PORT
FAILED = []


class FakeApp:
    def alive(self):
        return True


def check(name, ok):
    print("pass" if ok else "FAIL", name)
    if not ok:
        FAILED.append(name)


def call(path):
    with urllib.request.urlopen(BASE + path, timeout=10) as reply:
        return reply.read().decode()


def make_data(path):
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE branch (code INTEGER); CREATE TABLE visit (branch_code INTEGER);
        CREATE TABLE member (code INTEGER); CREATE TABLE loan (member_code INTEGER);
        CREATE TABLE ship (sent_on TEXT);
        INSERT INTO branch VALUES (1),(2),(3); INSERT INTO visit VALUES (1),(2),(2),(3);
        INSERT INTO member VALUES (1),(2); INSERT INTO loan VALUES (1),(2),(9);
        INSERT INTO ship VALUES ('03/04/2025'),('05/06/2025');
    """)
    conn.commit()
    conn.close()


def run(browser, database, case="", ai="off", mode="main", broken=(), limit=None):
    """One database's worth of open questions. Returns (understood record, server record, counts, error)."""
    call("/_reset?" + urllib.parse.urlencode([("case", case)] + [("broken", k) for k in broken]))
    results = {"mode": mode, "admin_counts": {"clicks": 0, "typed": 0, "ticks": 0},
               "observer_counts": {"clicks": 0, "typed": 0, "ticks": 0}}
    setup = {"database": database, "withheld": [], "figures": {
        "shop_sale.net_amount": "sum", "shop_sale.extra_charge": "avg",
        "fee_row.fee_one": "avg", "fee_row.fee_two": "none"}}
    one = driver.Driver(setup, [], FakeApp(), results, lambda: None, lambda *a: None, False, [], ai=ai)
    if limit:
        one.learn_limit = limit
    one.browser = browser
    page = one.context()
    error = None
    try:
        one.understood(screens.Screens(page, BASE, results["admin_counts"]))
    except Exception as raised:
        error = raised
    page.context.close()
    return results["understood"], json.loads(call("/_record")), results["admin_counts"], error


def main(app, python):
    with tempfile.TemporaryDirectory() as folder:
        database = os.path.join(folder, "paths.db")
        make_data(database)
        server = subprocess.Popen([python, "-I", os.path.join(HERE, "paths_page.py"), os.path.abspath(app), str(PORT)])
        try:
            for _ in range(120):
                try:
                    call("/_reset")
                    break
                except OSError:
                    time.sleep(0.5)
            driver.URL = BASE
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                prove(browser, database)
                browser.close()
        finally:
            server.kill()
    print("failed checks: %d" % len(FAILED))
    sys.exit(1 if FAILED else 0)


def prove(browser, database):
    record, seen, counts, error = run(browser, database)
    answers = {row["key"]: row for row in record["answers"]}
    saved = [tuple(s) for s in seen["saved"]]
    posts = {p["fields"]["key"]: p for p in seen["posts"]}
    shop = [p["fields"] for p in seen["posts"] if p["fields"]["key"] == "sums|shop_sale"]
    of = lambda subject: [s for s in saved if s[1] == subject]
    fields = lambda key: set(posts.get(key, {}).get("fields", {}))
    group = {"csrf_token", "generation", "key", "choice", "s_0", "s_1", "m_0", "m_1"}
    single = {"csrf_token", "generation", "key", "choice"}

    check("no error, nothing refused, every post saved",
          error is None and len(seen["posts"]) == 8 and all(p["outcome"] == "saved" for p in seen["posts"]))
    check("questions beyond the third are folded at the start", record.get("folded_at_start") == 5)
    part = shop[0] if shop else {}
    check("one Yes for several columns, only some ticked: fields",
          part.get("choice") == "yes" and set(part) in (group | {"t_0"}, group | {"t_1"}))
    check("one Yes for several columns, only some ticked: only the listed column is saved",
          saved.count(("column", "shop_sale.net_amount", "sum")) == 1
          and saved.index(("column", "shop_sale.net_amount", "sum")) < saved.index(of("shop_sale.extra_charge")[0]))
    check("the column left unticked stays open and then gets None of these",
          len(shop) == 2 and shop[1].get("choice") == "none" and shop[1].get("s_0") == "shop_sale.extra_charge"
          and of("shop_sale.extra_charge") == [("column", "shop_sale.extra_charge", "use")])
    none = posts.get("sums|fee_row", {}).get("fields", {})
    check("None of these: fields", none.get("choice") == "none" and set(none) == group | {"t_0", "t_1"})
    check("None of these: both columns saved as not added up",
          [of("fee_row.fee_one"), of("fee_row.fee_two")]
          == [[("column", "fee_row.fee_one", "use")], [("column", "fee_row.fee_two", "use")]])
    product = "sale_line.*price*qty"
    check("price times quantity: fields and saved",
          fields("sums|" + product) == single and of(product) == [("column", product, "sum")])
    yes, no = "link:visit.branch_code>branch.code", "link:loan.member_code>member.code"
    check("link question, the data supports it: Yes, asked_only",
          fields("links|" + yes) == single and of(yes) == [("link", yes, "accept")]
          and answers["links|" + yes].get("asked_only") is True)
    check("link question, the data does not support it: No",
          fields("links|" + no) == single and of(no) == [("link", no, "reject")])
    date = answers.get("dates|ship.sent_on", {})
    check("day and month: no answer offered or posted, left open and recorded",
          date.get("given") is None and "cannot show" in date.get("why", "") and "dates|ship.sent_on" not in posts
          and [x["key"] for x in record["left_open"]] == ["dates|ship.sent_on"])
    check("use in answers: Yes", fields("kind|stock_row.colour") == single
          and of("stock_row.colour") == [("column", "stock_row.colour", "use")])
    check("table question: Yes", fields("tables|memo") == single and of("memo") == [("row", "memo", "note")])
    check("AI off: Learn now not pressed", "learn" not in record)
    print("clicks %(clicks)d, ticks %(ticks)d" % counts)

    record, seen, counts, error = run(browser, database, case="folded")
    answered = [a for a in record["answers"] if a["given"] is not None]
    check("questions under the fold are opened and answered",
          error is None and len(answered) == 8 and all(a["folded"] for a in answered)
          and all(p["outcome"] == "saved" for p in seen["posts"]) and len(seen["posts"]) == 8)

    record, seen, counts, error = run(browser, database, broken=("kind|stock_row.colour",))
    lost = [a for a in record["answers"] if a.get("outcome") == "not answered, driver"]
    check("one failure: recorded with the page's words, the others answered",
          error is None and [a["key"] for a in lost] == ["kind|stock_row.colour"] and bool(lost[0]["page_words"])
          and sum(a["given"] is not None for a in record["answers"]) == 7)

    broken = ("kind|stock_row.colour", "tables|memo", "sums|sale_line.*price*qty")
    record, seen, counts, error = run(browser, database, broken=broken)
    check("three failures: test fault",
          isinstance(error, driver.NotConfirmed) and record.get("not_answered_driver") == 3)

    record, seen, counts, error = run(browser, database, case="learn", ai="on")
    learn = record.get("learn", {})
    check("AI on: Learn now pressed once, waited for, recorded",
          error is None and learn.get("pressed") and learn.get("ended") and learn.get("tables_learned") == 3
          and learn.get("open_before") == learn.get("open_after") == 8 and learn.get("clicks") == 1
          and sum(p["action"] == "learn" for p in seen["posts"]) == 1)
    record, seen, counts, error = run(browser, database, case="stuck", ai="on", limit=25)
    learn = record.get("learn", {})
    check("learning not finished at the limit: recorded, the job goes on",
          error is None and learn.get("pressed") and learn.get("ended") is False and learn.get("timed_out")
          and sum(a["given"] is not None for a in record["answers"]) == 8)
    record, seen, counts, error = run(browser, database, case="learn", ai="on", mode="links")
    check("links mode: Learn now not pressed",
          error is None and "learn" not in record and not any(p["action"] == "learn" for p in seen["posts"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
