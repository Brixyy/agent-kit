"""Test úklidu větví na GitHubu: python -I tests/test_uklid_vetvi.py (bez sítě, podvržené gh api)."""
import contextlib
import io
import json
import os
os.environ["AGENT_KIT_UCET"] = "Brixyy"  # účet se nebere natvrdo (krok 21); testy bez sítě
import subprocess
import sys
from datetime import datetime, timedelta, timezone

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KOREN, "scripts"))
import uklid_vetvi as u  # noqa: E402

chyby = 0
REPO = "Brixyy/demo"
# Pevný „dnešek“: testy nezávisí na skutečném datu (global/podrobnosti/ci-a-testy.md, Čas v testech).
TED = datetime(2030, 6, 15, 12, 0, tzinfo=timezone.utc)


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


def pred(dni):
    return (TED - timedelta(days=dni)).strftime("%Y-%m-%dT%H:%M:%SZ")


def vetev(jmeno, sha, chranena=False):
    return {"name": jmeno, "protected": chranena, "commit": {"sha": sha}}


def pr(cislo, ref, sha, stav="closed", slouceno=None, zavreno=None, vytvoreno=None, repo=REPO, cil="main"):
    return {"number": cislo, "state": stav, "merged_at": slouceno, "closed_at": zavreno,
            "created_at": vytvoreno or pred(400), "base": {"ref": cil},
            "head": {"ref": ref, "sha": sha, "repo": {"full_name": repo}}}


class FalesneGh:
    """Podvržené `gh api`: GET podle cesty ze slovníku, zápisy si pamatuje a stav značek drží."""

    def __init__(self, vetve, prs, commity=None, srovnani=None, znacky=None, chyba_na=None):
        self.vetve, self.prs = vetve, prs
        self.commity, self.srovnani = commity or {}, srovnani or {}
        self.znacky = dict(znacky or {})
        self.chyba_na = chyba_na
        self.volani = []

    def __call__(self, cesta, *args):
        metoda = args[args.index("-X") + 1] if "-X" in args else "GET"
        self.volani.append((metoda, cesta))
        if self.chyba_na and self.chyba_na in f"{metoda} {cesta}":
            raise u.ChybaApi(f"HTTP 500 {cesta}")
        zaklad = f"repos/{REPO}"
        if metoda == "DELETE":
            return ""
        if metoda == "POST" and cesta == f"{zaklad}/git/refs":
            pole = dict(a.split("=", 1) for a in args if "=" in a)
            self.znacky[pole["ref"].removeprefix("refs/tags/")] = pole["sha"]
            return json.dumps({"ref": pole["ref"]})
        if cesta == zaklad:
            return json.dumps({"default_branch": "main"})
        if cesta.startswith(f"{zaklad}/branches?"):
            return json.dumps(self._strana(self.vetve, cesta))
        if cesta.startswith(f"{zaklad}/pulls?"):
            return json.dumps(self._strana(self.prs, cesta))
        if cesta.startswith(f"{zaklad}/commits/"):
            return json.dumps({"commit": {"committer": {"date": self.commity[cesta.rsplit("/", 1)[1]]}}})
        if cesta.startswith(f"{zaklad}/compare/main..."):
            if self.srovnani[cesta.rsplit("...", 1)[1]] is None:
                raise u.Nenalezeno("HTTP 404 No common ancestor")
            return json.dumps({"ahead_by": self.srovnani[cesta.rsplit("...", 1)[1]]})
        if cesta.startswith(f"{zaklad}/git/ref/tags/"):
            jmeno = cesta.removeprefix(f"{zaklad}/git/ref/tags/")
            if jmeno not in self.znacky:
                raise u.Nenalezeno("HTTP 404")
            return json.dumps({"object": {"sha": self.znacky[jmeno]}})
        raise AssertionError(f"neočekávané volání {metoda} {cesta}")

    @staticmethod
    def _strana(polozky, cesta):
        strana = int(cesta.rsplit("page=", 1)[1])
        return polozky[(strana - 1) * u.NA_STRANKU:strana * u.NA_STRANKU]

    def zapisy(self):
        return [v for v in self.volani if v[0] != "GET"]


