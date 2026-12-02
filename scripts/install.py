"""Nainstaluje agent-kit na tento počítač pro agenty mimo Claude Code (Codex a další).

Použití (z kořene agent-kitu): python -I scripts/install.py [--bez-pojistky]
Pouští se po sloučení PR, které mění global/, skills/, hooks/pojistka.py nebo scripts/uklid.py: kopie se sama neobnovuje.
- globální pravidla  global/AGENTS.md a složka global/podrobnosti/ → ~/.agents/ a ~/.codex/
- skills             skills/*         → ~/.agents/skills/ (sdílené umístění pro Codex a další agenty)
- pojistka           hooks/pojistka.py → ~/.agents/hooks/pojistka.py + PreToolUse v ~/.codex/hooks.json
- úklid procesů      scripts/uklid.py  → ~/.agents/scripts/uklid.py (ruční úklid sirotků; hook úklidu má jen Claude Code)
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


def kopiruj(zdroj, cil):
    os.makedirs(os.path.dirname(cil), exist_ok=True)
    if os.path.exists(cil) and not filecmp.cmp(zdroj, cil, shallow=False) and os.path.getsize(cil) > 0:
        shutil.copy2(cil, cil + ".bak")
    shutil.copy2(zdroj, cil)
    print("  ", cil)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("Globální pravidla:")
    soubory = ["AGENTS.md"] + [os.path.join("podrobnosti", n) for n in sorted(os.listdir(os.path.join(KIT, "global", "podrobnosti")))]
    for nazev in soubory:
        kopiruj(os.path.join(KIT, "global", nazev), os.path.join(AGENTS, nazev))
        if os.path.isdir(CODEX):
            kopiruj(os.path.join(KIT, "global", nazev), os.path.join(CODEX, nazev))

    print("Skills:")
    for nazev in sorted(os.listdir(os.path.join(KIT, "skills"))):
        cil = os.path.join(AGENTS, "skills", nazev)
        shutil.copytree(os.path.join(KIT, "skills", nazev), cil, dirs_exist_ok=True)
        print("  ", cil)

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
    print("Hotovo. Claude Code: plugin agent-kit@agent-kit.")


main()
