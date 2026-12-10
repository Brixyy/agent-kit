"""Test háčku hooks/instrukce.py: python -I tests/test_instrukce.py

room-cli a gh nahrazují malé Python skripty (AGENT_KIT_ROOM_CLI, AGENT_KIT_GH); co vrátí, řídí soubory
v dočasné složce. Mezipaměť (AGENT_KIT_STAV) i log chyb (AGENT_KIT_LOG) jsou také v ní.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HAK = os.path.join(KOREN, "hooks", "instrukce.py")
ZDROJ = open(os.path.join(KOREN, "cloudroom", "instrukce.md"), encoding="utf-8").read()

# Stub: vypíše obsah souboru z proměnné, chybí-li soubor, skončí kódem 1; „SPI“ v souboru = nestihne limit.
STUB = r'''import os, sys, time
cesta = os.environ[sys.argv[0].endswith("room.py") and "STUB_ROOM" or "STUB_GH"]
if not os.path.exists(cesta):
    sys.exit(1)
text = open(cesta, encoding="utf-8").read()
if text == "SPI":
    time.sleep(20)
sys.stdout.reconfigure(encoding="utf-8")
sys.stdout.write(text)
'''


def priprav(tmp, nastaveno, main):
    """nastaveno/main: text, nebo None = program selže."""
    for nazev, obsah in (("room.txt", None if nastaveno is None else json.dumps({"instructions": nastaveno})),
                         ("gh.txt", main)):
        cesta = os.path.join(tmp, nazev)
        if obsah is None:
            if os.path.exists(cesta):
                os.remove(cesta)
        else:
            with open(cesta, "w", encoding="utf-8") as f:
                f.write(obsah)


def spust(tmp, vstup=None, vlakno=True):
    for nazev in ("room.py", "gh.py"):
        with open(os.path.join(tmp, nazev), "w", encoding="utf-8") as f:
            f.write(STUB)
    env = dict(os.environ, AGENT_KIT_ROOM_CLI=os.path.join(tmp, "room.py"), AGENT_KIT_GH=os.path.join(tmp, "gh.py"),
               STUB_ROOM=os.path.join(tmp, "room.txt"), STUB_GH=os.path.join(tmp, "gh.txt"),
               AGENT_KIT_STAV=os.path.join(tmp, "stav"), AGENT_KIT_LOG=os.path.join(tmp, "hooky.log"))
    env.pop("ROOM_THREAD_ID", None)
    if vlakno:
        env["ROOM_THREAD_ID"] = "thr_test"
    if vstup is None:
        vstup = json.dumps({"hook_event_name": "SessionStart"})
    zacatek = time.monotonic()
    r = subprocess.run([sys.executable, "-I", HAK], input=vstup, capture_output=True, text=True, encoding="utf-8",
                       env=env, timeout=30)
    text = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""
    return r, text, time.monotonic() - zacatek


def stav(tmp):
    with open(os.path.join(tmp, "stav", "instrukce.json"), encoding="utf-8") as f:
        return json.load(f)


def zestarni(tmp, o):
    s = stav(tmp)
    s["cas"] -= o
    with open(os.path.join(tmp, "stav", "instrukce.json"), "w", encoding="utf-8") as f:
        json.dump(s, f)


vysledky = []
with tempfile.TemporaryDirectory() as tmp:
    priprav(tmp, ZDROJ, ZDROJ)
    r, text, _ = spust(tmp, vlakno=False)
    vysledky.append(("mimo Cloudroom nic nedělá", r.returncode == 0 and not text
                     and not os.path.exists(os.path.join(tmp, "stav"))))

with tempfile.TemporaryDirectory() as tmp:
    priprav(tmp, ZDROJ.strip() + "\n\n", ZDROJ)
    r, text, _ = spust(tmp)
    vysledky.append(("shoda (bez okrajových mezer) nic nevypíše", r.returncode == 0 and not text
                     and stav(tmp)["vysledek"]["shoda"] is True))

with tempfile.TemporaryDirectory() as tmp:
    radky = ZDROJ.splitlines()
    radky[2] = "zastaralý řádek"
    priprav(tmp, "\n".join(radky), ZDROJ)
    r, text, _ = spust(tmp)
    vysledky.append(("rozdíl vloží výzvu s řádkem a příkazem", r.returncode == 0 and "řádku 3" in text
                     and "na main" in text and "room-cli instructions set" in text))
    priprav(tmp, ZDROJ, ZDROJ)
    r, text2, _ = spust(tmp)
    vysledky.append(("rozdíl platí v mezipaměti do 5 minut (room-cli se nevolá)", "řádku 3" in text2))
    zestarni(tmp, 400)
    r, text3, _ = spust(tmp)
    vysledky.append(("po 5 minutách rozdíl znovu ověří (po opravě zmizí)", r.returncode == 0 and not text3))
    zestarni(tmp, 1800)
    r, text3, _ = spust(tmp)
    vysledky.append(("shoda platí v mezipaměti i po 30 minutách", r.returncode == 0 and not text3
                     and stav(tmp)["vysledek"]["shoda"] is True and stav(tmp)["cas"] < time.time() - 1000))
    zestarni(tmp, 2000)
    r, text3, _ = spust(tmp)
    vysledky.append(("po hodině znovu zjistí (teď shoda)", r.returncode == 0 and not text3))

with tempfile.TemporaryDirectory() as tmp:
    priprav(tmp, "jiný text", None)
    r, text, _ = spust(tmp)
    vysledky.append(("bez gh porovná s kopií v pluginu", "v nainstalovaném pluginu" in text and "řádku 1" in text))

with tempfile.TemporaryDirectory() as tmp:
    priprav(tmp, None, ZDROJ)
    r, text, _ = spust(tmp)
    vysledky.append(("bez room-cli nic a neúspěch se pamatuje", r.returncode == 0 and not text
                     and stav(tmp)["vysledek"] is None))

with tempfile.TemporaryDirectory() as tmp:
    priprav(tmp, ZDROJ, ZDROJ)
    with open(os.path.join(tmp, "room.txt"), "w", encoding="utf-8") as f:
        f.write("{nejde")
    r, text, _ = spust(tmp)
    vysledky.append(("nečitelný výstup room-cli: nic", r.returncode == 0 and not text))

with tempfile.TemporaryDirectory() as tmp:
    priprav(tmp, ZDROJ, ZDROJ)
    with open(os.path.join(tmp, "room.txt"), "w", encoding="utf-8") as f:
        f.write("SPI")
    r, text, trvani = spust(tmp)
    vysledky.append((f"pomalé room-cli háček nezdrží ({trvani:.1f} s < 5 s)", r.returncode == 0 and not text
                     and trvani < 5))

with tempfile.TemporaryDirectory() as tmp:
    priprav(tmp, ZDROJ, ZDROJ)
    r, text, _ = spust(tmp, vstup="{nejde")
    log = os.path.join(tmp, "hooky.log")
    vysledky.append(("rozbitý vstup: kód 0 a záznam v logu", r.returncode == 0 and not text and os.path.exists(log)
                     and "instrukce" in open(log, encoding="utf-8").read()))

hooky = json.load(open(os.path.join(KOREN, "hooks", "hooks.json"), encoding="utf-8"))
start = [h["command"] for b in hooky["hooks"]["SessionStart"] for h in b["hooks"]]
vysledky.append(("registrován v SessionStart", any(c.endswith("spust.sh\" instrukce.py") for c in start)))

chyby = 0
for nazev, ok in vysledky:
    print(("OK   " if ok else "CHYBA") + " " + nazev)
    chyby += not ok
print("VŠE OK" if not chyby else f"{chyby} CHYB")
sys.exit(1 if chyby else 0)
