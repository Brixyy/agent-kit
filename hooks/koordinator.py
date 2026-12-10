"""Stop: koordinátor, který končí tah s méně běžícími pracovníky, než dovoluje strop souběhu, ač má v zásobníku ticket `k práci`,
dostane pokyn doplnit kapacitu.

Uživatel 9. 12. 2026 (Brixyy/asistent#498): koordinátor po doběhnutí posledního pod-vlákna stál do další zprávy uživatele
(3., 5., 6. a 8. 12.), i když měl připravené tickety; pravidlo ve skillu `koordinator` (Brixyy/agent-kit#219) samo nestačí.
Uživatel 10. 12. 2026 (Brixyy/agent-kit#318): Elyon měl běžícího 1 pracovníka ze 6 a hook mlčel, protože hlídal jen nulu
a vynechával koordinátora dne spuštěného Loopem.
Hook nic nespouští a nic nevypíná, jen jednou za tah vrátí koordinátorovi důvod, proč ještě nemá končit.
Spustí se, jen když platí všechno z toho:
- vlákno je koordinátor: nemá rodiče a založilo aspoň dvě pod-vlákna s názvem `#<č> …` (formát skillu `koordinator`);
  koordinátor dne spuštěný Loopem se počítá také;
- běží méně jeho pod-vláken `#<č> …` (pracovníků), než je strop souběhu z `KOORDINACE.md` v kořeni repozitáře (součet Local
  a Cloud, jinak první číslo za „Strop souběhu:“; bez souboru nebo čísla strop 1, tedy zásah jen když neběží nic);
  review a ověření UI se nepočítají; nečeká mu zpráva od uživatele. Pracovníky převzaté od předchůdce (štafeta) hook
  nevidí, protože jejich rodič je předchůdce: koordinátor je do stropu připočte sám (pokyn v textu důvodu);
- repozitář vlákna (`origin`) má otevřené issue se štítkem `k práci` (stav „zadáno a připraveno“; má-li issue omylem i jiný stavový štítek, nepočítá se;
  `global/podrobnosti/stitky.md`).
Během pauzy uživatele (`pauza.py`, uživatel 10. 12. 2026) mlčí. Podruhé v témže tahu (`stop_hook_active`) pustí, aby se nezacyklil; při jakékoli chybě pustí. Hranice z `KOORDINACE.md`
hook nezná: koordinátor je ověří a když nic z ticketů vzít nesmí, napíše v ⏳ přesně čím (pokyn v textu důvodu).
Test: python -I tests/test_koordinator.py
"""
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spolecne import repozitar as spolecny_repozitar, spust, zapis_chybu  # noqa: E402
from pauza import aktivni as pauza_aktivni  # noqa: E402

MIN_DETI = 2  # tolik pod-vláken `#<č> …` musí vlákno založit, aby bylo koordinátor (jednorázové delegování z běžného vlákna nestačí)
DETE = re.compile(r"#\d+\b")
JINY_STAV = {"rozpracováno", "čeká na uživatele", "čeká na zákazníka", "čeká na termín", "pozastaveno", "stálé", "myšlenka"}
BEZI = ("pending", "starting", "active", "stopping")  # stavy vlákna (`room-cli thread list --status`), kdy dítě pracuje
STITEK = "k práci"
LIMIT_TICKETU = 5  # tolik ticketů se vypíše do důvodu
LIMIT_S = 4  # jedno volání room-cli, git nebo gh; hook má limit 20 s (4 volání)

DUVOD = (
    "Jsi koordinátor, běžících pracovníků máš {bezi} ze stropu {strop} a v zásobníku jsou připravené tickety (štítek `{stitek}`): {tickety}. Nekonči tah. "
    "Podle skillu `koordinator` („Volné kapacity doplňuj sám a hned“) vezmi další úkol podle priority a rozjeď ho, "
    "až do stropu souběhu z `KOORDINACE.md` (připočti i pracovníky převzaté od předchůdce); budík ani slib „zítra“ práci nenahrazuje. Nejdřív ověř proti Hranicím v `KOORDINACE.md` "
    "a proti běžící práci nad týmiž soubory, co smíš vzít. Když nesmíš nic, napiš v ⏳ Dělám dál přesně čím (které tickety drží která "
    "Hranice nebo rozhodnutí) a ticketům, které připravené nejsou, oprav štítek. Čeká-li tah na odpověď uživatele na otázku, napiš to."
)


def pust(prikaz, cwd=None):
    """Výstup příkazu jako text, při chybě nebo vypršení času None (spolecne.spust: room-cli z PATH nebo $ROOM_CLI_CMD,
    po vypršení se zabije celý strom procesů, jinak by hook přesáhl limit a Claude Code ho přeskočil)."""
    return spust(prikaz, LIMIT_S, cwd)


