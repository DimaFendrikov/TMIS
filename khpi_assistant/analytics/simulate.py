"""Змодельовані сесії через той самий HTTP API, що й вебчат.

Спочатку запустіть бота з окремим журналом:  CHAT_DB=analytics/sessions.db python app.py
Потім:                                       python analytics/simulate.py
Користувач реагує на стан бота і натискає «Так», лише якщо у відповіді є потрібна йому інформація (need).
"""
import csv
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/chat"
MAX_STEPS = 15


def send(session, text):
    body = json.dumps({"session": session, "text": text}).encode()
    request = urllib.request.Request(URL, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def react(user, reply, seen, form):
    """Наступна дія користувача, коли заготовлені повідомлення закінчилися."""
    state, buttons = reply["state"], reply["buttons"]
    if state == "S8":
        return "Так" if user.get("need", "\0") in seen else "Ні"
    if state == "S3":
        return user.get("level", "Бакалаврат")
    if state == "S5":
        return user.get("group_code", "КН-Н426")
    if state == "S6":
        return "Достатньо" if user.get("need", "\0") in seen else "Потрібна консультація"
    if state == "S10":
        if user.get("topic") in buttons:
            return user["topic"]
        return "Інше" if "Інше" in buttons else user.get("rephrase", user["messages"][-1])
    if state == "S11":
        return "Консультант"
    if state == "S12":
        return "Так, передати" if user.get("consent", True) else "Ні, дайте контакти"
    if state == "S13":
        return next(form)
    return "Завершити"


rows = []
for number, user in enumerate(json.loads((HERE / "sessions.json").read_text(encoding="utf-8")), 1):
    reply, seen, steps = send(None, ""), "", 0
    planned, form = iter(user["messages"]), iter(["Тест", "test@example.com", "Тестове звернення для перевірки бота"])
    while not reply["state"].startswith("К") and steps < MAX_STEPS:
        reply = send(reply["session"], next(planned, None) or react(user, reply, seen, form))
        seen += " ".join(r["text"] + " ".join(link["url"] for link in r["links"]) for r in reply["replies"])
        steps += 1
    rows.append([f"S{number:02}", reply["session"], user["group"], user["goal"], user.get("expected", "К1")])
    print(*rows[-1], "->", reply["state"], steps)

with open(HERE / "plan.csv", "w", newline="", encoding="utf-8-sig") as file:
    csv.writer(file).writerows([["id", "session_id", "group", "goal", "expected"], *rows])
