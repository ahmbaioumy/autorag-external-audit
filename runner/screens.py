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
    "recommended": "form[action='/admin/data/recommended'] button",
    "column_form": "form[action='/admin/data/column']",
    "nav_model": "a[href='/admin/model']", "model_switch": "select[name=answers_questions]",
    "model_save": "form[action='/admin/model/settings'] button", "model_file": "select[name=model_file]",
    "model_test": "form[action='/admin/model/test'] button", "model_panel": "#model-panel",
    "conversation": "#conversation-id", "wording_waiting": "div.ai-result-wording[hx-get]",
    "closed_folds": "xpath=ancestor::details[not(@open)]",
    "nav_understood": "a[href='/admin/understood']", "doubt": "article.u-doubt[data-doubt=%s]",
    "learning": ".u-learn",
}
LABEL = {
    "connected": "Connection works and the account cannot write.",
    "build_ready": "The knowledge layer is ready.",
    "build_end": ("The knowledge layer is ready.", "The build stopped.", "The build did not finish."),
    "update_running": "An update is running.",
    "update_trigger": {"now": "By hand", "daily": "Schedule"},
    # the headings of the link lists, by how they start
    "link_groups": {"doubtful": "Please decide", "clear": "Probably right", "in_use": "Links in use",
                    "unlikely": "Unlikely"},
    # reasons the page gives against a link
    "link_against": ("only the numbers overlap", "happen to fit", "could not be measured", "hidden because",
                     "not a simple link", "repeats", "not released"),
    # said alone it is an open question, not a reason against the link: the data check decides
    "link_asks": "does not prove",
    # how far the learning of words is, as the page says it
    "learned_tables": r"(?:Meanings|learning words|is paused): (\d+) of (\d+) tables",
    "latest_only": "latest value", "personal_fold": "possibly personal",
    "number_kinds": ("whole numbers", "numbers with decimals"),
    "not_used": "Not used.",
    "none_of_these": "None of these", "reading_id": "PLAN-SAY", "answered": "Answered ",
    "model_ready": "Ready", "model_states": ("Not chosen", "Starting", "Ready", "Failed"),
    "confirmed": "Confirmed", "answer_service": "Answer service", "hidden_column": "a hidden column of ",
}
SETUP_CODE_FILE = r"on this computer: (.+?)\. Open it"  # how the first-run page names the file
# a mark beside the first reading: words that are not the reading itself
FIRST_MARK = r"\b(recommended|most likely|likely|suggested|usual)\b"

# What the pages list, read in one go; reading changes nothing.
READ_LINKS = """() => {
  if (!document.querySelector("h2#links")) return null;
  const heading = li => {
    const fold = li.closest("details.group");
    if (fold) return fold.querySelector("summary").textContent;
    let e = li.closest("ul");
    if (e.parentElement.tagName === "DETAILS") e = e.parentElement;
    while (e && e.tagName !== "H3") e = e.previousElementSibling;
    return e ? e.textContent : "";
  };
  return {
    links: [...document.querySelectorAll("li[data-state]")].map(li => {
      const p = li.querySelectorAll(":scope > p");
      return {reference: li.dataset.reference, state: li.dataset.state, heading: heading(li),
              ends: p[0] ? p[0].textContent : "", said: p[1] ? p[1].textContent : "",
              buttons: [...li.querySelectorAll("input[name=choice]")].map(i => i.value)};
    }),
    ways: [...document.querySelectorAll("li[data-way]")].map(li => ({
      subject: li.dataset.way, question: li.querySelector("label").textContent,
      chosen: li.querySelector("select").value,
      options: [...li.querySelectorAll("option")].map(o => ({value: o.value, label: o.textContent}))}))
  };
}"""
READ_COLUMNS = """() => [...document.querySelectorAll("article.card")]
  .filter(a => a.querySelector("form[action='/admin/data/column']")).map(a => {
    const f = a.querySelector("form"), p = a.querySelectorAll(":scope > p");
    const choice = f.querySelector("select[name=choice]"), date = f.querySelector("select[name=time_column]");
    return {subject: f.querySelector("input[name=subject]").value, selected: choice.value,
            options: [...choice.options].map(o => o.value), reason: p[1] ? p[1].textContent : "",
            status: p[2] ? p[2].textContent : "", name: f.querySelector("input[name=name]").value,
            words: f.querySelector("input[name=words]").value,
            fold: a.parentElement.tagName === "DETAILS" ? a.parentElement.querySelector("summary").textContent : "",
            date_options: date ? [...date.options].map(o => o.value).filter(v => v) : [],
            date: date ? date.value : ""};
  })"""


