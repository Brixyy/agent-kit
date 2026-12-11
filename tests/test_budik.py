"""Test hooku budík (PreToolUse, room-cli wake nad hodinu): python -I tests/test_budik.py"""
import importlib.util
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "budik.py")
_spec = importlib.util.spec_from_file_location("budik", HOOK)
budik = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(budik)

W = "room-cli wake "
ZPRAVA = '"zkontroluj CI"'

# (příkaz, zablokuje?)
PRIPADY = [
    # zakázané: nad 60 minut
    (W + "2h " + ZPRAVA, True),
    (W + "90m " + ZPRAVA, True),
    (W + "61m " + ZPRAVA, True),
    (W + "24h " + ZPRAVA, True),
    (W + "1h30m " + ZPRAVA, True),
    (W + "1.5h " + ZPRAVA, True),
    (W + "1d " + ZPRAVA, True),
    (W + "2H " + ZPRAVA, True),
    (W + '"2h" ' + ZPRAVA, True),
    # zakázané: pevný čas nebo datum
    (W + "19:00 " + ZPRAVA, True),
    (W + '"19:00" ' + ZPRAVA, True),
    (W + "2026-12-05T09:00 " + ZPRAVA, True),
    (W + "2026-12-05 " + ZPRAVA, True),
    (W + "tomorrow " + ZPRAVA, True),
    (W + "zítra " + ZPRAVA, True),
    # volání přes proměnnou, .cmd, cestu a PowerShell
    ("& $env:ROOM_CLI_CMD wake 2h " + ZPRAVA, True),
    ("& $env:ROOM_CLI_CMD wake 30m " + ZPRAVA, False),
    ("room-cli.cmd wake 19:00 " + ZPRAVA, True),
    ("room-cli.exe wake 3h " + ZPRAVA, True),
    ('& "C:\\Users\\Admin\\bin\\room-cli.cmd" wake 3h ' + ZPRAVA, True),
    ("/usr/local/bin/room-cli wake 3h " + ZPRAVA, True),
    ('"$ROOM_CLI" wake 3h ' + ZPRAVA, True),
    ("$ROOM_CLI wake 2m " + ZPRAVA, False),
    ("cd repo && " + W + "5h " + ZPRAVA, True),
    ("gh pr checks 5; " + W + "tomorrow " + ZPRAVA, True),
    ("FOO=1 " + W + "5h " + ZPRAVA, True),
    ("room-cli --json wake 5h " + ZPRAVA, True),
    ("echo hotovo\n" + W + "5h " + ZPRAVA, True),
    # povolené: krátké odklady
    (W + "2m " + ZPRAVA, False),
    (W + "30m " + ZPRAVA, False),
    (W + "60m " + ZPRAVA, False),
    (W + "1h " + ZPRAVA, False),
    (W + "45s " + ZPRAVA, False),
    (W + "1h0m " + ZPRAVA, False),
    (W + "0.5h " + ZPRAVA, False),
    (W + '"10m" ' + ZPRAVA, False),
    ("& $env:ROOM_CLI_CMD wake 2m " + ZPRAVA, False),
    ("room-cli.cmd wake 5m " + ZPRAVA, False),
    # nejde ověřit nebo bez času: pustí
    (W + "$ODKLAD " + ZPRAVA, False),
    (W + "--help", False),
    ("room-cli wake", False),
    # jiné příkazy a zmínky: nezasahuje
    ("room-cli loop create --cloud --new-thread --at 2026-12-05T09:00 --prompt-file p.md", False),
    ("room-cli thread list", False),
    ("room-cli status --json", False),
    ('echo "room-cli wake 2h"', False),
    ("echo room-cli wake 2h", False),
    ('gh pr create --title x --body "Budík: room-cli wake 19:00 je zakázaný"', False),
    ("gh pr create --body-file - <<'EOF'\nPoužij\nroom-cli wake 2h x\nEOF", False),
    ("git commit -m 'oprava room-cli wake 2h'", False),
    ("grep -rn 'room-cli wake 2h' global", False),
    ("ls", False),
    ("", False),
    # text uvnitř uvozovek za novým řádkem, ; a | (review PR #209, nález 1)
    ('git commit -m "Oprava\n\nroom-cli wake 2h je zakázaný"', False),
    ('git commit -m "krok 1; room-cli wake 2h"', False),
    ('gh pr create --body "| room-cli wake 2h | zakázáno |"', False),
    ("git commit -m 'a | room-cli wake 19:00 x'", False),
    ("gh pr create --body @'\nroom-cli wake 19:00 x\n'@", False),
    ('gh pr create --body @"\nTabulka\nroom-cli wake 2h x\n"@', False),
    ('echo "hotovo"; ' + W + "5h " + ZPRAVA, True),
    ("echo 'a'\n" + W + "5h " + ZPRAVA, True),
    # složené příkazy a obálky (nález 2)
    ("if true; then room-cli wake 2h x; fi", True),
    ("for i in 1 2; do room-cli wake 2h x; done", True),
    ("timeout 5 room-cli wake 2h x", True),
    ("cmd /c room-cli wake 2h x", True),
    ("room-cli \\\n wake 2h x", True),
    ("if true; then room-cli wake 2m x; fi", False),
    # číslo bez jednotky není odklad (nález 3): zastaví, hláška mluví o neznámém formátu
    (W + "2 x", True),
    # jednorázový Loop jen v novém vlákně (Brixyy/agent-kit#317)
    ('room-cli loop create --project "$ROOM_PROJECT_ID" --name x --at 2026-12-18T09:00 --prompt-file p.md', True),
    ("room-cli loop create --project P --name x --in 2h --target-thread thr_abc --prompt y", True),
    ("room-cli loop create --project P --name x --new-thread --same-thread --at 09:00 --prompt y", True),
    ("room-cli loop create --project P --name x --target-thread=thr_abc --new-thread --in=2h --prompt y", True),
    ("& $env:ROOM_CLI_CMD loop create --project P --name x --in 2h --prompt y", True),
    ("room-cli automation create --project P --name x --in 2h --prompt y", True),
    ('room-cli loop create --project "$ROOM_PROJECT_ID" --name x --new-thread --at 2026-12-18T09:00 --prompt y', False),
    ("room-cli loop create --project P --name x --new-thread --in 2h --prompt y", False),
    ("room-cli loop create --project P --name x --cron '0 9 * * *' --timezone Europe/Prague --prompt y", False),
    ("room-cli loop create --help --at 1h", False),
    ("room-cli loop update L --project P --at 2026-12-18T09:00", False),
    ('git commit -m "room-cli loop create --at 09:00"', False),
]

