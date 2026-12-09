"""Test karty shrnutí: python -I tests/test_karta.py"""
import json
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
SKRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "karta.py")
DATA = {"vysledek": "Pole <b> je hotové", "body": ["a", "b", "c", "d"], "na_tobe": "schval vzhled",
        "dela_dal": "CI u PR #1", "archivace": "ne: čeká CI",
        "postup": [{"nazev": "Návrh", "stav": "ok"}, {"nazev": "Testy", "stav": "bezi"}, {"nazev": "Zapnutí", "stav": "xx"}]}


def spust(data, slozka, cesta=None):
    env = {k: v for k, v in os.environ.items() if k != "ROOM_THREAD_STORAGE"}
    if cesta:
        env["PATH"] = cesta
    if slozka:
        env["ROOM_THREAD_STORAGE"] = slozka
    p = subprocess.run([sys.executable, "-I", SKRIPT], input=json.dumps(data, ensure_ascii=False), capture_output=True,
                       text=True, encoding="utf-8", env=env)
    return p.returncode, p.stdout.strip()


slozka = tempfile.mkdtemp()
kod, vystup = spust(DATA, slozka)
soubor = vystup.split('file="')[-1].rstrip('"}') if vystup.startswith("::inline-vis{") else ""
obsah = open(os.path.join(slozka, *soubor.split("/")), encoding="utf-8").read() if soubor else ""
kod_t, tab = spust(DATA, None)
kod_h, _ = spust({"vysledek": "x"}, slozka)
_, hotovo = spust({"vysledek": "x", "archivace": "ano: hotovo"}, slozka)
_, ceka = spust({"vysledek": "x", "archivace": "ne: čeká CI"}, slozka)
obsah_c = open(os.path.join(slozka, *ceka.split('file="')[-1].rstrip('"}').split("/")), encoding="utf-8").read()
_, tab_nl = spust({"vysledek": "a\nb", "archivace": "ne: x"}, None)
obsah_h = open(os.path.join(slozka, *hotovo.split('file="')[-1].rstrip('"}').split("/")), encoding="utf-8").read()

# náhradní room-cli: vlákno thr_znam má název, ostatní neexistují
falesne = tempfile.mkdtemp()
with open(os.path.join(falesne, "falesny_room.py"), "w", encoding="utf-8") as f:
    f.write("import json,sys\nprint(json.dumps({'thread': {'title': 'Denní stav projektu'}}) if 'thr_znam' in sys.argv else '')\n")
with open(os.path.join(falesne, "room-cli.cmd"), "w") as f:
    f.write(f'@"{sys.executable}" -I "%~dp0falesny_room.py" %*\r\n')
with open(os.path.join(falesne, "room-cli"), "w", newline="\n") as f:
    f.write(f'#!/bin/sh\nexec "{sys.executable}" -I "$(dirname "$0")/falesny_room.py" "$@"\n')
os.chmod(os.path.join(falesne, "room-cli"), 0o755)
_, vystup_v = spust({"vysledek": "x @thread:thr_znam a znovu @thread:thr_znam", "dela_dal": "Koordinátor @thread:thr_znam rozhodne", "body": ["a @thread:thr_nic", "b", "c", "d @thread:thr_ctvrty"],
                     "archivace": "ne: x"}, slozka, falesne + os.pathsep + os.environ.get("PATH", ""))
radky_v = vystup_v.splitlines()
obsah_v = open(os.path.join(slozka, *radky_v[-1].split('file="')[-1].rstrip('"}').split("/")), encoding="utf-8").read()

pripady = [
    ("vlákno: v kartě název místo čísla", "Koordinátor „Denní stav projektu“ rozhodne" in obsah_v and "thr_znam" not in obsah_v),
    ("vlákno: nad kartou klikací odkazy, karta poslední", radky_v[:-1] == ["↗ @thread:thr_znam", "↗ @thread:thr_nic"]
     and radky_v[-1].startswith("::inline-vis{")),
    ("vlákno bez názvu zůstane jako odkaz", "a @thread:thr_nic" in obsah_v),
    ("bez odkazu na vlákno jen řádek karty", len(vystup.splitlines()) == 1),
    ("vypíše řádek ::inline-vis se souborem v karty/", kod == 0 and soubor.startswith("karty/karta-")),
    ("stav se odvodí: něco na tobě → Čeká na tebe", "Čeká na tebe" in obsah),
    ("text se escapuje", "Pole &lt;b&gt; je" in obsah and "Pole <b>" not in obsah),
    ("nejvýš 3 body", "<li>c</li>" in obsah and "<li>d</li>" not in obsah),
    ("kroky: hotový s fajfkou, aktuální, zbývající", all(x in obsah for x in ('<div class="ok"><i>✓</i>Návrh', '<div class="bezi"><i></i>Testy',
                                                                             '<div class=""><i></i>Zapnutí'))),
    ("čtyři pruhy s obsahem", all(x in obsah for x in ("<b>Na tobě</b> · schval vzhled", "<b>Dělám dál</b> · CI u PR #1",
                                                        "<b>Příležitost</b> · nic", "<b>Archivace</b> · ne: čeká CI"))),
    ("prázdné pole → šedý pruh „nic“", '<div class="nic"' in obsah and obsah.count('class="nic"') == 1),
    ("archivace „ne“ červeně, „ano“ zeleně", "--b:var(--destructive)\"><b>Archivace" in obsah
     and "--b:var(--primary)\"><b>Archivace" in obsah_h),
    ("archivace „ano“ → Hotovo", "Hotovo" in obsah_h),
    ("bez Cloudroomu náhradní tabulka se všemi řádky", kod_t == 0 and all(z in tab for z in ("✅", "👉", "💡", "⏳", "📦"))
     and "|---|---|" in tab),
    ("chybí vysledek → chyba", spust({"body": ["a"], "archivace": "ne: x"}, slozka)[0] == 1),
    ("chybí archivace → chyba (žádná tichá náhrada)", kod_h == 1),
    ("archivace „ne“ bez dalších polí → Běží, ne Hotovo", "Běží" in obsah_c and "Hotovo" not in obsah_c),
    ("JSON pole místo objektu → chyba", spust([1], slozka)[0] == 1),
    ("body jako řetězec → chyba", spust({"vysledek": "x", "archivace": "ne: x", "body": "xyz"}, slozka)[0] == 1),
    ("konec řádku nerozbije náhradní tabulku", "a<br>b" in tab_nl),
    ("krok v postupu jako řetězec → chyba", spust({"vysledek": "x", "archivace": "ne: x", "postup": ["ok"]}, slozka)[0] == 1),
    ("náhradní tabulka ukáže kroky", "✓ Návrh" in tab and "☐ Testy" in tab),
]

chyby = 0
for nazev, ok in pripady:
    print(("OK   " if ok else "CHYBA ") + nazev)
    chyby += not ok
sys.exit(1 if chyby else 0)
