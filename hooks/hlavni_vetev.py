"""SessionStart a UserPromptSubmit: upozorní, když je hlavní větev projektu ve `cwd` červená.

Pravidlo „Zelená hlavní větev jako první“ (global/podrobnosti/cekani-a-rychlost.md; Brixyy/agent-kit#132):
hlavní větev Elyonu byla 1. 12. 2026 celé dopoledne červená a nikdo si toho nevšiml. Hook proto
nespoléhá na paměť koordinátora:
- Najde GitHub repozitář projektu (`git remote get-url origin`) a jeho výchozí větev
  (`refs/remotes/origin/HEAD`, záložně `gh repo view`).
- Zjistí poslední dokončený běh každého workflow na výchozí větvi (`gh run list`, jedno volání API).
  Počítají se jen běhy z pushe a plánu (stav kódu na větvi); ruční úlohy a běhy Dependabota ne.
  Červená = poslední rozhodnutý běh některého workflow (success/neutral, nebo failure, timed_out,
  startup_failure) je červený; zrušené a přeskočené běhy stav nemění (concurrency ruší starší běhy).
  Okno je 30 posledních běhů větve: zřídka běžící workflow z něj může vypadnout a přejmenovaný
  workflow, který naposledy selhal, hlásí červenou, dokud z okna nevypadne.
- Šetrnost k API (Levné CI, bod 5): výsledek na repozitář drží mezipaměť ~/.agents/stav/hlavni_vetev.json
  10 minut (i neúspěch dotazu), takže zprávy uživatele API většinou vůbec nevolají.
- Při startu session vloží výzvu vždy, když je větev červená; při zprávě uživatele jen jednou na každý
  nový červený stav v dané session.
Mimo git repo, mimo GitHub, bez `gh` nebo při chybě API tiše nic. Celý hook má strop ~3 s.
Pro testy: AGENT_KIT_STAV mění složku mezipaměti, AGENT_KIT_GH je cesta k Python skriptu místo `gh`.
Test: python -I tests/test_hlavni_vetev.py
"""
import json
import os
import re
import subprocess
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spolecne import zapis_chybu  # noqa: E402

