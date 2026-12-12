"""Test kontroly verze pluginu: python -I tests/test_kontrola_verze.py

Ověří pravidlo (změna pluginu bez vyššího `version` → chyba) a celý běh skriptu na dočasném git
repozitáři: návratové kódy 0 a 1 a českou hlášku.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SKRIPT = os.path.join(KOREN, "scripts", "kontrola_verze.py")
sys.path.insert(0, os.path.join(KOREN, "scripts"))
import kontrola_verze as k  # noqa: E402
# Háčky s rozbitým vstupem zapisují chybu do logu: v testech do dočasného, ne do ~/.agents/logs/hooky.log.
os.environ["AGENT_KIT_LOG"] = os.path.join(tempfile.mkdtemp(prefix="hooky-log-"), "hooky.log")

chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


# Pravidlo
over("změna mimo plugin nevyžaduje verzi", k.posoudit(["README.md", "tests/test_x.py", "scripts/stitky.py"], "2.45.0", "2.45.0") is None)
over("pravidla bez zvýšení → chyba", "nezvyšuje verzi" in (k.posoudit(["global/AGENTS.md"], "2.45.0", "2.45.0") or ""))
over("hook úklidu (scripts/uklid.py) je obsah pluginu", k.posoudit(["scripts/uklid.py"], "2.45.0", "2.45.0") is not None)
over("semafor zátěže (scripts/zatez.py, čte ho hook) je obsah pluginu",
     k.posoudit(["scripts/zatez.py"], "2.45.0", "2.45.0") is not None)
for cesta in ("hooks/verze.py", "skills/x/SKILL.md", "output-styles/pro-tebe.md", ".claude-plugin/marketplace.json"):
    over(f"{cesta} vyžaduje verzi", k.posoudit([cesta], "2.45.0", "2.45.0") is not None)
over("smazaná složka agents/ plugin není", k.posoudit(["agents/reviewer.md"], "2.45.0", "2.45.0") is None)
over("zvýšení opravy stačí", k.posoudit(["hooks/pojistka.py"], "2.45.0", "2.45.1") is None)
over("zvýšení vedlejší verze stačí", k.posoudit(["global/AGENTS.md"], "2.45.0", "2.46.0") is None)
over("číselné, ne textové porovnání (2.9 → 2.10)", k.posoudit(["global/AGENTS.md"], "2.9.0", "2.10.0") is None)
over("snížení verze → chyba", k.posoudit(["global/AGENTS.md"], "2.45.0", "2.44.9") is not None)
over("chybějící plugin.json → chyba", k.posoudit(["global/AGENTS.md"], "2.45.0", None) is not None)
over("bez plugin.json v základu nic", k.posoudit(["global/AGENTS.md"], None, "1.0.0") is None)
over("proti čerstvé main stejná verze → chyba s radou", "Čerstvá main" in (k.posoudit(["global/AGENTS.md"], "2.46.0", "2.46.0", cerstva=True) or ""))
over("PR mimo plugin se čerstvé main nedotkne (ani při její vyšší verzi)", k.posoudit(["README.md"], "2.46.0", "2.45.0", cerstva=True) is None)
over("proti čerstvé main vyšší verze stačí", k.posoudit(["global/AGENTS.md"], "2.46.0", "2.47.0", cerstva=True) is None)
hlaska = k.posoudit([f"skills/s{i}/SKILL.md" for i in range(7)], "2.45.0", "2.45.0")
over("dlouhý výčet se zkrátí", "a dalších 2" in hlaska and "skills/s6" not in hlaska)

# Celý běh na dočasném repozitáři
repo = tempfile.mkdtemp()


def g(*a):
    subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True)


def zapis(cesta, text):
    plna = os.path.join(repo, cesta)
    os.makedirs(os.path.dirname(plna), exist_ok=True)
    with open(plna, "w", encoding="utf-8") as f:
        f.write(text)


def commit(zprava):
    g("add", "-A")
    g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", zprava)


def spust(*argumenty):
    prostredi = {k_: v for k_, v in os.environ.items() if k_ != "GITHUB_ACTIONS"}
    return subprocess.run([sys.executable, "-I", SKRIPT, *argumenty], cwd=repo, env=prostredi, capture_output=True, text=True, encoding="utf-8")


g("init", "-q")
zapis(k.PLUGIN, json.dumps({"name": "x", "version": "2.45.0"}))
zapis("global/AGENTS.md", "pravidla")
commit("základ")
zapis("README.md", "popis")
commit("jen README")
over("běh: změna mimo plugin → 0", spust().returncode == 0)
zapis("global/AGENTS.md", "nová pravidla")
commit("pravidla bez verze")
beh = spust()
over("běh: pravidla bez verze → 1 s hláškou", beh.returncode == 1 and "nezvyšuje verzi" in beh.stdout and "global/AGENTS.md" in beh.stdout)
zapis(k.PLUGIN, json.dumps({"name": "x", "version": "2.46.0"}))
zapis("global/AGENTS.md", "ještě novější pravidla")
commit("pravidla s verzí")
over("běh: pravidla se zvýšenou verzí → 0", spust().returncode == 0)
# Souběh: čerstvá main (jiné PR sloučené dřív) už má stejnou verzi 2.46.0 jako tato větev.
g("tag", "cerstva", "HEAD")
beh = spust("HEAD^1", "cerstva")
over("běh: čerstvá main se stejnou verzí → 1 s radou", beh.returncode == 1 and "Čerstvá main" in beh.stdout)
g("tag", "starsi", "HEAD^1")
over("běh: čerstvá main s nižší verzí → 0", spust("HEAD^1", "starsi").returncode == 0)
zapis("README.md", "jen popis po čerstvé main")
commit("jen README po čerstvé main")
over("běh: PR mimo plugin proti čerstvé main se stejnou verzí → 0", spust("HEAD^1", "cerstva").returncode == 0)
g("mv", "global/AGENTS.md", "docs.md")
commit("přesun ven z pluginu")
over("běh: přesun souboru ven z pluginu bez verze → 1", spust().returncode == 1)
shutil.rmtree(repo, ignore_errors=True)

print(f"\n{'Vše prošlo' if not chyby else f'Chyb: {chyby}'}")
sys.exit(1 if chyby else 0)