def spust(gh, provest=False):
    u.gh = gh
    radky = []
    u.uklid_repa(REPO, provest, TED, radky)
    return {v: (a, d) for v, a, d in radky}


# Jedna větev od každého druhu rozhodnutí.
VETVE = [
    vetev("main", "m0"),
    vetev("chranena", "c1", chranena=True),
    vetev("otevrene-pr", "o1"),
    vetev("sloucene-pr", "s1"),
    vetev("zavrene-stare", "z1"),
    vetev("zavrene-cerstve", "z2"),
    vetev("bez-pr-stara", "b1"),
    vetev("bez-pr-stara-ve-main", "b2"),
    vetev("bez-pr-cerstva", "b3"),
    vetev("commity-po-slouceni", "p2"),
    vetev("jmeno-z-forku", "f1"),
    vetev("otevrene-z-forku", "f2"),
    vetev("cil-otevreneho-pr", "t1"),
    vetev("slouceno-jinam", "j1"),
    vetev("vice-pr", "v1"),
]
PRS = [
    pr(1, "otevrene-pr", "o1", stav="open"),
    pr(2, "sloucene-pr", "s1", slouceno=pred(2), zavreno=pred(2)),
    pr(3, "zavrene-stare", "z1", zavreno=pred(15)),
    pr(4, "zavrene-cerstve", "z2", zavreno=pred(13)),
    pr(5, "commity-po-slouceni", "p1", slouceno=pred(60), zavreno=pred(60)),
    pr(6, "jmeno-z-forku", "f1", slouceno=pred(1), zavreno=pred(1), repo="cizi/demo"),
    pr(7, "otevrene-z-forku", "f2", stav="open", repo="cizi/demo"),
    pr(8, "nejaka-hlava", "x8", stav="open", repo="cizi/demo", cil="cil-otevreneho-pr"),
    pr(9, "slouceno-jinam", "j1", slouceno=pred(50), zavreno=pred(50), cil="cil-otevreneho-pr"),
    pr(10, "vice-pr", "v0", slouceno=pred(90), zavreno=pred(90), vytvoreno=pred(100)),
    pr(11, "vice-pr", "v1", zavreno=pred(5), vytvoreno=pred(10)),
]
COMMITY = {"b1": pred(31), "b2": pred(31), "b3": pred(29), "p2": pred(40), "f1": pred(10), "f2": pred(10),
           "j1": pred(50)}
SROVNANI = {"b1": 3, "b2": 0, "p2": 1, "j1": 2}


def nova():
    return FalesneGh(VETVE, PRS, COMMITY, SROVNANI)


gh = nova()
vysledek = spust(gh)
akce = {v: a for v, (a, _d) in vysledek.items()}
over("výchozí větev se nezpracovává", "main" not in vysledek)
over("chráněná větev zůstane", akce["chranena"] == "nechat")
over("větev s otevřeným PR zůstane", akce["otevrene-pr"] == "nechat")
over("větev sloučeného PR se smaže", akce["sloucene-pr"] == "smazat")
over("PR zavřené bez sloučení před 15 dny: smazat", akce["zavrene-stare"] == "smazat")
over("PR zavřené bez sloučení před 13 dny: smazat hned, bez lhůty", akce["zavrene-cerstve"] == "smazat")
over("bez PR, commit starší 30 dní, práce mimo main: archivovat", akce["bez-pr-stara"] == "archivovat")
over("bez PR, starší 30 dní, obsah celý v main: jen smazat", akce["bez-pr-stara-ve-main"] == "smazat")
over("bez PR, commit mladší 30 dní: nechat", akce["bez-pr-cerstva"] == "nechat")
over("commity po sloučeném PR se posuzují jako větev bez PR (archiv)",
     akce["commity-po-slouceni"] == "archivovat" and "commity po PR #5" in vysledek["commity-po-slouceni"][1])
over("PR z forku se stejným jménem větve se nepočítá (čerstvá větev bez PR zůstane)",
     akce["jmeno-z-forku"] == "nechat" and "bez PR" in vysledek["jmeno-z-forku"][1])
