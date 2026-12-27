"""Prove the "Do you mean" handling against a small invented page with the same selectors. NOT the real app.

standin_choices.py  (needs playwright with Chromium; Windows only, as the driver is)
"""
import html
import http.server
import os
import sys
import threading
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "runner"))
from playwright.sync_api import sync_playwright  # noqa: E402

import driver  # noqa: E402
import screens  # noqa: E402

asked = {}  # question -> how often it was asked
clicked = []


def article(question, kind, text, choices=()):
    buttons = "".join('<form method="post" action="/ask"><button type="submit" name="question" value="{0}">{0}'
                      '</button></form>'.format(html.escape(c)) for c in choices)
    return ('<article><p>{}</p><div class="turn-answer card {}"><p class="answer-text">{}</p>'
            '<div class="choices">{}</div></div></article>').format(html.escape(question), kind, text, buttons)


def reply(question):
    asked[question] = asked.get(question, 0) + 1
    if question == "stable":
        return article(question, "ask-back", "Which one?", ["reading one", "reading two"])
    if question == "moving":
        return article(question, "ask-back", "Which one?",
                       ["first", "second"] if asked[question] == 1 else ["first", "other"])
    if question == "many":
        return article(question, "ask-back", "Which one?", ["c%d" % n for n in range(8)])
    return article(question, "result", "value of " + html.escape(question))


class Page(http.server.BaseHTTPRequestHandler):
    transcript = ""

    def log_message(self, *args):
        pass

    def send(self, body):
        data = ('<html><body><div id="answer">%s</div><p id="working" hidden>w</p><p id="send-failed" hidden>f</p>'
                '<form class="ask-form" method="post" action="/ask"><input id="conversation-id" type="hidden"><textarea id="question" name="question">'
                '</textarea><button type="submit">Ask</button></form></body></html>' % body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Page.transcript = ""  # a fresh conversation
        self.send("")

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        question = urllib.parse.parse_qs(self.rfile.read(length).decode())["question"][0]
        if Page.transcript:
            clicked.append(question)
        Page.transcript += reply(question)
        self.send(Page.transcript)


class FakeApp:
    def alive(self):
        return True


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    driver.URL = "http://127.0.0.1:%d" % server.server_address[1]
    results = {"user_counts": {"clicks": 0, "typed": 0}}
    one = driver.Driver({}, [], FakeApp(), results, lambda: None, lambda *a: None, False, [])
    with sync_playwright() as playwright:
        one.browser = playwright.chromium.launch()
        one.page = one.context()
        one.ui = screens.Screens(one.page, driver.URL, results["user_counts"])
        stable, moving, many, plain = [one.ask(n, {"id": q, "q": q})
                                       for n, q in enumerate(("stable", "moving", "many", "plain"), 1)]
        one.browser.close()
    checks = {
        "question back recorded with all choices": stable["choices_offered"] == ["reading one", "reading two"],
        "one path per choice, each answered": [p["answer"]["shown"] for p in stable["paths"]]
        == ["value of reading one", "value of reading two"],
        "each path has its own seconds": all(p["seconds"] > 0 for p in stable["paths"]),
        "nothing marked as preferred": "choice_clicked" not in stable,
        "changed choices make the path unclear": [p["outcome"] for p in moving["paths"]] == ["unclear", "unclear"]
        and all("answer" not in p and "repeat" in p for p in moving["paths"]),
        "at most six choices followed": len(many["paths"]) == 6 and many["choices_not_followed"] == ["c6", "c7"],
        "plain answer has no path": plain["paths"] == [] and plain["outcome"] == "app_result",
        "exactly the eight expected clicks": clicked == ["reading one", "reading two"] + ["c%d" % n for n in range(6)],
    }
    for name, ok in checks.items():
        print("pass" if ok else "FAIL", name)
    sys.exit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
