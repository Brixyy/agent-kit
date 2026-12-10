"""Test hooku koordinátora (Stop, další úkol ze zásobníku): python -I tests/test_koordinator.py"""
import json
import os
import subprocess
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(KOREN, "hooks"))
# Skutečná pauza uživatele (~/.agents/pauza.txt) nesmí test ovlivnit.
os.environ["AGENT_KIT_PAUZA"] = os.path.join(tempfile.mkdtemp(prefix="pauza-"), "pauza.txt")
import koordinator as k  # noqa: E402
# Háčky s rozbitým vstupem zapisují chybu do logu: v testech do dočasného, ne do ~/.agents/logs/hooky.log.
os.environ["AGENT_KIT_LOG"] = os.path.join(tempfile.mkdtemp(prefix="hooky-log-"), "hooky.log")

os.environ["ROOM_THREAD_ID"] = "thr_k"
ZASOBNIK = [(3, "První"), (12, "Druhý")]
REPO = lambda cwd: "Brixyy/test"  # noqa: E731


def rozhodni(vstup=None, bezi=lambda v: 0, zasobnik=lambda r: ZASOBNIK, repo=REPO, strop=lambda c: 1, pauza=lambda: None):
    return k.rozhodni(vstup or {}, bezi=bezi, zasobnik=zasobnik, repo=repo, strop_cwd=strop, pauza=pauza)


def vlakno(deti, rodic=None, **navic):
    """Odpovědi room-cli (list, show) pro bezici_pracovnici."""
    def room_cli(prikaz):
        if prikaz[2] == "list":
            return json.dumps(deti)
        return json.dumps({"thread": dict({"parentThreadId": rodic}, **navic)})
    return room_cli


def volne(deti, **k_):
    return k.bezici_pracovnici("thr_k", room_cli=vlakno(deti, **k_))


def strop_ve_slozce():
    """Strop z KOORDINACE.md v kořeni repozitáře, když cwd je podsložka."""
    koren = tempfile.mkdtemp(prefix="koord-")
    os.makedirs(os.path.join(koren, ".git"))
    os.makedirs(os.path.join(koren, "web", "src"))
    with open(os.path.join(koren, "KOORDINACE.md"), "w", encoding="utf-8") as f:
        f.write("# Koordinace\n- Zásobník: issues. Strop souběhu: Local 2, Cloud 3.\n")
    return k.strop(os.path.join(koren, "web", "src")), k.strop(tempfile.mkdtemp(prefix="bez-"))


def dve(*navic):
    """Dvě hotová pod-vlákna `#<č>` a případně další."""
    return [dite("idle", "#5 Úkol"), dite("idle", "#6 Další")] + list(navic)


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


def volani_show():
    """Argumenty posledního volání `thread show` při koordinátorovi se dvěma dětmi."""
    zaznam = []
    def room_cli(prikaz):
        zaznam.append(prikaz)
        return json.dumps(dve()) if prikaz[2] == "list" else json.dumps({"thread": {}})
    k.bezici_pracovnici("thr_k", room_cli=room_cli)
    return [p for p in zaznam if p[2] == "show"][-1]


def volne_volani():
    """Která volání room-cli proběhla, když dítě nemá název `#<č>` (kandidát to není)."""
    zaznam = []
    k.bezici_pracovnici("thr_k", room_cli=lambda p: zaznam.append(p[2]) or json.dumps([dite("idle", "Review PR #1")]))
    return zaznam


def zasobnik_gh(issues):
    puvodni = k.pust
    k.pust = lambda prikaz, cwd=None: json.dumps(issues)
    try:
        return k.pripravene("Brixyy/test")
    finally:
        k.pust = puvodni


def repozitar_z(url):
    puvodni = k.pust
    k.pust = lambda prikaz, cwd=None: url
    try:
        return k.repozitar("x")
    finally:
        k.pust = puvodni


def casovy_limit():
    """`pust` přeruší příkaz po LIMIT_S a vrátí None, ne dřív než po limitu a bez zaseknutí."""
    puvodni, k.LIMIT_S = k.LIMIT_S, 0.5
    try:
        start = time.time()
        vysledek = k.pust([sys.executable, "-I", "-c", "import time; time.sleep(30)"])
        return vysledek is None and 0.4 < time.time() - start < 5
    finally:
        k.LIMIT_S = puvodni


def skript(vstup):
    p = subprocess.run([sys.executable, "-I", os.path.join(KOREN, "hooks", "koordinator.py")], input=vstup, capture_output=True,
                       text=True, encoding="utf-8", env={**os.environ, "ROOM_THREAD_ID": "thr_k"}, timeout=30)
    return p.returncode, p.stdout.strip()


