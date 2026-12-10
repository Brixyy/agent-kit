"""Úklid větví na GitHubu: python -I scripts/uklid_vetvi.py [--provest] Brixyy/<repo> [...]

Bez `--provest` jen vypíše, co by udělal; s ním maže a archivuje (jen přes REST API `gh api`).
Pro každou větev mimo výchozí:
- otevřené PR, chráněná větev nebo cíl otevřeného PR → nechat;
- sloučené PR → smazat (obsah je ve výchozí větvi);
- PR zavřené bez sloučení → smazat hned (obnoví tlačítko Restore branch v PR);
- bez PR a poslední commit starší než 30 dní → značka `archiv/<větev>` na posledním commitu, ověřit,
  pak smazat; když je obsah celý ve výchozí větvi (compare ahead_by = 0), jen smazat;
- čerstvější → nechat;
- bez společné historie s výchozí větví (compare vrátí 404, třeba větev jen se snímky) → nechat.
Má-li větev po posledním PR další commity, nebo bylo PR sloučené jinam než do výchozí větve,
posuzuje se jako větev bez PR (nové commity PR neobnoví, obsah nemusí být ve výchozí větvi).
Návratový kód: 0 hotovo, 2 chyba API nebo špatné argumenty (výsledek je pak neúplný).
Pravidlo: global/podrobnosti/uklid.md (Pracovní složky a větve), Brixyy/agent-kit#134, #186.
"""
import functools
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks"))
from spolecne import ucet  # noqa: E402

BEZ_PR_DNI = 30
NA_STRANKU = 100


class ChybaApi(Exception):
    pass


class Nenalezeno(ChybaApi):
    pass


@functools.cache
def _ucet():
    """Účet GitHubu ($AGENT_KIT_UCET, jinak přihlášený gh); natvrdo se nebere (audit Brixyy/agent-kit#275, krok 21)."""
    u = ucet()
    if not u:
        print("Účet GitHubu nejde zjistit: přihlas gh (gh auth login), nebo nastav AGENT_KIT_UCET.", file=sys.stderr)
        sys.exit(2)  # 2 = chyba (1 je u --kontrola nález)
    return u


def gh(*args):
    """Jedno volání `gh api`; vrací text odpovědi. Chybu hlásí výjimkou, 404 zvlášť."""
    p = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        zprava = (p.stderr or p.stdout).strip()
        if "HTTP 404" in zprava:
            raise Nenalezeno(zprava)
        raise ChybaApi(f"gh api {' '.join(args)}: {zprava}")
    return p.stdout


def _json(*args):
    text = gh(*args)
    return json.loads(text) if text.strip() else None


def _vse(cesta):
    """Všechny stránky seznamu (ručně po stránkách, nezávisle na verzi gh)."""
    vysledek, strana = [], 1
    while True:
        oddelovac = "&" if "?" in cesta else "?"
        kus = _json(f"{cesta}{oddelovac}per_page={NA_STRANKU}&page={strana}")
        vysledek += kus
        if len(kus) < NA_STRANKU:
            return vysledek
        strana += 1


def _ref(nazev):
    return quote(nazev, safe="/")


