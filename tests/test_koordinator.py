"""Test hooku koordinátora (Stop, další úkol ze zásobníku): python -I tests/test_koordinator.py"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(KOREN, "hooks"))
import koordinator as k  # noqa: E402

os.environ["ROOM_THREAD_ID"] = "thr_k"
ZASOBNIK = [(3, "První"), (12, "Druhý")]
REPO = lambda cwd: "Brixyy/test"  # noqa: E731


def rozhodni(vstup=None, volne=lambda v: True, zasobnik=lambda r: ZASOBNIK, repo=REPO):
    return k.rozhodni(vstup or {}, volne=volne, zasobnik=zasobnik, repo=repo)


def vlakno(deti, rodic=None, **navic):
    """Odpovědi room-cli (list, show) pro volne_vlakno."""
    def room_cli(prikaz):
        if prikaz[2] == "list":
            return json.dumps(deti)
        return json.dumps({"thread": dict({"parentThreadId": rodic}, **navic)})
    return room_cli


def volne(deti, **k_):
    return k.volne_vlakno("thr_k", room_cli=vlakno(deti, **k_))


dite = lambda stav, nazev="#5 Úkol", **n: dict({"status": stav, "title": nazev, "archivedAt": None}, **n)  # noqa: E731
vysledek = rozhodni()
duvod = (vysledek or {}).get("reason", "")

def poradi():
    """Pořadí `pripravene` při odpovědi gh se štítky."""
    issues = [{"number": 1, "title": "a", "labels": []}, {"number": 2, "title": "b", "labels": [{"name": "priorita"}]},
              {"number": 3, "title": "c", "labels": [{"name": "naléhavé"}, {"name": "priorita"}]}, {"number": 4, "title": "d", "labels": []}]
    puvodni = k.pust
    k.pust = lambda prikaz, cwd=None: json.dumps(issues)
    try:
        return [c for c, _ in k.pripravene("Brixyy/test")]
    finally:
        k.pust = puvodni


pripady = [
    ("zásobník a nic neběží: blokuje", bool(vysledek) and vysledek["decision"] == "block"),
    ("důvod jmenuje tickety v pořadí zásobníku", duvod.index("Brixyy/test#3 První") < duvod.index("Brixyy/test#12 Druhý")),
    ("důvod odkazuje na skill a KOORDINACE.md", "koordinator" in duvod and "KOORDINACE.md" in duvod),
    ("podruhé v témže tahu pustí", rozhodni({"stop_hook_active": True}) is None),
    ("prázdný zásobník pustí", rozhodni(zasobnik=lambda r: []) is None),
    ("chyba zásobníku (None) pustí", rozhodni(zasobnik=lambda r: None) is None),
    ("neznámý repozitář pustí", rozhodni(repo=lambda cwd: None) is None),
    ("není koordinátor pustí", rozhodni(volne=lambda v: False) is None),
    ("přes limit ticketů jen výpis a počet", "a dalších 2" in rozhodni(zasobnik=lambda r: [(i, "T") for i in range(1, 8)])["reason"]),
    ("pořadí: naléhavé, priorita, pak číslo", poradi() == [3, 2, 1, 4]),
    # volne_vlakno
    ("koordinátor, hotové dítě: volný", volne([dite("idle")]) is True),
    ("běží dítě: nenaléhat", volne([dite("idle"), dite("active")]) is False),
    ("archivované dítě nezáleží na stavu", volne([dite("idle"), dite("active", archivedAt=1)]) is True),
    ("bez dětí s názvem #: není koordinátor", volne([dite("idle", "Review PR #3")]) is False),
    ("bez dětí vůbec", volne([]) is False),
    ("pod-vlákno (má rodiče)", volne([dite("idle")], rodic="thr_r") is False),
    ("běží úloha na pozadí", volne([dite("idle")], activeBackgroundCommandCount=1) is False),
    ("běží workflow", volne([dite("idle")], activeWorkflowCount=2) is False),
    ("room-cli selhal", k.volne_vlakno("thr_k", room_cli=lambda p: None) is False),
    ("room-cli vrátil nesmysl", k.volne_vlakno("thr_k", room_cli=lambda p: "ne json") is False),
    ("bez ROOM_THREAD_ID pustí", (os.environ.pop("ROOM_THREAD_ID"), rozhodni())[1] is None),
]

hooky = json.load(open(os.path.join(KOREN, "hooks", "hooks.json"), encoding="utf-8"))["hooks"]["Stop"]
polozky = [h for s in hooky for h in s["hooks"] if "koordinator.py" in h["command"]]
pripady.append(("hooks.json: koordinator.py ve Stop s limitem aspoň 20 s", len(polozky) == 1 and polozky[0]["timeout"] >= 20))
pripady.append(("hooks.json: ostatní Stop hooky zůstaly", sum("pro_tebe.py" in h["command"] or "obrazky.py" in h["command"] for s in hooky for h in s["hooks"]) == 2))

chyby = [n for n, ok in pripady if not ok]
for n, ok in pripady:
    print(("OK   " if ok else "CHYBA") + " " + n)
if chyby:
    sys.exit(1)
print(f"Vše prošlo ({len(pripady)} případů).")