STROP = 3.0  # s, celý hook; start session se nesmí zdržet
PLATNOST = 600  # s, mezipaměť výsledku na repozitář
STARI = 2 * 24 * 3600  # záznamy starší 2 dní se smažou
CERVENE = {"failure", "timed_out", "startup_failure"}
ZELENE = {"success", "neutral"}
UDALOSTI = {"push", "schedule"}  # běhy, které ukazují stav kódu na větvi
GITHUB = re.compile(r"github\.com[:/]+([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
ZACATEK = time.monotonic()


def zbyva():
    return STROP - (time.monotonic() - ZACATEK)


def spust(prikaz, cwd=None):
    """Výstup příkazu, nebo None při chybě, nenulovém kódu nebo vyčerpaném stropu."""
    cas = zbyva()
    if cas <= 0.1:
        return None
    try:
        p = subprocess.run(prikaz, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                           timeout=cas, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return p.stdout.strip() if p.returncode == 0 else None


def gh(*args):
    nahrada = os.environ.get("AGENT_KIT_GH")
    return spust(([sys.executable, "-I", nahrada] if nahrada else ["gh"]) + list(args))


def soubor_stavu():
    slozka = os.environ.get("AGENT_KIT_STAV") or os.path.join(os.path.expanduser("~"), ".agents", "stav")
    return os.path.join(slozka, "hlavni_vetev.json")


def nacti():
    try:
        with open(soubor_stavu(), encoding="utf-8") as f:
            stav = json.load(f)
        if isinstance(stav, dict):
            return {"repo": stav.get("repo") or {}, "oznameno": stav.get("oznameno") or {}}
    except (OSError, ValueError):
        pass
    return {"repo": {}, "oznameno": {}}


def uloz(stav):
    ted = time.time()
    stav["repo"] = {k: v for k, v in stav["repo"].items() if ted - v.get("cas", 0) < STARI}
    stav["oznameno"] = {k: v for k, v in stav["oznameno"].items() if ted - v.get("cas", 0) < STARI}
    cesta = soubor_stavu()
    os.makedirs(os.path.dirname(cesta), exist_ok=True)
    docasny = "%s.%d.tmp" % (cesta, os.getpid())
    with open(docasny, "w", encoding="utf-8") as f:
        json.dump(stav, f)
    os.replace(docasny, cesta)


def repozitar(cwd):
    """(owner/repo, kořen checkoutu) pro GitHub repozitář ve cwd, jinak None."""
    if not cwd or not os.path.isdir(cwd):
        return None
    koren = spust(["git", "rev-parse", "--show-toplevel"], cwd)
    adresa = koren and spust(["git", "remote", "get-url", "origin"], cwd)
    shoda = adresa and GITHUB.search(adresa)
    return (shoda.group(1) + "/" + shoda.group(2), koren) if shoda else None


def vychozi_vetev(repo, koren):
    odkaz = spust(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], koren)
    if odkaz and odkaz.startswith("origin/"):
        return odkaz[len("origin/"):]
    return gh("repo", "view", repo, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name") or None


def zjisti(repo, koren):
    """{"vetev", "cervene": [{"workflow", "url"}]}, nebo None, když stav nejde zjistit."""
    vetev = vychozi_vetev(repo, koren)
    if not vetev:
        return None
    vystup = gh("run", "list", "-R", repo, "--branch", vetev, "--limit", "30",
                "--json", "workflowName,event,status,conclusion,url")
    try:
        behy = json.loads(vystup) if vystup else None
    except ValueError:
        return None
    if not isinstance(behy, list):
        return None
    posledni = {}
    for beh in behy:  # gh vrací od nejnovějšího
        if (isinstance(beh, dict) and beh.get("status") == "completed" and beh.get("event") in UDALOSTI
                and beh.get("conclusion") in CERVENE | ZELENE):
            posledni.setdefault(beh.get("workflowName"), beh)
    cervene = [{"workflow": b.get("workflowName") or "CI", "url": b.get("url") or ""}
               for b in posledni.values() if b.get("conclusion") in CERVENE]
    return {"vetev": vetev, "cervene": cervene}


def vyzva(repo, vysledek):
    behy = ", ".join("%s: %s" % (b["workflow"], b["url"]) for b in vysledek["cervene"])
    return (
        f"Hlavní větev `{vysledek['vetev']}` projektu {repo} je červená ({behy}). Oprava je první úkol; "
        "do opravy se slučují jen PR, která ji opravují, a nic se nenasazuje (global/podrobnosti/"
        "cekani-a-rychlost.md, Zelená hlavní větev jako první). Jednou větou to řekni uživateli."
    )


def zpracuj(vstup):
    """Vrátí JSON výstupu hooku (dict) nebo None."""
    udalost = vstup.get("hook_event_name")
    if udalost not in ("SessionStart", "UserPromptSubmit"):
        return None
    nalez = repozitar(vstup.get("cwd"))
    if not nalez:
        return None
    repo, koren = nalez
    stav = nacti()
    ted = time.time()
    zaznam = stav["repo"].get(repo)
    if not zaznam or not 0 <= ted - zaznam.get("cas", 0) < PLATNOST:
        zaznam = {"cas": ted, "vysledek": zjisti(repo, koren)}  # i neúspěch: API znovu až za 10 minut
        stav["repo"][repo] = zaznam
    vysledek = zaznam.get("vysledek")
    session = vstup.get("session_id") if isinstance(vstup.get("session_id"), str) else ""
    klic_session = session + " " + repo
    text = None
    if vysledek and vysledek.get("cervene"):
        otisk = " ".join(sorted(b["url"] for b in vysledek["cervene"]))
        drive = stav["oznameno"].get(klic_session, {}).get("otisk")
        if udalost == "SessionStart" or not session or otisk != drive:
            text = vyzva(repo, vysledek)
            if session:
                stav["oznameno"][klic_session] = {"cas": ted, "otisk": otisk}
    elif vysledek:  # zelená: příští zčervenání se v session ohlásí znovu
        stav["oznameno"].pop(klic_session, None)
    try:
        uloz(stav)
    except OSError:
        pass
    if not text:
        return None
    return {"hookSpecificOutput": {"hookEventName": udalost, "additionalContext": text}}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
        vysledek = zpracuj(json.load(sys.stdin))
        if vysledek:
            print(json.dumps(vysledek, ensure_ascii=False))
    except Exception as chyba:
        zapis_chybu("hlavni_vetev", chyba)
    sys.exit(0)
