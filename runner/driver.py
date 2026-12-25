"""Operate the app as an admin and then as a user. All screen knowledge is in screens.py.

Every question ends as exactly one of app_result, test_fault or unclear, with the evidence for it.
Answers are not graded here.
"""
import base64
import datetime as dt
import hashlib
import json
import os
import secrets
import sqlite3
import time
import traceback
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

import admin_rule
import fetch
import practice
import screens
import winuser

ROOT = "C:\\ar"
URL = "http://127.0.0.1:%d" % screens.PORT
LIMIT = 120
CHOICES = 6  # how many offered choices are followed at most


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


class Driver:
    def __init__(self, setup, items, app, results, save, progress, fault, updates, daily_after=10):
        self.setup, self.items, self.app, self.updates = setup, items, app, updates
        self.daily_after, self.due = daily_after, None
        self.results, self.save, self.progress, self.fault = results, save, progress, fault
        self.browser = None
        self.blocked_as = "test_fault"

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

        def step(name, action):
            before, began = dict(counts), time.monotonic()
            row = {"step": name, "ok": False}
            results["admin_steps"].append(row)
            try:
                row["detail"] = action()
                row["ok"] = True
            except Exception as error:
                row["error"] = traceback.format_exc()
                if isinstance(error, screens.AppShowed) or ui.refused() or not self.app.alive():
                    self.blocked_as = "app_result"
                elif isinstance(error, screens.StepFailed):
                    self.blocked_as = "unclear"
                raise
            finally:
                row.update(seconds=round(time.monotonic() - began, 1), clicks=counts["clicks"] - before["clicks"],
                           typed=counts["typed"] - before["typed"], screenshot=picture(page), page_text=page_text(page))
                self.save()

        def first_admin():
            code = self.secret(json.loads(self.app.read_own_file(ui.setup_code_file()))["token"])
            ui.first_admin(code, admin_name, password)

        def build():
            seconds, said = ui.build()
            results["build_seconds"] = seconds
            return said

        def links():
            offered = ui.link_proposals()
            if offered is None:
                results["decisions"].append({"what": "table links", "decision": "none offered by the app's pages"})
                return "none offered"
            for link in offered:
                accept, reason = admin_rule.judge(setup["database"], link)
                results["decisions"].append({"what": "table link", **link, "accepted": accept, "reason": reason})
                if accept:
                    ui.accept_link(link)
            return "%d offered" % len(offered)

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
        step("connect", lambda: ui.connect(setup["name"], setup["database"]))
        step("choose_tables", tables)
        step("build", build)
        step("table_links", links)
        step("confirm", confirm)
        step("create_role", lambda: ui.create_role(self.role))
        step("create_user", lambda: ui.create_user(self.user_name, self.role, first_password))
        step("rights", rights)
        if self.updates:
            results["admin_steps"].append({"step": "choose_ai_model", "ok": False, "detail": "not available"})
            step("set_update", set_update)
        step("admin_sign_out", ui.log_out)
        page.context.close()
        self.first_password = first_password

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
        if self.ensure_ready(row):
            began = time.monotonic()
            try:
                outcome, evidence, answered = self.send(row, 1, lambda: self.ui.submit(item["q"]), inject)
                if answered:
                    row["answer"] = self.ui.read_answer()
                    row["choices_offered"] = row["answer"]["choices"]
                self.end(row, outcome, evidence)
            except Exception:
                self.failed(row)
        row["seconds"] = round(time.monotonic() - began, 1)
        self.evidence_of(row)
        offered = row["choices_offered"]
        if offered and row["answer"]["kind"] == "ask-back":
            row["choices_not_followed"] = offered[CHOICES:]
            for index in range(len(offered[:CHOICES])):
                row["paths"].append(self.follow(item, offered, index))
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
                self.end(row, outcome, evidence)
            except Exception:
                self.failed(row)
        self.evidence_of(row)
        return row

    def add(self, row, position, stage=0):
        """Stage 0 is the start; stages 1 and 2 (after each change set) are kept beside it. The log shows only the
        place in this job's list and the seconds; the item number stays in the encrypted result."""
        kept = self.results["items"][position - 1]
        if stage:
            kept["stages"]["set%d" % stage] = row
        else:
            if "stages" in kept:
                row["stages"] = kept["stages"]
            self.results["items"][position - 1] = row
        self.save()
        self.progress(stage * 1000 + position, row["seconds"])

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
            links = self.results["admin_pages"] = ui.admin_links()
            self.results["ai_model"] = ("a screen exists, not driven" if any(map(screens.MODEL_SCREEN.match, links))
                                        else "not available")
            page.context.close()
        except Exception:
            self.results["ai_model"] = "not seen: " + traceback.format_exc()

    def ask_all(self, stage):
        for position, item in enumerate(self.items, 1):
            inject = {2: "selector", 3: "crash"}.get(position) if self.fault and not stage else None
            self.add(self.ask(position, item, inject), position, stage)

    def update_round(self):
        """Per change set: change the source, let the app update, record the choices, ask again."""
        for number, step in enumerate(self.updates, 1):
            self.update(number, step)
            self.snapshot_choices("after_set%d" % number)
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
                self.session(self.first_password)
                self.results["status_page"] = self.ui.status()
            except Exception:
                # the flow is blocked: say whose fault it is, for every question
                self.results["blocked"] = traceback.format_exc()
                for position, item in enumerate(self.items, 1):
                    self.add({"n": item.get("n", position), "id": item.get("id"), "seconds": 0.0,
                              "outcome": self.blocked_as,
                              "evidence": "the flow before the questions did not complete"}, position)
                return False
            if self.updates:
                self.note_admin_pages()
                self.snapshot_choices("after_setup")
            self.ask_all(0)
            if self.updates:
                self.update_round()
            self.browser.close()
        return True


def drive(database_entry, user, password, results, save, progress, fault, work, name_server, daily_after=10):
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
    results.update(updates=[], confirmed_choices={}, ai_model="not seen", observer_counts={"clicks": 0, "typed": 0})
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
        return Driver(setup, items, app, results, save, progress, fault, updates, daily_after).run()
    finally:
        results["total_seconds"] = round(time.monotonic() - began, 1)
        app.kill()
        save()
