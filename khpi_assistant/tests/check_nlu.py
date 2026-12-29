"""Якість розпізнавання на фразах, яких немає в навчальних даних: python tests/check_nlu.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import nlu

data = json.loads((Path(__file__).parent / "nlu_phrases.json").read_text(encoding="utf-8"))
ok = total = 0
for expected, phrases in data["intents"].items():
    for phrase in phrases:
        (top, conf), (second, conf2) = nlu.classify(phrase)[:2]
        total += 1
        ok += top == expected
        print("  " if top == expected else "!!", f"{expected:10}{top:10}{conf:.2f}  2:{second} {conf2:.2f}  {phrase}")
print(f"Наміри: {ok} з {total}\n")

ok = 0
for phrase, doc in data["search"].items():
    found, score = nlu.search(phrase)
    ok += found["id"] == doc
    print("  " if found["id"] == doc else "!!", f'{found["id"]:12}{score:.2f}  {phrase}')
print(f"Пошук: {ok} з {len(data['search'])}\n")
for phrase in data["nothing"]:
    found, score = nlu.search(phrase)
    print("Немає в базі:", found["id"], round(score, 2), [(i, round(c, 2)) for i, c in nlu.classify(phrase)[:2]], phrase)
