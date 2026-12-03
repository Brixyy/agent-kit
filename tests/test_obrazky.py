"""Test hooku obrázků ve zprávě (Stop): python -I tests/test_obrazky.py"""
import json
import os
import subprocess
import sys
import tempfile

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


def spust(zprava, cloudroom=True, **navic):
    env = {k: v for k, v in os.environ.items() if k != "ROOM_THREAD_ID"}
    if cloudroom:
        env["ROOM_THREAD_ID"] = "thr_test"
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
    # mimo Cloudroom a podruhé pustí
    ("mimo Cloudroom pustí", pusti("Snímek `e6.png`.", cloudroom=False)),
    ("podruhé pustí (stop_hook_active)", pusti("Snímek `e6.png`.", stop_hook_active=True)),
    ("prázdná zpráva pustí", pusti("")),
]

kod, out = spust("Snímek `e6.png` a `C:\\x\\y.png`.")
duvod = json.loads(out)["reason"] if out else ""
pripady.append(("důvod jmenuje nálezy a návod", "`e6.png`" in duvod and "ROOM_THREAD_STORAGE" in duvod and "![popis]" in duvod))

for cesta in (OBRAZEK,):
    os.remove(cesta)
os.rmdir(ULOZISTE)
chyby = [n for n, ok in pripady if not ok]
for n, ok in pripady:
    print(("OK  " if ok else "CHYBA ") + n)
if chyby:
    sys.exit(f"{len(chyby)} chyb")
print(f"Vše prošlo ({len(pripady)} případů).")