# The open questions of the page "This is what I understood", folded ones too.
READ_DOUBTS = """() => [...document.querySelectorAll("article.u-doubt")].map(a => {
  const flat = e => e ? e.textContent.replace(/\\s+/g, " ").trim() : "";
  const items = [...a.querySelectorAll('input[type=hidden][name^="s_"]')].map((s, place) => {
    const reason = a.querySelectorAll("li")[place];
    return {place: s.name.slice(2), subject: s.value, reason: flat(reason)};
  });
  return {key: a.dataset.doubt, items: items, folded: !!a.closest("details"),
          question: flat(a.querySelector("p strong")), words: flat(a), why: flat(a.querySelector(":scope > p.muted"))};
})"""

READ_MARK = """(button) => {
  const inner = [...button.querySelectorAll("*")].map(e => e.textContent.trim()).filter(t => t);
  const form = button.closest("form");
  const beside = form ? form.innerText.replace(button.innerText, "").trim() : "";
  return inner.concat(beside ? [beside] : []).join(" ");
}"""


def end_of(text):
    """"table.column" as the page writes one end of a link -> (table, column). A hidden column has no name here."""
    text = text.strip()
    if text.startswith(LABEL["hidden_column"]):
        return text[len(LABEL["hidden_column"]):].split(".")[-1], ""
    if "." not in text:
        return text, ""
    table, column = text.rsplit(".", 1)
    return table.split(".")[-1], column


def quoted(value):
    return "'%s'" % value.replace("\\", "\\\\").replace("'", "\\'")


class StepFailed(Exception):
    """The page did not show what the step needs."""


class AppShowed(StepFailed):
    """The app itself said it failed, or was still working at the limit."""


