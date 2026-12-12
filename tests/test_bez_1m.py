"""Test přepnutí pod-vlákna z 1M kontextu: python -I tests/test_bez_1m.py (bez sítě, podvržené room-cli)."""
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


def podvrh(model, update_ok=True):
    volani = []

    def cli(*a):
        volani.append(a)
        if a[:2] == ("thread", "show"):
            return json.dumps({"thread": {"id": a[2]}, "execution": {"model": model}})
        if a[:2] == ("thread", "update"):
            return "ok" if update_ok else None
        return None
    return cli, volani


cli, volani = podvrh("claude-opus-5-5[1m]")
vysledek = bez_1m.oprav("thr_x", cli)
over("[1m] se přepne na model bez něj", ("thread", "update", "thr_x", "--model", "claude-opus-5-5") in volani)
over("výsledek říká nový model", "→ claude-opus-5-5" in vysledek)

cli, volani = podvrh("claude-opus-5-5")
vysledek = bez_1m.oprav("thr_x", cli)
over("bez [1m] se nic nemění", not any(a[1] == "update" for a in volani) and "beze změny" in vysledek)

cli, volani = podvrh("claude-opus-5-5[1m]", update_ok=False)
over("selhání přepnutí se ohlásí", "selhalo" in bez_1m.oprav("thr_x", cli))

over("porucha room-cli nic nezastaví", "nepodařilo" in bez_1m.oprav("thr_x", lambda *a: None))
over("nečitelný výstup nic nezastaví", "nepodařilo" in bez_1m.oprav("thr_x", lambda *a: "nejson"))

sys.exit(1 if chyby else 0)
