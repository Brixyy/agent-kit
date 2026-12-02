"""Stop: delší závěrečná zpráva musí končit řádkem `💡 `Dělám dál`` (output style `pro-tebe`).

Uživatel 14. 11. 2026 (Brixyy/agent-kit#31): v session je moc obsahu a část „pro mě“ zapadne.
Jen když je zapnutý styl STYL: zprávu delší než LIMIT znaků bez závěrečného řádku vrátí jednou agentovi,
aby ho doplnil (bez opakování podrobností). Zpráva začínající kódem nebo JSON projde.
Podruhé (stop_hook_active) už pustí, aby se agent nezacyklil. Při jakékoli chybě pustí.
Nastavení stylu se čte z CLAUDE_CONFIG_DIR (Cloudroom dává každému účtu vlastní složku), jinak z ~/.claude.
Test: python -I tests/test_pro_tebe.py
"""
import json
import os
import re
import sys

LIMIT = 500  # kratší odpověď (krátká otázka, potvrzení) závěr nepotřebuje
RADKU = 5  # řádek „Dělám dál“ hledá mezi posledními neprázdnými řádky (před ním může být 👉 a 💡 Příležitost)
ZAVER = re.compile(r"^\W*💡\W*Dělám dál", re.I)
STYL = "agent-kit:Pro tebe"  # hodnota outputStyle; jinde (cloudové rutiny, jiný styl) hook nic nevynucuje

DUVOD = (
    "Závěrečná zpráva nekončí řádkem `💡 `Dělám dál``. Napiš teď jen krátký doplněk: řádek "
    "`👉 <co čeká na uživatele>` (když nic: `👉 nic`) a řádek `💡 `Dělám dál` <co, nebo „nic“>`; "
    "řádek `💡 `Příležitost` …` jen když ji vidíš. Podrobnosti neopakuj, jsou výše. Nic dalšího nedělej."
)


def slozka_nastaveni():
    """Složka uživatelského nastavení Claude Code: CLAUDE_CONFIG_DIR, jinak ~/.claude."""
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def aktivni_styl(cwd):
    """outputStyle podle priority nastavení: projekt lokální > projekt > uživatel."""
    soubory = []
    if cwd:
        soubory += [os.path.join(cwd, ".claude", "settings.local.json"), os.path.join(cwd, ".claude", "settings.json")]
    soubory.append(os.path.join(slozka_nastaveni(), "settings.json"))
    for cesta in soubory:
        try:
            with open(cesta, encoding="utf-8") as f:
                hodnota = json.load(f).get("outputStyle")
        except Exception:
            continue
        if hodnota:
            return hodnota
    return None


def ma_zaver(text):
    radky = [r.strip() for r in text.splitlines() if r.strip()]
    if radky and radky[0].startswith(("```", "{", "[")):
        return True  # text v požadovaném tvaru (JSON, koncept e-mailu v bloku kódu)
    return any(ZAVER.match(r) for r in radky[-RADKU:])


def rozhodni(vstup, styl=None):
    if vstup.get("stop_hook_active") or styl != STYL:
        return None
    zprava = vstup.get("last_assistant_message")
    if not isinstance(zprava, str) or len(zprava) < LIMIT or ma_zaver(zprava):
        return None
    return {"decision": "block", "reason": DUVOD}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
        vstup = json.load(sys.stdin)
        vysledek = rozhodni(vstup, aktivni_styl(vstup.get("cwd")))
        if vysledek:
            print(json.dumps(vysledek, ensure_ascii=False))
    except Exception:
        pass
    sys.exit(0)
