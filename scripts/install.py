"""Nainstaluje agent-kit na tento počítač pro agenty mimo Claude Code (Codex a další).

Použití (z kořene agent-kitu): python -I scripts/install.py [--bez-pojistky]
Pouští se po sloučení PR, které mění global/, skills/, hooks/pojistka.py, scripts/uklid.py nebo scripts/uklid_lokalni.py:
kopie se sama neobnovuje.
- globální pravidla  global/AGENTS.md a složka global/podrobnosti/ → ~/.agents/ a ~/.codex/
- skills             skills/*         → ~/.agents/skills/ (sdílené umístění pro Codex a další agenty);
                     skilly, které agent-kit dřív nainstaloval a v repu už nejsou, se smažou (seznam nainstalovaných je
                     v ~/.agents/.agent-kit-skilly.json, cizí skilly zůstanou)
- pojistka           hooks/pojistka.py → ~/.agents/hooks/pojistka.py + PreToolUse v ~/.codex/hooks.json
- úklid procesů      scripts/uklid.py  → ~/.agents/scripts/uklid.py (ruční úklid sirotků; hook úklidu má jen Claude Code)
- karta shrnutí     scripts/karta.py  → ~/.agents/scripts/karta.py (konec odpovědi ve stylu „Pro tebe“)
- úklid větví a kopií scripts/uklid_lokalni.py → ~/.agents/scripts/uklid_lokalni.py (lokální větve a staré pracovní kopie)
--bez-pojistky vynechá pojistku a hook Codexu (cloud sandbox Cloudroomu, cloudroom/sandbox.sh:
potvrzení důvěry k hooku by tam nikdo neodklikl).
Claude Code dostává totéž přes plugin agent-kit@agent-kit (marketplace Brixyy/agent-kit).
Existující soubory s jiným obsahem nejdřív zazálohuje jako *.bak. Opakované spuštění je bezpečné.
"""
import filecmp
import json
import os
import shutil
import sys

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
AGENTS = os.path.join(HOME, ".agents")
CODEX = os.path.join(HOME, ".codex")
ZNACKA = os.path.join(AGENTS, ".agent-kit-skilly.json")
# Skilly zrušené dřív, než instalace začala zapisovat značku: název → začátek description (poznáme tak kopii z agent-kitu).
ZRUSENE = {"predavka": "Předávka ", "rozhodnuti": "Vypiš rozhodnutí z aktuální práce"}


def kopiruj(zdroj, cil):
    os.makedirs(os.path.dirname(cil), exist_ok=True)
    if os.path.exists(cil) and not filecmp.cmp(zdroj, cil, shallow=False) and os.path.getsize(cil) > 0:
        shutil.copy2(cil, cil + ".bak")
    shutil.copy2(zdroj, cil)
    print("  ", cil)


def hlavicka(soubor):
    """name a description z hlavičky SKILL.md (prázdné, když chybí)."""
    udaje = {}
    try:
        with open(soubor, encoding="utf-8") as f:
            radky = f.read().splitlines()
    except (OSError, ValueError):
        return udaje
    if radky and radky[0].strip() == "---":
        for radek in radky[1:]:
            if radek.strip() == "---":
                break
            klic, _, hodnota = radek.partition(":")
            udaje[klic.strip()] = hodnota.strip()
    return udaje


def smaz(cil):
    """Smaže složku skillu; odkaz (symlink, junction) a chybu mazání jen vypíše, instalace tím nepadne."""
    if os.path.islink(cil) or (hasattr(os.path, "isjunction") and os.path.isjunction(cil)):
        print("   přeskočeno (odkaz, ne složka skillu):", cil)
        return
    try:
        shutil.rmtree(cil)
        print("   smazáno (zrušený skill agent-kitu):", cil)
    except OSError as e:
        print("   nepodařilo se smazat", cil, "-", e)


