"""Stop: obrázek nebo soubor pro uživatele musí být ve zprávě vložený tak, aby ho Cloudroom zobrazil a šel otevřít.

Uživatel 3. 12. 2026: agent navrhne obrázky (varianty A, B, C), ale ve vlákně je nevidí ani neotevře; dostane
jen název souboru nebo cestu někam do počítače. Cloudroom zobrazí jen `![popis](<C:/absolutní/cesta.png>)`
a otevře jen `[název](<C:/absolutní/cesta>)` s lomítky `/` na soubor, který existuje.
Hook najde ve zprávě (mimo bloky kódu): obrázek nebo PDF jen jménem či cestou s `\\`, odkaz s relativní cestou
nebo na neexistující soubor a obrázek z dočasné složky (Temp, worktree se po práci maže). Zprávu vrátí jednou
agentovi s návodem; podruhé (stop_hook_active) pustí. Běží jen v Cloudroomu (ROOM_THREAD_ID). Při chybě pustí.
Test: python -I tests/test_obrazky.py
"""
import json
import os
import re
import sys
from urllib.parse import unquote
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spolecne import zapis_chybu  # noqa: E402

KOD = re.compile(r"(```|~~~).*?(\1|\Z)", re.S)
UKAZKA = re.compile(r"`[^`\n]*\]\([^`\n]*`")  # ukázka zápisu odkazu v `…`, ne skutečný odkaz
ODKAZ = re.compile(r"(!?)\[[^\]\n]*\]\(\s*(<[^>\n]*>|[^)\s]+)[^)\n]*\)")
SOUBOR = re.compile(r"[\w\\/:.\-]*[\w\-]\.(?:png|jpe?g|gif|webp|pdf)\b", re.I)  # bez svg: skoro vždy soubor v kódu
KODOVE = re.compile(r"^(?:\./)?(?:public|src|app)/", re.I)  # soubor webového projektu
WEB = re.compile(r"(?:https?://|www\.)\S+|(?<![\w/:.\\-])[\w-]+(?:\.[\w-]+)+/\S+|<img\b[^>]*>")  # adresa bez https:// a HTML značka
DOCASNE = re.compile(r"[\\/](?:temp|tmp|worktrees)[\\/]", re.I)
MAX = 5  # tolik nálezů stačí agentovi ukázat

DUVOD = (
    "Ve zprávě je obrázek nebo soubor, který uživatel ve vlákně Cloudroomu neuvidí ani neotevře: {nalezy}. "
    "Cloudroom zobrazí jen obrázek vložený jako `![popis](<C:/absolutní/cesta/soubor.png>)` a otevře jen odkaz "
    "`[název](<C:/absolutní/cesta>)`, vždy s lomítky `/` a na soubor, který existuje; v cloudu `![popis](</code/…>)`. "
    "Obrázky zkopíruj do složky vlákna (proměnná ROOM_THREAD_STORAGE), Temp a worktree se mažou. Napiš teď jen krátký "
    "doplněk: každý obrázek, který má uživatel vidět, vlož jednou, soubory jako odkaz; závěrečnou kartu nebo tabulku stylu, máš-li ji, dej na konec. Pokud jde "
    "jen o soubor v kódu, který uživatel vidět nemá, napiš jen „Obrázky nejsou potřeba.“"
)


def misto(cesta):
    """Kam vede místní cesta z odkazu: bez `<>`, `%20`, kotvy `#…` a čísla řádku `:12`."""
    cesta = unquote(cesta.strip("<>").strip()).split("#")[0]
    return re.sub(r"(:\d+){1,2}$", "", cesta)


def v_slozce_vlakna(cesta):
    """Složka vlákna (ROOM_THREAD_STORAGE) se nemaže, i kdyby ležela pod /tmp."""
    slozka = os.environ.get("ROOM_THREAD_STORAGE", "").replace("\\", "/").rstrip("/").lower()
    return bool(slozka) and cesta.replace("\\", "/").lower().startswith(slozka + "/")


def jmeno(cesta):
    return os.path.basename(cesta.replace("\\", "/")).lower()


def nalezy(text):
    text = UKAZKA.sub("", KOD.sub("", text))
    vysledek = []
    for obrazek, cil in ODKAZ.findall(text):
        cesta = misto(cil)
        mistni = re.match(r"^[A-Za-z]:[\\/]", cesta) or cesta.startswith("/")
        if not mistni:
            if re.match(r"^[A-Za-z][\w+.-]+:", cesta) or not cesta or cesta.startswith("#"):
                continue  # https:, mailto:, kotva
            vysledek.append(f"`{cesta}` (relativní cesta)")
        elif "\\" in cesta:
            vysledek.append(f"`{cesta}` (zpětná lomítka)")
        elif not os.path.exists(cesta):
            vysledek.append(f"`{cesta}` (soubor neexistuje)")
        elif obrazek and DOCASNE.search(cesta) and not v_slozce_vlakna(cesta):
            vysledek.append(f"`{cesta}` (dočasná složka)")
    vlozene = {jmeno(misto(c)) for _, c in ODKAZ.findall(text)}  # jméno vedle vloženého obrázku nevadí
    zbytek = WEB.sub("", ODKAZ.sub("", text))
    for s in dict.fromkeys(SOUBOR.findall(zbytek)):
        if not any(v == jmeno(s) or v.endswith(" " + jmeno(s)) for v in vlozene) and not KODOVE.match(s):  # jméno s mezerou
            vysledek.append(f"`{s}` (jen název nebo cesta v textu)")
    return vysledek


def rozhodni(vstup, v_cloudroomu=True):
    if vstup.get("stop_hook_active") or not v_cloudroomu:
        return None
    zprava = vstup.get("last_assistant_message")
    if not isinstance(zprava, str):
        return None
    chyby = nalezy(zprava)
    if not chyby:
        return None
    return {"decision": "block", "reason": DUVOD.format(nalezy=", ".join(chyby[:MAX]))}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
        vysledek = rozhodni(json.load(sys.stdin), bool(os.environ.get("ROOM_THREAD_ID")))
        if vysledek:
            print(json.dumps(vysledek, ensure_ascii=False))
    except Exception as chyba:
        zapis_chybu("obrazky", chyba)
    sys.exit(0)
