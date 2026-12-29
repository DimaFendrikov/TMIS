"""Сценарії з таблиць 1 і 3 ЛР3. Запуск: python -m pytest"""
import io
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import app as web
import llm
import pages
from dialog import Dialog, is_working_time
from journal import Journal


@pytest.fixture(autouse=True)
def no_gemini(monkeypatch):
    """Тести не залежать від ключа та мережі: Gemini вимкнено, доки тест сам його не підмінить."""
    monkeypatch.setattr(llm, "KEY", "")


def fake_gemini(monkeypatch, answer=None, error=None, page="Свіжий текст сторінки: проживання 900 грн."):
    """Підміняє мережу: сайт «віддає» текст page, Gemini «відповідає» текстом answer або помилкою error."""
    sent = []
    monkeypatch.setattr(pages, "fetch", lambda url: page)

    def urlopen(request, timeout=None):
        sent.append(json.loads(request.data))
        if error:
            raise error
        steps = [{"type": "thought", "signature": "x"},
                 {"type": "model_output", "content": [{"type": "text", "text": answer}]}]
        return io.BytesIO(json.dumps({"status": "completed", "steps": steps}).encode())

    monkeypatch.setattr(llm, "KEY", "test-key")
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return sent


@pytest.fixture
def bot():
    dialog = Dialog("test", Journal(":memory:"), clock=lambda: datetime(2026, 12, 28, 20, 0))
    dialog.start()
    return dialog


def talk(bot, *messages):
    for message in messages:
        reply = bot.handle(message)
    return reply


def path(bot):
    """Послідовність станів з журналу."""
    rows = bot.journal.db.execute("SELECT state FROM events WHERE event IN ('start','state','end') ORDER BY id")
    return " ".join(r[0] for r in rows)


def text(reply):
    return " ".join(r["text"] for r in reply["replies"])


# T01-T07: сценарії трьох персон з таблиці 3 ЛР3
def test_t01_documents_by_buttons(bot):
    reply = talk(bot, "Вступник", "Документи", "Бакалаврат")
    assert "НМТ" in text(reply) and reply["replies"][0]["links"]
    talk(bot, "Так")
    assert path(bot) == "S0 S1 S2 S3 S7 S8 S14 К1"


def test_t02_back_returns_to_level(bot):
    reply = talk(bot, "Вступник", "Документи", "Магістратура", "Назад")
    assert reply["state"] == "S3"
    talk(bot, "Бакалаврат", "Так")
    assert path(bot) == "S0 S1 S2 S3 S7 S8 S3 S7 S8 S14 К1"


def test_t03_schedule_with_wrong_group(bot):
    reply = talk(bot, "розклад кн426")
    assert reply["state"] == "S5"
    assert "КН-Н426" in text(talk(bot, "кн426"))
    assert "Група КН-Н426" in text(talk(bot, "кн-н426"))
    talk(bot, "Так")
    assert path(bot) == "S0 S1 S9 S5 S7 S8 S14 К1"


def test_t04_complex_question_from_knowledge(bot):
    reply = talk(bot, "Чи можна вступити в магістратуру з іншої спеціальності та скільки коштує заочне навчання?")
    assert "ЄФВВ" in text(reply) and "Вартість" in text(reply)
    assert len(reply["replies"][0]["links"]) == 2
    talk(bot, "Так")
    assert path(bot) == "S0 S1 S9 S7 S8 S14 К1"


def test_t05_no_source_gives_contacts(bot):
    reply = talk(bot, "чи є в університеті басейн")
    assert "не вигадуватиму" in text(reply) and reply["state"] == "S12"
    assert "707-66-34" in text(talk(bot, "Ні, дайте контакти"))
    assert path(bot) == "S0 S1 S9 S12 К3"


def test_t06_unrecognized_text(bot):
    talk(bot, "фывапролдж", "asdfgh")
    reply = talk(bot, "ыавпыв ывап")
    assert reply["state"] == "S11" and reply["buttons"] == ["Меню", "Консультант"]
    assert path(bot) == "S0 S1 S9 S10 S9 S10 S9 S11"


def test_t07_request_to_consultant(bot):
    talk(bot, "Студент", "Поновлення / переведення", "Потрібна консультація", "Так, передати", "Максим")
    assert "помилкою" in text(talk(bot, "maksym@"))
    reply = talk(bot, "maksym@example.com", "Повертаюся з академвідпустки, що подати?")
    assert reply["state"] == "К2" and "неробочий" in text(reply)
    assert path(bot) == "S0 S1 S4 S6 S12 S13 К2"
    assert bot.journal.db.execute("SELECT name, email FROM requests").fetchall() == [("Максим", "maksym@example.com")]