pripady = [
    ("zásobník a nic neběží: blokuje", bool(vysledek) and vysledek["decision"] == "block"),
    ("důvod jmenuje tickety v pořadí zásobníku", duvod.index("Brixyy/test#3 První") < duvod.index("Brixyy/test#12 Druhý")),
    ("důvod odkazuje na skill a KOORDINACE.md", "koordinator" in duvod and "KOORDINACE.md" in duvod),
    ("podruhé v témže tahu pustí", rozhodni({"stop_hook_active": True}) is None),
    ("prázdný zásobník pustí", rozhodni(zasobnik=lambda r: []) is None),
    ("chyba zásobníku (None) pustí", rozhodni(zasobnik=lambda r: None) is None),
    ("neznámý repozitář pustí", rozhodni(repo=lambda cwd: None) is None),
    ("není koordinátor pustí", rozhodni(bezi=lambda v: None) is None),
    ("pod stropem (1 z 6) blokuje", bool(rozhodni(bezi=lambda v: 1, strop=lambda c: 6))),
    ("důvod říká, kolik běží ze stropu", "běžících pracovníků máš 1 ze stropu 6" in rozhodni(bezi=lambda v: 1, strop=lambda c: 6)["reason"]),
    ("strop plný pustí", rozhodni(bezi=lambda v: 6, strop=lambda c: 6) is None),
    ("bez stropu (1) a jeden běží pustí", rozhodni(bezi=lambda v: 1) is None),
    ("strop: Local + Cloud", k.strop_z_textu("- Zásobník: x. Strop souběhu: Local 2, Cloud 3.") == 5),
    ("strop: jen Local", k.strop_z_textu("- Strop souběhu: Local 4; těžké testy jen v CI") == 4),
    ("strop: Cloud 0 nepřičte", k.strop_z_textu("Strop souběhu: Local 2, Cloud 0 (Free plán)") == 2),
    ("strop: číslo bez Local", k.strop_z_textu("- Strop souběhu: 6 pod-sessions najednou (koordinátor, 23. 11. 2026)") == 6),
    ("strop: datum před řádkem se nebere", k.strop_z_textu("Uživatel 23. 11. 2026: Strop souběhu: 3 vlákna") == 3),
    ("strop: chybí", k.strop_z_textu("# Koordinace\nnic") == 1 and k.strop_z_textu(None) == 1),
    ("strop: KOORDINACE.md v kořeni, bez souboru 1", strop_ve_slozce() == (5, 1)),
    ("přes limit ticketů jen výpis a počet", "a dalších 2" in rozhodni(zasobnik=lambda r: [(i, "T") for i in range(1, 8)])["reason"]),
    ("pořadí: naléhavé, priorita, pak číslo", poradi() == [3, 2, 1, 4]),
    # bezici_pracovnici
    ("koordinátor se dvěma hotovými dětmi: běží 0", volne(dve()) == 0),
    ("jen jedno dítě `#<č>`: běžné vlákno", volne([dite("idle")]) is None),
    ("běží jedno dítě: 1", volne(dve(dite("active"))) == 1),
    ("běžící review se do pracovníků nepočítá", volne(dve(dite("active", "Review PR #3"))) == 0),
    ("archivované dítě nezáleží na stavu", volne(dve(dite("active", archivedAt=1))) == 0),
    ("název `#` bez čísla se nepočítá", volne([dite("idle", "#nic"), dite("idle", "#bez čísla")]) is None),
    ("review se nepočítá", volne([dite("idle", "Review PR #3"), dite("idle", "Ověření UI #4")]) is None),
    ("bez dětí vůbec", volne([]) is None),
    ("pod-vlákno (má rodiče)", volne(dve(), rodic="thr_r") is None),
    ("koordinátor dne spuštěný Loopem se počítá", volne(dve(), originPluginId="automations") == 0),
    ("úloha na pozadí kapacitu neomlouvá", volne(dve(), activeBackgroundCommandCount=1) == 0),
    ("čeká zpráva od uživatele", volne(dve(), queuedMessageCount=1) is None),
    ("room-cli selhal", k.bezici_pracovnici("thr_k", room_cli=lambda p: None) is None),
    ("thread show selhal", k.bezici_pracovnici("thr_k", room_cli=lambda p: json.dumps(dve()) if p[2] == "list" else None) is None),
    ("room-cli vrátil nesmysl", k.bezici_pracovnici("thr_k", room_cli=lambda p: "ne json") is None),
    ("levná kontrola dětí jde před `thread show`", volne_volani() == ["list"]),
    ("`thread show` bez dotazu na PR", "--no-pr" in volani_show()),
    ("stavové štítky: jiný stav issue vyřadí", [c for c, _ in zasobnik_gh([{"number": 1, "title": "a", "labels": [{"name": "k práci"}, {"name": "rozpracováno"}]},
                                                                           {"number": 2, "title": "b", "labels": [{"name": "k práci"}]}])] == [2]),
    ("pořadí štítků v odpovědi nerozhoduje", [c for c, _ in zasobnik_gh([{"number": 1, "title": "a", "labels": [{"name": "priorita"}]},
                                                                           {"number": 2, "title": "b", "labels": [{"name": "priorita"}, {"name": "naléhavé"}]}])] == [2, 1]),
    ("repozitář: https", repozitar_z("https://github.com/Brixyy/agent-kit.git\n") == "Brixyy/agent-kit"),
    ("repozitář: ssh", repozitar_z("git@github.com:Brixyy/asistent.git\n") == "Brixyy/asistent"),
    ("repozitář: bez .git", repozitar_z("https://github.com/Brixyy/elyon") == "Brixyy/elyon"),
    ("repozitář: jiný hostitel", repozitar_z("https://gitlab.com/a/b.git") is None),
    ("pust: příkaz po limitu dá None a zabije strom", casovy_limit()),
    ("skript: rozbitý JSON na vstupu nespadne a nic nevypíše", skript("ne json") == (0, "")),
    ("skript: stop_hook_active nic nevypíše", skript('{"stop_hook_active": true}') == (0, "")),
    ("pauza uživatele: mlčí", rozhodni(pauza=lambda: "2026-12-11T08:00") is None),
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
