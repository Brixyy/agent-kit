"""Jednotné štítky issues napříč repozitáři Brixyy: python -I scripts/stitky.py [repo ...]

Bez argumentu srovná všechny nearchivované repozitáře účtu s Issues.
Standardní štítky zakládá a upravuje barvu a popis (jméno se nemění); u úpravy vypíše původní
hodnoty, aby šla vrátit. Anglické bug, enhancement a documentation přejmenuje na české (PREJMENOVAT, štítek
zůstane na issues i PR), ostatní výchozí anglické smaže (SMAZAT); uživatel 21. 11. 2026.
`--nanecisto` jen vypíše plán. `--kontrola` nic nemění a vypíše otevřená issues, která nemají
právě jeden štítek stavu. Návratový kód: 0 v pořádku, 1 nález, 2 chyba gh nebo neznámý přepínač.
Pravidlo a význam štítků: global/podrobnosti/stitky.md.
"""
import functools
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks"))
from spolecne import ucet  # noqa: E402


# Barvy podle konceptu „barva = co máš udělat ty“ (uživatel 12. 12. 2026): sytě jen žlutá (na tobě),
# červená a oranžová (hoří) a modrá (běží); ostatní bledé nebo šedé. Pravidlo: global/podrobnosti/stitky.md.
# Stav: každé otevřené issue má právě jeden.
STAVY = {
    "k práci": ("B6D7FA", "Zadáno a připraveno, čeká ve frontě na zpracování"),
    "rozpracováno": ("1D76DB", "Agent na tom právě pracuje (session, PR)"),
    "čeká na uživatele": ("FBCA04", "Čeká na rozhodnutí nebo krok uživatele (otázka v komentáři)"),
    "čeká na zákazníka": ("A371F7", "Čeká na podklad od zákazníka nebo jiné třetí strany"),
    "čeká na termín": ("D8C7FB", "Pokračuje až k danému datu"),
    "stálé": ("6E7781", "Stálé issue, zůstává otevřené záměrně (přehledy)"),
    "myšlenka": ("E1E4E8", "Nápad pro kontext, nic se nedělá bez zadání"),
    "pozastaveno": ("AFB8C1", "Téma je pozastavené, nepracuje se na něm"),
}
# Zvláštní štítky PR a issues, společné všem projektům.
OSTATNI = {
    "priorita": ("F0883E", "Další na řadě (pořadí práce)"),
    "naléhavé": ("D1242F", "Má přednost před štítkem priorita"),
    "nesloučit": ("24292F", "PR se nesmí sloučit, dokud podmínka v popisu neplatí"),
    "riziko: nízké": ("EAF2EA", "Změna s nízkým rizikem"),
    "riziko: střední": ("F5EFD9", "Změna se středním rizikem"),
    "riziko: vysoké": ("F5DEDA", "Změna s vysokým rizikem"),
    "audit-projektu": ("E6E8EB", "Souhrnné issue auditu projektu (skill audit, termín podle rizika projektu)"),
    "kritik": ("EAE7E1", "Návrh nebo chyba od kritika projektu (skill kritik)"),
    "závislosti": ("E1E7ED", "Aktualizace závislostí (PR od Dependabota)"),
    # Náročnost: odhad práce agenta a tedy tokenů, každý ticket právě jedna (uživatel 12. 12. 2026).
    # Pravidlo (i výjimky a obří úkol): global/podrobnosti/stitky.md.
    "náročnost: malá": ("E6F4F4", "Drobnost na pár minut práce agenta"),
    "náročnost: střední": ("CDEAEA", "Běžný úkol na jedno vlákno"),
    "náročnost: velká": ("B3DEDE", "Víc vláken, hodiny práce"),
    "náročnost: obří": ("99D2D2", "Dny práce; začne až po souhlasu uživatele (rozdělit, nebo pustit)"),
}
# Typ úkolu: nepovinný, vznikl přejmenováním výchozích anglických štítků.
TYPY = {
    "chyba": ("F2DCDC", "Něco nefunguje"),
    "vylepšení": ("DDEFE9", "Nová funkce nebo vylepšení"),
    "dokumentace": ("E4E9F0", "Dokumentace a návody"),
}
STANDARD = {**STAVY, **OSTATNI, **TYPY}
# Oblast: názvy si určuje projekt („oblast: …“), barva je společná.
PREDPONA_OBLASTI = "oblast:"
BARVA_OBLASTI = "DFF0E1"
VYHRAZENE_BARVY = {b for b, _p in STAVY.values()} | {OSTATNI["priorita"][0], OSTATNI["naléhavé"][0], BARVA_OBLASTI}
# Výchozí anglické štítky GitHubu: nahrazuje je český základ, mažou se.
# Přejmenováním zůstane štítek na všech issues a PR, které ho nesou.
PREJMENOVAT = {"bug": "chyba", "enhancement": "vylepšení", "documentation": "dokumentace"}
SMAZAT = {"duplicate", "good first issue", "help wanted", "invalid", "question", "wontfix", "accessibility"}
# Výchozí štítky Dependabota (nahrazuje je „závislosti“ v dependabot.yml; Brixyy/asistent#317).
SMAZAT |= {"dependencies", "github_actions", "javascript", "python", "python:uv", "docker", "npm"}