# T08-T16: інші переходи дерева рішень
def test_t08_level_from_text_is_kept(bot):
    reply = talk(bot, "коли подавати заяви на магістратуру")
    assert "22 серпня" in text(reply) and reply["state"] == "S8"


def test_t09_two_level_errors_give_help(bot):
    reply = talk(bot, "Вступник", "Вартість навчання", "фівапр", "не знаю")
    assert reply["state"] == "S11"


def test_t10_ambiguous_intent_is_clarified(bot):
    reply = talk(bot, "коли починаються пари")
    assert reply["state"] == "S10" and "Розклад" in reply["buttons"]
    assert talk(bot, "Розклад")["state"] == "S5"


def test_t11_complaint_goes_to_consultant(bot):
    reply = talk(bot, "хочу поскаржитися на викладача")
    assert reply["state"] == "S12" and "працівник" in text(reply)


def test_t12_offtopic(bot):
    reply = talk(bot, "розкажи анекдот")
    assert reply["state"] == "S1" and "лише на запитання" in text(reply)


def test_t13_not_helpful_answer(bot):
    assert talk(bot, "яка стипендія", "Ні")["state"] == "S12"


def test_t14_menu_cancels_request(bot):
    assert talk(bot, "Консультант", "Так, передати", "Меню")["state"] == "S1"
    assert bot.journal.db.execute("SELECT count(*) FROM requests").fetchone() == (0,)


def test_t15_finish(bot):
    assert talk(bot, "Завершити")["state"] == "К4"


def test_t16_back_to_main_menu(bot):
    assert talk(bot, "Вступник", "Строки вступу", "Назад")["state"] == "S2"
    assert talk(bot, "Назад")["state"] == "S1"


def test_t17_other_option_does_not_loop(bot):
    talk(bot, "коли починаються пари", "Інше")
    assert talk(bot, "Інше")["state"] == "S11"


# Gemini: відповідь за фрагментами, відмова та запасний варіант
def test_gemini_answers_from_fragments(bot, monkeypatch):
    sent = fake_gemini(monkeypatch, "Так, в університеті є 15 гуртожитків.")
    reply = talk(bot, "чи є гуртожиток")
    assert text(reply).startswith("Так, в університеті є 15 гуртожитків.") and reply["replies"][0]["links"]
    assert "6325" in sent[0]["input"] and "чи є гуртожиток" in sent[0]["input"]
    assert "проживання 900 грн" in sent[0]["input"]  # живий текст сторінки потрапив до запиту


def test_gemini_works_when_site_is_down(bot, monkeypatch):
    sent = fake_gemini(monkeypatch, "Є 15 гуртожитків.", page="")
    assert "Є 15 гуртожитків." in text(talk(bot, "чи є гуртожиток"))
    assert "не вдалося відкрити" in sent[0]["input"] and "6325" in sent[0]["input"]


def test_page_text_and_site_failure(monkeypatch):
    html = "<nav>Меню сайту</nav><h1>Ціни</h1><script>x()</script><table><tr><td>Денна</td><td>100</td></tr></table>"
    assert pages.to_text(html) == "Ціни\nДенна | 100 |"

    def broken(request, timeout=None):
        raise urllib.error.URLError("сайт не відповідає")

    monkeypatch.setattr(urllib.request, "urlopen", broken)
    assert pages.fetch("https://example.com/") == ""


def test_gemini_no_answer_goes_to_consultant(bot, monkeypatch):
    fake_gemini(monkeypatch, "NO_ANSWER")
    reply = talk(bot, "чи є гуртожиток")
    assert "не вигадуватиму" in text(reply) and reply["state"] == "S12"


def test_gemini_error_falls_back_to_fragments(bot, monkeypatch):
    fake_gemini(monkeypatch, error=urllib.error.URLError("немає мережі"))
    assert "15 гуртожитків" in text(talk(bot, "чи є гуртожиток"))


def test_working_time():
    assert is_working_time(datetime(2026, 12, 28, 12, 0))
    assert not is_working_time(datetime(2026, 12, 27, 12, 0))


def test_messages_are_not_stored(bot):
    talk(bot, "Консультант", "Так, передати", "Максим", "maksym@example.com", "Прошу пояснити умови")
    events = str(bot.journal.db.execute("SELECT * FROM events").fetchall())
    assert "Максим" not in events and "example.com" not in events


def test_web_api_starts_new_session_after_end(monkeypatch):
    monkeypatch.setattr(web, "journal", Journal(":memory:"))
    client = web.app.test_client()
    first = client.post("/chat", json={"text": ""}).get_json()
    assert first["state"] == "S1"
    end = client.post("/chat", json={"session": first["session"], "text": "Завершити"}).get_json()
    again = client.post("/chat", json={"session": end["session"], "text": "Меню"}).get_json()
    assert again["session"] != first["session"] and again["state"] == "S1"
