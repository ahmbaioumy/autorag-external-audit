"""Operate the app as an admin and then as a user. All screen knowledge is in screens.py.

Every question ends as exactly one of app_result, test_fault or unclear, with the evidence for it.
Answers are not graded here.
"""
import base64
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
import traceback
from collections import Counter
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

import admin_rule
import ai_assets
import fetch
import practice
import screens
import winuser

ROOT = "C:\\ar"
URL = "http://127.0.0.1:%d" % screens.PORT
LIMIT = 120
CHOICES = 6  # how many offered choices are followed at most
LEARN_LIMIT = 3600  # how long "Learn now" is waited for
DRIVER_FAILURES = 3  # open questions the driver may fail on in one database before the run is a test fault


class AppGone(Exception):
    pass


class App:
    def __init__(self, user, password):
        self.user, self.password, self.proc = user, password, None
        self.python = os.path.join(ROOT, "venv", "Scripts", "python.exe")
        self.tool = os.path.join(ROOT, "tools", "as_app.py")

    def spawn(self, *args):
        return winuser.spawn(self.user, self.password, [self.python, self.tool, *args], ROOT)

    def answers(self):
        try:
            urllib.request.urlopen(URL + screens.PATH["login"], timeout=5).close()
        except urllib.error.HTTPError:
            return True
        except OSError:
            return False
        return True

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, limit=180):
        self.proc = self.spawn("app", os.path.join(ROOT, "io", "app.log"), os.path.join(ROOT, "app"))
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if not self.alive():
                raise AppGone("the app ended while starting")
            if self.answers():
                return
            time.sleep(0.5)
        raise AppGone("the app did not answer after the start")

    def kill(self):
        winuser.kill_user(self.user)
        if self.proc:
            self.proc.wait(20)

    def read_own_file(self, path):
        """Read a file of the app user as that user (the first-run setup code)."""
        out = os.path.join(ROOT, "io", "own.tmp")
        if self.spawn("read", path, out).wait(60) != 0:
            raise screens.StepFailed("the setup code file could not be read")
        with open(out, "rb") as f:
            data = f.read()
        os.remove(out)
        return data


def picture(page):
    try:
        return base64.b64encode(page.screenshot(full_page=True, timeout=15000)).decode()
    except Exception:
        return ""


def page_text(page):
    try:
        return page.locator("body").inner_text(timeout=5000)
    except Exception:
        return ""


class NotConfirmed(screens.StepFailed):
    """The page cannot show that a condition of the run holds: a test fault, not an app result."""


USED = ("sum", "avg", "last")  # figure choices that count over a date column


def listed_value(listed, subject):
    """The list's entry for "table.column"; the page may write a longer name in front."""
    return next((value for key, value in listed.items() if subject == key or subject.endswith("." + key)), None)


def column_choice(card, listed, withheld):
    """What the administrator wants for one column. A listed "none" means never added up or averaged, not hidden."""
    selected, offered = card["selected"], card["options"]
    if withheld:  # no column of a withheld table is opened; a figure that is not listed as one is not added up
        return "hidden" if listed == "none" and selected in USED else selected if listed in (None, "none") else listed
    if listed == "none":
        return "use" if "use" in offered else "hidden"
    if listed is not None:
        return listed
    if not card["number"] and not card["confirmed"] and selected == "hidden" and "use" in offered:
        return "use"
    return selected


def link_name(link):
    return tuple(link[k] for k in ("child", "child_column", "parent", "parent_column"))


def listed_column(listed, withheld, subject):
    """(the list's entry, the column or table belongs to a withheld table)."""
    table = subject.rsplit(".", 1)[0].split(".")[-1]
    return listed_value(listed, subject), table in withheld


def doubt_answer(cause, subject, value, held, proposal, latest=False):
    """The administrator's answer to one open question that is not about a link: (yes, why)."""
    if cause == "sums":
        if "*" in subject:  # a figure of two columns: price times quantity
            return not held, "price times quantity" + (" on the withheld table" if held else "")
        wanted = "last" if latest else "sum"
        return value == wanted, "the column list %s %s" % ("says" if value == wanted else "does not say", wanted)
    if held:
        return False, "it concerns the withheld table"
    if cause == "kind" and (value == "hidden" or value in ("none", "use") and proposal in ("sum", "avg", "last")):
        return False, "a Yes would break the column list"
    return True, "it breaks neither the column list nor the withheld table"


def day_order(database, table, column):
    """Which comes first in a text date, as far as the runner's own copy of the data shows it."""
    conn = sqlite3.connect(database, timeout=60)
    try:
        values = [str(v) for v, in conn.execute('SELECT "%s" FROM "%s"' % (column.replace('"', '""'),
                                                                            table.replace('"', '""')))]
    except sqlite3.Error:
        return "not readable"
    finally:
        conn.close()
    parts = [m.groups() for m in (re.match(r"\s*(\d{1,2})\D(\d{1,2})\D", v) for v in values) if m]
    first, second = any(int(a) > 12 for a, _ in parts), any(int(b) > 12 for _, b in parts)
    return "day first" if first and not second else "month first" if second and not first else "the data cannot show it"


def model_used(answer):
    """What the answer itself says about the AI model."""
    mark = answer.get("model_mark")
    if not mark:
        return "not shown"
    return "no" if mark.endswith("without AI") else "yes"


