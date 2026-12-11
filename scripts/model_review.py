"""Provider, model a úsilí pro review a kritika: python -I scripts/model_review.py

Vypíše argumenty pro `room-cli thread spawn` (např. `--provider acp-antigravity --model gemini-4-neon`).
Model i zálohu bere z jediného zdroje: global/podrobnosti/orchestrace.md, Volba modelů, řádek Review
(první blok s `--provider` = hlavní model, druhý = záloha). Když nedávné vlákno hlavního providera
skončilo chybou „quota reached … Resets in 75h38m30s“ a limit se ještě neobnovil, vypíše rovnou zálohu
(a důvod na stderr), takže review nezačne neúspěšným pokusem (Brixyy/agent-kit#339).
Cloudroom zálohu modelu pro vlákna neumí a `room-cli settings usage` limit Antigravity neukazuje;
až to umět bude, skript nahradit.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ORCHESTRACE = os.path.join(KOREN, "global", "podrobnosti", "orchestrace.md")
LIMIT = re.compile(r"quota reached.*?Resets in\s*(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:(\d+)s)?", re.I | re.S)
POCET_VLAKEN = 5  # kolik posledních chybových vláken hlavního providera projít


def modely(text):
    """(hlavní, záloha) jako řetězce argumentů z řádku Review ve Volbě modelů."""
    for radek in text.splitlines():
        if radek.lstrip().startswith("- *Review"):
            bloky = [b for b in re.findall(r"`([^`]*)`", radek) if b.startswith("--provider ")]
            if len(bloky) >= 2:
                return bloky[0], bloky[1]
    raise SystemExit(f"V {ORCHESTRACE} chybí řádek Review s hlavním modelem a zálohou.")


def provider(argumenty):
    return argumenty.split()[1]


def konec_limitu(chyba, cas_ms):
    """Čas obnovení limitu v ms, nebo None, když chyba není vyčerpaný limit."""
    m = LIMIT.search(chyba or "")
    if not m or not any(m.groups()):
        return None
    h, mi, s = (int(x or 0) for x in m.groups())
    return cas_ms + ((h * 60 + mi) * 60 + s) * 1000


def room_cli(*argumenty):
    cesta = shutil.which("room-cli")
    if not cesta:
        return None
    try:  # porucha room-cli nesmí zastavit review: bez údajů platí hlavní model
        r = subprocess.run([cesta, *argumenty], capture_output=True, text=True, encoding="utf-8", timeout=60)
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def limit_do(prov, cli=room_cli):
    """Nejpozdější čas obnovení (ms) z posledních chybových vláken providera; 0 = limit nevyčerpán."""
    vlakna = cli("thread", "list", "--json", "--provider", prov, "--status", "error",
                 "--include-archived", "--limit", str(POCET_VLAKEN)) or []
    konec = 0
    for v in vlakna:
        detail = cli("thread", "show", v["id"], "--json") or {}
        t = detail.get("thread", v)
        cas = t.get("lastActivityAt") or t.get("updatedAt") or 0
        konec = max(konec, konec_limitu(detail.get("lastError"), cas) or 0)
    return konec


def vyber(text, ted_ms, cli=room_cli):
    hlavni, zaloha = modely(text)
    konec = limit_do(provider(hlavni), cli)
    if konec > ted_ms:
        kdy = time.strftime("%d. %m. %Y %H:%M", time.localtime(konec / 1000))
        return zaloha, f"{provider(hlavni)}: vyčerpaný limit do {kdy}, review na záloze (napiš to do výsledku)."
    return hlavni, ""


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    with open(ORCHESTRACE, encoding="utf-8") as f:
        argumenty, duvod = vyber(f.read(), time.time() * 1000)
    if duvod:
        print(duvod, file=sys.stderr)
    print(argumenty)
