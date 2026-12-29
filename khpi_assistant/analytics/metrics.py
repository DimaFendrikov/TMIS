"""Метрики ЛР5 за журналом подій: python analytics/metrics.py"""
import csv
import sqlite3
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
BLUE, ORANGE, INK, MUTED = "#257de0", "#f47230", "#191919", "#666666"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.spines.left": False, "axes.edgecolor": "#cccccc"})

# 1. Дані: план сесії + події журналу
db = sqlite3.connect(HERE / "sessions.db")
sessions = []
for plan in csv.DictReader(open(HERE / "plan.csv", encoding="utf-8-sig")):
    count = lambda event: db.execute("SELECT count(*) FROM events WHERE session_id=? AND event=?",
                                     (plan["session_id"], event)).fetchone()[0]
    end = db.execute("SELECT state FROM events WHERE session_id=? AND event='end'", (plan["session_id"],)).fetchone()
    result = end[0] if end else "не завершено"
    sessions.append(plan | {"result": result, "steps": count("message"), "errors": count("error"),
                            "success": result == plan["expected"], "handoff": result == "К2"})

total = len(sessions)
assert total and all(s["steps"] > 0 for s in sessions), "у журналі бракує подій"

# 2. Метрики
success = [s for s in sessions if s["success"]]
failed = [s for s in sessions if not s["success"]]
handoff = [s for s in sessions if s["handoff"]]
mean = lambda rows: sum(r["steps"] for r in rows) / len(rows)
print(f"Сесій: {total}, без події end: {sum(s['result'] == 'не завершено' for s in sessions)}")
print(f"Частка успішно завершених сценаріїв: {len(success)}/{total} = {len(success) / total:.1%}")
print(f"Частка переходів до консультанта:    {len(handoff)}/{total} = {len(handoff) / total:.1%}, "
      f"з них очікувані сценарієм: {sum(s['success'] for s in handoff)}")
print(f"Середня довжина діалогу: {sum(s['steps'] for s in sessions)}/{total} = {mean(sessions):.2f} кроку; "
      f"успішні {mean(success):.2f}, неуспішні {mean(failed):.2f}")

groups = list(dict.fromkeys(s["group"] for s in sessions))
print("\nГрупа | сесій | успішно | до консультанта | середня довжина")
for group in groups:
    rows = [s for s in sessions if s["group"] == group]
    print(group, "|", len(rows), "|", sum(s["success"] for s in rows), "|", sum(s["handoff"] for s in rows), "|", f"{mean(rows):.2f}")

with open(HERE / "results.csv", "w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, sessions[0].keys())
    writer.writeheader()
    writer.writerows(sessions)


# 3. Графіки
def stacked(labels, first, second, names, xlabel, path):
    """Горизонтальні стовпчики з двох частин і підписаними значеннями."""
    fig, ax = plt.subplots(figsize=(8, 0.55 * len(labels) + 1.5))
    ax.barh(labels, first, color=BLUE, height=0.55, label=names[0], edgecolor="white", linewidth=2)
    ax.barh(labels, second, left=first, color=ORANGE, height=0.55, label=names[1], edgecolor="white", linewidth=2)
    for y, (a, b) in enumerate(zip(first, second)):
        if a:
            ax.text(a / 2, y, a, ha="center", va="center", color="white", weight="bold")
        if b:
            ax.text(a + b / 2, y, b, ha="center", va="center", color=INK, weight="bold")
    ax.invert_yaxis()
    ax.set_xlabel(xlabel)
    ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.tick_params(length=0)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, frameon=False, borderaxespad=0.2)
    fig.savefig(HERE / path, dpi=200, bbox_inches="tight")


by_group = [[s for s in sessions if s["group"] == g] for g in groups]
stacked(groups, [sum(s["success"] for s in r) for r in by_group], [sum(not s["success"] for s in r) for r in by_group],
        ("Успішно", "Неуспішно"), "Кількість сесій", "chart_success.png")

ends = {"К1": "К1. Питання вирішено", "К2": "К2. Звернення передано", "К3": "К3. Надано контакти", "К4": "К4. Діалог завершено"}
by_end = [[s for s in sessions if s["result"] == k] for k in ends]
stacked(list(ends.values()), [sum(s["success"] for s in r) for r in by_end], [sum(not s["success"] for s in r) for r in by_end],
        ("Очікувано за сценарієм", "Не те, що було потрібно"), "Кількість сесій", "chart_ends.png")

steps = Counter(s["steps"] for s in sessions)
scale = range(min(steps), max(steps) + 1)
fig, ax = plt.subplots(figsize=(8, 3.6))
ax.bar(scale, [steps[n] for n in scale], color=BLUE, width=0.6)
for n in scale:
    if steps[n]:
        ax.text(n, steps[n] + 0.12, steps[n], ha="center")
ax.axvline(mean(sessions), color=MUTED, linewidth=1.5, linestyle="--")
ax.text(mean(sessions) + 0.08, max(steps.values()) + 0.9, f"середнє {mean(sessions):.1f}".replace(".", ","), color=MUTED)
ax.set(xlabel="Кількість кроків (повідомлень користувача) у сесії", ylabel="Кількість сесій", ylim=(0, max(steps.values()) + 1.5))
ax.set_xticks(scale)
ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
ax.tick_params(length=0)
fig.savefig(HERE / "chart_steps.png", dpi=200, bbox_inches="tight")