over("PR z forku, i otevřené, se stejným jménem větve větev nechrání ani nemaže",
     akce["otevrene-z-forku"] == "nechat" and "bez PR" in vysledek["otevrene-z-forku"][1])
over("cíl otevřeného PR (i z forku) zůstane, i když je stará a bez vlastního PR",
     vysledek["cil-otevreneho-pr"] == ("nechat", "cíl otevřeného PR #8"))
over("PR sloučené jinam než do výchozí větve: posoudit jako bez PR (archiv)",
     akce["slouceno-jinam"] == "archivovat" and "sloučené do cil-otevreneho-pr" in vysledek["slouceno-jinam"][1])
over("víc PR jedné větve: rozhoduje nejnovější (PR #11 zavřené bez sloučení, ne starší sloučené)",
     akce["vice-pr"] == "smazat" and "PR #11 zavřené bez sloučení" in vysledek["vice-pr"][1])
over("výpis bez --provest nic nemaže ani nezakládá", gh.zapisy() == [])
over("stáří a srovnání se ptá jen u větví bez platného PR",
     {c.rsplit("/", 1)[1] for m, c in gh.volani if "/commits/" in c} == set(COMMITY))

# --provest: přesné zápisy; značka se založí a ověří před smazáním větve
gh = nova()
spust(gh, provest=True)
z = f"repos/{REPO}/git/refs"
over("--provest smaže přesně větve k smazání a archivu",
     {c for m, c in gh.zapisy() if m == "DELETE"} == {f"{z}/heads/{v}" for v, a in akce.items() if a != "nechat"})
over("značky archiv/ jen u větví s prací mimo main, na jejich posledním commitu",
     gh.znacky == {"archiv/bez-pr-stara": "b1", "archiv/commity-po-slouceni": "p2", "archiv/slouceno-jinam": "j1"})
i_post = gh.volani.index(("POST", z))
i_over = gh.volani.index(("GET", f"repos/{REPO}/git/ref/tags/archiv/bez-pr-stara"), i_post)
i_del = gh.volani.index(("DELETE", f"{z}/heads/bez-pr-stara"))
over("pořadí: založit značku, ověřit ji, pak smazat větev", i_post < i_over < i_del)

# existující značka na jiném commitu: chyba a větev zůstane
gh = FalesneGh([vetev("stara", "b1")], [], {"b1": pred(90)}, {"b1": 2}, znacky={"archiv/stara": "jiny"})
try:
    spust(gh, provest=True)
    over("značka na jiném commitu zastaví smazání", False)
except u.ChybaApi:
    over("značka na jiném commitu zastaví smazání", ("DELETE", f"{z}/heads/stara") not in gh.volani)
gh = FalesneGh([vetev("stara", "b1")], [], {"b1": pred(90)}, {"b1": 2}, znacky={"archiv/stara": "b1"})
spust(gh, provest=True)
over("existující správná značka se znovu nezakládá a větev se smaže",
     gh.zapisy() == [("DELETE", f"{z}/heads/stara")])

# stránkování: plná stránka znamená dotaz na další
mnoho = [vetev(f"v{i:03}", f"s{i}") for i in range(u.NA_STRANKU + 1)]
gh = FalesneGh(mnoho, [], {f"s{i}": pred(1) for i in range(u.NA_STRANKU + 1)})
over("stránkování načte i větve za první stovkou", len(spust(gh)) == u.NA_STRANKU + 1)
mnoho_pr = [pr(i, f"jina-{i}", f"x{i}") for i in range(u.NA_STRANKU)] + [pr(999, "posledni", "s1", stav="open")]
gh = FalesneGh([vetev("posledni", "s1")], mnoho_pr)
over("stránkování načte i PR za první stovkou", spust(gh)["posledni"] == ("nechat", "otevřené PR #999"))

# názvy větví se v cestách API kódují (#, %, mezera, diakritika), lomítko zůstane
jmeno = "claude/oprava#1 50%-č"
gh = FalesneGh([vetev(jmeno, "e1")], [pr(1, jmeno, "e1", slouceno=pred(1), zavreno=pred(1))])
spust(gh, provest=True)
over("kódovaný název větve v cestě DELETE",
     gh.zapisy() == [("DELETE", f"{z}/heads/claude/oprava%231%2050%25-%C4%8D")])