class Driver:
    def __init__(self, setup, items, app, results, save, progress, fault, updates, daily_after=10, ai="off", extra=()):
        self.ai, self.links, self.mode = ai, {}, results.get("mode", "main")
        self.extra = extra
        self.setup, self.items, self.app, self.updates = setup, items, app, updates
        self.daily_after, self.due = daily_after, None
        self.results, self.save, self.progress, self.fault = results, save, progress, fault
        self.browser = None
        self.blocked_as = "test_fault"
        self.learn_limit = LEARN_LIMIT

    def secret(self, value):
        """Kept only as a hash, so that the logs can be searched for it later."""
        self.results["secret_hashes"].append(hashlib.sha256(value.encode()).hexdigest())
        return value

    def new_password(self):
        return self.secret("Aa1-" + secrets.token_hex(12))

    def context(self):
        context = self.browser.new_context(viewport={"width": 1100, "height": 800})
        context.route(lambda url: not url.startswith(URL + "/"), lambda route: route.abort())
        context.set_default_timeout(20000)
        return context.new_page()

    # ---- the administrator
    def admin(self):
        admin_name, password = self.secret("a" + secrets.token_hex(6)), self.new_password()
        self.admin_name, self.admin_password = admin_name, password
        self.user_name, self.role = self.secret("u" + secrets.token_hex(6)), self.secret("r" + secrets.token_hex(6))
        first_password, self.user_password = self.new_password(), self.new_password()
        setup, results = self.setup, self.results
        counts = results["admin_counts"]
        page = self.context()
        ui = screens.Screens(page, URL, counts)
        ui.journal = results["admin_click_order"] = []

        def step(name, action):
            before, began = dict(counts), time.monotonic()
            row = {"step": name, "ok": False}
            results["admin_steps"].append(row)
            try:
                row["detail"] = action()
                row["ok"] = True
            except Exception as error:
                row["error"] = traceback.format_exc()
                if isinstance(error, NotConfirmed):
                    self.blocked_as = "test_fault"
                elif isinstance(error, screens.AppShowed) or ui.refused() or not self.app.alive():
                    self.blocked_as = "app_result"
                elif isinstance(error, screens.StepFailed):
                    self.blocked_as = "unclear"
                raise
            finally:
                row.update(seconds=round(time.monotonic() - began, 1), clicks=counts["clicks"] - before["clicks"],
                           typed=counts["typed"] - before["typed"], ticks=counts["ticks"] - before["ticks"],
                           screenshot=picture(page), page_text=page_text(page))
                self.save()

        def first_admin():
            code = self.secret(json.loads(self.app.read_own_file(ui.setup_code_file()))["token"])
            ui.first_admin(code, admin_name, password)

        def build():
            seconds, said = ui.build()
            results["build_seconds"] = seconds
            return said

        def ai_model():
            return self.ai_model(ui)

        def set_update():
            ui.nav("nav_update")
            self.set_daily(ui, self.daily_after)
            return "daily at " + self.due.strftime("%H:%M")

        def confirm():
            proposal = ui.proposals()
            results["proposals"].append({"what": "confirm data", **proposal})
            accept = setup.get("confirm", True)
            decision = ("accepted" if accept else "not accepted") if proposal["open"] else "nothing to confirm"
            results["decisions"].append({"what": "confirm data", "decision": decision})
            if proposal["open"] and accept:
                ui.confirm_proposals()
            return decision

        def tables():
            offered, chosen = ui.choose_tables(setup.get("tables", "all"))
            results["proposals"].append({"what": "tables", **offered})
            results["decisions"].append({"what": "tables", "rule": setup.get("tables", "all"), "chosen": chosen})

        def rights():
            decisions = ui.rights(self.role, setup.get("withheld", []))
            results["decisions"].append({"what": "rights", "tables": decisions})

        step("first_admin", first_admin)
        step("admin_sign_in", lambda: ui.sign_in(admin_name, password))
        step("ai_model", ai_model)
        step("connect", lambda: ui.connect(setup["name"], setup["database"]))
        step("choose_tables", tables)
        step("build", build)
        step("table_links", lambda: self.read_and_reject(ui))
        step("figures", lambda: self.figures(ui))
        step("settle_links", lambda: self.settle_links(ui))
        if self.mode != "links" or "ask" in self.extra:
            step("confirm", confirm)
        step("understood", lambda: self.understood(ui))
        if self.mode != "links" or "ask" in self.extra:
            step("create_role", lambda: ui.create_role(self.role))
            step("create_user", lambda: ui.create_user(self.user_name, self.role, first_password))
            step("rights", rights)
        if self.updates:
            step("set_update", set_update)
        step("admin_sign_out", ui.log_out)
        page.context.close()
        self.first_password = first_password

    def ai_model(self, ui):
        """Set the switch to the wanted state and read it back. Without that state nothing is asked."""
        row = self.results["ai_model_detail"] = {"requested": self.ai, "model_name": None, "model_size": None,
                                                 "answer_mark": "read per answer"}
        self.results["ai_model"] = "not seen"
        seen = ui.set_model(self.ai)
        if self.ai == "on" and seen.get("switch") == "on" and seen["state"] != screens.LABEL["model_ready"] \
                and seen["offered_files"]:
            began = time.monotonic()
            seen = ui.test_model()
            row["seconds_until_ready"] = round(time.monotonic() - began, 1)
        row.update(seen)
        if seen.get("files") and seen.get("offered_files"):
            row["model_name"], row["model_size"] = seen["offered_files"][0], seen["files"][0]
        if seen.get("switch") != self.ai:
            self.results["ai_model"] = "not available"
            raise NotConfirmed("the page does not show the AI switch as %s" % self.ai)
        if self.ai == "on" and seen["state"] != screens.LABEL["model_ready"]:
            self.results["ai_model"] = "not available"
            row["reason"] = " | ".join(x for x in [seen["state"], seen["selected"], seen["reason"], *seen["files"]] if x)
            raise NotConfirmed("AI answering is switched on but the page shows no model that is ready")
        self.results["ai_model"] = self.ai
        return "%s, model: %s" % (self.ai, seen["state"])

    # ---- links and figures: the administrator's decisions
    def note_link(self, link, stage):
        """Keep this reading of one link; a link not listed before gets a new row."""
        row = self.links.get(link["reference"])
        if row is None:
            first = stage == "first"
            row = self.links[link["reference"]] = {
                "what": "table link", "accepted": False, "reference": link["reference"],
                "without_confirmation": first and link["state"] == "unconfirmed",
                "state_before": link["state"] if first else "not listed", "state_after": link["state"],
                "action": "none", "readings": {}}
            self.results["decisions"].append(row)
        row["readings"][stage] = {key: link[key] for key in ("group", "state", "said", "buttons")}
        return row

    def judge_link(self, link, row):
        """Put the rule's judgment of this reading into the row. A link the driver has said No to keeps its judgment."""
        if row["action"] == "No clicked":
            return
        group = link["group"]
        row.update({key: link[key] for key in ("child", "child_column", "parent", "parent_column", "group", "said",
                                               "buttons")})
        warned = group in ("weak", "unusable", "unknown") or link["against"]
        row.update(recommended=group in ("clear", "in_use"), warning=warned, with_warning=warned,
                   reason="", accepted=False)
        row.pop("asked_only", None)
        readable = all(link_name(link))
        if readable:
            supports, why = admin_rule.judge(self.setup["database"], {**row, "warning": False})
            readable = not why.startswith("table or column not found")
        row["readable"] = readable
        if not readable:  # composite, hidden or unknown names: the app's proposal stays, and is recorded
            row.update(accepted=link["state"] in ("confirmed", "unconfirmed"),
                       reason="the rule cannot be applied to this entry; the app's proposal is left")
            return
        row["data_supports"] = supports
        row["accepted"], row["reason"] = admin_rule.judge(self.setup["database"], row)
        # offered as an open question only ("the data does not prove it"): the data check alone has decided
        if row["accepted"] and link["asks"] and group == "doubtful" and not warned:
            row["asked_only"] = True

    def reject_link(self, ui, link, row):
        if ui.decide_link(link["reference"], "reject"):
            row["action"] = "No clicked"
        else:
            row["action"] = "the page offers no way to reject it"

    def read_stage(self, ui, stage):
        """Read the whole list again and count it, with the columns confirmed at this moment."""
        found = ui.read_links()
        links = found["links"] if found else []
        rows = [(link, self.note_link(link, stage)) for link in links]
        columns = ui.read_columns()
        self.results["link_stages"].append({
            "stage": stage, "links": len(links), "groups": dict(Counter(k["group"] for k in links)),
            "with_yes": sum("accept" in k["buttons"] for k in links),
            "in_use": sum(k["state"] in ("confirmed", "unconfirmed") for k in links),
            "columns": len(columns), "columns_confirmed": sum(c["confirmed"] for c in columns)})
        return found, rows

    def read_and_reject(self, ui):
        """The first reading, before any click on that page. No is said here only to what the one click would confirm
        against the rule; all else is decided on the second reading, after the columns."""
        self.results["link_stages"] = []
        found, rows = self.read_stage(ui, "first")
        if found is None:
            self.results["decisions"].append({"what": "table links", "decision": "none offered by the app's pages"})
            return "none offered"
        for way in found["ways"]:
            self.results["decisions"].append({"what": "usual way", **way, "decision": "left as the app proposes"})
        for link, row in rows:
            self.judge_link(link, row)
            if link["group"] == "clear" and row["readable"] and not row["accepted"]:
                self.reject_link(ui, link, row)
        return "%d offered" % len(rows)

    def decide_links(self, ui, stage):
        """Read all links, apply the rule to this list, decide, and read what came of it."""
        _found, rows = self.read_stage(ui, stage)
        for link, row in rows:
            self.judge_link(link, row)
            state = link["state"]
            if not row["readable"] or state == "rejected":
                continue
            first = row["readings"].get("first", {}).get("state")
            if row["accepted"]:
                if state == "waiting":
                    row["action"] = "Yes clicked" if ui.decide_link(link["reference"], "accept") else "no Yes offered"
                elif state == "unconfirmed" and link["group"] == "doubtful" and "accept" in link["buttons"]:
                    # found by the app and asked about: it waits for a Yes before figures go over it
                    row["action"] = "Yes clicked" if ui.decide_link(link["reference"], "accept") else "no Yes offered"
                elif state == "confirmed" and first == "waiting" and row["action"] == "none":
                    row["action"] = "confirmed by the one click"
            elif link["group"] in ("weak", "unusable"):
                row["action"] = "left waiting"
            else:
                self.reject_link(ui, link, row)
        _found, rows = self.read_stage(ui, stage + "_decided")
        now = {link["reference"]: link["state"] for link, _row in rows}
        for reference, row in self.links.items():
            row["state_after"] = now.get(reference, "gone")

    def figures(self, ui):
        """Set the listed choices where they differ, use the one click, and set again what it overwrote."""
        listed = self.setup.get("figures", {})
        dates = self.setup.get("dates", {})
        counts = self.results["admin_counts"]
        withheld = self.setup.get("withheld", [])
        cards = {c["subject"]: c for c in ui.read_columns()}
        rows, wanted, use = {}, {}, []
        for subject, card in cards.items():
            value = listed_value(listed, subject)
            table = subject.rsplit(".", 1)[0].split(".")[-1]
            choice = column_choice(card, value, table in withheld)
            date = next((d for d in card["date_options"] if dates.get(table) in (d, d.split(".")[-1])), None) \
                if choice in USED else None
            row = rows[subject] = {"what": "figure", "column": subject, "proposal": card["selected"], "listed": value,
                                   "options": card["options"], "date_options": card["date_options"],
                                   "reason": card["reason"], "status_before": card["status"], "fold": card["fold"],
                                   "number": card["number"], "clicks": 0, "overwritten": False,
                                   "folded_personal": screens.LABEL["personal_fold"] in card["fold"]}
            if value is None and card["number"]:
                row["numeric_without_entry"] = True
            if choice not in card["options"]:
                row["cannot_express"] = True
                continue
            if choice == "use" and table not in withheld:
                use.append(subject)
            if choice != card["selected"] or (date and date != card["date"]):
                wanted[subject] = (choice, date)

        def apply(subject, target):
            before = counts["clicks"]
            ui.set_column(subject, *target)
            rows[subject]["clicks"] += counts["clicks"] - before

        for subject, target in wanted.items():
            apply(subject, target)
        saved, one_click = None, 0
        waiting_clear = any(row.get("group") == "clear" and row["action"] == "none" for row in self.links.values())
        if waiting_clear or any(
                not c["confirmed"] and c["selected"] != "hidden" for s, c in cards.items() if s not in wanted):
            before = counts["clicks"]
            saved = ui.use_recommended()
            one_click = counts["clicks"] - before
        after = {c["subject"]: c for c in ui.read_columns()}
        for subject, (choice, date) in wanted.items():
            card = after.get(subject, {})
            if card.get("selected") != choice or not card.get("confirmed") or (date and card.get("date") != date):
                rows[subject]["overwritten"] = True
                apply(subject, (choice, date))
        # what is to be used for filtering and grouping but still waits, or is left unused, is saved one by one
        for subject in use:
            if subject not in wanted and not after.get(subject, {}).get("confirmed"):
                apply(subject, ("use", None))
        final = {c["subject"]: c for c in ui.read_columns()}
        for subject, row in rows.items():
            card = final.get(subject, {})
            row.update(final=card.get("selected") if card.get("confirmed") else "not confirmed",
                       date=card.get("date", ""))
            row["opened"] = row["folded_personal"] and row["final"] not in ("hidden", "not confirmed")
        self.results["decisions"].extend(rows.values())
        self.results["decisions"].append({"what": "one click", "page_says_saved": saved})
        self.results["column_clicks"] = {"one_by_one": sum(r["clicks"] for r in rows.values()),
                                         "one_click_for_many": one_click}
        return "%d columns, %d set one by one, one click saved %s" % (
            len(rows), sum(bool(r["clicks"]) for r in rows.values()), saved)

    def settle_links(self, ui):
        """The second reading and decision. Where the columns changed nothing, and only on request (sample input),
        once more after a second Build."""
        self.decide_links(ui, "second")

        def seen(stage):
            return {ref: row["readings"].get(stage) for ref, row in self.links.items()}

        if "rebuild" in self.extra and self.links and seen("first") == seen("second"):
            seconds, said = ui.build()
            self.results["second_build"] = {"seconds": seconds, "said": said}
            self.decide_links(ui, "after_build")
        if "yes" in self.extra:  # practice only: what a Yes would do on a link the rule refuses for its warning alone
            self.say_yes(ui)
        return "%d links" % len(self.links)

    def say_yes(self, ui):
        """Sample input only. The rule's judgment stays as recorded; the Yes is noted apart."""
        for reference, row in self.links.items():
            if row.get("data_supports") and not row["accepted"] and row.get("group") == "doubtful":
                row["practice_yes"] = ui.decide_link(reference, "accept")
        _found, rows = self.read_stage(ui, "after_yes")
        for link, _row in rows:
            self.links[link["reference"]]["state_after"] = link["state"]

    # ---- "This is what I understood": the open questions
    def decided(self, ui):
        """The choices as the Confirm data page shows them. Read without counting: it is not the administrator's work."""
        counts, journal = ui.counts, ui.journal
        ui.counts, ui.journal = self.results["observer_counts"], None
        try:
            ui.open("/admin/data")
            columns = {c["subject"]: {"confirmed": c["confirmed"], "choice": c["selected"], "date": c["date"],
                                      "name": c["name"]} for c in ui.read_columns()}
            links = {k["reference"]: k["state"] for k in (ui.read_links() or {}).get("links", [])}
        finally:
            ui.counts, ui.journal = counts, journal
        return {"columns": columns, "links": links}

    def learn(self, ui, open_before):
        """"Learn now" once, and wait for its end. Not finished or paused is recorded and the job goes on."""
        counts = self.results["admin_counts"]
        clicks, state = counts["clicks"], ui.learning_state()
        out = {"pressed": False, "seconds": 0.0, "open_before": open_before, "said_before": state["said"]}
        if state["button"]:
            try:
                out.update(ui.learn_now(self.learn_limit))
            except Exception:
                if not self.app.alive():
                    raise
                out["error"] = traceback.format_exc()
                ui.open("/admin/understood")
            out["pressed"] = counts["clicks"] > clicks
        after = ui.learning_state()
        complete = after["done"] is not None and after["done"] == after["total"]
        out.update(tables_learned=after["done"] or 0, tables_total=after["total"], said_after=after["said"],
                   ended=complete or (not ui.learning() and "error" not in out and not out.get("timed_out")),
                   open_after=len(ui.read_doubts()), clicks=counts["clicks"] - clicks)
        return out

    def look_understood(self):
        """For the record only: what the open-questions page says now. Nothing is answered."""
        page = None
        try:
            page, ui = self.admin_screens()
            ui.understood_page()
            return {"open_questions": len(ui.read_doubts()), "learning": ui.learning_state()}
        except Exception:
            return {"open_questions": None, "not_seen": traceback.format_exc()}
        finally:
            if page:
                page.context.close()

    def understood(self, ui):
        record = self.results["understood"] = {"opened_by": "the link on the administration page", "answers": [],
                                               "left_open": [], "overwritten": []}
        before = self.decided(ui)
        ui.understood_page()
        doubts = ui.read_doubts()
        record.update(open_at_start=len(doubts), folded_at_start=sum(d["folded"] for d in doubts),
                      learning=ui.learning(), page_before=ui.text())
        if self.ai == "on" and self.mode != "links":  # the rule: always once, before the open questions
            record["learn"] = self.learn(ui, len(doubts))
        tried, why_left, failed = set(), {}, 0
        for _ in range(400):
            todo = [d for d in ui.read_doubts() if (d["key"], tuple(i["subject"] for i in d["items"])) not in tried]
            if not todo:
                break
            doubt = todo[0]
            tried.add((doubt["key"], tuple(i["subject"] for i in doubt["items"])))
            counts = dict(self.results["admin_counts"])
            try:
                row = self.answer_one(ui, doubt, before)
                refused = row["given"] is not None and ui.refused()
                if refused:
                    row["refused"] = ui.text()[:300]
                    ui.open("/admin/understood")
            except Exception:  # one question the driver cannot answer does not end the database
                if not self.app.alive():
                    raise
                failed += 1
                row = {"given": None, "why": "not answered, driver", "outcome": "not answered, driver",
                       "error": traceback.format_exc(), "page_words": page_text(ui.page)[:2000]}
                ui.open("/admin/understood")
            row.update(cause=doubt["key"].split("|")[0], key=doubt["key"], words=doubt["words"],
                       folded=doubt["folded"], clicks=self.results["admin_counts"]["clicks"] - counts["clicks"],
                       ticks=self.results["admin_counts"]["ticks"] - counts["ticks"])
            if row["given"] is None:
                why_left[doubt["key"]] = row["why"]
            record["answers"].append(row)
            record["not_answered_driver"] = failed
            self.save()
            if failed >= DRIVER_FAILURES:
                raise NotConfirmed("the driver could not answer %d open questions" % failed)
        record["left_open"] = [{"key": d["key"], "words": d["words"],
                                "why": why_left.get(d["key"], "answered, the question stayed")}
                               for d in ui.read_doubts()]
        record["page_after"] = ui.text()
        after = self.decided(ui)
        for subject, was in before["columns"].items():
            if was["confirmed"] and after["columns"].get(subject) != was:
                record["overwritten"].append({"column": subject, "before": was, "after": after["columns"].get(subject)})
        for reference, state in before["links"].items():
            if state in ("confirmed", "rejected") and after["links"].get(reference) != state:
                record["overwritten"].append({"link": reference, "before": state,
                                              "after": after["links"].get(reference, "gone")})
        ui.open("/admin/understood")
        return "%d open, %d answered, %d left, %d earlier choices changed" % (
            record["open_at_start"], sum(a["given"] is not None for a in record["answers"]),
            len(record["left_open"]), len(record["overwritten"]))

    def answer_one(self, ui, doubt, before):
        cause, subject = doubt["key"].split("|", 1)
        listed, withheld = self.setup.get("figures", {}), self.setup.get("withheld", [])
        if doubt["items"]:  # one Yes for several columns together
            wanted, whys = [], []
            for item in doubt["items"]:
                value, held = listed_column(listed, withheld, item["subject"])
                yes, why = doubt_answer("sums", item["subject"], value, held, None,
                                        screens.LABEL["latest_only"] in item["reason"])
                wanted += [item["place"]] if yes else []
                whys.append("%s: %s" % (item["subject"], why))
            ui.answer_group(doubt["key"], [i["place"] for i in doubt["items"]], wanted)
            given = "None of these" if not wanted else "Yes" if len(wanted) == len(doubt["items"]) \
                else "Yes to %d of %d ticked" % (len(wanted), len(doubt["items"]))
            return {"given": given, "why": "; ".join(whys)}
        row = {"given": None}
        if cause == "links":
            yes, why = self.link_answer(subject, doubt, row)
        elif cause == "dates":
            table, column = subject.rsplit(".", 1)
            return {"given": None, "why": "the page offers no answer for day and month; the runner's data: "
                    + day_order(self.setup["database"], table.split(".")[-1], column)}
        else:
            if cause == "tables":
                value, held = None, subject.split(".")[-1] in withheld
            else:
                value, held = listed_column(listed, withheld, subject)
            proposal = before["columns"].get(subject, {}).get("choice")
            yes, why = doubt_answer(cause, subject, value, held, proposal,
                                    screens.LABEL["latest_only"] in doubt["question"])
        row["why"] = why
        if yes is None:
            return row
        if ui.answer_doubt(doubt["key"], "yes" if yes else "no"):
            row["given"] = "Yes" if yes else "No"
        else:
            row["why"] = why + "; the page offers no %s button" % ("Yes" if yes else "No")
        return row

    def link_answer(self, subject, doubt, row):
        """Rule for links, as on the Confirm data page. subject: "link:table.column>table.column"."""
        reference = hashlib.sha256(subject.encode()).hexdigest()
        known = self.links.get(reference)
        if known is None:
            ends = [end.rsplit(".", 1) for end in subject[len("link:"):].split(">")]
            if len(ends) != 2 or any(len(end) != 2 or "*" in end[1] for end in ends):
                return None, "the rule cannot be applied to this entry"
            warned = any(words in doubt["why"] for words in screens.LABEL["link_against"])
            link = {"child": ends[0][0].split(".")[-1], "child_column": ends[0][1],
                    "parent": ends[1][0].split(".")[-1], "parent_column": ends[1][1], "warning": warned}
            accepted, why = admin_rule.judge(self.setup["database"], link)
            asked = accepted and not warned and screens.LABEL["link_asks"] in doubt["why"]
        else:
            accepted, why, asked = known["accepted"], known["reason"], known.get("asked_only", False)
        if accepted and asked:
            row["asked_only"] = True
        row["reference"] = reference
        return accepted, why

    # ---- the normal user
    def session(self, password=None):
        """A new browser session, signed in as the normal user."""
        if self.page:
            self.page.context.close()
        self.page = self.context()
        self.ui = screens.Screens(self.page, URL, self.results["user_counts"])
        self.ui.sign_in(self.user_name, password or self.user_password)
        self.ui.change_password(self.user_name, password or self.user_password, self.user_password)

    def ensure_ready(self, row):
        """Check the page before a question; one restart of the session if it is not ready."""
        try:
            if not self.app.alive():
                raise AppGone("the app is not running")
            self.ui.ready()
            return True
        except Exception:
            row["restart"] = traceback.format_exc()
        try:
            if not self.app.alive():
                self.app.kill()
                row["app_restarted"] = True
                self.app.start()
            self.session()
            self.ui.ready()
            return True
        except AppGone:
            self.end(row, "app_result", "the app is not running and did not start again")
        except Exception:
            row["error"] = traceback.format_exc()
            if self.ui.error_text():
                self.end(row, "app_result", "the app shows an error page")
            else:
                self.end(row, "test_fault", "the chat page was not usable after one restart")
        return False

    def end(self, row, outcome, evidence):
        row.update(outcome=outcome, evidence=evidence)

    def wait_answer(self, expected, replies, began):
        """Returns (outcome, evidence, answered)."""
        quiet_since = None
        while True:
            late = time.monotonic() - began >= LIMIT
            try:
                if self.ui.articles() >= expected and not self.ui.working():
                    return "app_result", "answer shown", True
                if self.ui.error_text():
                    return "app_result", "the app showed an error", False
                if not self.app.alive():
                    return "app_result", "the app stopped running", False
                if replies and replies[-1] >= 400:
                    return "app_result", "the app replied with an error status", False
                if self.ui.send_failed():
                    return "unclear", "the page says sending failed while the app is running", False
                if replies and not self.ui.working():
                    quiet_since = quiet_since or time.monotonic()
                    if time.monotonic() - quiet_since > 10:
                        return "test_fault", "the app sent its reply, the driver did not find it on the page", False
                if late:
                    if self.ui.working():
                        return "app_result", "still visibly working at the time limit", False
                    return "unclear", "nothing shown at the time limit and no working sign", False
                self.page.wait_for_timeout(300)
            except Exception:
                if not self.app.alive():
                    return "app_result", "the app stopped running", False
                return "test_fault", "the browser or driver failed: " + traceback.format_exc()[-600:], False

    def send(self, row, expected, action, inject=None):
        """Do one sending action and wait for the page. Returns (outcome, evidence, answered)."""
        replies = []

        def seen(response):
            if response.url.endswith(screens.PATH["ask"]) and response.request.method == "POST":
                replies.append(response.status)

        def kill(route):
            self.app.kill()
            route.continue_()

        page, saved = self.page, screens.SEL["article"]
        page.on("response", seen)
        if inject == "selector":
            screens.SEL["article"] = "#deliberately-wrong article"
            row["injected"] = "wrong selector"
        if inject == "crash":
            row["injected"] = "app killed"
            page.route(URL + screens.PATH["ask"], kill)
        began = time.monotonic()
        try:
            action()
            return self.wait_answer(expected, replies, began)
        finally:
            screens.SEL["article"] = saved
            page.remove_listener("response", seen)
            if inject == "crash":
                page.unroute(URL + screens.PATH["ask"])

    def failed(self, row):
        row["error"] = traceback.format_exc()
        if not self.app.alive():
            self.end(row, "app_result", "the app stopped running")
        else:
            self.end(row, "test_fault", "the page could not be operated")

    def evidence_of(self, row):
        row.update(screenshot=picture(self.page) if self.page else "",
                   page_text=page_text(self.page) if self.page else "")

    def ask(self, number, item, inject=None):
        """Ask one question in a fresh conversation. A question back is recorded here, not clicked."""
        row = {"n": item.get("n", number), "id": item.get("id"), "choices_offered": [], "paths": [],
               "model_used": "not shown"}
        began = time.monotonic()
        to_answer = None
        if self.ensure_ready(row):
            row["fresh_conversation"] = True  # no turn shown and no conversation id: see Screens.ready
            began = time.monotonic()
            try:
                outcome, evidence, answered = self.send(row, 1, lambda: self.ui.submit(item["q"]), inject)
                to_answer = round(time.monotonic() - began, 1)
                if answered:
                    row["answer"] = self.ui.read_answer()
                    row["choices_offered"] = row["answer"]["choices"]
                    row["model_used"] = model_used(row["answer"])
                self.end(row, outcome, evidence)
            except Exception:
                self.failed(row)
        row["seconds"] = round(time.monotonic() - began, 1)
        self.evidence_of(row)
        offered = row["choices_offered"]
        reading = bool(offered) and row["answer"]["reading"]
        if reading:
            row["reading_page"] = {"choices": offered, "first_mark": row["answer"]["first_mark"],
                                   "none_of_these": screens.LABEL["none_of_these"] in offered,
                                   "seconds_to_choices": to_answer, "followed": []}
        if offered and (reading or row["answer"]["kind"] == "ask-back"):
            most = len(offered) if reading else CHOICES  # every reading is followed
            row["choices_not_followed"] = offered[most:]
            for index in range(len(offered[:most])):
                path = self.follow(item, offered, index)
                row["paths"].append(path)
                if reading:
                    row["reading_page"]["followed"].append(
                        {key: path.get(key) for key in ("index", "seconds", "outcome", "evidence", "answer")})
        return row

    def follow(self, item, offered, index):
        """The same question in a fresh conversation, then one click on one choice. No choice is preferred."""
        row = {"index": index, "choice": offered[index], "seconds": 0.0}
        if self.ensure_ready(row):
            try:
                outcome, evidence, answered = self.send(row, 1, lambda: self.ui.submit(item["q"]))
                if answered:
                    first = self.ui.read_answer()
                    if first["kind"] != "ask-back" or first["choices"] != offered:
                        row["repeat"] = first
                        outcome, evidence, answered = "unclear", "the choices differed on the repeat", False
                if answered:
                    began = time.monotonic()
                    outcome, evidence, answered = self.send(row, 2, lambda: self.ui.click_choice(index))
                    row["seconds"] = round(time.monotonic() - began, 1)
                    if answered:
                        row["answer"] = self.ui.read_answer()
                        row["model_used"] = model_used(row["answer"])
                self.end(row, outcome, evidence)
            except Exception:
                self.failed(row)
        self.evidence_of(row)
        return row

    def add(self, row, position, stage=0):
        """Stage 0 is the start; stages 1 and 2 (after each change set) are kept beside it. The log shows only the
        place in this job's list and the seconds; the item number stays in the encrypted result."""
        kept = self.results["items"][position - 1]
        place = self.items[position - 1].get("place", position)  # a repeat keeps the place in the job's full list
        if stage:
            kept["stages"]["set%d" % stage] = row
        else:
            if "stages" in kept:
                row["stages"] = kept["stages"]
            self.results["items"][position - 1] = row
        self.save()
        self.progress(stage * 1000 + place, row["seconds"])

    # ---- the update round
    def source_facts(self):
        """What is in the source now, read by the runner: columns and rows per table, and a fingerprint."""
        conn = sqlite3.connect(self.setup["database"], timeout=60)
        try:
            tables = {}
            for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
                quoted = '"%s"' % name.replace('"', '""')
                columns = [c[1] for c in conn.execute("PRAGMA table_info(%s)" % quoted)]
                tables[name] = {"columns": columns,
                                "rows": conn.execute("SELECT count(*) FROM %s" % quoted).fetchone()[0]}
            dump = hashlib.sha256("\n".join(conn.iterdump()).encode()).hexdigest()
        finally:
            conn.close()
        return {"tables": tables, "fingerprint": dump}

    def change_source(self, statements):
        conn = sqlite3.connect(self.setup["database"], timeout=60)
        try:
            with conn:
                return [conn.execute(sql).rowcount for sql in statements]
        finally:
            conn.close()

    def set_daily(self, ui, minutes):
        due = (dt.datetime.now().astimezone() + dt.timedelta(minutes=minutes)).replace(second=0, microsecond=0)
        ui.set_daily_time(due.strftime("%H:%M"))
        self.due = due
        self.results["schedule"] = {"set_for": due.isoformat(), "minutes_ahead": minutes, "set_again": False}

    def admin_screens(self):
        """The administrator's pages, for looking. Clicks here are not the administrator's work."""
        page = self.context()
        ui = screens.Screens(page, URL, self.results["observer_counts"])
        ui.sign_in(self.admin_name, self.admin_password)
        return page, ui

    def snapshot_choices(self, when):
        page = None
        try:
            page, ui = self.admin_screens()
            found = ui.confirmed(self.role)
            found["screenshot"] = picture(page)
        except Exception:
            found = {"outcome": "test_fault", "error": traceback.format_exc()}
        finally:
            if page:
                page.context.close()
        self.results["confirmed_choices"][when] = found
        self.save()

    def update(self, number, step):
        """Change the source, start the app's update the given way, and watch it from the pages."""
        how = step["how"]
        row = {"how": how, "outcome": "test_fault", "evidence": "not reached", "seconds": 0.0,
               "pages_while_updating": {"served": 0, "not_served": 0, "while_shown_running": 0, "faults": []}}
        self.results["updates"].append(row)
        page = None
        try:
            row["source_before"] = self.source_facts()
            row["statement_rows"] = self.change_source(step["sql"])
            row["source_after"] = self.source_facts()
            self.session()  # the normal user, to try pages while the update runs
            page, ui = self.admin_screens()
            ui.update_page()
            earlier = len(ui.update_runs(how))
            row["page_before"] = ui.text()
            now = dt.datetime.now().astimezone()
            if how == "daily":
                # The time was set during setup: no administrator action here. Only if the change could not be made
                # before that time, the test itself has to set a new one, and the result says so.
                if self.due is None or (self.due - now).total_seconds() < 60:
                    self.set_daily(ui, 3)
                    self.results["schedule"]["set_again"] = True
                    ui.update_page()
                due = self.due
                row["set_for"] = due.isoformat()
                began = time.monotonic() + (due - now).total_seconds()
                end = began + step.get("limit", 420)
            else:
                due = now
                began = time.monotonic()
                end = began + step.get("limit", 600)
                ui = screens.Screens(page, URL, self.results["admin_counts"])
                ui.update_now()
                ui = screens.Screens(page, URL, self.results["observer_counts"])
            pages = row["pages_while_updating"]
            while True:
                if not self.app.alive():
                    self.end(row, "app_result", "the app stopped running")
                    break
                ui.update_page()
                running = ui.update_running()
                if running and "seen_running" not in row:
                    row["seen_running"] = dt.datetime.now().astimezone().isoformat()
                    row["page_while_running"] = ui.text()
                listed = ui.update_runs(how)
                finished = len(listed) > earlier and not running
                if time.monotonic() >= began - 5:  # a daily run is not due before its time
                    served, why = self.ui.probe_chat()
                    pages["served" if served else "not_served"] += 1
                    pages["while_shown_running"] += running
                    if not served:
                        pages["faults"].append(why)
                if finished:
                    row["app_row"] = listed
                    self.end(row, "app_result", "the app lists the finished run")
                    break
                if time.monotonic() >= end:
                    if running:
                        self.end(row, "app_result", "still shown as running at the time limit")
                    else:
                        self.end(row, "unclear", "no run of this kind was listed within the limit")
                    break
                page.wait_for_timeout(500 if time.monotonic() >= began - 15 else 10000)
            row["start"] = due.isoformat()
            row["end"] = dt.datetime.now().astimezone().isoformat()
            row["seconds"] = round(max(0.0, time.monotonic() - began), 1)
            row["page_after"] = ui.text()
        except Exception as error:
            row["error"] = traceback.format_exc()
            if isinstance(error, screens.AppShowed) or not self.app.alive():
                self.end(row, "app_result", "the app refused or stopped during the update")
            else:
                self.end(row, "test_fault", "the update could not be operated")
        finally:
            if page:
                row["screenshot"] = picture(page)
                page.context.close()
        self.save()
        self.progress(3000 + number, row["seconds"])

    def note_admin_pages(self):
        try:
            page, ui = self.admin_screens()
            self.results["admin_pages"] = ui.admin_links()
            page.context.close()
        except Exception:
            self.results["admin_pages"] = "not seen: " + traceback.format_exc()

    def ask_all(self, stage):
        for position, item in enumerate(self.items, 1):
            inject = {2: "selector", 3: "crash"}.get(position) if self.fault and not stage else None
            self.add(self.ask(position, item, inject), position, stage)

    def update_round(self):
        """Per change set: change the source, let the app update, record the choices, ask again."""
        for number, step in enumerate(self.updates, 1):
            self.update(number, step)
            self.snapshot_choices("after_set%d" % number)
            self.results["updates"][number - 1]["understood_after"] = self.look_understood()
            try:
                self.session()
            except Exception:
                self.results["session_after_set%d" % number] = traceback.format_exc()
            self.ask_all(number)

    def run(self):
        self.page = None
        with sync_playwright() as playwright:
            self.browser = playwright.chromium.launch()
            try:
                self.admin()
                if self.mode == "links" and not self.items:
                    self.browser.close()
                    return True
                self.session(self.first_password)
                self.results["status_page"] = self.ui.status()
            except Exception:
                # the flow is blocked: say whose fault it is, for every question
                self.results.update(blocked=traceback.format_exc(), outcome=self.blocked_as)
                for position, item in enumerate(self.items, 1):
                    self.add({"n": item.get("n", position), "id": item.get("id"), "seconds": 0.0,
                              "outcome": self.blocked_as,
                              "evidence": "the flow before the questions did not complete"}, position)
                return False
            self.note_admin_pages()
            self.snapshot_choices("after_setup")
            if self.items:
                self.results["before_first_question"] = self.look_understood()
            self.ask_all(0)
            if self.updates:
                self.update_round()
            self.browser.close()
        return True