@functools.cache
def _ucet():
    """Účet GitHubu ($AGENT_KIT_UCET, jinak přihlášený gh); natvrdo se nebere (audit Brixyy/agent-kit#275, krok 21)."""
    u = ucet()
    if not u:
        print("Účet GitHubu nejde zjistit: přihlas gh (gh auth login), nebo nastav AGENT_KIT_UCET.", file=sys.stderr)
        sys.exit(2)  # 2 = chyba (1 je u --kontrola nález)
    return u


def plan(existujici):
    """Kroky (akce, jméno, barva, popis, původní) pro štítky repozitáře.

    akce = založit / přejmenovat / upravit / smazat / varování; „původní“ je (barva, popis) před
    úpravou nebo smazáním, u přejmenování (staré jméno, barva, popis), u varování vlastní štítek projektu v barvě vyhrazené stavu nebo oblasti (nic se
    s ním nedělá)."""
    podle_jmena = {s["name"]: s for s in existujici}
    kroky = []
    prejmenovane = set()
    for jmeno, (barva, popis) in STANDARD.items():
        stary = podle_jmena.get(jmeno)
        puvodni = next((a for a, c in PREJMENOVAT.items() if c == jmeno and a in podle_jmena), None)
        if stary is None and puvodni:
            prejmenovane.add(puvodni)
            p = podle_jmena[puvodni]
            kroky.append(("přejmenovat", jmeno, barva, popis, (puvodni, p["color"], p.get("description") or "")))
        elif stary is None:
            kroky.append(("založit", jmeno, barva, popis, None))
        elif stary["color"].upper() != barva or (stary.get("description") or "") != popis:
            kroky.append(("upravit", jmeno, barva, popis, (stary["color"], stary.get("description") or "")))
    for jmeno, stary in podle_jmena.items():
        barva = stary["color"].upper()
        if jmeno in prejmenovane:
            continue
        if jmeno in PREJMENOVAT:
            kroky.append(("varování", jmeno, barva, f"vedle existuje „{PREJMENOVAT[jmeno]}“, sluč ručně", None))
        elif jmeno in SMAZAT:
            kroky.append(("smazat", jmeno, None, None, (stary["color"], stary.get("description") or "")))
        elif jmeno.startswith(PREDPONA_OBLASTI):
            if barva != BARVA_OBLASTI:
                popis = stary.get("description") or ""
                kroky.append(("upravit", jmeno, BARVA_OBLASTI, popis, (stary["color"], popis)))
        elif jmeno not in STANDARD and barva in VYHRAZENE_BARVY:
            kroky.append(("varování", jmeno, barva, stary.get("description") or "", None))
    return kroky


def _gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout


def repozitare():
    data = json.loads(_gh("repo", "list", _ucet(), "--limit", "200", "--json", "name,isArchived,hasIssuesEnabled"))
    return sorted(r["name"] for r in data
                  if r["hasIssuesEnabled"] and not r["isArchived"])