# větev bez společné historie s main (compare 404): nechat, nic nemazat, běh nespadne
gh = FalesneGh([vetev("snimky", "o9")], [], {"o9": pred(90)}, {"o9": None})
over("větev bez společné historie zůstane",
     spust(gh, provest=True) == {"snimky": ("nechat", "bez PR, nemá společnou historii s main")}
     and gh.zapisy() == [])

# značka vznikla, ale smazání selhalo: tabulka to musí ukázat
gh = FalesneGh([vetev("stara", "b1")], [], {"b1": pred(90)}, {"b1": 2}, chyba_na="DELETE")
radky = []
u.gh = gh
try:
    u.uklid_repa(REPO, True, TED, radky)
except u.ChybaApi:
    pass
over("značka bez smazané větve je v tabulce jako nesmazaná",
     [(v, a) for v, a, _d in radky] == [("stara", "znacka")] and "NESMAZÁNA" in u.tabulka(REPO, radky, True))

# chyba API: nenulový kód, provedené akce vypsané, nic dalšího se nezpracuje
gh = FalesneGh(VETVE, PRS, COMMITY, SROVNANI, chyba_na="DELETE repos/Brixyy/demo/git/refs/heads/zavrene-stare")
u.gh = gh
u.ted_utc = lambda: TED
vystup, chyba = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(vystup), contextlib.redirect_stderr(chyba):
    kod = u.main(["--provest", REPO])
over("chyba API: kód 2 a hláška o neúplném výsledku", kod == 2 and "neúplný" in chyba.getvalue())
over("chyba API: tabulka ukáže jen to, co opravdu proběhlo",
     "`sloucene-pr` | smazáno" in vystup.getvalue() and "zavrene-stare" not in vystup.getvalue())
over("chyba API: po chybě se už nic nemaže",
     gh.zapisy()[-1] == ("DELETE", f"{z}/heads/zavrene-stare"))

# celý běh bez --provest: tabulka s počty, kód 0
u.gh = nova()
vystup = io.StringIO()
with contextlib.redirect_stdout(vystup):
    kod = u.main(["demo"])
over("výpis: krátké jméno repa, souhrn počtů, kód 0",
     kod == 0 and f"## {REPO}: smazat 5, archivovat a smazat 3, ponechat 6" in vystup.getvalue())
u.gh = FalesneGh([], [])
with contextlib.redirect_stderr(io.StringIO()):
    kody = (u.main(["--smaz", REPO]), u.main([]))
over("neznámý přepínač ani chybějící repo nic nespustí", kody == (2, 2) and u.gh.volani == [])


# skutečná funkce gh: 404 se pozná, jiná chyba je ChybaApi
def podvrh_run(kod, stderr):
    return lambda *a, **k: subprocess.CompletedProcess(a, kod, stdout="", stderr=stderr)


puvodni_run = subprocess.run
try:
    subprocess.run = podvrh_run(1, "gh: Not Found (HTTP 404)")
    try:
        import importlib
        skutecne = importlib.reload(u)
        skutecne.gh("repos/x/y")
        over("HTTP 404 je Nenalezeno", False)
    except skutecne.Nenalezeno:
        over("HTTP 404 je Nenalezeno", True)
    subprocess.run = podvrh_run(1, "gh: Server Error (HTTP 502)")
    try:
        skutecne.gh("repos/x/y")
        over("jiná chyba API je ChybaApi, ne Nenalezeno", False)
    except skutecne.Nenalezeno:
        over("jiná chyba API je ChybaApi, ne Nenalezeno", False)
    except skutecne.ChybaApi:
        over("jiná chyba API je ChybaApi, ne Nenalezeno", True)
finally:
    subprocess.run = puvodni_run

print(f"\n{'Vše prošlo' if not chyby else f'Chyb: {chyby}'}")
sys.exit(1 if chyby else 0)
