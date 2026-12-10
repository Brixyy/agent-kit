"""SessionStart: upozorní, když instrukce Cloudroomu nesedí s `cloudroom/instrukce.md` na main agent-kitu.

Audit Brixyy/agent-kit#275, krok 6: Cloudroom vkládá do všech agentů text z `room-cli instructions set`, ale soubor
`cloudroom/instrukce.md` se za měsíc změnil 17× a nastavení je ruční krok (README, Cloudroom). Instrukce tak
zastaraly a nikdo si toho nevšiml. Háček proto při startu session v Cloudroomu porovná:
- `room-cli instructions get --json` (co Cloudroom opravdu vkládá),
- `cloudroom/instrukce.md` na main (`gh api …/contents`; bez sítě kopie v tomto pluginu).
Porovnává se text bez okrajových mezer a s jednotnými konci řádků (gh na Windows může dát CRLF). Při rozdílu vloží do session výzvu: nastavení mění koordinátor agent-kitu,
ostatní to jen ohlásí. Mimo Cloudroom (bez ROOM_THREAD_ID), bez room-cli nebo při chybě tiše nic.
Šetrnost: výsledek drží mezipaměť ~/.agents/stav/instrukce.json hodinu (i neúspěch), rozdíl jen 5 minut, aby po
`room-cli instructions set` nehlásily další sessions hodinu falešný poplach (review #310); strop háčku ~3 s.
Pro testy: AGENT_KIT_STAV mění složku mezipaměti, AGENT_KIT_ROOM_CLI a AGENT_KIT_GH jsou cesty k Python skriptům
místo programů. Test: python -I tests/test_instrukce.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spolecne import spust, zapis_chybu  # noqa: E402

STROP = 3.0  # s, celý háček; start session se nesmí zdržet
PLATNOST = 3600  # s, mezipaměť výsledku
PLATNOST_ROZDILU = 300  # s, mezipaměť zjištěného rozdílu (po opravě má výzva brzy zmizet)
REPO = os.environ.get("AGENT_KIT_REPO") or "Brixyy/agent-kit"  # domov pluginu (marketplace, cloudroom/setup.sh)
SOUBOR = "cloudroom/instrukce.md"
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZACATEK = time.monotonic()


def zbyva():
    return STROP - (time.monotonic() - ZACATEK)


def program(promenna, nazev):
    nahrada = os.environ.get(promenna)
    return [sys.executable, "-I", nahrada] if nahrada else [nazev]


def pust(argumenty, nahrada, nazev):
    cas = zbyva()
    return spust(program(nahrada, nazev) + argumenty, cas) if cas > 0.1 else None


def nastavene():
    """Text, který Cloudroom vkládá do agentů, nebo None."""
    vystup = pust(["instructions", "get", "--json"], "AGENT_KIT_ROOM_CLI", "room-cli")
    try:
        text = json.loads(vystup)["instructions"] if vystup is not None else None
    except (ValueError, KeyError, TypeError):
        return None
    return text if isinstance(text, str) else None


def zdroj():
    """`cloudroom/instrukce.md` na main; bez sítě kopie v pluginu (může být starší), jinak None."""
    vystup = pust(["api", f"repos/{REPO}/contents/{SOUBOR}", "-H", "Accept: application/vnd.github.raw"],
                  "AGENT_KIT_GH", "gh")
    if vystup:
        return vystup, "main"
    try:
        with open(os.path.join(KIT, SOUBOR), encoding="utf-8") as f:
            return f.read(), "plugin"
    except OSError:
        return None


def radky(text):
    return text.strip().splitlines()


def prvni_rozdil(a, b):
    """Číslo prvního řádku, kde se texty liší (od 1)."""
    ra, rb = radky(a), radky(b)
    for i, (x, y) in enumerate(zip(ra, rb), 1):
        if x != y:
            return i
    return min(len(ra), len(rb)) + 1


def zjisti():
    """{"shoda": bool, "radek": int, "odkud": "main"|"plugin"}, nebo None, když to nejde zjistit."""
    text = nastavene()
    if text is None:
        return None
    nalez = zdroj()
    if not nalez:
        return None
    soubor, odkud = nalez
    shoda = radky(text) == radky(soubor)
    return {"shoda": shoda, "radek": 0 if shoda else prvni_rozdil(text, soubor), "odkud": odkud}


def soubor_stavu():
    slozka = os.environ.get("AGENT_KIT_STAV") or os.path.join(os.path.expanduser("~"), ".agents", "stav")
    return os.path.join(slozka, "instrukce.json")


def nacti():
    try:
        with open(soubor_stavu(), encoding="utf-8") as f:
            stav = json.load(f)
        return stav if isinstance(stav, dict) else {}
    except (OSError, ValueError):
        return {}


def uloz(stav):
    cesta = soubor_stavu()
    os.makedirs(os.path.dirname(cesta), exist_ok=True)
    docasny = "%s.%d.tmp" % (cesta, os.getpid())
    with open(docasny, "w", encoding="utf-8") as f:
        json.dump(stav, f)
    os.replace(docasny, cesta)


def vyzva(vysledek):
    odkud = "na main" if vysledek["odkud"] == "main" else "v nainstalovaném pluginu (main nešel načíst)"
    return (
        f"Instrukce Cloudroomu (`room-cli instructions get`) nesedí se souborem `{SOUBOR}` {odkud} v {REPO} "
        f"(první rozdíl na řádku {vysledek['radek']}). Agenti tak dostávají zastaralý návod. Nastavení mění koordinátor "
        f"agent-kitu: `room-cli instructions set \"$(cat {SOUBOR})\"` z čerstvé main (README, Cloudroom). Jsi-li jiné "
        f"vlákno, instrukce neměň a jednou větou to řekni koordinátorovi nebo uživateli (audit {REPO}#275, krok 6)."
    )


def zpracuj(vstup):
    """Vrátí JSON výstupu háčku (dict) nebo None."""
    if vstup.get("hook_event_name") != "SessionStart" or not os.environ.get("ROOM_THREAD_ID"):
        return None
    stav = nacti()
    ted = time.time()
    platnost = PLATNOST_ROZDILU if isinstance(stav.get("vysledek"), dict) and not stav["vysledek"].get("shoda") else PLATNOST
    if not 0 <= ted - stav.get("cas", 0) < platnost:
        stav = {"cas": ted, "vysledek": zjisti()}  # i neúspěch: znovu až za hodinu
        try:
            uloz(stav)
        except OSError:
            pass
    vysledek = stav.get("vysledek")
    if not isinstance(vysledek, dict) or vysledek.get("shoda", True):
        return None
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": vyzva(vysledek)}}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
        vysledek = zpracuj(json.load(sys.stdin))
        if vysledek:
            print(json.dumps(vysledek, ensure_ascii=False))
    except Exception as chyba:
        zapis_chybu("instrukce", chyba)
    sys.exit(0)
