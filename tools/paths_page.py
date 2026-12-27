"""Serve the app's own open-questions page with invented entries on 127.0.0.1: paths_page.py APP_FOLDER PORT

The page HTML, the grouping into questions and the two answer handlers are the app's own code. Only the reader of the
stored layer and the three save functions are replaced: they keep what would be saved. Posted fields are recorded.
Runs with the app's packages; used by prove_paths.py.
"""
import html
import http.server
import json
import sys
import urllib.parse
from types import SimpleNamespace

sys.path.insert(0, sys.argv[1])
from autorag.engine import answer_model as am  # noqa: E402
from autorag.engine import generated_measures as gm  # noqa: E402
from autorag.engine import knowledge_layer as kl  # noqa: E402
from autorag.ui import server as app_server  # noqa: E402
from autorag.ui import understood_pages as pages  # noqa: E402
from autorag.ui import understood_view as view  # noqa: E402

state = {}


class Config:
    def get_message(self, key, **values):
        raise KeyError(key)  # the app then takes the text from its own strings file


def say(key, **values):
    return app_server._text(Config(), key, **values)


def entry(ident, kind, table, column="", **more):
    base = dict(id=ident, kind=kind, table=table, column=column, name=column or table, role="", state=kl.DOUBTFUL,
                click=(), needs_yes=(), ready=(), basis="name", parts=(), evidence="invented reason", unlikely=False,
                to="", fingerprint="f", row="", row_from="", names=(), meaning="", meaning_from="", origin="code",
                depends_on=(), source=None, date="")
    base.update(more)
    return SimpleNamespace(**base)


def build():
    """The invented layer: one entry per answer path."""
    entries, proposals, states = {}, {}, {}

    def column(ident, **more):
        table, name = ident.split(".")
        entries[ident] = entry(ident, gm.COLUMN, table, name, **more)
        proposals[ident] = SimpleNamespace(allowed=(gm.SUM, gm.AVG, gm.USE, gm.HIDDEN), proposal=gm.USE, kind="column",
                                           subject=ident)

    for ident in ("shop_sale.net_amount", "shop_sale.extra_charge", "fee_row.fee_one", "fee_row.fee_two"):
        column(ident, click=(gm.OP_SUM,))
    product = "sale_line.*price*qty"
    entries[product] = entry(product, gm.PRODUCT, "sale_line", "price times qty", parts=(("price", ""), ("qty", "")),
                             click=(gm.OP_SUM,))
    proposals[product] = SimpleNamespace(allowed=(gm.SUM, gm.HIDDEN), proposal=gm.SUM, kind="column", subject=product)
    column("ship.sent_on", role=gm.R_DATE)
    column("stock_row.colour")
    for child, parent in (("visit.branch_code", "branch.code"), ("loan.member_code", "member.code")):
        ident = "link:%s>%s" % (child, parent)
        table, name = child.split(".")
        entries[ident] = entry(ident, gm.LINK, table, name, to=parent, evidence="the data does not prove it")
        states[ident] = SimpleNamespace(state="waiting", can_accept=True, subject=ident)
    names = ("shop_sale", "fee_row", "sale_line", "ship", "stock_row", "visit", "branch", "loan", "member", "memo")
    tables = []
    for name in names:
        one = entry(name, gm.TABLE, name, state=kl.DOUBTFUL if name == "memo" else kl.SURE, row="note"
                    if name == "memo" else name, evidence="the table declares no key")
        entries[name] = one
        tables.append(one)
    return {"documents": [], "when": str, "generation": 1, "entries": entries, "protected": {}, "proposals": proposals,
            "unique": set(names) - {"memo"}, "judged": {}, "growing": set(), "mixed": {"sale_line"}, "flags": set(),
            "ids": set(), "columns": {}, "new_columns": {}, "decisions": {}, "tables": tables, "waits": set(),
            "states": states, "links": 2, "figures": 0, "limit": 3, "readable": str, "one": str, "meanings": None,
            "new": [], "taken": [], "sure": 0, "waiting": 0, "learned": False}


