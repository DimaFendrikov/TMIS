"""Правила діалогу: стани S0-S14 і кінцеві стани К1-К4 з дерева рішень (ЛР3)."""
import re
from datetime import datetime

import llm
import nlu

SURE, MAYBE = 0.75, 0.45  # пороги впевненості з ЛР3
MAX_ERRORS = 2            # після двох невдалих спроб - допомога S11

APPLICANT = {"Документи": "documents", "Освітні програми": "programs",
             "Строки вступу": "deadlines", "Вартість навчання": "cost"}
STUDENT = {"Розклад": "schedule", "Навчальні сервіси": "services", "Поновлення / переведення": "renewal"}
TOPICS = APPLICANT | STUDENT
LABELS = {topic: label for label, topic in TOPICS.items()}

MENU = ["Вступник", "Студент", "Поставити запитання", "Консультант"]
LEVELS = ["Бакалаврат", "Магістратура"]
CONTACTS = ("Приймальна комісія: +38 (057) 707-66-34, вул. Кирпичова, 2, Харків. "
            "Довідкова університету: +38 (057) 707-66-00.")
CONTACTS_LINK = {"title": "Контакти приймальних комісій інститутів", "url": "https://vstup.kpi.kharkov.ua/contacts/"}


def is_working_time(now):
    """Графік приймальної комісії: будні, 10:00-16:00."""
    return now.weekday() < 5 and 10 <= now.hour < 16


