"""PreToolUse (Bash i PowerShell): zastaví budík `room-cli wake` na později než za hodinu.

Pravidlo (global/podrobnosti/rutiny.md, „Nic odloženého neváže na session“; Brixyy/agent-kit#208,
Brixyy/asistent#462): `room-cli wake` budí jen vlákno, které ho nastavilo, a s archivací vlákna zmizí.
Agenti ho přesto nastavovali na kontrolu za hodiny nebo na druhý den (5× za 2 dny). Hook proto zastaví
`room-cli wake`, když:
- odklad je delší než 60 minut (`90m`, `2h`, `1h30m`, `1d`), nebo
- je zadaný pevný čas či datum (`19:00`, `2026-12-05T09:00`, `tomorrow`, `zítra`).
Krátké odklady (`2m`, `30m`, `1h`) projdou. Výjimka: vlákno, které spustil Loop (`originPluginId` = `automations`),
budík na déle smí: Cloudroom mu Loop založit nedovolí („Automation-spawned threads cannot create automations“)
a samo je samostatnou kontrolou, ne pracovním vláknem uživatele (audit budíků 4. 12. 2026). Zastavení nejde potvrdit souborem jako u pojistky: správná cesta
je jednorázový Loop v novém vlákně, ne výjimka. Odklad v proměnné (`$ODKLAD`) hook neověří a pustí.
Volání se pozná na místě příkazu (i `& $env:ROOM_CLI_CMD wake`, `room-cli.cmd wake`, cesta k programu);
text v uvozovkách (i víceřádkovém), v těle heredocu, v PowerShell here-stringu nebo jako argument jiného příkazu
(echo, git commit, gh pr create) se nehlídá.
Hook chytá běžnou chybu agenta, ne záměrné obcházení (`sh -c "room-cli wake 2h"` projde).

Výstup: Claude Code dostane JSON s permissionDecision. S argumentem --exit-code se zákaz hlásí kódem 2
a důvodem na stderr. Test: python -I tests/test_budik.py
"""
import json
import os
import re
import shutil
import subprocess
import sys

EXIT_KOD = "--exit-code" in sys.argv
LIMIT_MIN = 60
LIMIT_ROOM_CLI_S = 2  # dotaz na vlákno; hook má limit 5 s (rezerva na start Pythonu a taskkill)

# Program: room-cli (i .cmd, .exe, s cestou, v uvozovkách) nebo proměnná $ROOM_CLI, ${ROOM_CLI}, $env:ROOM_CLI_CMD.
PROGRAM = (r"[\"']?(?:[^\s\"'|;&<>()]*[\\/])?room-cli(?:\.cmd|\.exe)?[\"']?"
           r"|[\"']?\$\{?(?:env:)?ROOM_CLI(?:_CMD)?\}?[\"']?")
# Příkaz stojí na začátku, za ; & | ( { ` nebo novým řádkem; před ním může být & (PowerShell), přiřazení
# proměnné a obálky (nohup, time, sudo, env, call).
VOLANI = re.compile(
    r"(?:^|(?<=[;&|(`{\n]))[ \t]*"
    r"(?:(?:&|\.)[ \t]+)?"
    r"(?:\$?\w+(?::\w+)?=\S*[ \t]+|(?:nohup|time|command|exec|sudo|env|call|start|then|do|else|elif|if|while|until|!)[ \t]+"
    r"|timeout[ \t]+\S+[ \t]+|cmd(?:\.exe)?[ \t]+/c[ \t]+)*"
    r"(?:" + PROGRAM + r")"
    r"(?:[ \t]+-[\w-]+(?:=\S+)?)*[ \t]+wake(?=[ \t]|$)"
    r"[ \t]*(?P<kdy>\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|<>()]+)?",
    re.I | re.M,
)
# Heredoc (bash) a here-string (PowerShell: @'…'@, @"…"@): text uvnitř není volání.
HEREDOC = re.compile(r"@(?P<h>[\"'])\n(?:.*\n)*?(?P=h)@|<<-?[ \t]*(?P<q>[\"']?)(?P<znacka>\w+)(?P=q)[^\n]*\n(?:.*\n)*?[ \t]*(?P=znacka)[ \t]*(?:\n|$)")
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


def bez_heredocu(prikaz):
    """Příkaz bez těl heredocu a here-stringů, pokračování řádků (\\ + nový řádek) spojené."""
    return HEREDOC.sub("\n", prikaz.replace("\r\n", "\n").replace("\\\n", " "))


def v_uvozovkach(text):
    """Pro každý znak: je uvnitř uvozovek? Otevírací uvozovka je ještě venku (program smí být v uvozovkách:
    `& "C:\\bin\\room-cli.cmd" wake`), zavírací už uvnitř."""
    stav, uvnitr = None, []
    for z in text:
        uvnitr.append(stav is not None)
        if stav is None:
            if z in "\"'":
                stav = z
        elif z == stav:
            stav = None
            uvnitr[-1] = True
    return uvnitr


def minuty(kdy):
    """Odklad v minutách, nebo None, když to není odklad (pevný čas, datum, slovo)."""
    if not ODKLAD.fullmatch(kdy):
        return None
    return sum(float(c) * MINUTY[j[0].lower()] for c, j in re.findall(CAST, kdy, re.I))


def riziko(prikaz):
    """Popis zakázaného budíku („na 2h“, „na pevný čas 19:00“), nebo None."""
    text = bez_heredocu(prikaz)
    uvnitr = v_uvozovkach(text)
    for m in VOLANI.finditer(text):
        zacatek = m.start() + len(m.group(0)) - len(m.group(0).lstrip(" \t"))
        if uvnitr[min(zacatek, len(uvnitr) - 1)]:
            continue  # začátek „příkazu“ je uvnitř uvozovek: text commitu, popisu PR, echo
        kdy = (m.group("kdy") or "").strip("\"'")
        if not kdy or kdy.startswith("-") or re.search(r"[$`]", kdy):
            continue  # bez času (nápověda, chyba) nebo odklad v proměnné: nejde ověřit
        min_ = minuty(kdy)
        if min_ is None:
            return f"s časem „{kdy}“ (pevný čas, datum nebo neznámý formát)"
        if min_ > LIMIT_MIN:
            return f"na {kdy}"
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
    program = shutil.which("room-cli") or os.environ.get("ROOM_CLI_CMD") or os.environ.get("ROOM_CLI")
    if not vlakno or not program:
        return False
    try:
        proces = subprocess.Popen([program, "thread", "show", vlakno, "--json"], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  start_new_session=(os.name != "nt"))
    except OSError:
        return False
    try:
        vystup, _ = proces.communicate(timeout=LIMIT_ROOM_CLI_S)
    except subprocess.TimeoutExpired:
        _zabij_strom(proces)
        return False
    try:
        return proces.returncode == 0 and z_loopu(json.loads(vystup.decode("utf-8", "replace")))
    except ValueError:
        return False


def _zabij_strom(proces):
    """Ukončí proces i s potomky (stejně jako pojistka.py) a nečeká na roury."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proces.pid)], capture_output=True, timeout=1)
        else:
            os.killpg(proces.pid, 9)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        proces.kill()
    except OSError:
        pass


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
    if popis is None or vlakno_z_loopu():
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
