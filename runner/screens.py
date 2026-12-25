"""Every screen step, label and selector of the app. When the app's screens change, change this file only.

`Screens` counts what a person would do: a click or a typed field. Opening the first address is not counted.
"""
import re
import time

PORT = 8765  # the app's default port
PATH = {"login": "/login", "ask": "/ask"}  # used to see that the app answers and to watch the sent question

SEL = {
    "nav_update": "a[href='/admin/update']", "update_now": "form[action='/admin/update/run'] button",
    "daily_time": "#daily-time", "daily_save": "form[action='/admin/update/schedule'] button:not([name=reset])",
    "update_panel": "#update-panel", "update_rows": "table.run-table tbody tr",
    "admin_links": "a[href^='/admin/']",
    "nav_admin": "a[href='/admin']",
    "setup_code": "#setup_code", "username": "#username", "password": "#password", "confirm": "#confirm",
    "current_password": "#current_password", "submit": "button[type=submit]",
    "nav_sources": "a[href='/admin/sources']", "nav_data": "a[href='/admin/data']",
    "nav_users": "a[href='/admin/users']",
    "kind_sqlite": "a[href*='kind=sqlite']", "source_name": "#sqlite-name", "source_file": "#sqlite-database",
    "source_save": "#sqlite-source-form button[type=submit]",
    "select_all": "a[href*='select=all']", "table_box": "input[name^='chosen:']",
    "table_save": "form[action='/admin/sources/choice'] button",
    "build": "form[action='/admin/sources/build'] button", "progress": "#source-build-progress",
    "data_rows": "table tbody tr", "data_items": "h2 ~ ul li",
    "confirm_data": "form[action='/admin/data/confirm'] button",
    "role_form": "form[action='/admin/roles/create']", "user_form": "form[action='/admin/users/create']",
    "rights_form": "form[action='/admin/rights']",
    "question": "#question", "ask": "form.ask-form button[type=submit]", "article": "#answer article",
    "working": "#working", "error_card": ".error-card, .safety-stop", "send_failed": "#send-failed",
    "choice": ".choices button", "sources": ".source-card", "details": "details",
    "logout": "form[action='/logout'] button",
}
LABEL = {
    "connected": "Connection works and the account cannot write.",
    "build_ready": "The knowledge layer is ready.",
    "build_end": ("The knowledge layer is ready.", "The build stopped.", "The build did not finish."),
    "update_running": "An update is running.",
    "update_trigger": {"now": "By hand", "daily": "Daily schedule"},
}
MODEL_SCREEN = re.compile(r"/admin/(model|llm|ai)\b")  # an admin screen for choosing the AI model, if there is one
SETUP_CODE_FILE = r"on this computer: (.+?)\. Open it"  # how the first-run page names the file
MODEL_MARK = None  # this version shows no mark per answer that says whether the AI model was used
LINK_PROPOSALS = None  # this version's pages offer no table link to accept or reject


class StepFailed(Exception):
    """The page did not show what the step needs."""


class AppShowed(StepFailed):
    """The app itself said it failed, or was still working at the limit."""


