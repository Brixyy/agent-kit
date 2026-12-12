"""Kontrola verze pluginu v CI: python -I scripts/kontrola_verze.py [základ [čerstvá-main]]

Změna obsahu pluginu (OBSAH) musí zvýšit `version` v `.claude-plugin/plugin.json` proti základu
(výchozí HEAD^1: u PR v CI základní větev slučovacího commitu, na main předchozí commit). Claude Code
obnoví mezipaměť pluginu jen při změně verze, jinak sessions dostávají stará pravidla
(Brixyy/agent-kit#141).

Souběh: dvě PR, která obě zvýšila verzi na stejné číslo, projdou, když druhé běželo před sloučením
prvního (Brixyy/agent-kit#146 a #147, obě 2.47.0). Proto CI na konci běhu PR zavolá skript podruhé
s čerstvě stažené main (`čerstvá-main`): verze musí být vyšší i než ta. Co se mezi koncem běhu a sloučením
přesto vloudí, chytí běh na `push` do main (základ HEAD^1 = předchozí commit main): main zčervená a
zelená hlavní větev je první úkol koordinátora.

Návratový kód: 0 v pořádku, 1 chybí zvýšení verze, 2 chyba gitu.
Test: python -I tests/test_kontrola_verze.py
"""
import json
import os
import subprocess
import sys

PLUGIN = ".claude-plugin/plugin.json"
# Co Claude Code z pluginu používá: pravidla, hooky, skills, styl odpovědí, manifest
# a soubory, které čtou hooky: skript úklidu, semafor zátěže (hooks/semafor.py) a instrukce Cloudroomu
# (záložní kopie pro hooks/instrukce.py, review #310).
OBSAH = ("global/", "hooks/", "skills/", "output-styles/", ".claude-plugin/", "scripts/uklid.py", "scripts/zatez.py",
         "cloudroom/instrukce.md")


def klic(verze):
    return tuple(int(c) for c in verze.split("."))


def plugin(nazev):
    return nazev.startswith(OBSAH)


def posoudit(zmenene, stara, nova, cerstva=False):
    """Vrátí českou hlášku chyby, nebo None, když je verze v pořádku. `cerstva`: základem je čerstvá main."""
    pluginove = sorted(n for n in zmenene if plugin(n))
    if not pluginove or stara is None:  # beze změny pluginu nebo plugin.json v základu není
        return None
    if nova is not None and klic(nova) > klic(stara):
        return None
    ukazka = ", ".join(pluginove[:5]) + (f" a dalších {len(pluginove) - 5}" if len(pluginove) > 5 else "")
    return (f"Změna mění obsah pluginu ({ukazka}), ale nezvyšuje verzi v {PLUGIN} "
            f"(základ {stara}, teď {nova or 'chybí'}). Zvyš ji (oprava → poslední číslo, nové pravidlo "
            f"nebo skill → prostřední), jinak Claude Code nový obsah nestáhne. "
            + ("Čerstvá main už má stejnou nebo vyšší verzi (jiné PR bylo sloučeno dřív): srovnej větev s main "
               "(`git pull --no-rebase origin main`) a zvyš verzi na další volnou. " if cerstva else "")
            + "Pravidlo: README, „Úpravy, testy, verze“.")


def git(*argumenty):
    return subprocess.run(["git", *argumenty], capture_output=True, text=True, encoding="utf-8", check=True).stdout


def verze(ref):
    try:
        return str(json.loads(git("show", f"{ref}:{PLUGIN}"))["version"])
    except subprocess.CalledProcessError:  # soubor v tomto commitu není
        return None


def main(argv):
    zaklad = argv[1] if len(argv) > 1 else "HEAD^1"
    cerstva = argv[2] if len(argv) > 2 else None
    try:
        zmenene = [n for n in git("diff", "--name-only", "--no-renames", "-z", zaklad, "HEAD").split("\0") if n]
        hlaska = posoudit(zmenene, verze(zaklad), verze("HEAD"))
        if not hlaska and cerstva:  # co PR mění, se bere proti základu, verze se porovnává s čerstvou main
            hlaska = posoudit(zmenene, verze(cerstva), verze("HEAD"), cerstva=True)
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as e:
        print(f"Kontrolu verze nejde provést: {e}", file=sys.stderr)
        return 2
    if hlaska:
        print(("::error::" if os.environ.get("GITHUB_ACTIONS") else "CHYBA: ") + hlaska)
        return 1
    print("Verze pluginu v pořádku.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
