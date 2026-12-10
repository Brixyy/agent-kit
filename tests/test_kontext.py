"""Test vkládaných pravidel: python -I tests/test_kontext.py

Claude Code vloží z hooku nejvýš 10 000 znaků; delší text nahradí náhledem prvních 2 000
a zbytek agent neuvidí (29. 10. 2026 tak zapadlo pravidlo o vykreslování diagramů).
Jádro pravidel proto musí zůstat pod limitem s rezervou, lokálně (hook) i v cloudu.
"""
import json
import os
import subprocess
import sys
import tempfile
# Háčky s rozbitým vstupem zapisují chybu do logu: v testech do dočasného, ne do ~/.agents/logs/hooky.log.
os.environ["AGENT_KIT_LOG"] = os.path.join(tempfile.mkdtemp(prefix="hooky-log-"), "hooky.log")

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIMIT = 10_000  # https://code.claude.com/docs/en/hooks (additionalContext a stdout)
REZERVA = 9_000
JADRO = 8_500  # rezerva pro výtah o uživateli a delší cesty (audit Brixyy/agent-kit#96)
CESTA = 150  # rozpočet na absolutní cestu k podrobnostem; skutečná délka závisí na stroji
CESTA_KARTY = 60  # totéž pro cestu ke scripts/karta.py (v CI ~55 znaků, jako dřív)
# Podrobnosti (global/podrobnosti/, nevkládají se, ale agent je čte při práci): za 9 dní narostly z 63 na 95 tis.
# znaků (audit Brixyy/agent-kit#275). Strop 100 tis. je jen pojistka proti dalšímu růstu; CÍL je stáhnout je pod 80 tis.
# a pak strop snížit, ať test dnes nepadne hned.
PODROBNOSTI = 100_000
CLOUD_HLAVICKA = 600  # úvodní řádky, odkaz na podrobnosti a na výtah o uživateli z cloudroom/sandbox.sh

def spust(source):
    vystup = subprocess.run(
        [sys.executable, "-I", os.path.join(KOREN, "hooks", "kontext.py")],
        input=json.dumps({"hook_event_name": "SessionStart", "source": source}),
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout
    return json.loads(vystup)["hookSpecificOutput"]["additionalContext"]


start = spust("startup")
text = spust("compact")  # nejdelší varianta (s připomínkou jazyka), měří se rozpočet
with open(os.path.join(KOREN, "global", "AGENTS.md"), encoding="utf-8") as f:
    jadro = f.read()

# Měří se bez skutečné cesty, aby výsledek nezávisel na stroji (worktree, nainstalovaný plugin).
cesta = text.rsplit("`", 2)[-2]
assert cesta.endswith("README.md"), "hook změnil formát řádku s cestou, uprav měření"
cesta_karty = text.rsplit("`", 4)[1].split('"')[1]
assert cesta_karty.endswith("karta.py"), "hook změnil formát řádku s kartou, uprav měření"
delka = len(text) - len(cesta) + CESTA - len(cesta_karty) + CESTA_KARTY

podrobnosti = 0
for kor, _, soubory in os.walk(os.path.join(KOREN, "global", "podrobnosti")):
    for soubor in (n for n in soubory if n.endswith(".md")):
        with open(os.path.join(kor, soubor), encoding="utf-8") as f:
            podrobnosti += len(f.read())  # ve znacích, ne v bajtech

chyby = 0
for nazev, ok in [
    (f"hook vloží {delka} znaků (cesty počítané jako {CESTA} a {CESTA_KARTY}), rezerva {REZERVA}", delka <= REZERVA),
    (f"jádro má {len(jadro)} znaků, limit {JADRO}", len(jadro) <= JADRO),
    (f"podrobnosti mají {podrobnosti} znaků, strop {PODROBNOSTI} (cíl pod 80 000)", podrobnosti <= PODROBNOSTI),
    (f"cloud vypíše asi {len(jadro) + CLOUD_HLAVICKA} znaků, limit {LIMIT}", len(jadro) + CLOUD_HLAVICKA <= LIMIT),
    ("hook předá cestu k podrobnostem, soubor existuje",
     "podrobnosti" in text and os.path.isfile(os.path.join(KOREN, "global", "podrobnosti", "README.md"))),
    ("pravidlo o vykreslování diagramů je v jádru", "vykresli jako obrázek" in jadro),
    # Brixyy/asistent#390: po zkrácení kontextu agent opakovaně přešel do angličtiny
    ("po zkrácení kontextu je navrch připomínka češtiny", text.startswith("Kontext byl právě zkrácen")),
    ("při běžném startu připomínka není", start.startswith(jadro[:40])),
    # 20. 11. 2026: pod-session 2,5 h stála na „čekám na doběhnutí testů“
    ("pravidlo „žádné čekám bez budíku“ je v podrobnostech i ve skillu koordinátora",
     "čekám“ bez budíku" in open(os.path.join(KOREN, "global", "podrobnosti", "cekani-a-rychlost.md"), encoding="utf-8").read()
     and "čekám bez budíku" in open(os.path.join(KOREN, "skills", "koordinator", "SKILL.md"), encoding="utf-8").read()),
]:
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)

print("VŠE OK" if not chyby else f"{chyby} CHYB")
sys.exit(1 if chyby else 0)