def smaz_zrusene(skilly, v_repu):
    """Smaže skilly, které agent-kit dřív nainstaloval (značka) nebo zrušil před značkou (ZRUSENE) a v repu už nejsou."""
    try:
        with open(ZNACKA, encoding="utf-8") as f:
            drive = json.load(f).get("skills", [])
    except (OSError, ValueError, AttributeError):
        drive = []
    drive = [n for n in drive if isinstance(n, str)] if isinstance(drive, list) else []
    for nazev in drive:
        cil = os.path.join(skilly, nazev)
        if nazev not in v_repu and nazev == os.path.basename(nazev) and nazev not in ("", ".", "..") and os.path.isdir(cil):
            smaz(cil)
    for nazev, popis in ZRUSENE.items():
        cil = os.path.join(skilly, nazev)
        h = hlavicka(os.path.join(cil, "SKILL.md"))
        if nazev not in v_repu and h.get("name") == nazev and h.get("description", "").startswith(popis):
            smaz(cil)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("Globální pravidla:")
    soubory = ["AGENTS.md"] + [os.path.join("podrobnosti", n) for n in sorted(os.listdir(os.path.join(KIT, "global", "podrobnosti")))]
    for nazev in soubory:
        kopiruj(os.path.join(KIT, "global", nazev), os.path.join(AGENTS, nazev))
        if os.path.isdir(CODEX):
            kopiruj(os.path.join(KIT, "global", nazev), os.path.join(CODEX, nazev))

    print("Skills:")
    v_repu = sorted(os.listdir(os.path.join(KIT, "skills")))
    for nazev in v_repu:
        cil = os.path.join(AGENTS, "skills", nazev)
        shutil.copytree(os.path.join(KIT, "skills", nazev), cil, dirs_exist_ok=True)
        print("  ", cil)
    smaz_zrusene(os.path.join(AGENTS, "skills"), v_repu)
    with open(ZNACKA, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"skills": v_repu}, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print("Karta shrnutí:")
    kopiruj(os.path.join(KIT, "scripts", "karta.py"), os.path.join(AGENTS, "scripts", "karta.py"))
    if "--bez-pojistky" in sys.argv[1:]:
        print("Pojistka: vynechána (--bez-pojistky).")
        print("Hotovo. Claude Code: plugin agent-kit@agent-kit.")
        return
    print("Pojistka:")
    pojistka = os.path.join(AGENTS, "hooks", "pojistka.py")
    kopiruj(os.path.join(KIT, "hooks", "pojistka.py"), pojistka)
    if os.path.isdir(CODEX):
        cesta = os.path.join(CODEX, "hooks.json")
        try:
            with open(cesta, encoding="utf-8") as f:
                nastaveni = json.load(f)
        except (OSError, ValueError):
            nastaveni = {}
        prikaz = f'python -I "{pojistka}" --exit-code'
        skupiny = nastaveni.setdefault("hooks", {}).setdefault("PreToolUse", [])
        if not any("pojistka.py" in json.dumps(s) for s in skupiny):
            skupiny.append({"matcher": ".*", "hooks": [{"type": "command", "command": prikaz, "timeout": 10}]})
            with open(cesta, "w", encoding="utf-8", newline="\n") as f:
                json.dump(nastaveni, f, ensure_ascii=False, indent=2)
                f.write("\n")
        print("  ", cesta, "(Codex se při dalším spuštění zeptá, jestli hooku důvěřuje)")
    print("Úklid procesů:")
    kopiruj(os.path.join(KIT, "scripts", "uklid.py"), os.path.join(AGENTS, "scripts", "uklid.py"))
    print("Úklid větví a pracovních kopií:")
    kopiruj(os.path.join(KIT, "scripts", "uklid_lokalni.py"), os.path.join(AGENTS, "scripts", "uklid_lokalni.py"))
    print("Hotovo. Claude Code: plugin agent-kit@agent-kit.")


main()
