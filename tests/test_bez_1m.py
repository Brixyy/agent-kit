"""Test pod-vlákna na Opusu bez 1M kontextu: python -I tests/test_bez_1m.py (bez sítě, podvržené room-cli)."""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KOREN, "scripts"))
import bez_1m  # noqa: E402

chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


def podvrh(model, update_ok=True, tell_ok=True, spawn_ok=True):
    volani = []

    def cli(*a):
        volani.append(a)
        prikaz = a[:2]
        if prikaz == ("thread", "spawn"):
            return json.dumps({"id": "thr_x"}) if spawn_ok else None
        if prikaz == ("thread", "show"):
            return json.dumps({"thread": {"id": a[2]}, "execution": {"model": model}})
        if prikaz == ("thread", "update"):
            return "ok" if update_ok else None
        if prikaz == ("thread", "tell"):
            return "ok" if tell_ok else None
        return ""
    return cli, volani


ARG = ["--provider", "claude-code", "--model", "claude-opus-5-5", "--title", "Review PR #1"]

cli, volani = podvrh("claude-opus-5-5[1m]")
vlakno, text = bez_1m.spust("zadani.md", ARG, cli)
prikazy = [a[1] for a in volani]
over("založí vlákno s krátkým úvodem", volani[0][-3:] == ("--prompt", bez_1m.UVOD, "--json"))
over("pořadí: spawn, čekání, model, přepnutí, zadání", prikazy == ["spawn", "wait", "show", "update", "tell"])
over("přepne na model bez [1m]", ("thread", "update", "thr_x", "--model", "claude-opus-5-5") in volani)
over("zadání jde ze souboru", ("thread", "tell", "thr_x", "--message-file", "zadani.md") in volani)
over("vrací id a výsledek", vlakno == "thr_x" and "→ claude-opus-5-5" in text)

cli, volani = podvrh("claude-opus-5-5")
vlakno, text = bez_1m.spust("zadani.md", ARG, cli)
over("bez [1m] jen pošle zadání", "update" not in [a[1] for a in volani] and "beze změny" in text and "posláno" in text)

cli, _ = podvrh("claude-opus-5-5[1m]", update_ok=False)
over("selhání přepnutí se ohlásí, zadání odejde", "selhalo" in bez_1m.spust("z.md", ARG, cli)[1])

cli, _ = podvrh("claude-opus-5-5[1m]", tell_ok=False)
over("neodeslané zadání se ohlásí", "nedorazilo" in bez_1m.spust("z.md", ARG, cli)[1])

cli, _ = podvrh("x", spawn_ok=False)
over("nezaložené vlákno vrátí None", bez_1m.spust("z.md", ARG, cli)[0] is None)

over("porucha room-cli u modelu nic nezastaví", "nepodařilo" in bez_1m.oprav("thr_x", lambda *a: None))

sys.exit(1 if chyby else 0)