def meanings():
    learn = state["learn"]
    if not learn:
        return None
    done, total = learn["done"], 3
    if done >= total:
        return {"state": "done", "done": done, "total": total,
                "text": say("LAYER-MEANINGS-PROGRESS", done=done, total=total)}
    key = "LAYER-LEARN-RUNNING" if learn["asked"] else "LAYER-LEARN-WAITING"
    return {"state": "running" if learn["asked"] else "waiting", "done": done, "total": total,
            "text": say(key, done=done, total=total, quiet=10)}


def current():
    data = state["data"]
    data["meanings"] = meanings()
    data["learned"] = bool(state["learn"] and state["learn"]["done"])
    data["doubts"] = pages._doubts(data)
    return data


def mark(subject, how=kl.CONFIRMED):
    state["data"]["entries"][subject].state = how


def keep_column(knowledge, data, subject, choice, admin):
    state["saved"].append(["column", subject, choice])
    mark(subject)
    return "saved"


def keep_link(knowledge, link, choice):
    state["saved"].append(["link", link.subject, choice])
    mark(link.subject, kl.CONFIRMED if choice == am.ACCEPT else kl.REJECTED)
    return "saved"


def keep_records(knowledge, records):
    for record in records:
        state["saved"].append(["row", record.subject, record.name])
        mark(record.subject)
    return "saved"


pages.collect = lambda knowledge, principal, learner=None: current()
pages._column, pages._link, pages._save = keep_column, keep_link, keep_records
view._View.cards = lambda self: ""  # the table cards are no part of the open questions


def reset(case, broken):
    data = build()
    if case == "folded":
        data["limit"] = 0  # every question under "more"
    state.update(data=data, saved=[], posts=[], broken=broken,
                 learn={"done": 0, "asked": False, "stuck": case == "stuck"} if case in ("learn", "stuck") else None)


def body(path):
    nav = '<nav><a href="/admin">Admin</a> <a href="/admin/data">Data</a> <a href="/admin/understood">Page</a></nav>'
    if path != "/admin/understood":
        return nav
    learn = state["learn"]
    if learn and learn["asked"] and not learn["stuck"]:
        learn["done"] = min(3, learn["done"] + 1)  # one table more at each look
    text = view.page(current(), say, "token")
    parts = text.split("<article")
    for number, part in enumerate(parts):  # a card whose buttons cannot be pressed: the driver fails on it
        if any('data-doubt="%s"' % html.escape(key) in part for key in state["broken"]):
            card, end, rest = part.partition("</article>")
            parts[number] = card.replace("<button ", "<button disabled ") + end + rest
    return nav + "<article".join(parts)


class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, text, kind="text/html", location=None):
        data = text.encode()
        self.send_response(status)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/_reset":
            asked = urllib.parse.parse_qs(query)
            reset(asked.get("case", [""])[0], asked.get("broken", []))
            return self.send(200, "ok")
        if path == "/_record":
            return self.send(200, json.dumps({"saved": state["saved"], "posts": state["posts"]}), "application/json")
        self.send(200, "<html><body>%s</body></html>" % body(path))

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"])).decode()
        fields = dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))
        action = self.path.rsplit("/", 1)[-1]
        if action == "answer":
            outcome = pages.answer(None, "admin", fields.get("key", ""), fields.get("choice", ""),
                                   fields.get("generation", ""))
        elif action == "sums":
            outcome = pages.answer_sums(None, "admin", fields)
        elif action == "learn" and state["learn"]:
            state["learn"]["asked"], outcome = True, "saved"
        else:
            outcome = "unknown action"
        state["posts"].append({"action": action, "fields": fields, "outcome": outcome})
        if outcome.startswith("saved"):
            return self.send(303, "", location="/admin/understood?saved=1")
        self.send(409, '<html><body><div class="error-card">%s</div></body></html>' % html.escape(outcome))


reset("", [])
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2])), Page).serve_forever()
