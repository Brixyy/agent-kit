"""PreToolUse (AskUserQuestion): klikací otázku nepokládej hned po obrázcích ve stejné odpovědi.

Uživatel 5. 12. 2026 (Brixyy/agent-kit#228): agent ukáže obrázky variant A, B, C a hned otevře klikací otázku;
dokud je okno otázky otevřené, Cloudroom text ani obrázky nad ní neukáže, objeví se až po odpovědi přes „Other“.
Hook projde zápis vlákna (transcript_path) od poslední zprávy uživatele; když agent v té odpovědi vložil obrázek
(`![…](…)`) nebo vizuál (`::inline-vis`), otázku zastaví s návodem. Běží jen v Cloudroomu (ROOM_THREAD_ID).
Při chybě pustí.
Test: python -I tests/test_otazka.py
"""
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spolecne import zapis_chybu  # noqa: E402

KOD = re.compile(r"(```|~~~).*?(\1|\Z)|`[^`\n]*`", re.S)  # bloky kódu i `ukázka` v textu
OBRAZEK = re.compile(r"!\[[^\]\n]*\]\(\s*[^)\s]|::inline-vis\{")

DUVOD = (
    "Klikací otázku teď nepokládej: v této odpovědi jsi uživateli ukázal obrázek nebo vizuál a Cloudroom ho "
    "neukáže, dokud je okno otázky otevřené (uživatel by vybíral naslepo, Brixyy/agent-kit#228). Ukonči odpověď: "
    "obrázky nech ve zprávě, varianty označ písmeny a doporučenou uveď první; do karty do pole Na tobě napiš "
    "„Vyber variantu: napiš A, B nebo C“. Uživatel odpoví písmenem v další zprávě."
)


def text_zpravy(zaznam):
    obsah = (zaznam.get("message") or {}).get("content")
    if isinstance(obsah, str):
        return [obsah]
    if isinstance(obsah, list):
        return [b.get("text", "") for b in obsah if isinstance(b, dict) and b.get("type") == "text"]
    return []


def od_uzivatele(zaznam):
    """Skutečná zpráva uživatele, ne výsledek nástroje."""
    if zaznam.get("type") != "user":
        return False
    obsah = (zaznam.get("message") or {}).get("content")
    if isinstance(obsah, list):
        return not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in obsah)
    return isinstance(obsah, str)


def obrazek_v_odpovedi(radky):
    for radek in reversed(radky):
        try:
            zaznam = json.loads(radek)
        except ValueError:
            continue
        if od_uzivatele(zaznam):
            return False
        if zaznam.get("type") == "assistant":
            if any(OBRAZEK.search(KOD.sub("", t)) for t in text_zpravy(zaznam)):
                return True
    return False


def rozhodni(vstup, v_cloudroomu=True):
    if not v_cloudroomu or vstup.get("tool_name") != "AskUserQuestion":
        return None
    cesta = vstup.get("transcript_path")
    if not cesta or not os.path.isfile(cesta):
        return None
    with open(cesta, encoding="utf-8", errors="replace") as f:
        radky = f.readlines()
    if not obrazek_v_odpovedi(radky):
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": DUVOD}}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
        vysledek = rozhodni(json.load(sys.stdin), bool(os.environ.get("ROOM_THREAD_ID")))
        if vysledek:
            print(json.dumps(vysledek, ensure_ascii=False))
    except Exception as chyba:
        zapis_chybu("otazka", chyba)
    sys.exit(0)