def drive(database_entry, user, password, results, save, progress, fault, work, name_server, daily_after=10,
          ai="off", extra=()):
    setup = dict(database_entry["admin"])
    folder = os.path.join(ROOT, "data")
    items = [dict(item) for item in database_entry["items"]]
    updates = database_entry.get("update", [])
    # every question has an outcome, also when the job ends early
    results["items"] = [{"n": item.get("n", position), "id": item.get("id"), "outcome": "test_fault",
                         "evidence": "not reached"} for position, item in enumerate(items, 1)]
    if updates:
        for row in results["items"]:
            row["stages"] = {"set%d" % n: {"outcome": "test_fault", "evidence": "not reached"}
                             for n in range(1, len(updates) + 1)}
    links_only = results.get("mode") == "links"
    if links_only:  # questions only on request, from the list kept for this mode
        items = [dict(item) for item in database_entry.get("link_items", [])] if "ask" in extra else []
        results["items"] = [{"n": item.get("n", position), "id": item.get("id"), "outcome": "test_fault",
                             "evidence": "not reached"} for position, item in enumerate(items, 1)]
    results.update(updates=[], confirmed_choices={}, ai_model="not seen", observer_counts={"clicks": 0, "typed": 0, "ticks": 0})
    source = database_entry.get("source")
    if source:
        setup["database"] = os.path.join(folder, "source.db")  # a neutral name, never one from the source
        try:
            results["source"] = fetch.load(source, items, setup["database"], work, name_server)
        except fetch.SourceFault:
            results["blocked"] = traceback.format_exc()
            for position, row in enumerate(results["items"], 1):
                row["evidence"] = "the data source could not be loaded"
                progress(position, 0.0)
            save()
            return False
    else:
        setup["database"] = os.path.join(folder, setup["name"] + ".db")
        practice.make(setup["database"], database_entry["theme"], database_entry["seed"])
        fetch.texts(items, None, {})
    if links_only:  # the same rows, with no key, unique or index declaration left
        keyless = os.path.join(folder, "keyless.db")
        left = results["keys_removed"] = practice.without_keys(setup["database"], keyless)
        os.remove(setup["database"])
        setup["database"] = keyless
        if left["primary_keys"] or left["foreign_keys"] or left["indexes"] or not left["rows_equal"]:
            results.update(blocked="the copy has key declarations left or lost rows", outcome="test_fault")
            save()
            return False
    if ai == "on":  # fetched and checked by the workflow before the protections; here only put in place
        try:
            results["ai_assets"] = ai_assets.place(user)
        except OSError:
            results.update(blocked=traceback.format_exc(), outcome="test_fault")
            save()
            return False
    app = App(user, password)
    began = time.monotonic()
    try:
        try:
            app.start()
        except AppGone:
            for row in results["items"]:
                row.update(outcome="app_result", evidence="the app did not start")
            raise
        results["start_seconds"] = round(time.monotonic() - began, 1)
        return Driver(setup, items, app, results, save, progress, fault, updates, daily_after, ai, extra).run()
    finally:
        results["total_seconds"] = round(time.monotonic() - began, 1)
        app.kill()
        save()
