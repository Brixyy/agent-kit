"""PreToolUse (Bash i PowerShell): zastaví budík `room-cli wake` na později než za hodinu.

Pravidlo (global/podrobnosti/rutiny.md, „Nic odloženého neváže na session“; Brixyy/agent-kit#208,
Brixyy/asistent#462): `room-cli wake` budí jen vlákno, které ho nastavilo, a s archivací vlákna zmizí.
Agenti ho přesto nastavovali na kontrolu za hodiny nebo na druhý den (5× za 2 dny). Hook proto zastaví
`room-cli wake`, když:
- odklad je delší než 60 minut (`90m`, `2h`, `1h30m`, `1d`), nebo
- je zadaný pevný čas či datum (`19:00`, `2026-12-05T09:00`, `tomorrow`, `zítra`).
Krátké odklady (`2m`, `30m`, `1h`) projdou. Stejně zastaví jednorázový Loop (`room-cli loop create --at/--in`)
bez `--new-thread` nebo s `--same-thread`/`--target-thread`: ten by vzbudil toto vlákno, a to by pak nešlo
archivovat (Brixyy/agent-kit#317). Výjimka: vlákno, které spustil Loop (`originPluginId` = `automations`),
budík na déle smí: Cloudroom mu Loop založit nedovolí („Automation-spawned threads cannot create automations“)
a samo je samostatnou kontrolou, ne pracovním vláknem uživatele (audit budíků 4. 12. 2026). Zastavení nejde potvrdit souborem jako u pojistky: správná cesta
je jednorázový Loop v novém vlákně, ne výjimka. Odklad v proměnné (`$ODKLAD`) hook neověří a pustí.
Příkazy rozebere společný rozbor shellu (spolecne.prikazy, audit Brixyy/agent-kit#275, krok 4): volání na místě
příkazu (i `& $env:ROOM_CLI_CMD wake`, `room-cli.cmd wake`, cesta k programu, `sh -c "…"`); text v uvozovkách,
v těle heredocu, v PowerShell here-stringu nebo jako argument jiného příkazu (echo, git commit, gh pr create) se nehlídá.

Stejný hook volá i semafor zátěže PC (hooks/semafor.py, Brixyy/agent-kit#368): `room-cli thread spawn` bez
`--machine cloud` při červené zastaví, při žluté a u těžkého příkazu při červené jen upozorní.

Výstup: Claude Code dostane JSON s permissionDecision. S argumentem --exit-code se zákaz hlásí kódem 2
a důvodem na stderr. Test: python -I tests/test_budik.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from semafor import odpoved as semafor  # noqa: E402
from spolecne import prikazy, spust  # noqa: E402

EXIT_KOD = "--exit-code" in sys.argv
LIMIT_MIN = 60
LIMIT_ROOM_CLI_S = 2  # dotaz na vlákno; hook má limit 5 s (rezerva na start Pythonu a taskkill)

# Program v proměnné: $ROOM_CLI, ${ROOM_CLI}, $env:ROOM_CLI_CMD (room-cli s cestou a příponou pozná nazev_programu).
PROGRAM_V_PROMENNE = re.compile(r"\$\{?(env:)?ROOM_CLI(_CMD)?\}?", re.I)
# Odklad: nápověda `room-cli wake --help` uvádí `5m`, `2h`, `24h`; hook toleruje i `1h30m`, `1.5h`, `30s`, `1d`,
# `2 hours` (kdyby je room-cli přijal, nad hodinu se zastaví také).
CAST = r"(\d+(?:\.\d+)?)[ \t]*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|w)"
ODKLAD = re.compile(r"(?:" + CAST + r")+", re.I)
MINUTY = {"s": 1 / 60, "m": 1, "h": 60, "d": 24 * 60, "w": 7 * 24 * 60}

DUVOD = (
    "Budík `room-cli wake` {co} se zastavil: budí jen toto vlákno a s jeho archivací zmizí. "
    "Kontrola za déle než hodinu (po sloučení, po nasazení, „zítra ráno“) je jednorázový Loop v novém vlákně: "
    "`room-cli loop create --project \"$ROOM_PROJECT_ID\" --name <název> --new-thread --at <čas>` "
    "nebo `--in <za jak dlouho>`, zadání do `--prompt-file` (global/podrobnosti/rutiny.md, Jednorázová kontrola). "
    "`room-cli wake` jen na čekání v rozpracované práci do ~1 h (`2m`, `30m`, `1h`)."
)
DUVOD_LOOP = (
    "Jednorázový Loop {co} se zastavil: vzbudil by toto vlákno, takže by kontrola zůstala vázaná na session "
    "a vlákno by nešlo archivovat. Odložená kontrola běží v novém vlákně: přidej `--new-thread` "
    "(bez `--same-thread` a `--target-thread`), tedy `room-cli loop create --project \"$ROOM_PROJECT_ID\" "
    "--name <název> --new-thread --at <čas>` nebo `--in <za jak dlouho>` (global/podrobnosti/rutiny.md, "
    "Jednorázová kontrola bez ptaní)."
)


def minuty(kdy):
    """Odklad v minutách, nebo None, když to není odklad (pevný čas, datum, slovo)."""
    if not ODKLAD.fullmatch(kdy):
        return None
    return sum(float(c) * MINUTY[j[0].lower()] for c, j in re.findall(CAST, kdy, re.I))


def riziko(prikaz, ps=False):
    """Důvod zákazu (budík na 2h nebo pevný čas, jednorázový Loop bez nového vlákna), nebo None. Příkazy rozebere
    společný rozbor shellu (spolecne.prikazy), stejný jako v pojistce."""
    for p in prikazy(prikaz, ps):
        if not p.slova or not (p.program == "room-cli" or PROGRAM_V_PROMENNE.fullmatch(p.slova[0][0])):
            continue
        slova = [s for s in p.argumenty if not s[0].startswith("-")]
        prepinace = {s.split("=", 1)[0] for s, _ in p.argumenty if s.startswith("--")}
        napoveda = any(s in ("--help", "-h") for s, _ in p.argumenty)
        if [s for s, _ in slova[:2]] in (["loop", "create"], ["automation", "create"]) and prepinace & {"--at", "--in"} \
                and not napoveda:
            if spatne := prepinace & {"--same-thread", "--target-thread"}:
                return DUVOD_LOOP.format(co="s " + ", ".join(sorted(spatne)))
            if "--new-thread" not in prepinace:
                return DUVOD_LOOP.format(co="bez --new-thread")
            continue
        if not slova or slova[0][0] != "wake":
            continue
        kdy, prom = slova[1] if len(slova) > 1 else ("", False)
        if not kdy or prom:
            continue  # bez času (nápověda, chyba) nebo odklad v proměnné: nejde ověřit
        min_ = minuty(kdy)
        if min_ is None:
            return DUVOD.format(co=f"s časem „{kdy}“ (pevný čas, datum nebo neznámý formát)")
        if min_ > LIMIT_MIN:
            return DUVOD.format(co=f"na {kdy}")
    return None


def z_loopu(vlakno):
    """Spustil vlákno Loop? `vlakno` je odpověď `room-cli thread show <id> --json`."""
    t = vlakno.get("thread") if isinstance(vlakno, dict) else None
    return isinstance(t, dict) and t.get("originPluginId") == "automations"


def vlakno_z_loopu():
    """Je toto vlákno spuštěné Loopem? Při chybě, bez room-cli nebo po 2 s False (budík se zastaví jako jinde).
    Na Windows room-cli.cmd spouští node, který drží roury i po zabití cmd: zabije se celý strom, jinak by hook
    přesáhl svůj limit 5 s a Claude Code by budík pustil (review PR #211). Plugin `automations` zakládá i vlákna
    skenů (Workflow scan, Cyber scan); i v nich by delší budík prošel, dopad je jen budík (review PR #211)."""
    vlakno = os.environ.get("ROOM_THREAD_ID")
    if not vlakno:
        return False
    vystup = spust(["room-cli", "thread", "show", vlakno, "--json"], LIMIT_ROOM_CLI_S)
    try:
        return vystup is not None and z_loopu(json.loads(vystup))
    except ValueError:
        return False


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        data = json.load(sys.stdin)
    except ValueError:
        sys.exit(0)
    vstup = data.get("tool_input") if isinstance(data, dict) else None
    prikaz = vstup.get("command") if isinstance(vstup, dict) else None
    if not isinstance(prikaz, str):
        sys.exit(0)
    ps = data.get("tool_name") == "PowerShell"
    duvod = riziko(prikaz, ps)
    if duvod is None or vlakno_z_loopu():
        stav = semafor(prikaz, ps)
        if stav is None:
            sys.exit(0)
        vystup = stav["hookSpecificOutput"]
        if EXIT_KOD:
            print(vystup.get("permissionDecisionReason") or stav["systemMessage"], file=sys.stderr)
            sys.exit(2 if vystup.get("permissionDecision") == "deny" else 0)
        print(json.dumps(stav, ensure_ascii=False))
        sys.exit(0)
    if EXIT_KOD:
        print(duvod, file=sys.stderr)
        sys.exit(2)
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": duvod,
    }}, ensure_ascii=False))


if __name__ == "__main__":
    main()
