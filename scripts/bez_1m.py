"""Pod-vlákno na Opusu bez 1M kontextu: python -I scripts/bez_1m.py <soubor zadání> <argumenty spawnu bez --prompt>

Příklad: python -I scripts/bez_1m.py zadani.md --parent-self --project "$ROOM_PROJECT_ID" --provider claude-code
         --model claude-opus-5-5 --reasoning-level high --title "Review PR #12"
Cloudroom dá dítěti rodiče na Opusu model `claude-opus-5-5[1m]`, i když spawn 1M nežádá (Brixyy/agent-kit#346),
a změna modelu platí až od dalšího tahu. Skript proto založí vlákno s krátkým úvodním tahem, počká na jeho konec,
přepne model bez `[1m]` (`room-cli thread update --model`) a teprve pak pošle zadání (`thread tell --message-file`).
Vypíše id vlákna a co se stalo. Po přepnutí modelu hlásí Cloudroom u zadání chybu „timed out: turn/start“
(vlákno „failed“), ale zadání se přesto spustí asi o 45 s později (12. 12. 2026, 2 ze 2): znovu ho neposílej,
běželo by dvakrát. Rodič dostane „completed: připraven“, možná „failed“, a teprve pak „completed“ s výsledkem;
vlákno do té doby nečti jako hotové ani ho nearchivuj.
Až Cloudroom chybu opraví (vlákno po spawnu nemá `[1m]`), skript i odkazy na něj smazat a vrátit běžný spawn.
"""
import json
import shutil
import subprocess
import sys

PRIPONA = "[1m]"
UVOD = "Zadání přijde další zprávou. Teď nic nedělej a odpověz jen: připraven."


def room_cli(*argumenty):
    cesta = shutil.which("room-cli")
    if not cesta:
        return None
    try:
        r = subprocess.run([cesta, *argumenty], capture_output=True, text=True, encoding="utf-8", timeout=600)
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def json_z(text):
    try:
        return json.loads(text or "{}")
    except ValueError:
        return {}


def oprav(vlakno, cli=room_cli):
    """Text výsledku; když model končí na [1m], přepne ho na model bez něj."""
    model = (json_z(cli("thread", "show", vlakno, "--json")).get("execution") or {}).get("model")
    if not model:
        return "model se nepodařilo zjistit, nic neměním"
    if not model.endswith(PRIPONA):
        return f"{model}, beze změny"
    zaklad = model[: -len(PRIPONA)]
    if cli("thread", "update", vlakno, "--model", zaklad) is None:
        return f"{model}, přepnutí na {zaklad} selhalo"
    return f"{model} → {zaklad}"


def spust(zadani, argumenty, cli=room_cli):
    """Založí vlákno, přepne model a pošle zadání. Vrací (id nebo None, text výsledku)."""
    vystup = json_z(cli("thread", "spawn", *argumenty, "--prompt", UVOD, "--json"))
    vlakno = vystup.get("id") or (vystup.get("thread") or {}).get("id")
    if not vlakno:
        return None, "vlákno se nepodařilo založit"
    cli("thread", "wait", vlakno, "--status", "idle", "--timeout", "300")
    model = oprav(vlakno, cli)
    if cli("thread", "tell", vlakno, "--message-file", zadani) is None:
        return vlakno, f"{model}; odeslání zadání hlásí chybu: než ho pošleš znovu, ověř v room-cli thread log {vlakno}, že nedorazilo"
    return vlakno, f"{model}; zadání posláno"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 3 or any(a in ("--prompt", "--prompt-file") for a in sys.argv[2:]):
        raise SystemExit(__doc__.splitlines()[0])
    vlakno, text = spust(sys.argv[1], sys.argv[2:])
    print(f"{vlakno or '-'}: {text}")
    sys.exit(0 if vlakno else 1)
