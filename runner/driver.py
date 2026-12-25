"""Operate the app as an admin and then as a user. All screen knowledge is in screens.py.

Every question ends as exactly one of app_result, test_fault or unclear, with the evidence for it.
Answers are not graded here.
"""
import base64
import hashlib
import json
import os
import secrets
import time
import traceback
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

import practice
import screens
import winuser

ROOT = "C:\\ar"
URL = "http://127.0.0.1:8765"  # the app's default port
LIMIT = 120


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
            urllib.request.urlopen(URL + "/login", timeout=5).close()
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
    def __init__(self, setup, items, app, results, save, progress, fault):
        self.setup, self.items, self.app = setup, items, app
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
        step("confirm", confirm)
        step("create_role", lambda: ui.create_role(self.role))
        step("create_user", lambda: ui.create_user(self.user_name, self.role, first_password))
        step("rights", rights)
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

    def ask(self, number, item):
        row = {"n": number, "id": item["id"], "choices_offered": [], "choice_clicked": None,
               "model_used": "not shown"}
        inject = {2: "selector", 3: "crash"}.get(number) if self.fault else None
        began = time.monotonic()
        saved = screens.SEL["article"]
        if self.ensure_ready(row):
            replies = []

            def seen(response):
                if response.url.endswith("/ask") and response.request.method == "POST":
                    replies.append(response.status)

            page = self.page
            page.on("response", seen)
            if inject == "selector":
                screens.SEL["article"] = "#deliberately-wrong article"
                row["injected"] = "wrong selector"
            if inject == "crash":
                row["injected"] = "app killed"

                def kill(route):
                    self.app.kill()
                    route.continue_()

                page.route(URL + "/ask", kill)
            began = time.monotonic()
            try:
                self.ui.submit(item["q"])
                outcome, evidence, answered = self.wait_answer(1, replies, began)
                if answered:
                    row["first_answer"] = self.ui.read_answer()
                    row["answer"] = row["first_answer"]
                    offered = row["choices_offered"] = row["first_answer"]["choices"]
                    if offered and row["first_answer"]["kind"] == "ask-back":
                        row["choice_clicked"] = offered[0]  # the fixed rule: the first choice, once
                        replies.clear()
                        again = time.monotonic()
                        self.ui.click_choice()
                        outcome, evidence, answered = self.wait_answer(2, replies, again)
                        if answered:
                            row["answer"] = self.ui.read_answer()
                self.end(row, outcome, evidence)
            except Exception:
                row["error"] = traceback.format_exc()
                if not self.app.alive():
                    self.end(row, "app_result", "the app stopped running")
                else:
                    self.end(row, "test_fault", "the page could not be operated")
            finally:
                screens.SEL["article"] = saved
                page.remove_listener("response", seen)
                if inject == "crash":
                    page.unroute(URL + "/ask")
        row["seconds"] = round(time.monotonic() - began, 1)
        row.update(screenshot=picture(self.page) if self.page else "", page_text=page_text(self.page) if self.page else "")
        return row

    def add(self, row):
        self.results["items"][row["n"] - 1] = row
        self.save()
        self.progress(row["n"], row["seconds"])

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
                for number, item in enumerate(self.items, 1):
                    self.add({"n": number, "id": item["id"], "seconds": 0.0, "outcome": self.blocked_as,
                              "evidence": "the flow before the questions did not complete"})
                return False
            for number, item in enumerate(self.items, 1):
                self.add(self.ask(number, item))
            self.browser.close()
        return True


def drive(database_entry, user, password, results, save, progress, fault):
    setup = dict(database_entry["admin"])
    folder = os.path.join(ROOT, "data")
    setup["database"] = os.path.join(folder, setup["name"] + ".db")
    practice.make(setup["database"], database_entry["theme"], database_entry["seed"])
    app = App(user, password)
    items = database_entry["items"]
    # every question has an outcome, also when the job ends early
    results["items"] = [{"n": n, "id": item["id"], "outcome": "test_fault", "evidence": "not reached"}
                        for n, item in enumerate(items, 1)]
    began = time.monotonic()
    try:
        try:
            app.start()
        except AppGone:
            for row in results["items"]:
                row.update(outcome="app_result", evidence="the app did not start")
            raise
        results["start_seconds"] = round(time.monotonic() - began, 1)
        return Driver(setup, database_entry["items"], app, results, save, progress, fault).run()
    finally:
        results["total_seconds"] = round(time.monotonic() - began, 1)
        app.kill()
        save()