def srovnej(repo, nanecisto):
    existujici = json.loads(_gh("label", "list", "-R", f"{_ucet()}/{repo}", "--limit", "200",
                                "--json", "name,color,description"))
    kroky = plan(existujici)
    for akce, jmeno, barva, popis, puvodni in kroky:
        if akce == "varování":
            duvod = popis if jmeno in PREJMENOVAT else "má barvu vyhrazenou stavu nebo oblasti, přebarvi ho v projektu"
            print(f"{repo}: varování „{jmeno}“ #{barva} {duvod}")
            continue
        if akce == "smazat":
            print(f"{repo}: smazat „{jmeno}“ #{puvodni[0]} „{puvodni[1]}“, zmizí z {pouziti(repo, jmeno)} issues a PR")
            if not nanecisto:
                _gh("label", "delete", jmeno, "--yes", "-R", f"{_ucet()}/{repo}")
            continue
        if akce == "přejmenovat":
            print(f"{repo}: přejmenovat „{puvodni[0]}“ #{puvodni[1]} „{puvodni[2]}“ → „{jmeno}“ #{barva}")
            if not nanecisto:
                _gh("label", "edit", puvodni[0], "--name", jmeno, "--color", barva, "--description", popis,
                    "-R", f"{_ucet()}/{repo}")
            continue
        if akce == "upravit":
            print(f"{repo}: upravit „{jmeno}“ #{puvodni[0]} „{puvodni[1]}“ → #{barva} „{popis}“")
        else:
            print(f"{repo}: založit „{jmeno}“ #{barva}")
        if not nanecisto:
            _gh("label", "create", jmeno, "--color", barva, "--description", popis, "--force",
                "-R", f"{_ucet()}/{repo}")
    if not kroky:
        print(f"{repo}: beze změny")


def chybny_stav(issues):
    """Otevřená issues, která nemají právě jeden štítek stavu: [(číslo, název, [stavy])]."""
    vysledek = []
    for i in issues:
        stavy = [s["name"] for s in i["labels"] if s["name"] in STAVY]
        if len(stavy) != 1:
            vysledek.append((i["number"], i["title"], stavy))
    return vysledek


def pouziti(repo, jmeno):
    """Kolik issues a PR (otevřených i zavřených) štítek nese; přiřazení se smazáním ztratí."""
    pocet = 0
    for druh in ("issue", "pr"):
        vystup = _gh(druh, "list", "-R", f"{_ucet()}/{repo}", "--label", jmeno, "--state", "all",
                     "--limit", "1000", "--json", "number")
        pocet += len(json.loads(vystup)) if vystup.strip() else 0
    return pocet


def zkontroluj(repo):
    """Vypíše otevřená issues bez právě jednoho stavu; vrátí jejich počet."""
    issues = json.loads(_gh("issue", "list", "-R", f"{_ucet()}/{repo}", "--state", "open", "--limit", "1000",
                            "--json", "number,title,labels"))
    spatne = chybny_stav(issues)
    for cislo, nazev, stavy in spatne:
        print(f"{repo}#{cislo} {'bez stavu' if not stavy else 'víc stavů: ' + ', '.join(stavy)} – {nazev}")
    if not spatne:
        print(f"{repo}: stavy v pořádku")
    return len(spatne)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    prepinace = {a for a in argv if a.startswith("--")}
    nezname = prepinace - {"--nanecisto", "--kontrola"}
    if nezname:
        print(f"Neznámý přepínač: {', '.join(sorted(nezname))} (povolené: --nanecisto, --kontrola)")
        return 2
    nanecisto = "--nanecisto" in argv
    kontrola = "--kontrola" in argv
    repa = [a for a in argv if not a.startswith("--")] or repozitare()
    chyby = 0
    nalezy = 0
    for repo in repa:
        try:
            if kontrola:
                nalezy += zkontroluj(repo)
                continue
            srovnej(repo, nanecisto)
        except subprocess.CalledProcessError as e:
            chyby += 1
            print(f"{repo}: CHYBA gh: {(e.stderr or '').strip()}")
    return 2 if chyby else 1 if nalezy else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
