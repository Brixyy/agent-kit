"""Test skillů: python -I tests/test_skilly.py

Každý skill v skills/ má ve frontmatteru `user-invocable: false` (nesmí být v nabídce „/“)
a nikde v repu není odkaz na zrušený skill `predavka`.
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


slozka = os.path.join(KOREN, "skills")
for nazev in sorted(os.listdir(slozka)):
    with open(os.path.join(slozka, nazev, "SKILL.md"), encoding="utf-8") as f:
        text = f.read()
    hlavicka = text.split("---")[1] if text.startswith("---") else ""
    over(f"{nazev}: user-invocable: false", re.search(r"^user-invocable: false\s*$", hlavicka, re.M) is not None)

over("skill predavka neexistuje", not os.path.exists(os.path.join(slozka, "predavka")))
odkaz = []
# Výslovně povolené cesty: seznam zrušených skillů v instalaci (maže starou kopii z doby před značkou) a jeho test.
# Kdekoli jinde odkaz na zrušený skill dál selže.
POVOLENO = {os.path.join(KOREN, "scripts", "install.py"), os.path.join(KOREN, "tests", "test_install.py")}
for koren, slozky, soubory in os.walk(KOREN):
    slozky[:] = [s for s in slozky if s not in (".git", "__pycache__")]
    for s in soubory:
        if s.endswith((".md", ".py", ".json", ".yml", ".sh")) and s != "test_skilly.py" and os.path.join(koren, s) not in POVOLENO:
            with open(os.path.join(koren, s), encoding="utf-8", errors="replace") as f:
                if "predavka" in f.read():
                    odkaz.append(os.path.join(koren, s))
over("žádný odkaz na zrušený skill predavka", not odkaz)
sys.exit(1 if chyby else 0)
