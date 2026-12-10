"""Test pauzy koordinátorů (UserPromptSubmit „pauza“ / „konec pauzy“): python -I tests/test_pauza.py"""
import datetime
import json
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(KOREN, "hooks"))
SLOZKA = tempfile.mkdtemp(prefix="pauza-")
os.environ["AGENT_KIT_PAUZA"] = os.path.join(SLOZKA, "pauza.txt")
os.environ["AGENT_KIT_LOG"] = os.path.join(SLOZKA, "hooky.log")
os.environ["ROOM_THREAD_ID"] = "thr_ja"
import pauza as p  # noqa: E402

D = datetime.datetime
VLAKNA = [
    {"id": "thr_k1", "title": "Koordinátor – Statika", "parentThreadId": None, "archivedAt": None},
    {"id": "thr_p1", "title": "#12 sekce", "parentThreadId": "thr_k1", "archivedAt": None},
    {"id": "thr_k2", "title": "Hlavní vlákno", "parentThreadId": None, "archivedAt": None},
    {"id": "thr_p2", "title": "#5 oprava", "parentThreadId": "thr_k2", "archivedAt": None},
    {"id": "thr_p3", "title": "#6 dřív", "parentThreadId": "thr_k2", "archivedAt": "2026-12-09"},
    {"id": "thr_j", "title": "Běžné vlákno", "parentThreadId": None, "archivedAt": None},
    {"id": "thr_pj", "title": "#8 jedno", "parentThreadId": "thr_j", "archivedAt": None},
    {"id": "thr_x", "title": "Brainstorming", "parentThreadId": None, "archivedAt": None},
    {"id": "thr_a", "title": "Staré", "parentThreadId": None, "archivedAt": None},
    {"id": "thr_pa", "title": "#7 hotovo", "parentThreadId": "thr_a", "archivedAt": "2026-12-01"},
    {"id": "thr_ka", "title": "Koordinátor – archiv", "parentThreadId": None, "archivedAt": "2026-12-01"},
    {"id": "thr_ja", "title": "Koordinátor – já", "parentThreadId": None, "archivedAt": None},
    {"id": "thr_r", "title": "Nezávislý review", "parentThreadId": "thr_k1", "archivedAt": None},
]


def zapni_s(odpovedi_tell=None):
    volani = []

    def room_cli(prikaz):
        volani.append(prikaz)
        if prikaz[2] == "list":
            return json.dumps(VLAKNA)
        return None if odpovedi_tell == "chyba" else "ok"
    vysledek = p.zapni(D(2026, 12, 10, 21, 30), room_cli=room_cli)
    return vysledek, volani


def skript(vstup):
    r = subprocess.run([sys.executable, "-I", os.path.join(KOREN, "hooks", "pauza.py")], input=vstup.encode("utf-8"),
                       capture_output=True, env={k: v for k, v in dict(os.environ, PATH="").items() if k != "ROOM_CLI_CMD"})
    return r.returncode, r.stdout.decode("utf-8").strip()


(konec, pocet, chyby, ja), volani = zapni_s()
tell = [v[3] for v in volani if v[2] == "tell"]
soubor = open(os.environ["AGENT_KIT_PAUZA"], encoding="utf-8").read().strip()
zprava = ja
(_, _, chyby_spatne, _), _ = zapni_s("chyba")
os.environ["ROOM_THREAD_ID"] = "thr_x"
(_, _, _, ja_bezny), _ = zapni_s()
os.environ["ROOM_THREAD_ID"] = "thr_ja"

