"""PreToolUse (Bash i PowerShell): zastaví budík `room-cli wake` na později než za hodinu.

Pravidlo (global/podrobnosti/rutiny.md, „Nic odloženého neváže na session“; Brixyy/agent-kit#208,
Brixyy/asistent#462): `room-cli wake` budí jen vlákno, které ho nastavilo, a s archivací vlákna zmizí.
Agenti ho přesto nastavovali na kontrolu za hodiny nebo na druhý den (5× za 2 dny). Hook proto zastaví
`room-cli wake`, když:
- odklad je delší než 60 minut (`90m`, `2h`, `1h30m`, `1d`), nebo
- je zadaný pevný čas či datum (`19:00`, `2026-12-05T09:00`, `tomorrow`, `zítra`).
Krátké odklady (`2m`, `30m`, `1h`) projdou. Zastavení nejde potvrdit souborem jako u pojistky: správná cesta
je jednorázový Loop v novém vlákně, ne výjimka. Odklad v proměnné (`$ODKLAD`) hook neověří a pustí.
Volání se pozná na místě příkazu (i `& $env:ROOM_CLI_CMD wake`, `room-cli.cmd wake`, cesta k programu);
text v uvozovkách, v těle heredocu nebo jako argument jiného příkazu (echo, gh pr create) se nehlídá.
Hook chytá běžnou chybu agenta, ne záměrné obcházení (`sh -c "room-cli wake 2h"` projde).

Výstup: Claude Code dostane JSON s permissionDecision. S argumentem --exit-code se zákaz hlásí kódem 2
a důvodem na stderr. Test: python -I tests/test_budik.py
"""
import json
import re
import sys

EXIT_KOD = "--exit-code" in sys.argv
LIMIT_MIN = 60

# Program: room-cli (i .cmd, .exe, s cestou, v uvozovkách) nebo proměnná $ROOM_CLI, ${ROOM_CLI}, $env:ROOM_CLI_CMD.
PROGRAM = (r"[\"']?(?:[^\s\"'|;&<>()]*[\\/])?room-cli(?:\.cmd|\.exe)?[\"']?"
           r"|[\"']?\$\{?(?:env:)?ROOM_CLI(?:_CMD)?\}?[\"']?")
# Příkaz stojí na začátku, za ; & | ( { ` nebo novým řádkem; před ním může být & (PowerShell), přiřazení
# proměnné a obálky (nohup, time, sudo, env, call).
VOLANI = re.compile(
    r"(?:^|(?<=[;&|(`{\n]))[ \t]*"
    r"(?:(?:&|\.)[ \t]+)?"
    r"(?:\$?\w+(?::\w+)?=\S*[ \t]+|(?:nohup|time|command|exec|sudo|env|call|start)[ \t]+)*"
    r"(?:" + PROGRAM + r")"
    r"(?:[ \t]+-[\w-]+(?:=\S+)?)*[ \t]+wake(?=[ \t]|$)"
    r"[ \t]*(?P<kdy>\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|<>()]+)?",
    re.I | re.M,
)
HEREDOC = re.compile(r"<<-?[ \t]*(?P<q>[\"']?)(?P<znacka>\w+)(?P=q)[^\n]*\n(?:.*\n)*?[ \t]*(?P=znacka)[ \t]*(?:\n|$)")
# Odklad: 5m, 2h, 90m, 1h30m, 1.5h, 30s, 1d, 2 hours (jednotky jako v room-cli: s, m, h, d, w).
CAST = r"(\d+(?:\.\d+)?)[ \t]*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|w)"
ODKLAD = re.compile(r"(?:" + CAST + r")+", re.I)
MINUTY = {"s": 1 / 60, "m": 1, "h": 60, "d": 24 * 60, "w": 7 * 24 * 60}

DUVOD = (
    "Budík `room-cli wake` {co} se zastavil: budí jen toto vlákno a s jeho archivací zmizí. "
    "Kontrola za déle než hodinu (po sloučení, po nasazení, „zítra ráno“) je jednorázový Loop v novém vlákně: "
    "`room-cli loop create --cloud --new-thread --at <čas>` nebo `--in <za jak dlouho>`, "
    "zadání do `--prompt-file` (global/podrobnosti/rutiny.md, Jednorázová kontrola). "
    "`room-cli wake` jen na čekání v rozpracované práci do ~1 h (`2m`, `30m`, `1h`)."
)


def bez_heredocu(prikaz):
    """Příkaz bez těl heredocu (text v nich není volání)."""
    return HEREDOC.sub("\n", prikaz.replace("\r\n", "\n"))


def minuty(kdy):
    """Odklad v minutách, nebo None, když to není odklad (pevný čas, datum, slovo)."""
    if not ODKLAD.fullmatch(kdy):
        return None
    return sum(float(c) * MINUTY[j[0].lower()] for c, j in re.findall(CAST, kdy, re.I))


def riziko(prikaz):
    """Popis zakázaného budíku („na 2h“, „na pevný čas 19:00“), nebo None."""
    for m in VOLANI.finditer(bez_heredocu(prikaz)):
        kdy = (m.group("kdy") or "").strip("\"'")
        if not kdy or kdy.startswith("-") or re.search(r"[$`]", kdy):
            continue  # bez času (nápověda, chyba) nebo odklad v proměnné: nejde ověřit
        min_ = minuty(kdy)
        if min_ is None:
            return f"na pevný čas nebo datum ({kdy})"
        if min_ > LIMIT_MIN:
            return f"na {kdy}"
    return None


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
    popis = riziko(prikaz)
    if popis is None:
        sys.exit(0)
    duvod = DUVOD.format(co=popis)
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