chyby = []
for prikaz, ceka in PRIPADY:
    zablokovano = budik.riziko(prikaz) is not None
    ok = zablokovano == ceka
    print(("OK    " if ok else "CHYBA ") + ("blokuje " if ceka else "pustí   ") + repr(prikaz))
    if not ok:
        chyby.append(prikaz)


def spust(data, *argumenty):
    p = subprocess.run([sys.executable, "-I", HOOK, *argumenty], input=data, capture_output=True, text=True,
                       encoding="utf-8")
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def over(popis, podminka):
    print(("OK    " if podminka else "CHYBA ") + popis)
    if not podminka:
        chyby.append(popis)


# Celá cesta hooku: JSON z Claude Code (Bash i PowerShell), jiný agent (--exit-code), vadný vstup.
for nastroj in ("Bash", "PowerShell"):
    kod, out, _ = spust(json.dumps({"tool_name": nastroj, "tool_input": {"command": W + "2h " + ZPRAVA}}))
    rozhodnuti = json.loads(out)["hookSpecificOutput"] if out else {}
    over(f"{nastroj}: deny s českým důvodem a návodem na Loop",
         kod == 0 and rozhodnuti.get("permissionDecision") == "deny"
         and "room-cli loop create" in rozhodnuti.get("permissionDecisionReason", "")
         and "rutiny.md" in rozhodnuti["permissionDecisionReason"] and "na 2h" in rozhodnuti["permissionDecisionReason"])
    over(f"{nastroj}: krátký odklad projde beze slova",
         spust(json.dumps({"tool_name": nastroj, "tool_input": {"command": W + "30m " + ZPRAVA}})) == (0, "", ""))