class Screens:
    def __init__(self, page, base, counts):
        self.page, self.base, self.counts = page, base, counts
        self.journal = None  # a list: what is clicked, in order

    # ---- what a person does
    def open(self, path):
        response = self.page.goto(self.base + path)
        self.page.wait_for_load_state("load")
        return response

    def locate(self, target):
        return self.page.locator(SEL.get(target, target)) if isinstance(target, str) else target

    def click(self, target):
        self.counts["clicks"] += 1
        if self.journal is not None:
            label = self.locate(target).first.inner_text(timeout=15000).strip()
            self.journal.append("%s: %s" % (self.page.url[len(self.base):].split("?")[0], label[:80]))
        # a click also waits for the next page; a slow save is waited for as a person would
        self.locate(target).first.click(timeout=60000)
        self.page.wait_for_load_state("load")

    def tick(self, box, wanted):
        """A tick or untick of a table box; counted apart from the clicks."""
        self.reveal(box)
        if box.is_checked() != wanted:
            self.counts["ticks"] += 1
            box.set_checked(wanted)

    def reveal(self, target):
        """Open the folds around something, outermost first, as a person would."""
        node = self.locate(target).first
        folds = node.locator(SEL["closed_folds"])
        for _level in range(6):
            if not folds.count():
                return
            self.click(folds.first.locator("xpath=./summary"))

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
                    self.tick(box, False)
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

    # ---- table links and figures (the same page)
    def data_page(self):
        self.page.wait_for_load_state("load")
        self.nav("nav_data")
        if self.refused():  # a refusal page stands at this address: read the page again
            self.open("/admin/data")

    def read_links(self):
        """None: the page has no links part. Else {"links": [...], "ways": [...]}."""
        self.data_page()
        found = self.page.evaluate(READ_LINKS)
        if found is None:
            return None
        for link in found["links"]:
            link["group"] = next((g for g, start in LABEL["link_groups"].items()
                                  if link["heading"].strip().startswith(start)), "unknown")
            if link["group"] == "unlikely":  # one fold holds three cases
                link["group"] = ("rejected" if link["state"] == "rejected" else
                                 "weak" if "accept" in link["buttons"] else "unusable")
            link["against"] = any(words in link["said"] for words in LABEL["link_against"])
            link["asks"] = LABEL["link_asks"] in link["said"]
            ends = link["ends"].split(": ", 1)[-1].split("\u2192")
            if len(ends) == 2:
                (link["child"], link["child_column"]), (link["parent"], link["parent_column"]) = map(end_of, ends)
            else:
                link.update(child="", child_column="", parent="", parent_column="")
        return found

    def decide_link(self, reference, choice):
        """Yes (accept) or No (reject) on one link; a folded list is opened first. Read again after a refusal."""
        for _attempt in range(2):
            self.data_page()
            item = self.page.locator("li[data-reference=%s]" % quoted(reference))
            button = item.locator("form:has(input[name=choice][value='%s']) button" % choice)
            if not button.count():
                return False
            self.reveal(button)
            self.click(button)
            if not self.refused():
                return True
        raise AppShowed("the link decision was refused twice: " + self.text()[:300])

    def read_columns(self):
        self.data_page()
        cards = self.page.evaluate(READ_COLUMNS)
        for card in cards:
            card["confirmed"] = card["status"].strip().startswith(LABEL["confirmed"])
            card["number"] = any(kind in card["reason"].split(".")[0] for kind in LABEL["number_kinds"])
            card["not_used"] = card["status"].strip().startswith(LABEL["not_used"])
        return cards

    def set_column(self, subject, choice, date=None):
        """One card: pick the choice (and the date column), then Save. Nothing is typed."""
        for _attempt in range(2):
            self.data_page()
            form = self.page.locator(SEL["column_form"]).filter(
                has=self.page.locator("input[name=subject][value=%s]" % quoted(subject)))
            self.reveal(form)
            for name, value in (("choice", choice), ("time_column", date)):
                box = form.locator("select[name=%s]" % name)
                if value is not None and box.input_value() != value:
                    self.counts["clicks"] += 1
                    box.select_option(value)
                    if self.journal is not None:
                        self.journal.append("%s: select %s = %s" % (subject, name, value))
            self.click(form.locator("button[type=submit]"))
            if not self.refused():
                return
        raise AppShowed("the column choice was refused twice: " + self.text()[:300])

    def use_recommended(self):
        """The one button for all clear figures and links. Returns how many the page says it saved, None: no button."""
        for _attempt in range(2):
            self.data_page()
            if not self.locate("recommended").count():
                return None
            self.click("recommended")
            if not self.refused():
                found = re.search(r"[?&]all=(\d+)", self.page.url)
                return int(found.group(1)) if found else 0
        raise AppShowed("the recommended choices were refused twice: " + self.text()[:300])

    # ---- the AI model
    def model_page(self):
        """What the AI model page shows now."""
        response = self.open("/admin/model")
        if response is None or response.status != 200 or not self.locate("model_switch").count():
            return {"switch": None, "page": self.text()}
        panel = self.locate("model_panel").inner_text()
        lines = [line.strip() for line in panel.splitlines() if line.strip()]
        state = next((s for s in LABEL["model_states"] if lines and lines[0].endswith(s)), "")
        choose = self.locate("model_file")
        return {"switch": self.locate("model_switch").input_value(), "state": state,
                "selected": lines[1] if len(lines) > 1 else "",
                "files": self.locate("model_panel").locator("ul li").all_inner_texts(),
                "offered_files": choose.locator("option").all_text_contents() if choose.count() else [],
                "reason": " ".join(self.locate("model_panel").locator(".error-card").all_inner_texts()),
                "page": self.text()}

    def set_model(self, wanted):
        """Set the switch for AI answering, save, and read the page again."""
        self.nav("nav_model")
        switch = self.locate("model_switch")
        if not switch.count():
            return self.model_page()
        if switch.input_value() != wanted:
            self.counts["clicks"] += 1
            switch.select_option(wanted)
        self.click("model_save")
        return self.model_page()

    def test_model(self, limit=300):
        """"Test and use this AI" on the file the page offers; wait for the end of the test."""
        # the page answers only when the test has ended, which can take minutes for a large model
        self.counts["clicks"] += 1
        button = self.locate("model_test").first
        if self.journal is not None:
            self.journal.append("/admin/model: " + button.inner_text().strip()[:80])
        with self.page.expect_navigation(timeout=limit * 1000):
            button.click(timeout=limit * 1000)
        end = time.monotonic() + limit
        seen = self.model_page()
        while seen.get("state") == "Starting" and time.monotonic() < end:
            self.page.wait_for_timeout(3000)
            seen = self.model_page()
        return seen

    # ---- "This is what I understood"
    def understood_page(self):
        """Go there by the link the app offers; after a refusal the page is read again."""
        self.nav("nav_understood")
        if self.refused():
            self.open("/admin/understood")

    def read_doubts(self):
        self.page.wait_for_load_state("load")
        return self.page.evaluate(READ_DOUBTS)

    def doubt_card(self, key):
        return self.page.locator(SEL["doubt"] % quoted(key))

    def answer_doubt(self, key, choice):
        """Yes (yes) or No (no) on one question. False: the page offers no such button."""
        button = self.doubt_card(key).locator("form:has(input[name=choice][value='%s']) button" % choice)
        if not button.count():
            return False
        self.reveal(button)
        self.click(button)
        return True

    def answer_group(self, key, places, wanted):
        """One question for several columns. Yes to all wanted: tick only those, or "None of these" when none is."""
        card = self.doubt_card(key)
        if not wanted:
            button = card.locator("button[name=choice][value=none]")
        else:
            for place in places:
                if place not in wanted:
                    self.tick(card.locator("input[type=checkbox][name='t_%s']" % place), False)
            button = card.locator("button[name=choice][value=yes]")
        self.reveal(button)
        self.click(button)

    def learning(self):
        """What the page says about learning everyday words; "" when it says nothing."""
        box = self.locate("learning")
        return " ".join(box.first.inner_text().split()) if box.count() else ""

    def learning_state(self):
        """The page's words about learning, how many tables it says are learned, and whether it offers "Learn now"."""
        said = self.learning()
        found = re.search(LABEL["learned_tables"], said or self.text())
        button = self.locate("learning").locator("form[action$='/learn'] button, button").count() > 0
        return {"said": said or (found.group(0) if found else ""), "button": button,
                "done": int(found.group(1)) if found else None, "total": int(found.group(2)) if found else None}

    def learn_now(self, limit=3600):
        """Press "Learn now" and wait until the page stops saying that it learns or waits."""
        button = self.locate("learning").locator("form[action$='/learn'] button, button").first
        self.click(button)
        began, seen, quiet = time.monotonic(), [], 0
        while time.monotonic() - began < limit and quiet < 2:
            self.page.wait_for_timeout(10000)
            self.open("/admin/understood")
            said = self.learning()
            seen = seen if seen and seen[-1] == said else seen + [said]
            running = self.locate("learning").locator("form[action$='/pause']").count() > 0
            quiet = 0 if running else quiet + 1
        return {"seconds": round(time.monotonic() - began, 1), "timed_out": quiet < 2, "said": seen[-12:]}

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
            self.tick(box, grant)
            decisions.append({"table": path, "granted": grant})
        if not any(d["granted"] for d in decisions):
            raise StepFailed("no table rights offered")
        save = form.locator("button[type=submit]")
        self.reveal(save)
        self.click(save)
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
        if not box.is_enabled() or self.locate("article").count() or self.locate("conversation").input_value():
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

    def wait_wording(self):
        """A text of the AI that follows an answer: wait until it has come or gone."""
        waiting = self.locate("article").last.locator(SEL["wording_waiting"])
        end = time.monotonic() + 120
        while waiting.count() and time.monotonic() < end:
            self.page.wait_for_timeout(500)

    def read_answer(self):
        self.wait_wording()
        article = self.locate("article").last
        card = article.locator(".turn-answer")
        facts = {}
        for pair in article.locator(SEL["sources"] + " > div").all():
            facts[pair.locator("dt").text_content().strip()] = pair.locator("dd").text_content().strip()
        values = article.locator(".answer-text, .answer-table")

        def texts(selector):
            return [t.strip() for t in article.locator(selector).all_text_contents()]

        buttons = article.locator(SEL["choice"])
        choices = buttons.all_inner_texts()
        message_ids = texts(".message-id code")
        reading = bool(choices) and any(i.startswith(LABEL["reading_id"]) for i in message_ids)
        mark = None
        if reading:
            mark = buttons.first.evaluate(READ_MARK)
            found = re.search(FIRST_MARK, choices[0], re.I)
            mark = mark or (found.group(0) if found else None)
        answered = [t for t in texts("details p") if t.startswith(LABEL["answered"])]

        return {"reading": reading, "first_mark": mark, "kind": (card.get_attribute("class") or "").split()[-1],
                "shown": values.first.inner_text() if values.count() else card.inner_text(),
                "card_text": card.text_content(), "visible_text": card.inner_text(), "source_facts": facts,
                "details": article.locator(SEL["details"]).all_text_contents(),
                "choices": choices,
                "title": texts(".card-title"), "figure_name": texts(".number-label"),
                "figure": texts(".number-value"),
                "table": [row.locator("th, td").all_text_contents()
                          for row in article.locator(".answer-table tr").all()],
                "notes": texts(".answer-notes li"), "notices": texts("p.notice"),
                "worded": texts(".ai-result-wording"), "ai_steps": texts(".ai-steps"),
                "message_id": message_ids, "model_mark": answered[-1] if answered else None}

    # ---- what the admin has confirmed, read without changing anything
    def confirmed(self, role):
        self.open("/admin/sources")
        tables = {name: box.is_checked() for name, box in self._boxes()}
        sources_page = self.text()
        self.open("/admin/data")
        data = self.proposals()
        links = (self.read_links() or {}).get("links", [])
        columns = self.read_columns()
        self.open("/admin/understood")  # what the app says it read: looked at, nothing is pressed
        understood = self.page.locator("body").evaluate("b => b.textContent")
        self.open("/admin/users")
        form = self.locate("rights_form").filter(has=self.page.locator("input[name=role][value='%s']" % role))
        rights = {box.get_attribute("name")[len("r:"):]: box.is_checked()
                  for box in form.locator("input[type=checkbox]").all()}
        users_page = self.text()
        self.update_page()
        daily = self.locate("daily_time").input_value()
        return {"tables": tables, "sources_page": sources_page, "data": data, "rights": rights,
                "users_page": users_page, "understood_page": understood,
                "links": {"%s.%s > %s.%s%s" % (k["child"], k["child_column"], k["parent"], k["parent_column"],
                          "" if k["child_column"] and k["parent_column"] else " " + k["reference"][:12]):
                          k["state"] for k in links},
                "figures": {c["subject"]: c["selected"] if c["confirmed"] else "not confirmed" for c in columns},
                "dates": {c["subject"]: c["date"] for c in columns if c["confirmed"] and c["date_options"]},
                "names": {c["subject"]: c["name"] for c in columns if c["confirmed"]},
                "daily_time": daily}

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
