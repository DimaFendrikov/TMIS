"""Інтелектуальний компонент: розпізнавання намірів, сутностей і пошук у базі знань."""
import json
import re
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

DATA = Path(__file__).parent / "data"
INTENTS = json.loads((DATA / "intents.json").read_text(encoding="utf-8"))
KNOWLEDGE = json.loads((DATA / "knowledge.json").read_text(encoding="utf-8"))

FOUND = 0.25     # від цієї схожості фрагмент вважається відповіддю
UNKNOWN = 0.10   # нижче - текст узагалі не схожий на жодну тему


def _ngrams():
    """Текст -> частоти буквосполучень: стійко до відмінків і описок."""
    return TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)


# 1. Класифікатор намірів
_x = [phrase for phrases in INTENTS.values() for phrase in phrases]
_y = [name for name, phrases in INTENTS.items() for _ in phrases]
_classifier = make_pipeline(_ngrams(), LogisticRegression(alpha=1 / 60, max_iter=2000)).fit(_x, _y)

# 2. Пошук по базі знань
_search = _ngrams()
_docs = _search.fit_transform([f'{d["title"]}. {d["title"]}. {d["text"]}' for d in KNOWLEDGE])


def classify(text):
    """Повертає [(намір, упевненість), ...] від найімовірнішого."""
    probs = _classifier.predict_proba([text.lower()])[0]
    return sorted(zip(_classifier.classes_.tolist(), probs.tolist()), key=lambda p: -p[1])


def search(text, level=None):
    """Повертає найближчий фрагмент і схожість; level відкидає фрагменти для іншого рівня освіти."""
    scores = (_docs @ _search.transform([text]).T).toarray().ravel()
    allowed = [i for i, d in enumerate(KNOWLEDGE) if not (level and d["level"] and d["level"] != level)]
    best = max(allowed, key=lambda i: scores[i])
    return KNOWLEDGE[best], float(scores[best])


def find_level(text):
    text = text.lower()
    if re.search(r"маг[іи]ст", text):
        return "магістратура"
    if re.search(r"бакалавр|після школи|після 11", text):
        return "бакалаврат"
    return None


def find_group(text):
    """Шифр групи у форматі КН-Н426 або КН-422В (дефіс обов'язковий, як у дереві рішень ЛР3)."""
    match = re.search(r"\b([а-яіїєґ]{1,4}-[а-яіїєґ]?\d{3}[а-яіїєґ]?)\b", text.lower())
    return match.group(1).upper() if match else None