kod, out, err = spust(json.dumps({"tool_input": {"command": W + "19:00 " + ZPRAVA}}), "--exit-code")
over("--exit-code: kód 2 a důvod na stderr", kod == 2 and out == "" and "pevný čas" in err)
over("jiný nástroj bez příkazu projde", spust(json.dumps({"tool_name": "Read", "tool_input": {"file_path": "a"}})) == (0, "", ""))
over("vadný vstup projde", spust("není json") == (0, "", ""))
over("příkaz není text: projde", spust(json.dumps({"tool_input": {"command": 5}})) == (0, "", ""))

# Vlákno spuštěné Loopem smí budík i na déle (Loop založit nemůže).
over("vlákno z Loopu se pozná", budik.z_loopu({"thread": {"originPluginId": "automations"}}))
over("běžné vlákno není z Loopu", not budik.z_loopu({"thread": {"originPluginId": None}}))
over("vadná odpověď není z Loopu", not budik.z_loopu(None) and not budik.z_loopu({"thread": "x"}))
# Pomalý room-cli: hook do 5 s zakáže (selže do zákazu, ne otevřeně).
import tempfile, time
with tempfile.TemporaryDirectory() as adr:
    if os.name == "nt":
        pomaly = os.path.join(adr, "room-cli.cmd")
        obsah = "@echo off\r\nping -n 20 127.0.0.1 >nul\r\n"
    else:
        pomaly = os.path.join(adr, "room-cli")
        obsah = "#!/bin/sh\nsleep 20\n"
    with open(pomaly, "w", encoding="utf-8") as f:
        f.write(obsah)
    os.chmod(pomaly, 0o755)
    prostredi = dict(os.environ, PATH=adr + os.pathsep + os.environ.get("PATH", ""), ROOM_THREAD_ID="thr_test")
    zacatek = time.monotonic()
    p = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps({"tool_input": {"command": W + "2h " + ZPRAVA}}),
                       capture_output=True, text=True, encoding="utf-8", env=prostredi, timeout=30)
    trvani = time.monotonic() - zacatek
    over(f"pomalý room-cli: zákaz do 5 s ({trvani:.1f} s)", '"deny"' in p.stdout and trvani < 5)
    prostredi["ROOM_THREAD_ID"] = ""
    p = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps({"tool_input": {"command": W + "2h " + ZPRAVA}}),
                       capture_output=True, text=True, encoding="utf-8", env=prostredi, timeout=30)
    over("bez ROOM_THREAD_ID: zákaz", '"deny"' in p.stdout)

over("návod na Loop bez --cloud (Free plán)", "--cloud" not in budik.DUVOD and "--new-thread" in budik.DUVOD)

# Registrace: hook je v pluginu na Bash i PowerShell.
with open(os.path.join(os.path.dirname(HOOK), "hooks.json"), encoding="utf-8") as f:
    skupiny = json.load(f)["hooks"]["PreToolUse"]
skupina = [s for s in skupiny if "budik.py" in json.dumps(s)]
over("hooks.json: budik.py v PreToolUse na Bash a PowerShell",
     len(skupina) == 1 and {"Bash", "PowerShell"} <= set(skupina[0]["matcher"].split("|")))

if chyby:
    sys.exit(f"{len(chyby)} chyb")
print(f"Vše prošlo ({len(PRIPADY)} příkazů + kontrola celé cesty).")
