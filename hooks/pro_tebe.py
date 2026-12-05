"""Stop: delší závěrečná zpráva musí končit tabulkou s řádky ✅ Výsledek, 👉 Na tobě, 💡 Příležitost, ⏳ Dělám dál a 📦 Archivace; buňka nejvýš BUNKA znaků a nad ní nejvýš NAD znaků prostého textu (output style `pro-tebe`).

Uživatel 14. 11. 2026 (Brixyy/agent-kit#31): v session je moc obsahu a část „pro mě“ zapadne.
Uživatel 5. 12. 2026: odpověď je jen tabulka; text nad ní (kromě obrázku, vizuálu a bloku kódu) delší než NAD znaků vrátí,
protože ho uživatel četl dvakrát („musím číst stejně oboje dvoje“). Výsledek smí být delší (BUNKA_VYSLEDEK, body přes `<br>`).
Jen když je zapnutý styl STYL: zprávu delší než LIMIT znaků bez těchto řádků na konci vrátí jednou agentovi,
aby tabulku na konci doplnil (bez opakování podrobností). Zpráva začínající kódem nebo JSON projde.
Podruhé (stop_hook_active) už pustí, aby se agent nezacyklil. Při jakékoli chybě pustí.
Nastavení stylu se čte z CLAUDE_CONFIG_DIR (Cloudroom dává každému účtu vlastní složku), jinak z ~/.claude.
Test: python -I tests/test_pro_tebe.py
"""
import json
import os
import sys

LIMIT = 500  # kratší odpověď (krátká otázka, potvrzení) tabulku na konci nepotřebuje
KONEC = 7  # tolik posledních neprázdných řádků se hledá (záhlaví, oddělovač, ✅, 👉, 💡, ⏳, 📦)
BUNKA = 250  # nejdelší text buňky; uživatel čte jen tabulku, chce v ní krátké věty (2. 12. 2026)
BUNKA_VYSLEDEK = 500  # ✅ Výsledek nese celou odpověď: až 3 krátké body oddělené `<br>` (5. 12. 2026)
NAD = 200  # nejvýš tolik znaků prostého textu nad tabulkou (jedna krátká věta); obrázky, vizuály a bloky kódu se nepočítají
ZNAKY = ("✅", "👉", "💡", "⏳", "📦")  # 📦 Archivace vždy „ano/ne + proč“ (uživatel 3. 12. 2026: řádek často chyběl)
STYL = "agent-kit:Pro tebe"  # hodnota outputStyle; jinde (cloudové rutiny, jiný styl) hook nic nevynucuje

DUVOD = (
    "Závěrečná zpráva nekončí tabulkou stylu. Napiš teď jen krátký doplněk: prázdný řádek, záhlaví `| | |` "
    "a `|---|---|`, pak řádky `| ✅ **Výsledek** | … |` (co se stalo a kde to uvidí), `| 👉 **Na tobě** | … |` (co čeká na uživatele, nebo „nic“), "
    "`| 💡 **Příležitost** | … |` (nebo „nic“), `| ⏳ **Dělám dál** | … |` (konkrétní běžící věc a na co se čeká, nebo „nic“) a "
    "`| 📦 **Archivace** | … |` („ano: <proč>“, nebo „ne: <co ještě chybí>“). Každá buňka nejvýš dvě krátké "
    "věty, ✅ Výsledek až 3 krátké body oddělené `<br>`. Shrň do buněk vše, co má uživatel vědět; text nad tabulkou neopakuj. Nic dalšího nedělej."
)
DUVOD_DELKA = (
    "Buňka závěrečné tabulky je delší než " + str(BUNKA) + " znaků. Napiš teď jen tabulku znovu (záhlaví `| | |`, "
    "`|---|---|` a řádky ✅ Výsledek, 👉 Na tobě, 💡 Příležitost, ⏳ Dělám dál, 📦 Archivace), každou buňku nejvýš dvěma krátkými "
    "větami, ✅ Výsledek nejvýš " + str(BUNKA_VYSLEDEK) + " znaků (až 3 krátké body oddělené `<br>`). Nic dalšího nedělej."
)
DUVOD_NAD = (
    "Nad závěrečnou tabulkou je prostý text; uživatel čte jen tabulku a jinak čte všechno dvakrát. Napiš teď odpověď "
    "znovu jen jako tabulku (záhlaví `| | |`, `|---|---|` a řádky ✅ Výsledek, 👉 Na tobě, 💡 Příležitost, ⏳ Dělám dál, "
    "📦 Archivace): obsah textu přesuň do ✅ Výsledek jako až 3 krátké body oddělené `<br>`. Obrázek nebo vizuál nad "
    "tabulkou nech. Nic dalšího nedělej."
)


def slozka_nastaveni():
    """Složka uživatelského nastavení Claude Code: CLAUDE_CONFIG_DIR (Cloudroom dává každému účtu vlastní), jinak ~/.claude."""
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


def ma_ramecek(text):
    radky = [r.strip() for r in text.splitlines() if r.strip()]
    konec = [r.lstrip("|* ") for r in radky[-KONEC:] if r.startswith("|")]
    oddelovac = any(r.startswith(("---", ":--")) for r in konec)  # bez něj Markdown tabulku nevykreslí
    if oddelovac and all(any(r.startswith(z) for r in konec) for z in ZNAKY):
        return True
    for radek in text.splitlines():
        radek = radek.strip()
        if radek:
            return radek.startswith(("```", "{", "["))
    return False


def dlouha_bunka(text):
    """Má některý řádek závěrečné tabulky (✅ 👉 💡 ⏳ 📦) text delší než BUNKA (✅ Výsledek BUNKA_VYSLEDEK)?"""
    radky = [r.strip() for r in text.splitlines() if r.strip()][-KONEC:]
    for r in radky:
        bunky = [b.strip() for b in r.strip("|").split("|")]
        if len(bunky) < 2 or not bunky[0].lstrip("* ").startswith(ZNAKY):
            continue
        limit = BUNKA_VYSLEDEK if bunky[0].lstrip("* ").startswith("✅") else BUNKA
        if len("|".join(bunky[1:])) > limit:
            return True
    return False


def text_nad(text):
    """Délka prostého textu mimo tabulky (nad i pod nimi); bloky kódu, obrázky (`![`), vizuály (`::`) a HTML se nepočítají."""
    delka, plot = 0, None
    for r in text.splitlines():
        r = r.strip()
        if plot is None and r.startswith(("```", "~~~")):
            plot = r[: len(r) - len(r.lstrip(r[0]))]  # otevírací plot (``` nebo ````, ~~~); zavírá jen stejný
            continue
        if plot is not None:
            if r.startswith(plot) and r.strip(plot[0]) == "":
                plot = None
            continue
        if not r or r.startswith(("|", "![", "::", "<")):
            continue
        delka += len(r)
    return delka


def rozhodni(vstup, styl=None):
    if vstup.get("stop_hook_active") or styl != STYL:
        return None
    zprava = vstup.get("last_assistant_message")
    if not isinstance(zprava, str) or len(zprava) < LIMIT:
        return None
    if not ma_ramecek(zprava):
        return {"decision": "block", "reason": DUVOD}
    if dlouha_bunka(zprava):
        return {"decision": "block", "reason": DUVOD_DELKA}
    ma_tabulku = any(r.strip().startswith("|") for r in zprava.splitlines()[-KONEC - 3:])
    if ma_tabulku and text_nad(zprava) > NAD:
        return {"decision": "block", "reason": DUVOD_NAD}
    return None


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
