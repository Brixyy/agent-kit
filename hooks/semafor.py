"""Semafor zátěže počítače před Local vláknem a těžkým příkazem (jen Windows); volá ho hook budik.py.

Pravidlo (global/podrobnosti/orchestrace.md, „Kde vlákno běží“; Brixyy/agent-kit#368): před Local dítětem
semafor (scripts/zatez.py), červená → Cloud vlákno nebo počkat. Hook:
- `room-cli thread spawn` bez `--machine cloud` při červené zastaví („PC je přetížené (…), pusť dítě
  v cloudu nebo počkej“), při žluté pustí s upozorněním;
- těžký lokální příkaz (celá sada testů, build: `npm test`, `npm run build`, `pytest`, `vitest`, `next build`,
  `cargo build`…) při červené pustí s upozorněním.
Měří se jen u těchto příkazů (vzorek CPU VZOREK_S); ostatní příkazy se jen rozeberou. Selhání měření nic
neblokuje (zápis do ~/.agents/logs/hooky.log). Mimo Windows (Cloud vlákno) hook nic nedělá: měřil by
sandbox, ne počítač uživatele. Příkazy rozebere společný rozbor shellu (spolecne.prikazy), stejně jako budík.
Zastavení nejde potvrdit souborem: správná cesta je `--machine cloud`, nebo počkat (`room-cli wake 15m`).

Registrace: PreToolUse Bash|PowerShell jde přes už registrovaný hook budik.py (limit 5 s; měření trvá
VZOREK_S + ~0,1 s), ne vlastní položkou v seznamu hooků. Výstup: JSON pro Claude Code (permissionDecision
deny, nebo additionalContext s upozorněním).
Test: python -I tests/test_semafor.py
"""
import os
import re
import sys

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.join(KIT, "scripts"))
from spolecne import prikazy, zapis_chybu  # noqa: E402

VZOREK_S = 1.5  # hook budik.py má limit 5 s

PROGRAM_V_PROMENNE = re.compile(r"\$\{?(env:)?ROOM_CLI(_CMD)?\}?", re.I)
SPRAVCI = {"npm", "pnpm", "yarn", "bun"}
SKRIPTY = re.compile(r"^(build|test|e2e)(:.*)?$")  # npm run build, npm run test:all, e2e
TEZKE = {"pytest", "vitest", "jest", "tox"}
PODPRIKAZY = {"next": {"build"}, "vite": {"build"}, "cargo": {"build", "test"}, "go": {"build", "test"},
              "dotnet": {"build", "test"}, "playwright": {"test"}, "gradle": {"build", "test"},
              "mvn": {"package", "test", "verify"}}

STOP = ("PC je přetížené ({duvod}), pusť dítě v cloudu nebo počkej. Cloud: přidej `--machine cloud "
        "--base-branch <pushnutá větev>` (nejdřív push); počkat: `room-cli wake 15m` a semafor znovu "
        "(`python -I scripts/zatez.py`). Pravidlo: global/podrobnosti/orchestrace.md, Kde vlákno běží.")
POZOR_SPAWN = ("Semafor zátěže PC je žlutý ({duvod}). Local dítě se spouští, ale další raději v cloudu "
               "(`--machine cloud`).")
POZOR_TEZKE = ("PC je přetížené ({duvod}). Těžký příkaz (celé testy, build) teď lokálně nepouštěj: nech ho na CI, "
               "nebo pusť jen cílené testy změněných částí (global/podrobnosti/cekani-a-rychlost.md).")


def _je_room_cli(p):
    return p.slova and (p.program == "room-cli" or PROGRAM_V_PROMENNE.fullmatch(p.slova[0][0]))


def druh(prikaz, ps=False):
    """'spawn' (Local vlákno), 'tezke' (celé testy, build), nebo None."""
    vysledek = None
    for p in prikazy(prikaz, ps):
        if not p.slova:
            continue
        argumenty = [s for s, _ in p.argumenty]
        slova = [s for s in argumenty if not s.startswith("-")]
        if _je_room_cli(p):
            if slova[:2] != ["thread", "spawn"] or {"--help", "-h"} & set(argumenty):
                continue
            stroj = next((argumenty[i + 1] for i, s in enumerate(argumenty[:-1]) if s == "--machine"), None)
            stroj = stroj or next((s.split("=", 1)[1] for s in argumenty if s.startswith("--machine=")), "")
            if stroj.strip("'\"").lower() != "cloud":
                return "spawn"
            continue
        program = p.program
        if program in ("python", "python3", "py") and argumenty[:1] == ["-m"] and len(argumenty) > 1:
            program, slova = argumenty[1], [s for s in argumenty[2:] if not s.startswith("-")]
        if program in ("npx", "pnpx", "bunx") and slova:
            program, slova = slova[0], slova[1:]
        if program in SPRAVCI:
            if slova[:1] == ["run"]:
                slova = slova[1:]
            if slova and SKRIPTY.match(slova[0]):
                vysledek = "tezke"
        elif program in TEZKE or (slova[:1] and slova[0] in PODPRIKAZY.get(program, ())):
            vysledek = "tezke"
    return vysledek


def rozhodni(druh_prikazu, mereni):
    """JSON odpověď hooku podle druhu příkazu a měření (slovník ze zatez.zmer), nebo None."""
    duvod = "; ".join(mereni["duvody"])
    if druh_prikazu == "spawn" and mereni["stav"] == "cervena":
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": STOP.format(duvod=duvod)}}
    if druh_prikazu == "spawn" and mereni["stav"] == "zluta":
        text = POZOR_SPAWN.format(duvod=duvod)
    elif druh_prikazu == "tezke" and mereni["stav"] == "cervena":
        text = POZOR_TEZKE.format(duvod=duvod)
    else:
        return None
    return {"systemMessage": text, "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}


def odpoved(prikaz, ps=False, zmer=None):
    """JSON odpověď hooku pro příkaz, nebo None. Mimo Windows nic; chyba měření jde do logu a nic neblokuje.
    `zmer` jen pro testy (jinak zatez.zmer)."""
    if os.name != "nt" and zmer is None:
        return None
    druh_prikazu = druh(prikaz, ps)
    if not druh_prikazu:
        return None
    try:
        if zmer is None:
            from zatez import zmer
        return rozhodni(druh_prikazu, zmer(VZOREK_S))
    except Exception as chyba:  # noqa: BLE001 – semafor nesmí rozbít práci; rozbitá kontrola ale nemlčí
        zapis_chybu("semafor", chyba)
        return None
