"""Test hooku červené hlavní větve: python -I tests/test_hlavni_vetev.py

Na dočasném git repozitáři s adresou na GitHub a falešném `gh` (AGENT_KIT_GH, Python skript se
záznamem volání) ověří: červená větev → výzva s odkazem na běh, zelená → nic, `gh` nedostupné
nebo chyba API → tiše nic, mimo git repo → nic a bez volání API, mezipaměť drží výsledek 10 minut
a v jedné session se stejný červený stav při zprávě uživatele ohlásí jen jednou.
Hook se spouští stejně jako v Claude Code (stdin JSON, proměnné prostředí).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
# Háčky s rozbitým vstupem zapisují chybu do logu: v testech do dočasného, ne do ~/.agents/logs/hooky.log.
os.environ["AGENT_KIT_LOG"] = os.path.join(tempfile.mkdtemp(prefix="hooky-log-"), "hooky.log")

sys.stdout.reconfigure(encoding="utf-8")
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "hlavni_vetev.py")
TMP = tempfile.mkdtemp()
STAV = os.path.join(TMP, "stav")
DATA = os.path.join(TMP, "gh.json")
LOG = os.path.join(TMP, "gh.log")
FALESNE_GH = os.path.join(TMP, "falesne_gh.py")
REPO = os.path.join(TMP, "projekt")
MIMO = os.path.join(TMP, "mimo")

with open(FALESNE_GH, "w", encoding="utf-8") as f:
    f.write(
        "import json, os, sys, time\n"
        "with open(os.environ['GH_LOG'], 'a', encoding='utf-8') as f:\n"
        "    f.write(' '.join(sys.argv[1:]) + '\\n')\n"
        "with open(os.environ['GH_DATA'], encoding='utf-8') as f:\n"
        "    d = json.load(f)\n"
        "time.sleep(d.get('spi', 0))\n"
        "if d.get('kod'):\n"
        "    sys.exit(d['kod'])\n"
        "if sys.argv[1:3] == ['repo', 'view']:\n"
        "    print(d.get('vetev', 'main'))\n"
        "else:\n"
        "    print(json.dumps(d['behy']))\n"
    )


def git(*args, cwd=REPO):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


os.makedirs(REPO)
os.makedirs(MIMO)
git("init", "-q")
git("remote", "add", "origin", "https://github.com/Brixyy/zkouska.git")
git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")

CERVENA_URL = "https://github.com/Brixyy/zkouska/actions/runs/2"
CERVENA = [
    {"workflowName": "testy", "event": "push", "status": "in_progress", "conclusion": "", "url": ".../3"},
    {"workflowName": "testy", "event": "push", "status": "completed", "conclusion": "cancelled", "url": ".../7"},
    {"workflowName": "testy", "event": "schedule", "status": "completed", "conclusion": "failure",
     "url": CERVENA_URL},
    {"workflowName": "nasazeni", "event": "push", "status": "completed", "conclusion": "success", "url": ".../1"},
    {"workflowName": "testy", "event": "push", "status": "completed", "conclusion": "success", "url": ".../0"},
]
ZELENA = [
    {"workflowName": "Dependabot Updates", "event": "dynamic", "status": "completed", "conclusion": "failure",
     "url": ".../6"},
    {"workflowName": "regrese", "event": "workflow_dispatch", "status": "completed", "conclusion": "failure",
     "url": ".../5"},
    {"workflowName": "testy", "event": "push", "status": "completed", "conclusion": "success", "url": ".../4"},
    {"workflowName": "testy", "event": "push", "status": "completed", "conclusion": "failure", "url": ".../2"},
]


def gh_vraci(behy=None, kod=0, spi=0):
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump({"behy": behy or [], "kod": kod, "spi": spi}, f)


def path_bez_gh():
    """PATH s gitem, ale bez gh (v Linuxu jsou oba v /usr/bin, proto odkaz na git zvlášť)."""
    slozka = os.path.dirname(shutil.which("git"))
    if not shutil.which("gh", path=slozka):
        return slozka
    jen_git = os.path.join(TMP, "jen-git")
    os.makedirs(jen_git, exist_ok=True)
    os.symlink(shutil.which("git"), os.path.join(jen_git, "git"))
    return jen_git


def novy_stav():
    shutil.rmtree(STAV, ignore_errors=True)
    open(LOG, "w").close()


def volani():
    with open(LOG, encoding="utf-8") as f:
        return [r for r in f.read().splitlines() if r]


def spust(udalost="UserPromptSubmit", cwd=REPO, sid="s1", gh=FALESNE_GH):
    env = {**os.environ, "AGENT_KIT_STAV": STAV, "GH_DATA": DATA, "GH_LOG": LOG}
    env.pop("AGENT_KIT_GH", None)
    if gh:
        env["AGENT_KIT_GH"] = gh
    else:  # skutečné gh, které na PATH není
        env["PATH"] = path_bez_gh()
    vstup = {"hook_event_name": udalost, "session_id": sid, "cwd": cwd, "prompt": "ahoj"}
    p = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(vstup), capture_output=True,
                       text=True, encoding="utf-8", env=env, timeout=10)
    if p.returncode != 0:
        return "KÓD %d" % p.returncode
    return json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] if p.stdout.strip() else ""


def zestarni_mezipamet():
    cesta = os.path.join(STAV, "hlavni_vetev.json")
    with open(cesta, encoding="utf-8") as f:
        stav = json.load(f)
    for zaznam in stav["repo"].values():
        zaznam["cas"] -= 601
    with open(cesta, "w", encoding="utf-8") as f:
        json.dump(stav, f)


chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


try:
    novy_stav()
    gh_vraci(CERVENA)
    text = spust("SessionStart")
    over("červená větev při startu → výzva s odkazem na běh",
         CERVENA_URL in text and "`main`" in text and "Brixyy/zkouska" in text)
    over("výzva říká opravu jako první úkol a jen opravná PR",
         "první úkol" in text and "jen PR, která ji opravují" in text)
    over("červená = poslední rozhodnutý běh workflow; zrušený, běžící ani starší zelený ji neschová",
         CERVENA_URL in text and ".../1" not in text and ".../3" not in text and ".../7" not in text)
    over("v run list se ptá na výchozí větev repozitáře",
         any("run list -R Brixyy/zkouska --branch main" in v for v in volani()))
    over("stejný červený stav se při zprávě v téže session znovu neohlásí", spust() == "")
    over("jiná session ho při zprávě ohlásí", CERVENA_URL in spust(sid="s2"))
    over("mezipaměť: další dotazy do 10 minut API nevolají", len(volani()) == 1)

    gh_vraci(ZELENA)
    over("zelená v mezipaměti se do 10 minut neprojeví", spust(sid="s3") != "")
    zestarni_mezipamet()
    over("po 10 minutách nový dotaz: zelená → nic", spust() == "" and len(volani()) == 2)
    gh_vraci(CERVENA)
    zestarni_mezipamet()
    over("po zezelenání se nové zčervenání v session ohlásí znovu", CERVENA_URL in spust())

    novy_stav()
    gh_vraci(ZELENA)
    over("zelená větev při startu → nic (selhaný Dependabot ani ruční úloha ji nečervení)",
         spust("SessionStart") == "")

    novy_stav()
    gh_vraci(CERVENA)
    over("gh nedostupné → tiše nic", spust("SessionStart", gh=None) == "")
    novy_stav()
    gh_vraci(kod=1)
    over("chyba API → tiše nic", spust("SessionStart") == "")
    over("chyba API se také drží v mezipaměti", spust() == "" and len(volani()) == 1)

    novy_stav()
    gh_vraci(CERVENA)
    over("mimo git repo → nic a bez volání API", spust("SessionStart", cwd=MIMO) == "" and volani() == [])
    over("neexistující cwd → nic", spust("SessionStart", cwd=os.path.join(TMP, "neni")) == "")
    git("remote", "set-url", "origin", "https://gitlab.com/Brixyy/zkouska.git")
    over("repozitář mimo GitHub → nic", spust("SessionStart") == "" and volani() == [])
    git("remote", "set-url", "origin", "git@github.com:Brixyy/zkouska.git")
    git("symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
    novy_stav()
    over("SSH adresa a výchozí větev z gh repo view, když chybí origin/HEAD",
         CERVENA_URL in spust("SessionStart") and volani()[0].startswith("repo view Brixyy/zkouska"))

    over("jiná událost → nic", spust("Stop") == "")
    novy_stav()
    gh_vraci(CERVENA, spi=8)
    zacatek = time.monotonic()
    text = spust("SessionStart")
    over("pomalé API: hook skončí do stropu ~3 s a tiše nic", text == "" and time.monotonic() - zacatek < 5)
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("\n%s" % ("Vše v pořádku." if not chyby else "Chyb: %d" % chyby))
sys.exit(1 if chyby else 0)
