"""Test podrobností pravidel: python -I tests/test_podrobnosti.py

Hlídá strukturu global/podrobnosti/: každý soubor je v rejstříku README.md, každý odkaz
`podrobnosti/<soubor>.md` a `<soubor>.md` v pravidlech, skillech a hoocích míří na existující soubor,
soubory mají rozumnou velikost a žádný odkaz nesměřuje na zrušený soubor PODROBNOSTI.md.
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SLOZKA = os.path.join(KOREN, "global", "podrobnosti")
chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


def cti(cesta):
    with open(cesta, encoding="utf-8") as f:
        return f.read()


soubory = sorted(n for n in os.listdir(SLOZKA) if n.endswith(".md"))
rejstrik = cti(os.path.join(SLOZKA, "README.md"))
over("složka podrobností má rejstřík README.md", "README.md" in soubory)
for n in soubory:
    if n == "README.md":
        continue
    over(f"{n} je v rejstříku", f"`{n}`" in rejstrik)
    d = len(cti(os.path.join(SLOZKA, n)))
    over(f"{n} má {d} znaků (cíl 1 500 až 10 000, aby agent četl jen, co řeší)", 1500 <= d <= 10000)
for odkaz in re.findall(r"\| `([\w-]+\.md)` \|", rejstrik):
    over(f"rejstřík odkazuje na existující {odkaz}", odkaz in soubory)

# odkazy `podrobnosti/<soubor>.md` v celém repu (kromě testů) míří na existující soubor
zname = set(soubory)
nalezeno = 0
for koren, slozky, nazvy in os.walk(KOREN):
    slozky[:] = [s for s in slozky if s not in (".git", "tests", "__pycache__")]
    for nazev in nazvy:
        if not nazev.endswith((".md", ".py", ".yml", ".sh", ".json")):
            continue
        cesta = os.path.join(koren, nazev)
        text = cti(cesta)
        rel = os.path.relpath(cesta, KOREN).replace("\\", "/")
        for soubor in re.findall(r"podrobnosti/([\w-]+\.md)", text):
            nalezeno += 1
            over(f"{rel}: odkaz na podrobnosti/{soubor} existuje", soubor in zname)
        over(f"{rel}: bez odkazu na zrušený PODROBNOSTI.md", "PODROBNOSTI" not in text)
over("odkazy na podrobnosti v repu existují (aspoň jeden nalezen)", nalezeno > 0)

# odkazy mezi soubory podrobností bez předpony: `<soubor>.md` (malá písmena; AGENTS.md, DESIGN.md… jsou jinde)
for n in soubory:
    for odkaz in re.findall(r"`([a-z][a-z-]*\.md)`", cti(os.path.join(SLOZKA, n))):
        over(f"{n}: odkaz na {odkaz} existuje", odkaz in zname)

print(f"\n{'Vše prošlo' if not chyby else f'Chyb: {chyby}'}")
sys.exit(1 if chyby else 0)