def _cas(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def ted_utc():
    return datetime.now(timezone.utc)


def rozhodni(repo, vychozi, vetev, prs, cil_pr, ted):
    """(akce, důvod) pro jednu větev; akce = nechat / smazat / archivovat.

    `prs` jsou PR z tohoto repozitáře, jejichž hlava je tato větev; `cil_pr` je číslo otevřeného PR,
    které do větve míří (smazání cílové větve by PR zavřelo), jinak None. Volá API jen u větví,
    kde rozhoduje stáří commitu nebo srovnání s výchozí větví."""
    sha = vetev["commit"]["sha"]
    if vetev.get("protected"):
        return "nechat", "chráněná větev"
    otevrene = [p for p in prs if p["state"] == "open"]
    if otevrene:
        return "nechat", f"otevřené PR #{otevrene[0]['number']}"
    if cil_pr:
        return "nechat", f"cíl otevřeného PR #{cil_pr}"
    posledni = max(prs, key=lambda p: p["created_at"]) if prs else None
    # Sloučení do jiné větve než výchozí neznamená, že je obsah ve výchozí větvi: posoudit jako bez PR.
    sloucene_jinam = bool(posledni and posledni.get("merged_at") and posledni["base"]["ref"] != vychozi)
    if posledni and posledni["head"]["sha"] == sha and not sloucene_jinam:
        cislo = posledni["number"]
        if posledni.get("merged_at"):
            return "smazat", f"sloučené PR #{cislo}"
        return "smazat", f"PR #{cislo} zavřené bez sloučení {_cas(posledni['closed_at']):%Y-%m-%d}"
    if not posledni:
        proc = "bez PR"
    elif posledni["head"]["sha"] != sha:
        proc = f"commity po PR #{posledni['number']}"
    else:
        proc = f"PR #{posledni['number']} sloučené do {posledni['base']['ref']}"
    commit = _json(f"repos/{repo}/commits/{sha}")
    datum = _cas(commit["commit"]["committer"]["date"])
    if ted - datum <= timedelta(days=BEZ_PR_DNI):
        return "nechat", f"{proc}, poslední commit {datum:%Y-%m-%d} (méně než {BEZ_PR_DNI} dní)"
    try:
        srovnani = _json(f"repos/{repo}/compare/{_ref(vychozi)}...{sha}")
    except Nenalezeno:
        # Větev bez společné historie s výchozí (třeba jen snímky pro PR): obsah nejde porovnat, nechat.
        return "nechat", f"{proc}, nemá společnou historii s {vychozi}"
    if srovnani["ahead_by"] == 0:
        return "smazat", f"{proc}, obsah je celý v {vychozi}"
    return "archivovat", f"{proc}, poslední commit {datum:%Y-%m-%d}, commitů mimo {vychozi}: {srovnani['ahead_by']}"


def archivuj(repo, jmeno, sha):
    """Lightweight značka archiv/<větev> na sha; existující značka musí mířit na stejný commit."""
    ref = f"tags/archiv/{jmeno}"
    try:
        stavajici = _json(f"repos/{repo}/git/ref/{_ref(ref)}")
    except Nenalezeno:
        _json(f"repos/{repo}/git/refs", "-X", "POST", "-f", f"ref=refs/{ref}", "-f", f"sha={sha}")
        stavajici = _json(f"repos/{repo}/git/ref/{_ref(ref)}")
    if stavajici["object"]["sha"] != sha:
        raise ChybaApi(f"{repo}: značka archiv/{jmeno} míří na {stavajici['object']['sha'][:7]}, "
                       f"větev na {sha[:7]}; větev nesmazána")


def smaz(repo, jmeno):
    gh(f"repos/{repo}/git/refs/heads/{_ref(jmeno)}", "-X", "DELETE")


def uklid_repa(repo, provest, ted, radky):
    """Doplní do `radky` (větev, akce, důvod) pro repozitář; s provest akce rovnou provede.
    Řádek přibude až po provedení akce, takže při chybě `radky` ukazují, co opravdu proběhlo."""
    vychozi = _json(f"repos/{repo}")["default_branch"]
    podle_vetve, cile = {}, {}
    for p in _vse(f"repos/{repo}/pulls?state=all"):
        # Cíl otevřeného PR (i z forku) se nesmí smazat, GitHub by PR zavřel.
        if p["state"] == "open":
            cile.setdefault(p["base"]["ref"], p["number"])
        # PR z forku má hlavu v cizím repozitáři; stejný název větve tu nic neznamená.
        if ((p["head"].get("repo") or {}).get("full_name") or "").lower() == repo.lower():
            podle_vetve.setdefault(p["head"]["ref"], []).append(p)
    for v in _vse(f"repos/{repo}/branches"):
        if v["name"] == vychozi:
            continue
        akce, duvod = rozhodni(repo, vychozi, v, podle_vetve.get(v["name"], []), cile.get(v["name"]), ted)
        if provest and akce != "nechat":
            try:
                if akce == "archivovat":
                    archivuj(repo, v["name"], v["commit"]["sha"])
                smaz(repo, v["name"])
            except ChybaApi:
                if akce == "archivovat":
                    # Značka mohla vzniknout i při chybě ověření nebo smazání; větev zůstala.
                    radky.append((v["name"], "znacka", duvod))
                raise
        radky.append((v["name"], akce, duvod))


SLOVA = {False: {"nechat": "ponechat", "smazat": "smazat", "archivovat": "archivovat a smazat"},
         True: {"nechat": "ponecháno", "smazat": "smazáno", "archivovat": "archivováno a smazáno",
                "znacka": "chyba: značka archiv/ mohla vzniknout, větev NESMAZÁNA"}}


def tabulka(repo, radky, provest):
    slova = SLOVA[provest]
    poradi = {"znacka": -1, "archivovat": 0, "smazat": 1, "nechat": 2}
    pocty = {a: sum(1 for _v, b, _d in radky if b == a) for a in poradi}
    # Řádek „znacka“ (jen po chybě) se do souhrnu nepočítá, je vidět v tabulce.
    out = [f"## {repo}: {slova['smazat']} {pocty['smazat']}, {slova['archivovat']} {pocty['archivovat']}, "
           f"{slova['nechat']} {pocty['nechat']}", "", "| Větev | Akce | Proč |", "|---|---|---|"]
    for vetev, akce, duvod in sorted(radky, key=lambda r: (poradi[r[1]], r[0])):
        out.append(f"| `{vetev}` | {slova[akce]} | {duvod} |")
    return "\n".join(out) + "\n"


def main(argv):
    provest = "--provest" in argv
    neznamy = [a for a in argv if a.startswith("-") and a != "--provest"]
    repa = [a if "/" in a else f"{_ucet()}/{a}" for a in argv if not a.startswith("-")]
    if neznamy or not repa:
        print(__doc__, file=sys.stderr)
        return 2
    ted = ted_utc()
    if not provest:
        print("Jen výpis (bez --provest se nic nemaže).\n")
    for repo in repa:
        radky = []
        try:
            uklid_repa(repo, provest, ted, radky)
        except (ChybaApi, KeyError, TypeError, ValueError) as e:
            if radky:
                print(tabulka(repo, radky, provest))
            print(f"CHYBA {repo}: {e}\nVýsledek je neúplný: zbylé větve a repozitáře nezpracovány"
                  + (", provedené akce jsou v tabulce výše." if provest else "."), file=sys.stderr)
            return 2
        print(tabulka(repo, radky, provest))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
