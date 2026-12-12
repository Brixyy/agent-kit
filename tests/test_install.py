"""Test install.py (kopie pravidel, skills a pojistky do ~/.agents): python -I tests/test_install.py
Běží v prázdném dočasném domově, na skutečné ~/.agents nesahá a ~/.codex nikdy nezakládá ani neplní."""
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
    os.makedirs(os.path.join(domov, ".codex"))  # po odchodu z Codexu se do něj nesmí nic kopírovat
    r = spust(domov)
    over("instalace skončí bez chyby", r.returncode == 0)
    agents, codex = os.path.join(domov, ".agents"), os.path.join(domov, ".codex")
    podrobnosti = sorted(os.path.join("podrobnosti", n) for n in os.listdir(os.path.join(KIT, "global", "podrobnosti")))
    over("podrobnosti mají rejstřík README.md", os.path.join("podrobnosti", "README.md") in podrobnosti)
    for nazev in ["AGENTS.md"] + podrobnosti:
        over(f"pravidla {nazev} zkopírována do ~/.agents", stejne(os.path.join(KIT, "global", nazev), os.path.join(agents, nazev)))
    over("~/.codex zůstal prázdný (Codex se nepoužívá)", os.listdir(codex) == [])
    over("skills zkopírovány", os.path.isfile(os.path.join(agents, "skills", "prace-workflow", "SKILL.md")))
    over("pojistka zkopírovaná jako aktuální kopie",
         stejne(os.path.join(KIT, "hooks", "pojistka.py"), os.path.join(agents, "hooks", "pojistka.py")))
    over("společný modul háčků zkopírovaný vedle pojistky",
         stejne(os.path.join(KIT, "hooks", "spolecne.py"), os.path.join(agents, "hooks", "spolecne.py")))
    # Kopie pojistky musí běžet sama (Codex): import společného modulu z ~/.agents/hooks.
    beh = subprocess.run([sys.executable, "-I", os.path.join(agents, "hooks", "pojistka.py")], input=json.dumps(
        {"tool_name": "Bash", "tool_input": {"command": "ls"}}), capture_output=True, text=True, encoding="utf-8", timeout=30)
    over("kopie pojistky běží v ~/.agents/hooks", beh.returncode == 0 and "deny" not in beh.stdout)
    over("úklid procesů zkopírován",
         stejne(os.path.join(KIT, "scripts", "uklid.py"), os.path.join(agents, "scripts", "uklid.py")))
    over("semafor zátěže zkopírován",
         stejne(os.path.join(KIT, "scripts", "zatez.py"), os.path.join(agents, "scripts", "zatez.py")))
    over("úklid větví a kopií zkopírován",
         stejne(os.path.join(KIT, "scripts", "uklid_lokalni.py"), os.path.join(agents, "scripts", "uklid_lokalni.py")))
    r2 = spust(domov)
    over("opakované spuštění nezakládá zálohy ani ~/.codex/hooks.json",
         r2.returncode == 0 and not os.path.exists(os.path.join(agents, "AGENTS.md.bak")) and os.listdir(codex) == [])
    # Zastaralá kopie se přepíše a stará verze zálohuje.
    with open(os.path.join(agents, "AGENTS.md"), "w", encoding="utf-8") as f:
        f.write("stará kopie\n")
    spust(domov)
    over("zastaralá kopie se obnoví a stará verze se zazálohuje",
         stejne(os.path.join(KIT, "global", "AGENTS.md"), os.path.join(agents, "AGENTS.md"))
         and os.path.isfile(os.path.join(agents, "AGENTS.md.bak")))

with tempfile.TemporaryDirectory() as domov:
    r = spust(domov, "--cloud")
    over("--cloud: pravidla a karta ano, pojistka, modul háčků a úklid ne",
         r.returncode == 0 and os.path.isfile(os.path.join(domov, ".agents", "AGENTS.md"))
         and os.path.isfile(os.path.join(domov, ".agents", "scripts", "karta.py"))
         and not os.path.exists(os.path.join(domov, ".agents", "hooks"))
         and not os.path.exists(os.path.join(domov, ".agents", "scripts", "uklid.py"))
         and not os.path.exists(os.path.join(domov, ".agents", "scripts", "zatez.py"))
         and not os.path.exists(os.path.join(domov, ".agents", "scripts", "uklid_lokalni.py")))

with tempfile.TemporaryDirectory() as domov:
    r = spust(domov, "--neznamy")
    over("neznámý přepínač skončí kódem 2 a nic nenainstaluje",
         r.returncode == 2 and not os.path.exists(os.path.join(domov, ".agents")))

