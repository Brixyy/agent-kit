"""Stop: koordinátor, který končí tah bez běžícího pod-vlákna, ač má v zásobníku ticket `k práci`, dostane pokyn vzít další úkol.

Uživatel 9. 12. 2026 (Brixyy/asistent#498): koordinátor po doběhnutí posledního pod-vlákna stál do další zprávy uživatele
(3., 5., 6. a 8. 12.), i když měl připravené tickety; pravidlo ve skillu `koordinator` (Brixyy/agent-kit#219) samo nestačí.
Hook nic nespouští a nic nevypíná, jen jednou za tah vrátí koordinátorovi důvod, proč ještě nemá končit.
Spustí se, jen když platí všechno z toho:
- vlákno je koordinátor: nemá rodiče a založilo aspoň jedno pod-vlákno s názvem `#<č> …` (formát skillu `koordinator`);
- žádné jeho pod-vlákno neběží (běžící dítě ho po doběhnutí samo vzbudí) a nemá běžící úlohu na pozadí;
- repozitář vlákna (`origin`) má otevřené issue se štítkem `k práci` (stav „zadáno a připraveno“, vylučuje `čeká na uživatele`,
  `pozastaveno`, `rozpracováno`; `global/podrobnosti/stitky.md`).
Podruhé v témže tahu (`stop_hook_active`) pustí, aby se nezacyklil; při jakékoli chybě pustí. Hranice a strop souběhu z `KOORDINACE.md`
hook nezná: koordinátor je ověří a když nic z ticketů vzít nesmí, napíše v ⏳ přesně čím (pokyn v textu důvodu).
Test: python -I tests/test_koordinator.py
"""
import json
import os
import re
import shutil
import subprocess
import sys

BEZI = ("pending", "starting", "active", "stopping")  # stavy vlákna (`room-cli thread list --status`), kdy dítě pracuje
STITEK = "k práci"
LIMIT_TICKETU = 5  # tolik ticketů se vypíše do důvodu
LIMIT_S = 4  # jedno volání room-cli, git nebo gh; hook má limit 20 s (4 volání)

DUVOD = (
    "Jsi koordinátor, nic ti neběží a v zásobníku jsou připravené tickety (štítek `{stitek}`): {tickety}. Nekonči tah. "
    "Podle skillu `koordinator` („Volné kapacity doplňuj sám a hned“) vezmi další úkol podle priority a rozjeď ho, "
    "až do stropu souběhu z `KOORDINACE.md`; budík ani slib „zítra“ práci nenahrazuje. Nejdřív ověř proti Hranicím v `KOORDINACE.md` "
    "a proti běžící práci nad týmiž soubory, co smíš vzít. Když nesmíš nic, napiš v ⏳ Dělám dál přesně čím (které tickety drží která "
    "Hranice nebo rozhodnutí) a ticketům, které připravené nejsou, oprav štítek. Čeká-li tah na odpověď uživatele na otázku, napiš to."
)


def pust(prikaz, cwd=None):
    """Výstup příkazu jako text, při chybě nebo vypršení času None. `room-cli` je na Windows `.cmd` s procesem node, který drží
    roury i po zabití cmd: po vypršení se zabije celý strom (jako v budik.py), jinak by hook přesáhl limit a Claude Code ho přeskočil."""
    if prikaz[0] == "room-cli":
        prikaz = [shutil.which("room-cli") or os.environ.get("ROOM_CLI_CMD") or os.environ.get("ROOM_CLI") or "room-cli"] + prikaz[1:]
    try:
        proces = subprocess.Popen(prikaz, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=cwd,
                                  start_new_session=(os.name != "nt"))
    except OSError:
        return None
    try:
        vystup, _ = proces.communicate(timeout=LIMIT_S)
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proces.pid)], capture_output=True, timeout=1)
            else:
                os.killpg(proces.pid, 9)
        except (OSError, subprocess.TimeoutExpired):
            pass
        return None
    return vystup.decode("utf-8", "replace") if proces.returncode == 0 else None


def volne_vlakno(vlakno_id, room_cli=pust):
    """Je vlákno koordinátor, kterému nic neběží? Koordinátor nemá rodiče a založil aspoň jedno pod-vlákno s názvem `#<č> …`
    (formát skillu `koordinator`; review a ověření UI se jmenují jinak, takže obyčejné vlákno s reviewerem koordinátor není).
    Běžící dítě ho po doběhnutí samo vzbudí. Neznámý stav nebo chyba = False (nenaléhat)."""
    deti = room_cli(["room-cli", "thread", "list", "--parent-thread", vlakno_id, "--include-archived", "--json", "--all"])
    sam = room_cli(["room-cli", "thread", "show", vlakno_id, "--json"])
    if deti is None or sam is None:
        return False
    try:
        deti = json.loads(deti)
        vlakno = json.loads(sam)["thread"]
        if vlakno.get("parentThreadId") or not any(str(d.get("title", "")).startswith("#") for d in deti):
            return False
        if any(d.get("status") in BEZI and not d.get("archivedAt") for d in deti):
            return False
        return not any(vlakno.get(k) for k in ("activeBackgroundAgentCount", "activeBackgroundCommandCount", "activeWorkflowCount"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def repozitar(cwd):
    """`owner/repo` z `origin` složky cwd."""
    url = pust(["git", "remote", "get-url", "origin"], cwd=cwd)
    m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?\s*$", url or "")
    return m.group(1) if m else None


def pripravene(repo):
    """Otevřená issues se štítkem `k práci` jako (číslo, název), v pořadí práce (`naléhavé`, `priorita`, pak nejnižší číslo; stitky.md);
    při chybě None."""
    vystup = pust(["gh", "issue", "list", "-R", repo, "--state", "open", "--label", STITEK, "--json", "number,title,labels", "-L", "50"])
    try:
        issues = json.loads(vystup)
        poradi = lambda i: ({"naléhavé": 0, "priorita": 1}.get(next((l["name"] for l in i["labels"] if l["name"] in ("naléhavé", "priorita")), ""), 2), i["number"])
        return [(i["number"], i["title"]) for i in sorted(issues, key=poradi)]
    except (ValueError, KeyError, TypeError):
        return None


def rozhodni(vstup, volne=volne_vlakno, zasobnik=pripravene, repo=repozitar):
    if vstup.get("stop_hook_active"):
        return None
    vlakno = os.environ.get("ROOM_THREAD_ID")
    if not vlakno or not volne(vlakno):
        return None
    kde = repo(vstup.get("cwd"))
    tickety = zasobnik(kde) if kde else None
    if not tickety:
        return None
    vypis = "; ".join(f"{kde}#{c} {n}" for c, n in tickety[:LIMIT_TICKETU])
    if len(tickety) > LIMIT_TICKETU:
        vypis += f" … a dalších {len(tickety) - LIMIT_TICKETU}"
    return {"decision": "block", "reason": DUVOD.format(stitek=STITEK, tickety=vypis)}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
        vysledek = rozhodni(json.load(sys.stdin))
        if vysledek:
            print(json.dumps(vysledek, ensure_ascii=False))
    except Exception:
        pass
    sys.exit(0)