def bezici_pracovnici(vlakno_id, room_cli=pust):
    """Kolik pracovníků (pod-vláken `#<č> …`) koordinátorovi běží; None, když vlákno koordinátor není nebo čeká na zprávu
    uživatele. Koordinátor nemá rodiče a založil aspoň MIN_DETI pod-vláken `#<č> …` (review a ověření UI se jmenují jinak,
    jednorázové delegování z běžného vlákna nestačí). Neznámý stav nebo chyba = None (nenaléhat).
    Nejdřív levná kontrola dětí, `thread show` (bez dotazu na PR) jen pro kandidáta."""
    deti = room_cli(["room-cli", "thread", "list", "--parent-thread", vlakno_id, "--include-archived", "--json", "--all"])
    try:
        deti = json.loads(deti) if deti is not None else []
        pracovnici = [d for d in deti if DETE.match(str(d.get("title", "")))]
        if len(pracovnici) < MIN_DETI:
            return None
        sam = room_cli(["room-cli", "thread", "show", vlakno_id, "--no-pr", "--json"])
        vlakno = json.loads(sam)["thread"] if sam is not None else {"parentThreadId": "?"}
        if vlakno.get("parentThreadId") or any(vlakno.get(k) for k in ("queuedMessageCount", "dispatchingMessageCount")):
            return None
        return sum(d.get("status") in BEZI and not d.get("archivedAt") for d in pracovnici)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def strop_z_textu(text):
    """Strop souběhu z textu `KOORDINACE.md`: součet čísel za Local a Cloud, jinak první číslo za „Strop souběhu:“; jinak 1."""
    radek = next((r for r in (text or "").splitlines() if "Strop souběhu" in r), "")
    radek = radek[radek.index("Strop souběhu"):] if radek else ""
    casti = [int(c) for c in re.findall(r"\b(?:Local|Cloud)\s+(\d+)", radek)]
    if casti:
        return max(sum(casti), 1)
    cislo = re.search(r"Strop souběhu\W*(\d+)", radek)
    return max(int(cislo.group(1)), 1) if cislo else 1


def strop(cwd):
    """Strop souběhu z `KOORDINACE.md` v kořeni repozitáře cwd (hledá nahoru po složku s `.git`, bez dalšího procesu; bez souboru 1)."""
    slozka = os.path.abspath(cwd or ".")
    while True:
        try:
            with open(os.path.join(slozka, "KOORDINACE.md"), encoding="utf-8") as f:
                return strop_z_textu(f.read())
        except OSError:
            pass
        nadrazena = os.path.dirname(slozka)
        if os.path.exists(os.path.join(slozka, ".git")) or nadrazena == slozka:
            return 1
        slozka = nadrazena


def repozitar(cwd):
    """`owner/repo` z `origin` složky cwd."""
    r = spolecny_repozitar(cwd, lambda prikaz, c: pust(prikaz, cwd=c), s_korenem=False)
    return r[0] if r else None


def pripravene(repo):
    """Otevřená issues se štítkem `k práci` (bez jiného stavového štítku) jako (číslo, název), v pořadí práce (`naléhavé`,
    `priorita`, pak nejnižší číslo; stitky.md); při chybě None."""
    vystup = pust(["gh", "issue", "list", "-R", repo, "--state", "open", "--label", STITEK, "--json", "number,title,labels", "-L", "50"])
    try:
        issues = [i for i in json.loads(vystup) if not JINY_STAV & {l["name"] for l in i["labels"]}]
        poradi = lambda i: (min([{"naléhavé": 0, "priorita": 1}.get(l["name"], 2) for l in i["labels"]] or [2]), i["number"])
        return [(i["number"], i["title"]) for i in sorted(issues, key=poradi)]
    except (ValueError, KeyError, TypeError):
        return None


def rozhodni(vstup, bezi=bezici_pracovnici, zasobnik=pripravene, repo=repozitar, strop_cwd=strop, pauza=pauza_aktivni):
    if vstup.get("stop_hook_active") or pauza():
        return None
    vlakno = os.environ.get("ROOM_THREAD_ID")
    pocet = bezi(vlakno) if vlakno else None
    if pocet is None:
        return None
    limit = strop_cwd(vstup.get("cwd"))
    if pocet >= limit:
        return None
    kde = repo(vstup.get("cwd"))
    tickety = zasobnik(kde) if kde else None
    if not tickety:
        return None
    vypis = "; ".join(f"{kde}#{c} {n}" for c, n in tickety[:LIMIT_TICKETU])
    if len(tickety) > LIMIT_TICKETU:
        vypis += f" … a dalších {len(tickety) - LIMIT_TICKETU}"
    return {"decision": "block", "reason": DUVOD.format(stitek=STITEK, tickety=vypis, bezi=pocet, strop=limit)}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
        vysledek = rozhodni(json.load(sys.stdin))
        if vysledek:
            print(json.dumps(vysledek, ensure_ascii=False))
    except Exception as chyba:
        zapis_chybu("koordinator", chyba)
    sys.exit(0)
