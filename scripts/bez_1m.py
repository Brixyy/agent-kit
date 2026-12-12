"""Vrátí pod-vláknu model bez 1M kontextu: python -I scripts/bez_1m.py <id vlákna>

Spusť hned po `room-cli thread spawn ... --model claude-opus-5-5`. Cloudroom dá dítěti rodiče na Opusu
model `claude-opus-5-5[1m]`, i když spawn 1M nežádá (Brixyy/agent-kit#346). Skript přečte model vlákna
(`room-cli thread show <id> --json`, pole `execution.model`) a když končí na `[1m]`, přepne ho
`room-cli thread update <id> --model <model bez [1m]>`. Platí od dalšího tahu, první tah poběží s 1M.
Porucha room-cli nesmí zastavit práci: skript vždy skončí kódem 0 a co se stalo, napíše na stdout.
Až Cloudroom chybu opraví (vlákno po spawnu nemá `[1m]`), skript i odkazy na něj smazat.
"""
import json
import shutil
import subprocess
import sys

PRIPONA = "[1m]"


def room_cli(*argumenty):
    cesta = shutil.which("room-cli")
    if not cesta:
        return None
    try:
        r = subprocess.run([cesta, *argumenty], capture_output=True, text=True, encoding="utf-8", timeout=60)
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def oprav(vlakno, cli=room_cli):
    """Text výsledku; když model končí na [1m], přepne ho na model bez něj."""
    try:
        model = (json.loads(cli("thread", "show", vlakno, "--json") or "{}").get("execution") or {}).get("model")
    except ValueError:
        model = None
    if not model:
        return f"{vlakno}: model se nepodařilo zjistit, nic neměním."
    if not model.endswith(PRIPONA):
        return f"{vlakno}: {model}, beze změny."
    zaklad = model[: -len(PRIPONA)]
    if cli("thread", "update", vlakno, "--model", zaklad) is None:
        return f"{vlakno}: {model}, přepnutí na {zaklad} selhalo."
    return f"{vlakno}: {model} → {zaklad} (od dalšího tahu)."


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        raise SystemExit("Použití: python -I scripts/bez_1m.py <id vlákna>")
    print(oprav(sys.argv[1]))