# Zrušené skilly: maže se jen to, co agent-kit sám nainstaloval (značka) nebo co je jeho zrušená kopie (první běh bez značky).
with tempfile.TemporaryDirectory() as domov:
    skilly = os.path.join(domov, ".agents", "skills")

    def napis_skill(nazev, jmeno, popis):
        os.makedirs(os.path.join(skilly, nazev), exist_ok=True)
        with open(os.path.join(skilly, nazev, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(["---", f"name: {jmeno}", f"description: {popis}", "---", "obsah", ""]))

    napis_skill("predavka", "predavka", "Předávka rozpracované práce jinému vláknu.")  # stará kopie bez značky
    napis_skill("rozhodnuti", "rozhodnuti", "Vypiš rozhodnutí z aktuální práce, kterými si nejsi jistý.")  # zrušen v 2.47.0
    napis_skill("cizi", "cizi", "Cizí skill, ne z agent-kitu.")
    napis_skill("predavka-cizi", "predavka", "Něčí vlastní skill stejného jména.")
    r = spust(domov)
    over("první běh bez značky smaže starou kopii skillu predavka", r.returncode == 0 and not os.path.exists(os.path.join(skilly, "predavka")))
    over("první běh bez značky smaže i starou kopii skillu rozhodnuti", not os.path.exists(os.path.join(skilly, "rozhodnuti")))
    over("cizí skilly zůstanou", os.path.isfile(os.path.join(skilly, "cizi", "SKILL.md"))
         and os.path.isfile(os.path.join(skilly, "predavka-cizi", "SKILL.md")))
    napis_skill("predavka", "predavka", "Můj vlastní skill se jménem predavka, ne z agent-kitu.")
    spust(domov)
    over("skill predavka s jiným popisem (cizí) se nesmaže", os.path.isfile(os.path.join(skilly, "predavka", "SKILL.md")))
    # Značka: skill, který agent-kit nainstaloval a pak zmizel z repa, se smaže; cizí ne.
    with open(os.path.join(domov, ".agents", ".agent-kit-skilly.json"), encoding="utf-8") as f:
        znacka = json.load(f)
    over("značka obsahuje nainstalované skilly agent-kitu, ne cizí", "prace-workflow" in znacka["skills"] and "cizi" not in znacka["skills"])
    znacka["skills"] += ["zruseny", "../mimo"]
    os.makedirs(os.path.join(domov, ".agents", "mimo"))
    with open(os.path.join(domov, ".agents", ".agent-kit-skilly.json"), "w", encoding="utf-8") as f:
        json.dump(znacka, f)
    napis_skill("zruseny", "zruseny", "Dřív nainstalovaný agent-kitem.")
    spust(domov)
    over("skill ze značky, který v repu není, se smaže", not os.path.exists(os.path.join(skilly, "zruseny")))
    over("cesta mimo složku skillů ve značce se nesmaže, aktuální skilly zůstanou",
         os.path.isdir(os.path.join(domov, ".agents", "mimo")) and os.path.isfile(os.path.join(skilly, "prace-workflow", "SKILL.md")))

# Poškozená značka a odkazy: nic cizího se nesmaže a instalace nespadne.
with tempfile.TemporaryDirectory() as domov:
    skilly = os.path.join(domov, ".agents", "skills")
    znacka = os.path.join(domov, ".agents", ".agent-kit-skilly.json")
    os.makedirs(os.path.join(skilly, "a"))
    os.makedirs(os.path.join(skilly, "predavka"))
    with open(os.path.join(skilly, "predavka", "SKILL.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(["---", "name: predavka", "description: Předávka práce do nové session nebo jinému vláknu.", "---", ""]))
    for obsah in ('{"skills": "ab"}', '{"skills": null}', "[1, 2]", "není json"):
        with open(znacka, "w", encoding="utf-8") as f:
            f.write(obsah)
        r = spust(domov)
        over(f"poškozená značka {obsah!r}: instalace projde a cizí skill zůstane", r.returncode == 0 and os.path.isdir(os.path.join(skilly, "a")))
    over("stará verze skillu predavka (jiný začátek popisu) se smaže", not os.path.exists(os.path.join(skilly, "predavka")))
    cizi = os.path.join(domov, "cizi-data")
    os.makedirs(cizi)
    try:
        os.symlink(cizi, os.path.join(skilly, "zruseny"), target_is_directory=True)
    except OSError:
        print("PŘESKOČENO odkaz na složku (symlink nelze vytvořit)")
    else:
        with open(znacka, "w", encoding="utf-8") as f:
            json.dump({"skills": ["zruseny"]}, f)
        r = spust(domov)
        over("odkaz na složku ve značce: instalace projde a cizí data zůstanou", r.returncode == 0 and os.path.isdir(cizi))

print("VŠE OK" if not chyby else f"{chyby} CHYB")
sys.exit(1 if chyby else 0)
