"""Test hooku obrázků ve zprávě (Stop): python -I tests/test_obrazky.py"""
import json
import atexit
import os
import shutil
import subprocess
import sys
import tempfile
# Háčky s rozbitým vstupem zapisují chybu do logu: v testech do dočasného, ne do ~/.agents/logs/hooky.log.
os.environ["AGENT_KIT_LOG"] = os.path.join(tempfile.mkdtemp(prefix="hooky-log-"), "hooky.log")

sys.stdout.reconfigure(encoding="utf-8")
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "obrazky.py")
SLOZKA = tempfile.mkdtemp(prefix="vlakno-")  # jako složka vlákna (ROOM_THREAD_STORAGE), mimo Temp jen jménem
ULOZISTE = os.path.join(os.path.expanduser("~"), "agent-kit-test-obrazky")
os.makedirs(ULOZISTE, exist_ok=True)
OBRAZEK = os.path.join(ULOZISTE, "navrh a.png").replace("\\", "/")
DOCASNY = os.path.join(SLOZKA, "temp", "b.png").replace("\\", "/")
for cesta in (OBRAZEK, DOCASNY):
    os.makedirs(os.path.dirname(cesta), exist_ok=True)
    open(cesta, "wb").close()
atexit.register(shutil.rmtree, ULOZISTE, True)  # úklid i po pádu testu
atexit.register(shutil.rmtree, SLOZKA, True)


def spust(zprava, cloudroom=True, ROOM_STORAGE=None, **navic):
    env = {k: v for k, v in os.environ.items() if k not in ("ROOM_THREAD_ID", "ROOM_THREAD_STORAGE")}
    if cloudroom:
        env["ROOM_THREAD_ID"] = "thr_test"
    if ROOM_STORAGE:
        env["ROOM_THREAD_STORAGE"] = ROOM_STORAGE
    data = json.dumps({"last_assistant_message": zprava, **navic}, ensure_ascii=False)
    p = subprocess.run([sys.executable, "-I", HOOK], input=data, capture_output=True, text=True, encoding="utf-8", env=env)
    return p.returncode, p.stdout.strip()


def blokuje(zprava, **k):
    kod, out = spust(zprava, **k)
    return kod == 0 and out != "" and json.loads(out)["decision"] == "block"


def pusti(zprava, **k):
    kod, out = spust(zprava, **k)
    return kod == 0 and out == ""


pripady = [
    # skutečné chybné zprávy z vláken (prosinec 2026)
    ("jen názvy snímků v textu", blokuje("Snímky: `e6.png`, `e12a.png`, `e13.png`.")),
    ("cesta se zpětnými lomítky", blokuje("Snímky: `C:\\Users\\Admin\\AppData\\Local\\Temp\\ov\\B5-desktop.png`")),
    ("relativní odkaz na návrh", blokuje("- [Návrh A · Záložky](_navrhy-485/navrh-a.png)")),
    ("relativní cesta v repu", blokuje("snímky `pilot/v12/snimky/a-pc.png`")),
    ("odkaz na neexistující soubor", blokuje("![x](<C:/neexistuje/nikde/x.png>)")),
    ("obrázek z dočasné složky", blokuje(f"![b](<{DOCASNY}>)")),
    ("PDF jen jménem", blokuje("Výpočet je v `statika.pdf`.")),
    # správně
    ("vložený obrázek s absolutní cestou", pusti(f"Návrh A:\n\n![Návrh A](<{OBRAZEK}>)")),
    ("odkaz se jménem souboru v textu odkazu", pusti(f"Snímek v [navrh a.png](<{OBRAZEK}>).")),
    ("odkaz s %20 místo mezery", pusti(f"[a]({OBRAZEK.replace(' ', '%20')})")),
    ("odkaz na kód s číslem řádku", pusti(f"[hook]({HOOK.replace(chr(92), '/')}:12)")),
    ("webová adresa s obrázkem", pusti("![logo](https://example.com/logo.png) a https://example.com/x.png")),
    ("zpráva bez souborů", pusti("Hotovo, PR je sloučené. Formáty PNG a PDF fungují.")),
    ("obrázek v bloku kódu", pusti("```powershell\nCopy-Item a.png C:\\x\\b.png\n```")),
    ("ukázka zápisu v `…`", pusti("Vlož ho jako `![popis](<C:/cesta/soubor.png>)`.")),
    ("kotva a mailto", pusti("[nahoru](#zacatek), [mail](mailto:a@b.cz)")),
    ("jméno vedle vloženého obrázku", pusti(f"Návrh A (`navrh a.png`):\n\n![A](<{OBRAZEK}>)")),
    ("soubory webového projektu", pusti("Změnil jsem `public/favicon.svg`, `app/og-image.png` a `src/logo.png`.")),
    ("blok kódu s ~~~", pusti("~~~\ncp a.png b.png\n~~~")),
    ("HTML a adresa bez https", pusti('<img src="navrh.png"> a example.com/a.png')),
    ("obrázek ve složce assets", blokuje("Návrhy jsou v `assets/navrh-a.png`.")),
    ("cesta se složkou s tečkou jen v textu", blokuje("Snímek: C:/Users/x/2.68.0/navrh.png")),
    ("jiné jméno se stejným koncem", blokuje("Viz `a.png`.\n\n![A](https://example.com/navrh-a.png)")),
    ("obrázek ve složce vlákna pod tmp", pusti(f"![b](<{DOCASNY}>)", ROOM_STORAGE=os.path.dirname(DOCASNY))),
    # mimo Cloudroom a podruhé pustí
    ("mimo Cloudroom pustí", pusti("Snímek `e6.png`.", cloudroom=False)),
    ("podruhé pustí (stop_hook_active)", pusti("Snímek `e6.png`.", stop_hook_active=True)),
    ("prázdná zpráva pustí", pusti("")),
]

kod, out = spust("Snímek `e6.png` a `C:\\x\\y.png`.")
duvod = json.loads(out)["reason"] if out else ""
pripady.append(("důvod jmenuje nálezy a návod", "`e6.png`" in duvod and "ROOM_THREAD_STORAGE" in duvod and "![popis]" in duvod))

chyby = [n for n, ok in pripady if not ok]
for n, ok in pripady:
    print(("OK  " if ok else "CHYBA ") + n)
if chyby:
    sys.exit(f"{len(chyby)} chyb")
print(f"Vše prošlo ({len(pripady)} případů).")
