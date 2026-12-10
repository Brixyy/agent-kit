"""Test hooku klikací otázky po obrázcích (PreToolUse): python -I tests/test_otazka.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
# Háčky s rozbitým vstupem zapisují chybu do logu: v testech do dočasného, ne do ~/.agents/logs/hooky.log.
os.environ["AGENT_KIT_LOG"] = os.path.join(tempfile.mkdtemp(prefix="hooky-log-"), "hooky.log")

sys.stdout.reconfigure(encoding="utf-8")
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "otazka.py")
SLOZKA = tempfile.mkdtemp(prefix="otazka-")


def uzivatel(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def agent(*texty):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": t} for t in texty]}}


def vysledek_nastroje():
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "content": "ok"}]}}


def otazka():
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}


def spust(zaznamy, cloudroom=True, nastroj="AskUserQuestion"):
    cesta = os.path.join(SLOZKA, "vlakno.jsonl")
    with open(cesta, "w", encoding="utf-8") as f:
        for z in zaznamy:
            f.write(json.dumps(z, ensure_ascii=False) + "\n")
    env = {k: v for k, v in os.environ.items() if k != "ROOM_THREAD_ID"}
    if cloudroom:
        env["ROOM_THREAD_ID"] = "thr_test"
    data = json.dumps({"tool_name": nastroj, "transcript_path": cesta, "tool_input": {}})
    p = subprocess.run([sys.executable, "-I", HOOK], input=data, capture_output=True, text=True, encoding="utf-8", env=env)
    return p.returncode, p.stdout.strip()


def zastavi(zaznamy, **k):
    kod, out = spust(zaznamy, **k)
    return kod == 0 and out != "" and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def pusti(zaznamy, **k):
    kod, out = spust(zaznamy, **k)
    return kod == 0 and out == ""


OBR = "Návrh A:\n\n![Návrh A](<C:/Users/x/navrh-a.png>)"
pripady = [
    ("obrázky a hned otázka", zastavi([uzivatel("navrhni vzhled"), agent(OBR), otazka()])),
    ("obrázky, pak nástroj, pak otázka", zastavi([uzivatel("navrhni"), agent(OBR), vysledek_nastroje(), agent("Vyber."), otazka()])),
    ("vizuál inline-vis", zastavi([uzivatel("navrhni"), agent('::inline-vis{title="x" file="a.html"}'), otazka()])),
    ("otázka bez obrázků", pusti([uzivatel("co dál?"), agent("Mám dvě cesty."), otazka()])),
    ("obrázky v předchozí odpovědi", pusti([agent(OBR), uzivatel("líbí se mi A, B ne"), agent("Rozumím."), otazka()])),
    ("obrázek jen v bloku kódu", pusti([uzivatel("x"), agent("```\n![a](<C:/a.png>)\n```"), otazka()])),
    ("ukázka zápisu v `…`", pusti([uzivatel("x"), agent("Obrázek se vkládá jako `![a](<C:/a.png>)`."), otazka()])),
    ("mimo Cloudroom", pusti([uzivatel("x"), agent(OBR), otazka()], cloudroom=False)),
    ("jiný nástroj", pusti([uzivatel("x"), agent(OBR)], nastroj="Bash")),
]

shutil.rmtree(SLOZKA, True)
chyby = [n for n, ok in pripady if not ok]
for n, ok in pripady:
    print(("OK   " if ok else "CHYBA") + " " + n)
if chyby:
    sys.exit(1)
print(f"Vše prošlo ({len(pripady)} případů).")