class Dialog:
    def __init__(self, session_id, journal, clock=datetime.now):
        self.id, self.journal, self.clock = session_id, journal, clock
        self.state, self.history, self.buttons, self.replies = "S0", [], [], []
        self.topic = self.level = self.outcome = None
        self.errors = self.unclear = 0
        self.request = {}
        self.log("start", "S0")

    # --- службові функції ---
    def log(self, event, state="", detail=""):
        self.journal.event(self.id, event, state or self.state, detail)

    def say(self, text, buttons=(), links=()):
        self.replies.append({"text": text, "links": list(links)})
        self.buttons = list(buttons)

    def go(self, state, detail=""):
        """Перехід між станами; стани-меню запам'ятовуються для команди «Назад»."""
        if state != self.state:
            if self.state in ("S1", "S2", "S3", "S4", "S5", "S6"):
                self.history.append(self.state)
            self.errors = 0
        self.state = state
        self.log("state", state, detail)

    def finish(self, outcome, text, links=()):
        self.outcome = outcome
        self.say(text, ["Меню"], links)
        self.log("end", outcome)

    def failed(self, hint, buttons=()):
        """Некоректне введення: підказка, а після другої помилки - допомога."""
        self.errors += 1
        self.log("error")
        if self.errors >= MAX_ERRORS:
            self.show_help()
        else:
            self.say(hint, buttons)

    # --- точка входу ---
    def start(self):
        self.say("Вітаю! Я «ХПІ Асистент». Допоможу з питаннями вступу та навчання в НТУ «ХПІ». "
                 "Оберіть розділ або напишіть запитання своїми словами.")
        self.show_menu()
        return self.flush()

    def handle(self, text):
        text = text.strip()[:500]
        pressed = next((b for b in self.buttons if b.lower() == text.lower()), None)
        self.log("message", detail="button" if pressed else "text")
        command = {"меню": self.show_menu, "назад": self.go_back, "консультант": self.offer_consultant,
                   "завершити": self.goodbye}.get(text.lower())
        if command:
            command()
        else:
            getattr(self, "on_" + self.state)(pressed or text)
        return self.flush()

    def flush(self):
        replies, self.replies = self.replies, []
        return {"session": self.id, "state": self.outcome or self.state, "replies": replies, "buttons": self.buttons}

    # --- S1, глобальні команди ---
    def show_menu(self):
        self.go("S1")
        self.history, self.topic, self.level, self.unclear = [], None, None, 0
        self.say("Головне меню. Хто ви або що вас цікавить?", MENU)

    def go_back(self):
        previous = self.history.pop() if self.history else "S1"
        self.state = "S0"  # щоб перехід назад не потрапив до історії
        {"S1": self.show_menu, "S2": self.show_applicant, "S3": self.ask_level, "S4": self.show_student,
         "S5": self.ask_group, "S6": self.show_renewal}[previous]()

    def goodbye(self):
        self.go("S14")
        self.finish("К4", "Діалог завершено. Дякую за звернення!")

    def on_S1(self, text):
        if text == "Вступник":
            self.show_applicant()
        elif text == "Студент":
            self.show_student()
        elif text == "Поставити запитання":
            self.say("Напишіть запитання своїми словами, наприклад: «коли подавати заяви на магістратуру».", ["Меню"])
        else:
            self.recognize(text)

    # --- S2, S3: вступник ---
    def show_applicant(self):
        self.go("S2")
        self.say("Оберіть тему для вступника:", [*APPLICANT, "Назад"])

    def on_S2(self, text):
        self.open_topic(TOPICS[text]) if text in APPLICANT else self.recognize(text)

    def ask_level(self):
        self.go("S3")
        self.say(f"{LABELS[self.topic]}: який рівень освіти вас цікавить?", [*LEVELS, "Назад"])

    def on_S3(self, text):
        self.level = nlu.find_level(text)
        if self.level:
            self.answer_topic()
        else:
            self.failed("Не розпізнав рівень освіти. Натисніть кнопку або напишіть «бакалаврат» чи «магістратура».",
                        [*LEVELS, "Назад"])

    # --- S4, S5, S6: студент ---
    def show_student(self):
        self.go("S4")
        self.say("Оберіть тему для студента:", [*STUDENT, "Назад"])

    def on_S4(self, text):
        self.open_topic(TOPICS[text]) if text in STUDENT else self.recognize(text)

    def ask_group(self):
        self.go("S5")
        self.say("Введіть шифр академічної групи, наприклад: КН-Н426.", ["Назад"])

    def on_S5(self, text):
        group = nlu.find_group(text)
        if group:
            self.answer_topic(f"Група {group}. ")
        else:
            self.failed("Не розпізнав шифр групи. Введіть його з дефісом, як у прикладі: КН-Н426.", ["Назад", "Меню"])

    def show_renewal(self):
        self.go("S6")
        self.topic = "renewal"
        doc = self.topic_doc("renewal")
        self.say(doc["text"], ["Достатньо", "Потрібна консультація"], [{"title": doc["source"], "url": doc["url"]}])

    def on_S6(self, text):
        if text == "Достатньо":
            self.ask_rating()
        elif text == "Потрібна консультація":
            self.offer_consultant()
        else:
            self.recognize(text)

    # --- S7, S8: відповідь та оцінка ---
    def open_topic(self, topic):
        """Перехід до готового сценарію зі збереженими даними."""
        self.topic, self.unclear = topic, 0
        if topic == "schedule":
            self.ask_group()
        elif topic == "renewal":
            self.show_renewal()
        elif topic in APPLICANT.values() and not self.level:
            self.ask_level()
        else:
            self.answer_topic()

    def answer_topic(self, prefix=""):
        doc = self.topic_doc(self.topic)
        self.go("S7", self.topic)
        self.say(f'{prefix}{doc["title"]}. {doc["text"]}', links=[{"title": doc["source"], "url": doc["url"]}])
        self.ask_rating()

    def ask_rating(self):
        self.go("S8")
        self.say("Чи допомогла відповідь?", ["Так", "Ні", "Інше питання", "Назад"])

    def on_S8(self, text):
        if text == "Так" or text.lower().strip(" .!") in ("так", "да", "дякую"):
            self.go("S14")
            self.finish("К1", "Радий, що допоміг! Якщо з'являться інші запитання, просто напишіть.")
        elif text == "Ні" or text.lower().strip(" .!") in ("ні", "нет"):
            self.offer_consultant()
        elif text == "Інше питання":
            self.show_menu()
        else:
            self.recognize(text)

    # --- S9, S10, S11: вільний текст ---
    def recognize(self, text):
        self.go("S9")
        self.level = nlu.find_level(text)
        guesses = nlu.classify(text)
        intent, confidence = guesses[0]
        self.log("nlu", detail=f"{intent}:{confidence:.2f}")
        if intent == "complaint" and confidence >= MAYBE:
            self.say("Скарги та особисті ситуації розглядає лише працівник, автоматично я на них не відповідаю.")
            self.offer_consultant()
        elif intent == "greeting" and confidence >= SURE:
            self.show_menu()
        elif intent == "offtopic" and confidence >= MAYBE:
            self.say("Відповідаю лише на запитання про вступ і навчання в НТУ «ХПІ».")
            self.show_menu()
        elif intent in LABELS and confidence >= SURE and not self.is_complex(text):
            if intent == "schedule" and nlu.find_group(text):
                self.topic = "schedule"
                self.answer_topic(f"Група {nlu.find_group(text)}. ")
            else:
                self.open_topic(intent)
        elif intent in LABELS and confidence >= MAYBE and not self.is_complex(text):
            self.clarify([LABELS[i] for i, _ in guesses if i in LABELS][:3])
        else:
            self.answer_from_knowledge(text)

    @staticmethod
    def parts(text):
        """«Чи можна ... та скільки коштує ...» -> два запитання."""
        parts = [p for p in re.split(r"\s(?:та|і|й|а також)\s|[?;]", text) if len(p.split()) >= 3]
        return parts or [text]

    def is_complex(self, text):
        """Запит із кількох тем не має готового сценарію."""
        return len({nlu.classify(p)[0][0] for p in self.parts(text)}) > 1

    def find_fragment(self, part):
        """Для готової теми - її фрагмент, для решти запитань - пошук за текстом."""
        intent, confidence = nlu.classify(part)[0]
        if intent in LABELS and confidence >= SURE:
            return self.topic_doc(intent), confidence
        return nlu.search(part, self.level)

    def topic_doc(self, topic):
        docs = [d for d in nlu.KNOWLEDGE if d["topic"] == topic]
        return next((d for d in docs if d["level"] == self.level), docs[0])

    def answer_from_knowledge(self, text):
        best = [self.find_fragment(part) for part in self.parts(text)]
        fragments = [doc for doc, score in best if score >= nlu.FOUND]
        result = llm.generate(text,list({d["id"]: d for d in fragments}.values()))
        if result["found"]:
            self.unclear = 0
            self.go("S7", "knowledge")
            self.say(result["answer"], links=result["sources"])
            self.ask_rating()
        elif max(score for _, score in best) >= nlu.UNKNOWN:
            self.say("У перевірених джерелах немає відповіді на це запитання, тому не вигадуватиму її.")
            self.offer_consultant()
        else:
            self.clarify(["Документи", "Вартість навчання", "Розклад"])

    def clarify(self, options):
        self.log("error")
        if self.unclear >= MAX_ERRORS:
            return self.show_help()
        self.unclear += 1
        self.go("S10")
        self.say("Уточніть, будь ласка, що саме вас цікавить, або напишіть запит інакше.", [*options, "Інше"])

    def on_S10(self, text):
        if text in TOPICS:
            self.open_topic(TOPICS[text])
        elif text == "Інше":
            if self.unclear >= MAX_ERRORS:
                self.show_help()
            else:
                self.unclear += 1
                self.say("Спробуйте написати запит іншими словами.", ["Меню"])
        else:
            self.recognize(text)

    def show_help(self):
        self.go("S11")
        self.say("Допоможу сформулювати запит. Приклади: «документи на бакалаврат», «розклад КН-Н426», "
                 "«скільки коштує магістратура». Або оберіть дію:", ["Меню", "Консультант"])

    on_S9 = on_S11 = recognize

    # --- S12, S13: консультант ---
    def offer_consultant(self):
        self.go("S12")
        self.say("Можу передати звернення консультанту. Для цього потрібні ім'я, e-mail і суть питання. "
                 "Ви погоджуєтеся на передачу цих даних?", ["Так, передати", "Ні, дайте контакти"])

    def on_S12(self, text):
        if text.lower().startswith("так"):
            self.go("S13")
            self.request = {}
            self.say("Як до вас звертатися?", ["Меню"])
        elif text.lower().startswith("ні"):
            self.finish("К3", CONTACTS, [CONTACTS_LINK])
        else:
            self.failed("Оберіть «Так, передати» або «Ні, дайте контакти».", ["Так, передати", "Ні, дайте контакти"])

    def on_S13(self, text):
        if "name" not in self.request:
            if len(re.findall(r"[^\W\d_]", text)) < 2:
                return self.failed("Вкажіть ім'я літерами.", ["Меню"])
            self.request["name"], self.errors = text, 0
            self.say("Вкажіть e-mail для відповіді.", ["Меню"])
        elif "email" not in self.request:
            if not re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", text):
                return self.failed("E-mail введено з помилкою. Приклад: name@example.com.", ["Меню"])
            self.request["email"], self.errors = text, 0
            self.say("Коротко опишіть суть питання. Не вказуйте паролі та номери документів.", ["Меню"])
        else:
            if len(text) < 10:
                return self.failed("Опишіть питання трохи докладніше (від 10 символів).", ["Меню"])
            number = self.journal.request(self.id, issue=text, **self.request)
            when = ("Зараз робочий час, консультант побачить його одразу."
                    if is_working_time(self.clock()) else
                    "Зараз неробочий час, консультант відповість у найближчий робочий день з 10:00 до 16:00.")
            self.finish("К2", f"Звернення №{number} збережено. {when} "
                              "(Прототип: звернення записано в журнал, реальному працівнику воно не надсилається.)")
