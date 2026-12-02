"""Test install.py (kopie pravidel, skills a pojistky pro Codex): python -I tests/test_install.py
Běží v prázdném dočasném domově, na skutečné ~/.agents ani ~/.codex nesahá."""
import json
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
INSTALL = os.path.join(KIT, "scripts", "install.py")
chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


def spust(domov, *argumenty):
    env = dict(os.environ, HOME=domov, USERPROFILE=domov)
    return subprocess.run([sys.executable, "-I", INSTALL, *argumenty], capture_output=True, text=True,
                          encoding="utf-8", env=env)


def stejne(a, b):
    with open(a, "rb") as f, open(b, "rb") as g:
        return f.read() == g.read()


with tempfile.TemporaryDirectory() as domov:
    os.makedirs(os.path.join(domov, ".codex"))
    r = spust(domov)
    over("instalace skončí bez chyby", r.returncode == 0)
    agents, codex = os.path.join(domov, ".agents"), os.path.join(domov, ".codex")
    podrobnosti = sorted(os.path.join("podrobnosti", n) for n in os.listdir(os.path.join(KIT, "global", "podrobnosti")))
    over("podrobnosti mají rejstřík README.md", os.path.join("podrobnosti", "README.md") in podrobnosti)
    for nazev in ["AGENTS.md"] + podrobnosti:
        over(f"pravidla {nazev} zkopírována do ~/.agents i ~/.codex",
             stejne(os.path.join(KIT, "global", nazev), os.path.join(agents, nazev))
             and stejne(os.path.join(KIT, "global", nazev), os.path.join(codex, nazev)))
    over("skills zkopírovány", os.path.isfile(os.path.join(agents, "skills", "prace-workflow", "SKILL.md")))
    over("pojistka zkopírovaná jako aktuální kopie",
         stejne(os.path.join(KIT, "hooks", "pojistka.py"), os.path.join(agents, "hooks", "pojistka.py")))
    over("úklid procesů zkopírován",
         stejne(os.path.join(KIT, "scripts", "uklid.py"), os.path.join(agents, "scripts", "uklid.py")))
    with open(os.path.join(codex, "hooks.json"), encoding="utf-8") as f:
        hooky = json.load(f)
    over("hook pojistky v ~/.codex/hooks.json", "pojistka.py" in json.dumps(hooky["hooks"]["PreToolUse"]))
    r2 = spust(domov)
    with open(os.path.join(codex, "hooks.json"), encoding="utf-8") as f:
        po = json.load(f)
    over("opakované spuštění hook nezdvojí a nezakládá zálohy",
         r2.returncode == 0 and po == hooky and not os.path.exists(os.path.join(agents, "AGENTS.md.bak")))
    # Zastaralá kopie se přepíše a stará verze zálohuje.
    with open(os.path.join(agents, "AGENTS.md"), "w", encoding="utf-8") as f:
        f.write("stará kopie\n")
    spust(domov)
    over("zastaralá kopie se obnoví a stará verze se zazálohuje",
         stejne(os.path.join(KIT, "global", "AGENTS.md"), os.path.join(agents, "AGENTS.md"))
         and os.path.isfile(os.path.join(agents, "AGENTS.md.bak")))

with tempfile.TemporaryDirectory() as domov:
    r = spust(domov, "--bez-pojistky")
    over("--bez-pojistky: pravidla ano, pojistka a hook Codexu ne",
         r.returncode == 0 and os.path.isfile(os.path.join(domov, ".agents", "AGENTS.md"))
         and not os.path.exists(os.path.join(domov, ".agents", "hooks", "pojistka.py"))
         and not os.path.exists(os.path.join(domov, ".codex", "hooks.json")))

print("VŠE OK" if not chyby else f"{chyby} CHYB")
sys.exit(1 if chyby else 0)