pripady = [
    ("konec: večer → zítra 8:00", p.konec_pauzy(D(2026, 12, 10, 21, 30)) == D(2026, 12, 11, 8, 0)),
    ("konec: v noci → dnes 8:00", p.konec_pauzy(D(2026, 12, 11, 2, 0)) == D(2026, 12, 11, 8, 0)),
    ("konec: přesně 8:00 → zítra 8:00", p.konec_pauzy(D(2026, 12, 11, 8, 0)) == D(2026, 12, 12, 8, 0)),
    ("zapni: soubor s koncem", soubor == "2026-12-11T08:00"),
    ("zapni: pokyn koordinátorům podle názvu i podle aspoň 2 pod-vláken #<č>", sorted(tell) == ["thr_k1", "thr_k2"]),
    ("zapni: běžné vlákno s jedním pod-vláknem pokyn nedostane", "thr_j" not in tell),
    ("zapni: koordinátor, který pauzu zapnul, dostane pokyn v kontextu", ja is not None and "Nezačínej" in ja),
    ("zapni: běžné vlákno, které pauzu zapnulo, pokyn pro sebe nedostane", ja_bezny is None),
    ("zapni: seznam vláken i s archivovanými", "--include-archived" in volani[0]),
    ("zapni: sobě, archivovaným a běžným vláknům nepíše", pocet == 2 and chyby == 0),
    ("zapni: zpráva řadí do fronty", all("queue" in v for v in volani if v[2] == "tell")),
    ("zpráva: konec a zákaz nové práce", "11. 12. 08:00" in zprava and "Nezačínej" in zprava),
    ("zpráva: otázky k rozběhnuté práci hned", "hned, ne ráno" in zprava),
    ("zpráva: pauzu ruší jen výslovný pokyn", "konec pauzy" in zprava and "další zprávy" not in zprava),
    ("zapni: dočasná zpráva smazaná", not os.path.exists(volani[1][5])),
    ("zapni: neodeslané zprávy spočítá", chyby_spatne == 2),
    ("aktivní: před koncem", p.aktivni(D(2026, 12, 11, 7, 59)) == D(2026, 12, 11, 8, 0)),
    ("aktivní: po konci už ne", p.aktivni(D(2026, 12, 11, 8, 0)) is None),
    ("povel: pauza", p.povel("  Pauza. ") == "zapni" and p.povel("pauza!") == "zapni"),
    ("povel: konec pauzy", p.povel("Konec pauzy") == "vypni"),
    ("povel: jiná věta nic", p.povel("dej si pauzu a pak pokračuj") is None and p.povel(None) is None),
    ("hook: jiná zpráva nic nevrátí", p.hook({"prompt": "ahoj"}) is None),
]
vypnuto = p.hook({"prompt": "konec pauzy"})
pripady += [
    ("hook: konec pauzy smaže soubor", not os.path.exists(os.environ["AGENT_KIT_PAUZA"])),
    ("hook: konec pauzy vrátí kontext", "vypnutá" in vypnuto["hookSpecificOutput"]["additionalContext"]),
    ("aktivní: bez souboru ne", p.aktivni() is None),
]
with open(os.environ["AGENT_KIT_PAUZA"], "w", encoding="utf-8") as f:
    f.write("nesmysl")
pripady += [
    ("aktivní: rozbitý soubor ne", p.aktivni() is None),
    ("aktivní: čas s časovou zónou nespadne", (open(os.environ["AGENT_KIT_PAUZA"], "w").write("2026-12-11T08:00+01:00"),
                                              p.aktivni(D(2026, 12, 11, 7, 0)))[1] == D(2026, 12, 11, 8, 0)),
    ("skript: rozbitý JSON nespadne a nic nevypíše", skript("ne json") == (0, "")),
    ("skript: běžná zpráva nic nevypíše", skript('{"prompt": "uprav tlačítko"}') == (0, "")),
]
navrat, vystup = skript('{"prompt": "pauza"}')
pripady.append(("skript: „pauza“ bez room-cli zapne pauzu a nespadne", navrat == 0 and "zapnutá" in vystup and p.aktivni() is not None))

hooky = json.load(open(os.path.join(KOREN, "hooks", "hooks.json"), encoding="utf-8"))["hooks"]["UserPromptSubmit"]
polozky = [h for s in hooky for h in s["hooks"] if "pauza.py" in h["command"]]
pripady.append(("hooks.json: pauza.py v UserPromptSubmit s limitem aspoň 30 s", len(polozky) == 1 and polozky[0]["timeout"] >= 30))

chybne = [n for n, ok in pripady if not ok]
for n, ok in pripady:
    print(("OK   " if ok else "CHYBA") + " " + n)
if chybne:
    sys.exit(1)
print(f"Vše prošlo ({len(pripady)} případů).")