class Screens:
    def __init__(self, page, base, counts):
        self.page, self.base, self.counts = page, base, counts

    # ---- what a person does
    def open(self, path):
        response = self.page.goto(self.base + path)
        self.page.wait_for_load_state("load")
        return response

    def locate(self, target):
        return self.page.locator(SEL.get(target, target)) if isinstance(target, str) else target

    def click(self, target):
        self.counts["clicks"] += 1
        self.locate(target).first.click(timeout=15000)
        self.page.wait_for_load_state("load")

    def type(self, target, value):
        self.counts["typed"] += 1
        self.locate(target).first.fill(value, timeout=15000)

    def text(self):
        return self.page.locator("body").inner_text(timeout=10000)

    def nav(self, target):
        """Click the way to an admin page, through the admin start page when needed."""
        address = re.search(r"href='([^']+)'", SEL[target]).group(1)
        if self.page.url.split("?")[0] == self.base + address:
            return
        if not self.locate(target).count():
            if not self.locate("nav_admin").count():
                self.open("/chat")
            self.click("nav_admin")
        self.click(target)

    def refused(self):
        return self.locate("error_card").count() > 0

    # ---- steps
    def setup_code_file(self):
        """The first page says where the setup code is."""
        self.open("/")
        found = re.search(SETUP_CODE_FILE, self.text())
        if not found:
            raise StepFailed("the first-run page names no setup code file")
        return found.group(1)

    def first_admin(self, code, user, password):
        self.type("setup_code", code)
        self.type("username", user)
        self.type("password", password)
        self.type("confirm", password)
        self.click("submit")
        if "/login" not in self.page.url:
            raise StepFailed("first admin was not created")

    def sign_in(self, user, password):
        self.open("/login")
        self.type("username", user)
        self.type("password", password)
        self.click("submit")
        if "/chat" not in self.page.url and "/password-change" not in self.page.url:
            raise StepFailed("sign-in refused")

    def change_password(self, user, old, new):
        if "/password-change" not in self.page.url:
            return
        self.type("current_password", old)
        self.type("password", new)
        self.type("confirm", new)
        self.click("submit")
        if "/login" in self.page.url:
            self.sign_in(user, new)
        if "/chat" not in self.page.url:
            raise StepFailed("password change refused")

    def connect(self, name, database):
        self.nav("nav_sources")
        self.click("kind_sqlite")
        self.type("source_name", name)
        self.type("source_file", database)
        self.click("source_save")
        if LABEL["connected"] not in self.text():
            raise StepFailed("the connection was not accepted")

    def _boxes(self):
        return [(b.get_attribute("name").split(":", 1)[1], b) for b in self.locate("table_box").all()]

    def choose_tables(self, wanted):
        """wanted: "all" or a list of table names."""
        self.nav("nav_sources")
        first = self._boxes()
        if not first:
            raise StepFailed("no tables offered")
        offered = {"offered": [n for n, _ in first], "preselected": [n for n, b in first if b.is_checked()]}
        self.click("select_all")
        if wanted != "all":
            for name, box in self._boxes():
                if name.split(".")[-1] not in wanted:
                    self.counts["clicks"] += 1
                    box.uncheck()
        chosen = [n for n, b in self._boxes() if b.is_checked()]
        self.click("table_save")
        if self.refused():
            raise StepFailed("table choice refused")
        return offered, chosen

    def build(self, limit=600):
        self.nav("nav_sources")
        began = time.monotonic()
        self.click("build")
        seen = ""
        while time.monotonic() - began < limit:
            try:
                seen = self.locate("progress").inner_text(timeout=2000)
            except Exception:  # the page is loading again
                seen = ""
            if any(end in seen for end in LABEL["build_end"]):
                break
            self.page.wait_for_timeout(500)
        seconds = round(time.monotonic() - began, 1)
        self.page.wait_for_timeout(3000)  # the page loads itself again when the build ends
        if LABEL["build_ready"] not in seen:
            raise AppShowed("build did not end ready: " + seen)
        return seconds, seen

    def proposals(self):
        self.page.wait_for_load_state("load")
        self.nav("nav_data")
        rows = [r.locator("td").all_inner_texts() for r in self.locate("data_rows").all()]
        return {"columns": rows, "bindings_and_undecided": self.locate("data_items").all_inner_texts(),
                "open": self.locate("confirm_data").count() > 0, "page": self.text()}

    def link_proposals(self):
        """Table links the app offers for a decision: {child, child_column, parent, parent_column, recommended,
        warning}. None: this version offers none, so there is nothing to read."""
        return LINK_PROPOSALS

    def accept_link(self, link):
        raise StepFailed("no way is known to accept a table link on this page")

    def confirm_proposals(self):
        self.click("confirm_data")
        if self.locate("confirm_data").count() or self.refused():
            raise StepFailed("the proposal was not confirmed")

    def create_role(self, role):
        self.nav("nav_users")
        self.type(SEL["role_form"] + " input[name=role]", role)
        self.click(SEL["role_form"] + " button")
        if self.refused():
            raise StepFailed("role refused")

    def create_user(self, user, role, password):
        self.nav("nav_users")
        form = SEL["user_form"]
        self.type(form + " input[name=username]", user)
        self.counts["clicks"] += 1
        self.page.select_option(form + " select[name=role]", role)
        self.type(form + " input[name=temporary_password]", password)
        self.click(form + " button")
        if self.refused():
            raise StepFailed("user refused")

    def rights(self, role, withheld):
        """Grant every offered table except the withheld ones. Returns the decisions."""
        self.nav("nav_users")
        form = self.locate("rights_form").filter(has=self.page.locator("input[name=role][value='%s']" % role))
        decisions = []
        for box in form.locator("input[type=checkbox]").all():
            path = box.get_attribute("name")[len("r:"):]
            if "/" not in path:  # the box of the whole source is left as it is
                continue
            grant = path.split("/")[-1] not in withheld
            if grant != box.is_checked():
                self.counts["clicks"] += 1
                box.set_checked(grant)
            decisions.append({"table": path, "granted": grant})
        if not any(d["granted"] for d in decisions):
            raise StepFailed("no table rights offered")
        self.click(form.locator("button[type=submit]"))
        return decisions

    def log_out(self):
        self.open("/chat")
        self.click("logout")

    def status(self):
        self.open("/status")
        return self.text()

    # ---- asking
    def ready(self):
        """A fresh conversation with a usable question box."""
        self.open("/chat")
        box = self.locate("question")
        box.wait_for(state="visible", timeout=10000)
        if not box.is_enabled() or self.locate("article").count():
            raise StepFailed("chat page not ready")

    def submit(self, question):
        self.locate("question").fill(question, timeout=10000)
        self.locate("ask").click(timeout=10000)

    def click_choice(self, index):
        self.locate("article").last.locator(SEL["choice"]).nth(index).click(timeout=10000)

    def choices(self):
        return self.locate("article").last.locator(SEL["choice"]).all_inner_texts()

    def articles(self):
        return self.locate("article").count()

    def working(self):
        return self.locate("working").is_visible()

    def error_text(self):
        card = self.locate("error_card")
        return card.first.inner_text() if card.count() else ""

    def send_failed(self):
        return self.locate("send_failed").is_visible()

    def read_answer(self):
        article = self.locate("article").last
        card = article.locator(".turn-answer")
        facts = {}
        for pair in article.locator(SEL["sources"] + " > div").all():
            facts[pair.locator("dt").text_content().strip()] = pair.locator("dd").text_content().strip()
        values = article.locator(".answer-text, .answer-table")
        return {"kind": (card.get_attribute("class") or "").split()[-1],
                "shown": values.first.inner_text() if values.count() else card.inner_text(),
                "card_text": card.text_content(), "source_facts": facts,
                "details": article.locator(SEL["details"]).all_text_contents(),
                "choices": article.locator(SEL["choice"]).all_inner_texts()}

    # ---- what the admin has confirmed, read without changing anything
    def confirmed(self, role):
        self.open("/admin/sources")
        tables = {name: box.is_checked() for name, box in self._boxes()}
        sources_page = self.text()
        self.open("/admin/data")
        data = self.proposals()
        self.open("/admin/users")
        form = self.locate("rights_form").filter(has=self.page.locator("input[name=role][value='%s']" % role))
        rights = {box.get_attribute("name")[len("r:"):]: box.is_checked()
                  for box in form.locator("input[type=checkbox]").all()}
        return {"tables": tables, "sources_page": sources_page, "data": data, "rights": rights,
                "users_page": self.text()}

    def admin_links(self):
        self.open("/admin")
        return sorted({a.get_attribute("href") for a in self.locate("admin_links").all()})

    # ---- the update
    def update_page(self):
        response = self.open("/admin/update")
        if response is None or response.status != 200 or not self.locate("update_panel").count():
            raise StepFailed("the update page is not there")

    def update_runs(self, how):
        """Listed runs started the given way: the full text of each row."""
        found = []
        for row in self.locate("update_rows").all():
            cells = row.locator("td").all_text_contents()
            if len(cells) > 2 and cells[2].strip() == LABEL["update_trigger"][how]:
                found.append(" | ".join(c.strip() for c in cells))
        return found

    def update_running(self):
        return LABEL["update_running"] in self.locate("update_panel").inner_text(timeout=5000)

    def update_now(self):
        self.click("update_now")
        if not self.locate("update_panel").count():
            raise AppShowed("the update was refused: " + self.text())

    def set_daily_time(self, value):
        self.type("daily_time", value)
        self.click("daily_save")
        if not self.locate("daily_time").count() or self.locate("daily_time").input_value() != value:
            raise AppShowed("the daily time was not saved: " + self.text())

    def probe_chat(self):
        """Is a correctly formed chat page served right now?"""
        response = self.open("/chat")
        ok = bool(response) and response.status == 200 and self.locate("question").is_visible()
        return ok, "" if ok else "status %s: %s" % (response.status if response else None, self.text()[:300])
