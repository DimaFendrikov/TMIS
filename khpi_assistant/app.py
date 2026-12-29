"""Вебсервер чат-бота «ХПІ Асистент». Запуск: python app.py, адреса http://127.0.0.1:8000"""
import os
import uuid
from datetime import datetime, timedelta

from flask import Flask, jsonify, request

import llm
from dialog import Dialog
from journal import Journal

TIMEOUT = timedelta(minutes=15)

app = Flask(__name__)
journal = Journal(os.environ.get("CHAT_DB", "chat.db"))
sessions = {}  # ідентифікатор -> (діалог, час останнього повідомлення)


@app.get("/")
def page():
    return app.send_static_file("index.html")


@app.post("/chat")
def chat():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", "")).strip()
    dialog, last = sessions.pop(str(data.get("session")), (None, None))
    if dialog and not dialog.outcome and datetime.now() - last > TIMEOUT:
        dialog.goodbye()  # К4: неактивність 15 хвилин
    if dialog is None or dialog.outcome or not text:  # нова розмова
        dialog = Dialog(uuid.uuid4().hex[:8], journal)
        reply = dialog.start()
        if text:
            reply = dialog.handle(text)
    else:
        reply = dialog.handle(text)
    sessions[dialog.id] = (dialog, datetime.now())
    return jsonify(reply)


if __name__ == "__main__":
    print(llm.status())
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 8000)))
