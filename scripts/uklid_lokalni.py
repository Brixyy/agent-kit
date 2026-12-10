"""Úklid lokálních větví a starých pracovních kopií na počítači:
python -I scripts/uklid_lokalni.py [--provest] [--podrobne] [<cesta k repu> ...]

Bez cest projde všechny git repozitáře v ~/Dev. Bez `--provest` jen vypíše, co by udělal (a stáhne
`git fetch` bez `--prune`, aby nic nemazal); s ním na začátku `git fetch --prune`, pak maže a archivuje.
`--podrobne` vypíše každou kopii a větev, jinak jen počty, důvody a ponechané kopie.

Obsah je ve výchozí větvi, když: commit je její předek; nebo je hlavou sloučeného PR do výchozí větve
(`gh pr list --state merged`, jedno volání na repo), případně předkem hlavy sloučeného PR stejné větve;
nebo `git merge-tree --write-tree <výchozí> <commit>` dá strom výchozí větve (sloučení squashem).

Pracovní kopie (`git worktree list`, kromě hlavní složky):
- zamčená (`git worktree lock`) → nechat; chybějící složka → `git worktree prune`;
- kopie Cloudroomu (`.gui-cloudroom/…/worktrees/`) → nechat, uklízí je Cloudroom;
- bez `room-cli` (seznam vláken nebo prostředí) → nechat (nejde ověřit, že ji nepoužívá vlákno);
- používá ji neuzavřené vlákno Cloudroomu (`environmentPath`, `archivedAt` null) → nechat; s `--provest` se to
  ověří znovu těsně před odstraněním (stav Cloudroomu se čte pro každé repo zvlášť);
- rozdělaný rebase nebo bisect (`rebase-merge`, `rebase-apply`, `BISECT_START` v gitdiru kopie) → nechat, i s větví
  z `head-name` (u bisectu z `BISECT_START`): kopie hlásí odpojenou HEAD, ale ta větev je otevřená;
- neuložené změny (`git status --porcelain --untracked-files=normal`) nebo soubory skryté před gitem
  (skip-worktree, assume-unchanged) → nechat;
- ignorované soubory, které nejdou znovu vytvořit (třeba `_local/`, `.backups/`; ne `node_modules`, `.venv`,
  `.next`, mezipaměti a `.env*` shodné s hlavní složkou; rozhoduje název ignorované položky) → nechat,
  `git worktree remove` by je smazal;
- obsah ve výchozí větvi → `git worktree remove`; jinak commit mladší 24 h → nechat; jinak značka
  `archiv/<větev>` (u odpojené HEAD `archiv/wt-<složka>`), ověřit, `git worktree remove`;
- po odstranění (i po `prune`) se smaže záznam neřízeného prostředí Cloudroomu se stejnou cestou
  (`room-cli environment delete`; u prostředí „project-checkout“ maže jen záznam, složek se nedotkne),
  aby ji Cloudroom nenabízel novým vláknům.
Větve (`refs/heads` kromě výchozí a větví checkoutnutých v ponechané kopii):
- obsah ve výchozí větvi → `git branch -D`;
- větev uložené práce Cloudroomu (`branchName` neodstraněného prostředí) → nechat;
- bez `room-cli` → nechat (nejde ověřit předchozí bod);
- poslední commit starší 30 dní → značka `archiv/<větev>`, ověřit, smazat; čerstvější → nechat.
Větev se maže `git update-ref -d <větev> <posouzený commit>`: posunula-li se mezitím, smazání selže; otevřela-li ji
mezitím některá kopie, nechá se. Smaže se i její oddíl `[branch]` v .git/config (jako u `git branch -D`).
Značky `archiv/*` jen lokálně (žádný push); existující značka na jiném commitu → přípona `-2`, `-3`…
Nakonec prázdné složky `host-data/worktrees/thr_*` Cloudroomu (bez jediného souboru), jejichž vlákno je v seznamu
Cloudroomu archivované a žádné neuzavřené vlákno v nich nemá prostředí, smaže (`os.rmdir`, neprázdnou složku smazat nejde).
Cache pluginu agent-kit v Claude Code (`<kořen pluginů>/cache/agent-kit/agent-kit/<verze>/`; kořen je `~/.claude/plugins`,
`CLAUDE_CODE_PLUGIN_CACHE_DIR`, `$CLAUDE_CONFIG_DIR/plugins` a profily Cloudroomu `~/.gui-cloudroom/plugins/accounts/profiles/*/plugins`): Claude Code
sám maže staré verze až po 14 dnech a nikdy ty, které mají ve značkách `.in_use` zapomenuté záznamy skončených sessions,
proto jich bývají desítky (~1 MB každá).
Zůstane vždy: 3 nejnovější verze; verze, kterou používá běžící session (v `.in_use/` je značka s PID a časem vzniku
procesu, který ještě běží; nečitelná značka = používá se); verze z `installed_plugins.json` pro uživatele a pro projekt,
jehož složka ještě existuje (nejde-li soubor přečíst, nesmaže se nic). Ostatní verze s číslem `X.Y.Z` se smažou; jiné
složky v cache se nedotkne. Uklízí se jen bez zadaných cest (cache je společná pro celý počítač, ne pro jedno repo). Značky se před smazáním znovu zkontrolují.
Návratový kód: 0 hotovo, 2 chyba nebo špatné argumenty (výsledek je pak neúplný, ostatní repa proběhla).
Pravidlo: global/podrobnosti/uklid.md (Pracovní složky a větve), Brixyy/agent-kit#169.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

KOPIE_HODIN = 24
VETVE_DNI = 30
# Ignorované soubory, které jde znovu vytvořit (závislosti, buildy, mezipaměti); jiné ignorované = data.
OBNOVITELNE = {"node_modules", ".next", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache",
               ".ruff_cache", "dist", "build", ".turbo", ".cache", "test-results", "playwright-report",
               ".vercel", "coverage", ".parcel-cache", ".svelte-kit", "next-env.d.ts"}
OBNOVITELNE_PRIPONY = (".tsbuildinfo", ".pyc")
LOKALNI_NASTAVENI = os.path.join(".claude", "settings.local.json")


class Chyba(Exception):
    pass


def ted():
    return datetime.now(timezone.utc)


def _spust(prikaz, cwd=None):
    return subprocess.run(prikaz, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def git(repo, *args):
    return _spust(["git", "-C", repo, *args])


def git_text(repo, *args):
    p = git(repo, *args)
    if p.returncode != 0:
        raise Chyba(f"git {' '.join(args)}: {(p.stderr or p.stdout).strip()}")
    return p.stdout


def room(*args):
    exe = shutil.which("room-cli")
    if not exe:
        raise Chyba("room-cli není dostupné")
    p = _spust([exe, *args])
    if p.returncode != 0:
        raise Chyba(f"room-cli {' '.join(args)}: {(p.stderr or p.stdout).strip()}")
    return p.stdout


def room_vlakna():
    """Všechna vlákna Cloudroomu (i archivovaná a skrytá), nebo None, když room-cli nejde použít."""
    try:
        return json.loads(room("thread", "list", "--json", "--include-archived", "--include-hidden", "--all"))
    except (Chyba, OSError, ValueError):
        return None


def room_prostredi():
    """Neodstraněná prostředí Cloudroomu, nebo None."""
    try:
        return json.loads(room("environment", "list", "--json"))
    except (Chyba, OSError, ValueError):
        return None


def room_smaz_prostredi(env_id):
    room("environment", "delete", env_id, "--json")


def gh_sloucene(repo):
    """Sloučená PR repozitáře [{number, headRefName, headRefOid, baseRefName}], nebo None bez gh/GitHubu."""
    exe = shutil.which("gh")
    if not exe:
        return None
    p = _spust([exe, "pr", "list", "--state", "merged", "--limit", "100000",
                "--json", "number,headRefName,headRefOid,baseRefName"], cwd=repo)
    if p.returncode != 0:
        return None
    try:
        return json.loads(p.stdout)
    except ValueError:
        return None


def norm(cesta):
    return os.path.normcase(os.path.normpath(cesta))


def pod(cesta, slozka):
    """Je `cesta` složka `slozka` nebo uvnitř ní (obojí normalizované)?"""
    return cesta == slozka or cesta.startswith(slozka.rstrip(os.sep) + os.sep)


def je_cloudroom(cesta):
    casti = norm(cesta).split(os.sep)
    return ".gui-cloudroom" in casti and "worktrees" in casti


class Repo:
    def __init__(self, cesta, sloucene):
        self.cesta = cesta
        self.nazev = os.path.basename(os.path.normpath(cesta))
        self.vychozi = self._vychozi()
        remote = f"refs/remotes/origin/{self.vychozi}"
        self.zaklad = remote if git(cesta, "rev-parse", "-q", "--verify", remote).returncode == 0 \
            else f"refs/heads/{self.vychozi}"
        self.strom = git_text(cesta, "rev-parse", f"{self.zaklad}^{{tree}}").strip()
        self.predci = set(git_text(cesta, "for-each-ref", f"--merged={self.zaklad}", "--format=%(objectname)",
                                   "refs/heads").split())
        self.pr_oid, self.pr_jmena = {}, {}
        for p in sloucene or []:
            if p.get("baseRefName") == self.vychozi and p.get("headRefOid"):
                self.pr_oid.setdefault(p["headRefOid"], p["number"])
                self.pr_jmena.setdefault(p["headRefName"], []).append(p)

    def _vychozi(self):
        p = git(self.cesta, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.strip().split("/", 1)[1]
        for jmeno in ("main", "master"):
            if git(self.cesta, "rev-parse", "-q", "--verify", f"refs/heads/{jmeno}").returncode == 0:
                return jmeno
        raise Chyba("nejde určit výchozí větev (origin/HEAD, main ani master)")

    def predek(self, a, b):
        return git(self.cesta, "merge-base", "--is-ancestor", a, b).returncode == 0

    def obsah_ve_vychozi(self, sha, jmeno=None):
        """Důvod, proč je obsah commitu ve výchozí větvi, nebo None."""
        if sha in self.predci or self.predek(sha, self.zaklad):
            return f"obsah je v {self.vychozi}"
        if sha in self.pr_oid:
            return f"sloučené PR #{self.pr_oid[sha]}"
        for p in self.pr_jmena.get(jmeno or "", []):
            if git(self.cesta, "cat-file", "-e", f"{p['headRefOid']}^{{commit}}").returncode == 0 \
                    and self.predek(sha, p["headRefOid"]):
                return f"sloučené PR #{p['number']}"
        m = git(self.cesta, "merge-tree", "--write-tree", self.zaklad, sha)
        if m.returncode == 0 and m.stdout.split("\n", 1)[0].strip() == self.strom:
            return f"obsah je v {self.vychozi} (sloučeno squashem)"
        return None

    def datum(self, sha):
        return datetime.fromtimestamp(int(git_text(self.cesta, "log", "-1", "--format=%ct", sha).strip()),
                                      timezone.utc)

    def archivuj(self, jmeno, sha):
        """Lightweight značka archiv/<jmeno> (při kolizi s jiným commitem přípona), ověřená; vrací název."""
        zaklad = nazev = f"archiv/{jmeno}"
        for i in range(2, 100):
            p = git(self.cesta, "rev-parse", "-q", "--verify", f"refs/tags/{nazev}^{{commit}}")
            if p.returncode != 0:
                git_text(self.cesta, "tag", nazev, sha)
                break
            if p.stdout.strip() == sha:
                break
            nazev = f"{zaklad}-{i}"
        over = git(self.cesta, "rev-parse", "-q", "--verify", f"refs/tags/{nazev}^{{commit}}")
        if over.stdout.strip() != sha:
            raise Chyba(f"značka {nazev} nemíří na {sha[:7]}")
        return nazev


def _precti(cesta):
    try:
        with open(cesta, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def rozdelano(cesta):
    """Rozdělaný rebase/bisect v kopii: None, když žádný; jinak jméno jeho větve ("" když ji nejde zjistit).
    Kopie v takovém stavu hlásí odpojenou HEAD, větev je ale otevřená (bez ní by rebase nešel dokončit)."""
    p = git(cesta, "rev-parse", "--absolute-git-dir")
    if p.returncode != 0:
        return None
    gitdir = p.stdout.strip()
    vetev, nalezeno = None, False
    for slozka in ("rebase-merge", "rebase-apply"):
        if os.path.isdir(os.path.join(gitdir, slozka)):
            nalezeno = True
            text = _precti(os.path.join(gitdir, slozka, "head-name"))
            if text.startswith("refs/heads/"):
                vetev = text[len("refs/heads/"):]
    if os.path.isfile(os.path.join(gitdir, "BISECT_START")):
        nalezeno = True
        zacatek = _precti(os.path.join(gitdir, "BISECT_START"))
        # Z odpojené HEAD tam bývá SHA; za větev ho bereme, jen když taková větev existuje.
        if vetev is None and zacatek and git(cesta, "rev-parse", "-q", "--verify", f"refs/heads/{zacatek}").returncode == 0:
            vetev = zacatek
    return (vetev or "") if nalezeno else None


def otevrene_vetve(k):
    """Větve otevřené v kopii: checkoutnutá a ta z rozdělaného rebase/bisectu."""
    return {v for v in (k["vetev"], k.get("rozdelano")) if v}


def kopie(repo):
    """Záznamy `git worktree list --porcelain` bez hlavní složky + hlavní složka zvlášť."""
    zaznamy, aktualni = [], None
    for radek in git_text(repo, "worktree", "list", "--porcelain").splitlines():
        if radek.startswith("worktree "):
            aktualni = {"cesta": os.path.normpath(radek[9:]), "vetev": None, "sha": None}
            zaznamy.append(aktualni)
        elif aktualni is None:
            continue
        elif radek.startswith("HEAD "):
            aktualni["sha"] = radek[5:]
        elif radek.startswith("branch refs/heads/"):
            aktualni["vetev"] = radek[18:]
        elif radek.split(" ", 1)[0] in ("locked", "prunable", "bare"):
            aktualni[radek.split(" ", 1)[0]] = True
    for z in zaznamy:
        z["rozdelano"] = rozdelano(z["cesta"]) if not z["vetev"] and os.path.isdir(z["cesta"]) else None
    return zaznamy[0], zaznamy[1:]


def neobnovitelne(cesta, hlavni):
    """Ignorované soubory kopie, které nejdou znovu vytvořit (a `remove` by je smazal)."""
    vysledek = []
    for radek in git_text(cesta, "status", "--porcelain", "-z", "--ignored", "--untracked-files=normal").split("\0"):
        if not radek.startswith("!! "):
            continue
        rel = radek[3:].rstrip("/")
        casti = rel.split("/")
        # Rozhoduje název ignorované položky (git hlásí nejvyšší ignorovanou složku), ne složka nad ní:
        # `_local/build/` je ignorované `_local`, tedy data.
        if casti[-1] in OBNOVITELNE or rel.endswith(OBNOVITELNE_PRIPONY) \
                or os.path.normpath(rel) == LOKALNI_NASTAVENI:
            continue
        jmeno = casti[-1]
        if jmeno.startswith(".env") and _stejny_soubor(os.path.join(cesta, rel), os.path.join(hlavni, rel)):
            continue
        vysledek.append(rel)
    return vysledek


def _stejny_soubor(a, b):
    try:
        with open(a, "rb") as f, open(b, "rb") as g:
            return f.read() == g.read()
    except OSError:
        return False


class Vysledek:
    def __init__(self, nazev):
        self.nazev = nazev
        self.radky = []  # (druh, co, akce, duvod, detail)
        self.chyby = []

    def pridej(self, druh, co, akce, duvod, detail=""):
        self.radky.append((druh, co, akce, duvod, detail))


def zive_cesty(vlakna):
    return [(norm(v["environmentPath"]), v["id"]) for v in vlakna
            if not v.get("archivedAt") and v.get("environmentPath")]


def zive_vlakno(cesta, zive):
    cesta = norm(cesta)
    return next((i for p, i in zive if pod(p, cesta)), None)


def rozhodni_kopii(repo, k, hlavni, zive, okamzik):
    """(akce, důvod, detail) pro jednu kopii; akce = prune / nechat / smazat / archivovat.
    `zive` je None, když room-cli nejde použít (vlákna nebo prostředí)."""
    if k.get("locked"):
        return "nechat", "zamčená kopie", ""
    if k.get("prunable") or not os.path.isdir(k["cesta"]):
        return "prune", "složka chybí", ""
    if je_cloudroom(k["cesta"]):
        return "nechat", "kopie Cloudroomu (uklízí ji Cloudroom)", ""
    if zive is None:
        return "nechat", "room-cli nedostupné (nejde ověřit vlákna a prostředí)", ""
    vlakno = zive_vlakno(k["cesta"], zive)
    if vlakno:
        return "nechat", "používá ji neuzavřené vlákno", vlakno
    if k.get("rozdelano") is not None:
        return "nechat", "rozdělaný rebase/bisect", k["rozdelano"]
    # Nesledované soubory vždy, i když repo má status.showUntrackedFiles=no (`worktree remove` by je smazal).
    zmeny = git_text(k["cesta"], "status", "--porcelain", "--untracked-files=normal").splitlines()
    if zmeny:
        return "nechat", "neuložené změny", f"{len(zmeny)} souborů"
    # Soubory skryté před `git status` (skip-worktree, assume-unchanged): jejich úpravy status neukáže.
    skryte = [r[2:] for r in git_text(k["cesta"], "ls-files", "-v").splitlines() if r[:1] == "S" or r[:1].islower()]
    if skryte:
        return "nechat", "soubory skryté před gitem (skip-worktree, assume-unchanged)", ", ".join(skryte[:5])
    data = neobnovitelne(k["cesta"], hlavni)
    if data:
        return "nechat", "ignorované soubory, které nejdou obnovit", ", ".join(data[:5])
    duvod = repo.obsah_ve_vychozi(k["sha"], k["vetev"])
    if duvod:
        return "smazat", duvod, ""
    datum = repo.datum(k["sha"])
    if okamzik - datum < timedelta(hours=KOPIE_HODIN):
        return "nechat", f"commit mimo {repo.vychozi} mladší {KOPIE_HODIN} h", f"{datum:%Y-%m-%d %H:%M}"
    return "archivovat", f"commit mimo {repo.vychozi}", f"{datum:%Y-%m-%d}"


def smaz_prostredi(cesta, prostredi, vysledek, provest):
    """Záznam neřízeného prostředí Cloudroomu se stejnou cestou: jinak by ho Cloudroom nabízel novým vláknům."""
    for e in prostredi or []:
        if e.get("managed") is False and e.get("environmentProviderId") == "project-checkout" \
                and e.get("status") != "destroyed" and e.get("path") and norm(e["path"]) == norm(cesta):
            if provest:
                room_smaz_prostredi(e["id"])
            vysledek.pridej("prostredi", e["id"], "smazat", "záznam prostředí odstraněné kopie", cesta)


def uklid_repa(cesta, provest, okamzik, vlakna, prostredi):
    v = Vysledek(os.path.basename(os.path.normpath(cesta)))
    if git(cesta, "remote", "get-url", "origin").returncode == 0:
        f = git(cesta, "fetch", "--quiet", *(["--prune"] if provest else []), "origin")
        if f.returncode != 0:
            posledni = (f.stderr or f.stdout).strip().splitlines()
            v.pridej("repo", "git fetch", "varovani", "fetch selhal, výchozí větev může být zastaralá",
                     posledni[-1] if posledni else "")
    repo = Repo(cesta, gh_sloucene(cesta))
    # Bez seznamu prostředí by po odstranění kopie zůstal její záznam a Cloudroom by ji dál nabízel.
    zive = zive_cesty(vlakna) if vlakna is not None and prostredi is not None else None
    hlavni, ostatni = kopie(cesta)
    obsazene = otevrene_vetve(hlavni)
    prune = []
    for k in ostatni:
        try:
            akce, duvod, detail = rozhodni_kopii(repo, k, hlavni["cesta"], zive, okamzik)
        except Chyba as e:
            akce, duvod, detail = "chyba", str(e), ""
            v.chyby.append(f"{k['cesta']}: {e}")
        if akce in ("nechat", "chyba"):
            obsazene |= otevrene_vetve(k)
        if akce == "prune":
            prune.append(k)
            continue
        if provest and akce in ("smazat", "archivovat"):
            # Běh trvá minuty: těsně před odstraněním znovu ověřit, že kopii mezitím nezačalo používat vlákno.
            cerstva = room_vlakna()
            vlakno = None if cerstva is None else zive_vlakno(k["cesta"], zive_cesty(cerstva))
            if cerstva is None or vlakno:
                v.pridej("kopie", k["cesta"], "nechat", "používá ji neuzavřené vlákno" if vlakno
                         else "room-cli nedostupné (nejde ověřit vlákna a prostředí)", vlakno or "")
                obsazene |= otevrene_vetve(k)
                continue
            try:
                if akce == "archivovat":
                    detail += f", značka {repo.archivuj(k['vetev'] or 'wt-' + os.path.basename(k['cesta']), k['sha'])}"
                git_text(cesta, "worktree", "remove", k["cesta"])
                if os.path.exists(k["cesta"]):
                    raise Chyba("složka po odstranění zůstala")
            except Chyba as e:
                v.chyby.append(f"{k['cesta']}: {e}")
                v.pridej("kopie", k["cesta"], "chyba", duvod, f"{detail}; {e}")
                obsazene |= otevrene_vetve(k)
                continue
        v.pridej("kopie", k["cesta"], akce, duvod, (k["vetev"] or "odpojená HEAD") + (f"; {detail}" if detail else ""))
        if akce in ("smazat", "archivovat"):
            _prostredi(k["cesta"], prostredi, v, provest)
    if prune:
        try:
            if provest:
                git_text(cesta, "worktree", "prune")
            for k in prune:
                v.pridej("kopie", k["cesta"], "prune", "složka chybí", k["vetev"] or "")
                _prostredi(k["cesta"], prostredi, v, provest)
        except Chyba as e:
            v.chyby.append(f"git worktree prune: {e}")
    uklid_vetvi(repo, obsazene, prostredi, provest, okamzik, v)
    return v


def _prostredi(cesta, prostredi, v, provest):
    try:
        smaz_prostredi(cesta, prostredi, v, provest)
    except Chyba as e:
        v.chyby.append(f"prostředí {cesta}: {e}")
        v.pridej("prostredi", cesta, "chyba", "záznam prostředí nesmazán", str(e))


def uklid_vetvi(repo, obsazene, prostredi, provest, okamzik, v):
    # Cloudroom při odstranění své kopie uloží rozdělanou práci do větve prostředí a vlákno z ní obnoví.
    ulozene = None if prostredi is None else {e.get("branchName") for e in prostredi
                                              if e.get("branchName") and e.get("environmentProviderId") == "git-worktree"}
    vetve = git_text(repo.cesta, "for-each-ref", "refs/heads",
                     "--format=%(refname:lstrip=2)%00%(objectname)%00%(committerdate:unix)").splitlines()
    for radek in vetve:
        jmeno, sha, cas = radek.split("\0")
        if jmeno == repo.vychozi:
            continue
        if jmeno in obsazene:
            v.pridej("vetev", jmeno, "nechat", "otevřená v ponechané kopii (checkout, rebase nebo bisect)")
            continue
        duvod = repo.obsah_ve_vychozi(sha, jmeno)
        datum = datetime.fromtimestamp(int(cas), timezone.utc)
        akce, detail = "smazat", ""
        if not duvod:
            if ulozene is None:
                akce, duvod = "nechat", "room-cli nedostupné (nejde ověřit uloženou práci vláken)"
            elif jmeno in ulozene:
                akce, duvod = "nechat", "uložená práce prostředí Cloudroomu"
            elif okamzik - datum <= timedelta(days=VETVE_DNI):
                akce, duvod = "nechat", f"poslední commit mladší {VETVE_DNI} dní"
            else:
                akce, duvod = "archivovat", f"poslední commit starší {VETVE_DNI} dní"
            detail = f"{datum:%Y-%m-%d}"
        if provest and akce != "nechat":
            try:
                # Běh trvá minuty: větev, kterou mezitím otevřela některá kopie, nechat (`update-ref -d`
                # na rozdíl od `git branch -D` otevřenou větev nehlídá).
                hlavni, ostatni = kopie(repo.cesta)
                if any(jmeno in otevrene_vetve(k) for k in [hlavni, *ostatni]):
                    v.pridej("vetev", jmeno, "nechat", "otevřená v ponechané kopii (checkout, rebase nebo bisect)", "otevřena během běhu")
                    continue
                if akce == "archivovat":
                    detail += f", značka {repo.archivuj(jmeno, sha)}"
                # Jako `git branch -D`, ale jen když větev pořád míří na posouzený commit.
                git_text(repo.cesta, "update-ref", "-d", f"refs/heads/{jmeno}", sha)
                # Napojení na vzdálenou větev (`[branch "x"]` v .git/config) maže i `git branch -D`.
                git(repo.cesta, "config", "--remove-section", f"branch.{jmeno}")
            except Chyba as e:
                v.chyby.append(f"větev {jmeno}: {e}")
                v.pridej("vetev", jmeno, "chyba", duvod, f"{detail}; {e}")
                continue
        v.pridej("vetev", jmeno, akce, duvod, detail)


def slozky_cloudroomu(provest, vlakna):
    """Prázdné složky host-data/worktrees/thr_* Cloudroomu, jejichž vlákno je v seznamu archivované
    a žádné neuzavřené vlákno v nich nemá prostředí."""
    v = Vysledek("Cloudroom: prázdné složky vláken")
    koren = os.path.join(os.path.expanduser("~"), ".gui-cloudroom", "plugins", "environment-git-worktree",
                         "host-data", "worktrees")
    if not os.path.isdir(koren):
        return v
    for jmeno in sorted(os.listdir(koren)):
        slozka = os.path.join(koren, jmeno)
        shoda = re.fullmatch(r"(thr_[a-z0-9]+)-\d+", jmeno)
        if not shoda or not os.path.isdir(slozka):
            continue
        if any(soubory for _k, _d, soubory in os.walk(slozka)):
            continue
        if vlakna is None:
            v.pridej("slozka", jmeno, "nechat", "room-cli nedostupné (nejde ověřit vlákna)")
            continue
        cesta = norm(slozka)
        if not any(t.get("id") == shoda.group(1) and t.get("archivedAt") for t in vlakna):
            v.pridej("slozka", jmeno, "nechat", "vlákno složky není archivované (nebo chybí v seznamu)")
            continue
        zive = [t["id"] for t in vlakna if not t.get("archivedAt") and t.get("environmentPath")
                and pod(norm(t["environmentPath"]), cesta)]
        if zive:
            v.pridej("slozka", jmeno, "nechat", "neuzavřené vlákno", ", ".join(zive))
            continue
        if provest:
            try:
                for k, _d, _s in os.walk(slozka, topdown=False):
                    os.rmdir(k)
            except OSError as e:
                if getattr(e, "winerror", None) == 32:
                    # Složku drží jiný běžící proces (Windows: sdílení souboru); smaže se v dalším běhu.
                    v.pridej("slozka", jmeno, "nechat", "složku drží jiný běžící proces, zkusí se příště", str(e))
                    continue
                v.chyby.append(f"{slozka}: {e}")
                v.pridej("slozka", jmeno, "chyba", "prázdnou složku nejde smazat", str(e))
                continue
        v.pridej("slozka", jmeno, "smazat", "prázdná, vlákna archivovaná")
    return v


DRUHY = {"kopie": "kopie", "vetev": "větve", "prostredi": "záznamy prostředí", "slozka": "složky", "cache": "cache pluginu", "repo": "repo"}
SLOVA = {False: {"smazat": "smazat", "archivovat": "archivovat a smazat", "prune": "pročistit (git worktree prune)",
                 "nechat": "ponechat", "chyba": "chyba", "varovani": "varování"},
         True: {"smazat": "smazáno", "archivovat": "archivováno a smazáno", "prune": "pročištěno",
                "nechat": "ponecháno", "chyba": "chyba", "varovani": "varování"}}
PORADI = ["chyba", "varovani", "archivovat", "smazat", "prune", "nechat"]


def souhrn(v, provest, podrobne):
    slova = SLOVA[provest]
    if not v.radky and not v.chyby:
        return f"## {v.nazev}: nic k úklidu\n"
    casti = []
    for druh, popis in DRUHY.items():
        mezi = [r for r in v.radky if r[0] == druh]
        if mezi:
            pocty = [f"{slova[a]} {sum(1 for r in mezi if r[2] == a)}" for a in PORADI
                     if any(r[2] == a for r in mezi)]
            casti.append(f"{popis}: " + ", ".join(pocty))
    out = [f"## {v.nazev}: " + "; ".join(casti), ""]
    for druh, popis in DRUHY.items():
        duvody = {}
        for r in v.radky:
            if r[0] == druh and r[2] in ("nechat", "varovani"):
                duvody[r[3]] = duvody.get(r[3], 0) + 1
        if duvody:
            out.append(f"Ponecháno ({popis}): " + "; ".join(f"{d} {n}" for d, n in
                                                           sorted(duvody.items(), key=lambda x: -x[1])))
    radky = v.radky if podrobne else [r for r in v.radky if r[0] == "kopie" or r[2] in ("chyba", "varovani")]
    if radky:
        out += ["", "| Co | Akce | Proč | Podrobnosti |", "|---|---|---|---|"]
        for druh, co, akce, duvod, detail in sorted(radky, key=lambda r: (PORADI.index(r[2]), r[0], r[1])):
            out.append(f"| {DRUHY[druh]} `{co}` | {slova[akce]} | {duvod} | {detail} |")
    return "\n".join(out) + "\n"


CACHE_ZACHOVAT = 3
VERZE_CACHE = re.compile(r"\d+\.\d+\.\d+")


def _koreny_pluginu():
    domov = os.path.expanduser("~")
    kandidati = [os.environ.get("CLAUDE_CODE_PLUGIN_CACHE_DIR") or os.path.join(domov, ".claude", "plugins")]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        kandidati.append(os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "plugins"))
    profily = os.path.join(domov, ".gui-cloudroom", "plugins", "accounts", "profiles")
    if os.path.isdir(profily):
        kandidati += [os.path.join(profily, n, "plugins") for n in sorted(os.listdir(profily))]
    videno, koreny = set(), []
    for k in kandidati:
        if os.path.isdir(k) and os.path.realpath(k).lower() not in videno:
            videno.add(os.path.realpath(k).lower())
            koreny.append(k)
    return koreny


def _bezi(pid, start):
    """Žije proces `pid` a vznikl v čase `start` (Windows FILETIME; None = čas se nekontroluje)?
    Nejde-li to zjistit, vrací True (raději nechat)."""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            return True
        return True
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ctypes.get_last_error() == 5  # odepřen přístup = proces existuje
    try:
        kod = wintypes.DWORD()
        if k.GetExitCodeProcess(h, ctypes.byref(kod)) and kod.value != 259:  # STILL_ACTIVE
            return False
        casy = [wintypes.FILETIME() for _ in range(4)]
        if start is None or not k.GetProcessTimes(h, *[ctypes.byref(c) for c in casy]):
            return True
        return ((casy[0].dwHighDateTime << 32) | casy[0].dwLowDateTime) == start
    finally:
        k.CloseHandle(h)


def _pouziva(slozka):
    """PID běžících sessions, které mají verzi ve značkách `.in_use/`; nečitelná značka se bere jako živá ("?")."""
    znacky = os.path.join(slozka, ".in_use")
    zive = []
    if not os.path.isdir(znacky):
        return zive
    for jmeno in sorted(os.listdir(znacky)):
        try:
            with open(os.path.join(znacky, jmeno), encoding="utf-8") as f:
                z = json.load(f)
            pid, start = int(z["pid"]), z.get("procStartFt")
            start = int(start) if start is not None else None
        except (OSError, ValueError, KeyError, TypeError):
            zive.append("?")
            continue
        if _bezi(pid, start):
            zive.append(str(pid))
    return zive


def _instalace(koren):
    """(verze pro uživatele, verze pro existující projekty) z installed_plugins.json, nebo None, když ho nejde přečíst."""
    try:
        with open(os.path.join(koren, "installed_plugins.json"), encoding="utf-8") as f:
            zaznamy = json.load(f)["plugins"].get("agent-kit@agent-kit", [])
        uzivatel, projekty = set(), set()
        for z in zaznamy:
            verze = re.split(r"[\\/]", z["installPath"].rstrip("\\/"))[-1]
            if z.get("scope") == "user":
                uzivatel.add(verze)
            elif os.path.isdir(z.get("projectPath") or ""):
                projekty.add(verze)
        return uzivatel, projekty
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _velikost(slozka):
    return sum(os.path.getsize(os.path.join(k, n)) for k, _d, soubory in os.walk(slozka) for n in soubory
               if os.path.isfile(os.path.join(k, n)))


def _smaz_strom(slozka):
    def uvolni(fce, cesta, _info):
        os.chmod(cesta, 0o700)
        fce(cesta)
    if sys.version_info >= (3, 12):
        shutil.rmtree(slozka, onexc=lambda fce, cesta, _e: uvolni(fce, cesta, None))
    else:
        shutil.rmtree(slozka, onerror=uvolni)


def uklid_cache(provest):
    """Staré verze pluginu agent-kit v cache Claude Code (viz začátek souboru)."""
    v = Vysledek("Cache pluginu agent-kit")
    for koren in _koreny_pluginu():
        cache = os.path.join(koren, "cache", "agent-kit", "agent-kit")
        if not os.path.isdir(cache):
            continue
        verze = sorted((n for n in os.listdir(cache) if VERZE_CACHE.fullmatch(n) and os.path.isdir(os.path.join(cache, n))),
                       key=lambda n: tuple(int(c) for c in n.split(".")), reverse=True)
        instalace = _instalace(koren)
        for poradi, nazev in enumerate(verze):
            co = f"{nazev} v {koren.replace(os.path.expanduser('~'), '~', 1)}"
            slozka = os.path.join(cache, nazev)
            mb = f"{_velikost(slozka) / 1048576:.1f} MB"
            if poradi < CACHE_ZACHOVAT:
                v.pridej("cache", co, "nechat", f"{CACHE_ZACHOVAT} nejnovější", mb)
            elif instalace is None:
                v.pridej("cache", co, "nechat", "installed_plugins.json nejde přečíst", mb)
            elif nazev in instalace[0]:
                v.pridej("cache", co, "nechat", "nainstalovaná pro uživatele", mb)
            elif nazev in instalace[1]:
                v.pridej("cache", co, "nechat", "nainstalovaná pro existující projekt", mb)
            elif zive := _pouziva(slozka):
                v.pridej("cache", co, "nechat", "používá běžící session", "PID " + ", ".join(zive))
            else:
                if provest:
                    if _pouziva(slozka):  # těsně před smazáním: mezitím mohla začít session
                        v.pridej("cache", co, "nechat", "používá běžící session", "začala během úklidu")
                        continue
                    try:
                        _smaz_strom(slozka)
                    except OSError as e:
                        v.chyby.append(f"{slozka}: {e}")
                        v.pridej("cache", co, "chyba", "složku nejde smazat", str(e))
                        continue
                v.pridej("cache", co, "smazat", f"starší než {CACHE_ZACHOVAT} nejnovější, nikdo ji nepoužívá", mb)
    return v


def repozitare():
    dev = os.path.join(os.path.expanduser("~"), "Dev")
    if not os.path.isdir(dev):
        raise Chyba(f"složka {dev} neexistuje")
    return [os.path.join(dev, n) for n in sorted(os.listdir(dev)) if os.path.isdir(os.path.join(dev, n, ".git"))]


def main(argv):
    provest = "--provest" in argv
    podrobne = "--podrobne" in argv
    neznamy = [a for a in argv if a.startswith("-") and a not in ("--provest", "--podrobne")]
    cesty = [a for a in argv if not a.startswith("-")]
    if neznamy or any(not os.path.isdir(c) for c in cesty):
        print(__doc__, file=sys.stderr)
        return 2
    cesty_zadane = bool(cesty)
    try:
        cesty = cesty or repozitare()
    except Chyba as e:
        print(f"CHYBA: {e}", file=sys.stderr)
        return 2
    okamzik = ted()
    print("Jen výpis (bez --provest se nic nemaže).\n" if not provest else "")
    chyba = False
    for cesta in cesty:
        # Čerstvý stav Cloudroomu pro každé repo: běh trvá minuty a vlákna mezitím vznikají.
        vlakna, prostredi = room_vlakna(), room_prostredi()
        if vlakna is None or prostredi is None:
            print("VAROVÁNÍ: room-cli nedostupné (vlákna nebo prostředí): kopie a nesloučené větve se nechají.\n")
        try:
            v = uklid_repa(cesta, provest, okamzik, vlakna, prostredi)
        except Chyba as e:
            print(f"## {os.path.basename(os.path.normpath(cesta))}: CHYBA {e}\n")
            chyba = True
            continue
        print(souhrn(v, provest, podrobne))
        chyba |= bool(v.chyby)
    v = slozky_cloudroomu(provest, room_vlakna())
    if v.radky:
        print(souhrn(v, provest, podrobne))
    chyba |= bool(v.chyby)
    if not cesty_zadane:
        v = uklid_cache(provest)
        if v.radky:
            print(souhrn(v, provest, podrobne))
        chyba |= bool(v.chyby)
    if chyba:
        print("Výsledek je neúplný: některé kroky selhaly (viz CHYBA a řádky „chyba“).", file=sys.stderr)
    return 2 if chyba else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
