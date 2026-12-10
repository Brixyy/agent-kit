"""Test úklidu lokálních větví a kopií: python -I tests/test_uklid_lokalni.py
Jen dočasná repa a dočasný domov; bez sítě, `gh` a `room-cli` jsou podvržené funkce."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KOREN, "scripts"))
import uklid_lokalni as u  # noqa: E402

chyby = 0
# Pevný „dnešek“: testy nezávisí na skutečném datu (global/podrobnosti/ci-a-testy.md, Čas v testech).
TED = datetime(2030, 6, 15, 12, 0, tzinfo=timezone.utc)
u.ted = lambda: TED
TMP = tempfile.mkdtemp(prefix="uklid-lokalni-")
# Izolace od nastavení gitu na počítači (podpisy, hooky, autocrlf).
prazdny = os.path.join(TMP, "gitconfig")
open(prazdny, "w").close()
os.environ.update(GIT_CONFIG_GLOBAL=prazdny, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Test",
                  GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="Test",
                  GIT_COMMITTER_EMAIL="t@example.invalid", HOME=TMP, USERPROFILE=TMP)
# Úklid cache pluginu nesmí sahat do skutečné cache na počítači.
os.environ.pop("CLAUDE_CONFIG_DIR", None)
os.environ.pop("CLAUDE_CODE_PLUGIN_CACHE_DIR", None)


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


def g(cwd, *args, pred=None):
    env = dict(os.environ)
    if pred is not None:
        datum = (TED - pred).strftime("%Y-%m-%dT%H:%M:%S+0000")
        env.update(GIT_AUTHOR_DATE=datum, GIT_COMMITTER_DATE=datum)
    p = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, encoding="utf-8", env=env)
    if p.returncode != 0:
        raise AssertionError(f"git {args}: {p.stderr}")
    return p.stdout.strip()


def zapis(cesta, text):
    os.makedirs(os.path.dirname(cesta), exist_ok=True)
    with open(cesta, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def commit(cwd, soubor, text, pred=timedelta(days=90)):
    zapis(os.path.join(cwd, soubor), text)
    g(cwd, "add", "-A")
    g(cwd, "commit", "-q", "-m", f"{soubor}: {text.strip()}", pred=pred)
    return g(cwd, "rev-parse", "HEAD")


def ref(cwd, jmeno):
    p = subprocess.run(["git", "-C", cwd, "rev-parse", "-q", "--verify", jmeno], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else None


def novy_repo(nazev):
    r = os.path.join(TMP, nazev)
    os.makedirs(r)
    g(r, "init", "-q", "-b", "main")
    g(r, "config", "core.autocrlf", "false")
    zapis(os.path.join(r, ".gitignore"), "node_modules/\n_local/\n.env.local\n")
    commit(r, "a.txt", "1\n", pred=timedelta(days=200))
    return r


def vetev(r, jmeno, soubor, text, pred, od="main"):
    g(r, "checkout", "-q", "-b", jmeno, od)
    sha = commit(r, soubor, text, pred=pred)
    g(r, "checkout", "-q", "main")
    return sha


def kopie(r, jmeno, vetev_=None, od="main"):
    cesta = os.path.join(r, ".claude", "worktrees", jmeno)
    if vetev_:
        g(r, "worktree", "add", "-q", "-b", vetev_, cesta, od)
    else:
        g(r, "worktree", "add", "-q", "--detach", cesta, od)
    return cesta


def radky(v):
    return {(druh, os.path.basename(co) if druh == "kopie" else co): (akce, duvod) for druh, co, akce, duvod, _d in v.radky}


def postav():
    """Repo se všemi případy; vrací (repo, cesty kopií, sha, podvržená data Cloudroomu a gh)."""
    r = novy_repo("hlavni")
    zapis(os.path.join(r, ".env.local"), "KLIC=x\n")
    sha = {}
    # Sloučená squashem: obsah větve je v main jako jeden commit.
    sha["squash"] = vetev(r, "squash", "b.txt", "squash\n", timedelta(days=5))
    g(r, "merge", "-q", "--squash", "squash")
    g(r, "commit", "-q", "-m", "squash (#3)", pred=timedelta(days=4))
    # Sloučená přes PR, ale main pak stejný řádek změnila: merge-tree nepomůže, pozná ji jen gh.
    sha["pr"] = vetev(r, "pr", "a.txt", "z PR\n", timedelta(days=60))
    commit(r, "a.txt", "z PR\n", pred=timedelta(days=59))
    commit(r, "a.txt", "pozdější změna\n", pred=timedelta(days=58))
    sha["predek"] = g(r, "rev-parse", "HEAD~1")
    g(r, "branch", "predek", sha["predek"])
    sha["stara"] = vetev(r, "stara", "c.txt", "stará\n", timedelta(days=60))
    sha["kolize"] = vetev(r, "kolize", "d.txt", "kolize\n", timedelta(days=61))
    g(r, "tag", "archiv/kolize", sha["predek"])
    sha["cerstva"] = vetev(r, "cerstva", "e.txt", "čerstvá\n", timedelta(days=5))
    sha["ulozena"] = vetev(r, "ulozena", "f.txt", "uložená\n", timedelta(days=90))
    k = {}
    k["spinava"] = kopie(r, "spinava", "k-spinava")
    zapis(os.path.join(k["spinava"], "a.txt"), "rozdělaná práce\n")
    k["zive"] = kopie(r, "zive", "k-zive")
    k["hotova"] = kopie(r, "hotova", "k-hotova")
    zapis(os.path.join(k["hotova"], "node_modules", "x.js"), "x\n")
    zapis(os.path.join(k["hotova"], ".env.local"), "KLIC=x\n")
    k["data"] = kopie(r, "data", "k-data")
    zapis(os.path.join(k["data"], "_local", "vysledek.csv"), "1\n")
    k["archiv"] = kopie(r, "archiv", "k-archiv")
    sha["k-archiv"] = commit(k["archiv"], "g.txt", "archiv\n", pred=timedelta(days=3))
    k["nova"] = kopie(r, "nova", "k-nova")
    commit(k["nova"], "h.txt", "nová\n", pred=timedelta(hours=1))
    k["chybi"] = kopie(r, "chybi", "k-chybi")
    shutil.rmtree(k["chybi"])
    k["nesledovane"] = kopie(r, "nesledovane", "k-nesledovane")
    g(k["nesledovane"], "config", "status.showUntrackedFiles", "no")  # repo skrývá nové soubory
    zapis(os.path.join(k["nesledovane"], "nova.txt"), "nový soubor\n")
    k["skryte"] = kopie(r, "skryte", "k-skryte")
    g(k["skryte"], "update-index", "--skip-worktree", "a.txt")
    zapis(os.path.join(k["skryte"], "a.txt"), "úprava skrytá před gitem\n")
    k["build_v_datech"] = kopie(r, "build_v_datech", "k-build-v-datech")
    zapis(os.path.join(k["build_v_datech"], "_local", "build", "vysledek.csv"), "1\n")
    k["zamcena"] = kopie(r, "zamcena", "k-zamcena")
    g(r, "worktree", "lock", k["zamcena"])
    shutil.rmtree(k["zamcena"])
    k["pozdni"] = kopie(r, "pozdni", "k-pozdni")
    k["odpojena"] = kopie(r, "odpojena")
    sha["odpojena"] = commit(k["odpojena"], "i.txt", "odpojená\n", pred=timedelta(days=40))
    vlakna = [{"id": "thr_zive", "environmentPath": k["zive"], "archivedAt": None},
              {"id": "thr_stare", "environmentPath": k["hotova"], "archivedAt": 123}]
    prostredi = [{"id": "env_hotova", "path": k["hotova"], "managed": False, "status": "ready",
                  "environmentProviderId": "project-checkout"},
                 {"id": "env_chybi", "path": k["chybi"], "managed": False, "status": "ready",
                  "environmentProviderId": "project-checkout"},
                 {"id": "env_hlavni", "path": r, "managed": False, "status": "ready",
                  "environmentProviderId": "project-checkout"},
                 {"id": "env_cloud", "path": "/jinde", "managed": True, "status": "ready", "branchName": "ulozena",
                  "environmentProviderId": "git-worktree"}]
    sloucene = [{"number": 7, "headRefName": "pr", "headRefOid": sha["pr"], "baseRefName": "main"},
                {"number": 8, "headRefName": "cerstva", "headRefOid": sha["cerstva"], "baseRefName": "jina"}]
    return r, k, sha, vlakna, prostredi, sloucene


smazana_prostredi = []
u.room_smaz_prostredi = smazana_prostredi.append

# --- Výpis bez --provest nic nemění ---
r, k, sha, vlakna, prostredi, sloucene = postav()
u.gh_sloucene = lambda cesta: sloucene
pred_vypisem = g(r, "for-each-ref", "--format=%(refname) %(objectname)")
v = u.uklid_repa(r, False, TED, vlakna, prostredi)
vys = radky(v)
over("výpis nic nezmění (větve, značky, kopie, prostředí)",
     g(r, "for-each-ref", "--format=%(refname) %(objectname)") == pred_vypisem
     and all(os.path.isdir(c) for n, c in k.items() if n not in ("chybi", "zamcena")) and not smazana_prostredi)
over("výpis: sloučená squashem → smazat", vys[("vetev", "squash")] == ("smazat", "obsah je v main (sloučeno squashem)"))
over("výpis: sloučené PR (merge-tree nestačí) → smazat", vys[("vetev", "pr")] == ("smazat", "sloučené PR #7"))
over("výpis: předek main → smazat", vys[("vetev", "predek")][0] == "smazat")
over("výpis: nesloučená stará → archivovat", vys[("vetev", "stara")][0] == "archivovat")
over("výpis: čerstvá (PR sloučené jinam než do main) → nechat",
     vys[("vetev", "cerstva")] == ("nechat", "poslední commit mladší 30 dní"))
over("výpis: uložená práce Cloudroomu → nechat", vys[("vetev", "ulozena")][1] == "uložená práce prostředí Cloudroomu")
over("výpis: kopie s neuloženými změnami → nechat", vys[("kopie", "spinava")] == ("nechat", "neuložené změny"))
over("výpis: větev kopie s neuloženými změnami se nemaže",
     vys[("vetev", "k-spinava")] == ("nechat", "otevřená v ponechané kopii (checkout, rebase nebo bisect)"))
over("výpis: kopie živého vlákna → nechat", vys[("kopie", "zive")] == ("nechat", "používá ji neuzavřené vlákno"))
over("výpis: hotová kopie (node_modules, stejný .env.local) → smazat", vys[("kopie", "hotova")][0] == "smazat")
over("výpis: kopie s ignorovanými daty → nechat",
     vys[("kopie", "data")] == ("nechat", "ignorované soubory, které nejdou obnovit"))
over("výpis: kopie s commitem 3 dny → archivovat", vys[("kopie", "archiv")][0] == "archivovat")
over("výpis: kopie s commitem 1 h → nechat", vys[("kopie", "nova")][0] == "nechat")
over("výpis: chybějící složka → prune", vys[("kopie", "chybi")][0] == "prune")
over("výpis: nový soubor při status.showUntrackedFiles=no → nechat",
     vys[("kopie", "nesledovane")] == ("nechat", "neuložené změny"))
over("výpis: úprava souboru se skip-worktree → nechat",
     vys[("kopie", "skryte")][1] == "soubory skryté před gitem (skip-worktree, assume-unchanged)")
over("výpis: build/ uvnitř ignorovaných dat → nechat",
     vys[("kopie", "build_v_datech")] == ("nechat", "ignorované soubory, které nejdou obnovit"))
over("výpis: zamčená kopie s chybějící složkou → nechat (ne prune)", vys[("kopie", "zamcena")] == ("nechat", "zamčená kopie"))
over("výpis: odpojená HEAD se starým commitem → archivovat", vys[("kopie", "odpojena")][0] == "archivovat")
over("výpis: větev odstraňované kopie se posoudí (ne „checkoutnutá“)", vys[("vetev", "k-hotova")][0] == "smazat")
over("výpis: hlásí smazání záznamů prostředí jen u odstraněných kopií",
     {co for druh, co, *_ in v.radky if druh == "prostredi"} == {"env_hotova", "env_chybi"})

over("výpis bez seznamu prostředí: kopie nechá", all(
    a == "nechat" for d, co, a, *_ in u.uklid_repa(r, False, TED, vlakna, None).radky if d == "kopie" and a != "prune"))

# --- Provedení ---
g(r, "config", "branch.squash.remote", "origin")
g(r, "branch", "otevrena", sha["predek"])
puvodni_obsah = u.Repo.obsah_ve_vychozi


def otevri_behem_behu(self, sha_, jmeno=None):
    if jmeno == "otevrena":  # vlákno větev otevře mezi začátkem běhu a jejím smazáním
        g(r, "worktree", "add", "-q", os.path.join(TMP, "otevrena-kopie"), "otevrena")
    return puvodni_obsah(self, sha_, jmeno)


u.Repo.obsah_ve_vychozi = otevri_behem_behu
# Těsně před odstraněním se vlákna čtou znovu: mezitím vzniklé vlákno v kopii „pozdni“ ji ochrání.
u.room_vlakna = lambda: vlakna + [{"id": "thr_pozdni", "environmentPath": k["pozdni"], "archivedAt": None}]
v = u.uklid_repa(r, True, TED, vlakna, prostredi)
u.Repo.obsah_ve_vychozi = puvodni_obsah
vys = radky(v)
over("provedení bez chyb", not v.chyby)
over("větev otevřená v kopii během běhu zůstala", ref(r, "refs/heads/otevrena") == sha["predek"]
     and vys[("vetev", "otevrena")] == ("nechat", "otevřená v ponechané kopii (checkout, rebase nebo bisect)"))
over("smazaná větev nemá zbytek v .git/config",
     subprocess.run(["git", "-C", r, "config", "--get-regexp", "^branch[.]squash[.]"], capture_output=True).stdout == b"")
over("sloučená squashem a PR smazány", ref(r, "refs/heads/squash") is None and ref(r, "refs/heads/pr") is None)
over("stará větev archivována a smazána",
     ref(r, "refs/heads/stara") is None and ref(r, "refs/tags/archiv/stara") == sha["stara"])
over("kolize značky → přípona -2, původní značka nedotčena",
     ref(r, "refs/tags/archiv/kolize-2") == sha["kolize"] and ref(r, "refs/tags/archiv/kolize") == sha["predek"]
     and ref(r, "refs/heads/kolize") is None)
over("čerstvá, uložená a větev špinavé kopie zůstaly",
     all(ref(r, f"refs/heads/{n}") for n in ("cerstva", "ulozena", "k-spinava", "k-zive", "k-data", "k-nova")))
over("kopie s neuloženými změnami, živého vlákna, s daty a nová zůstaly",
     all(os.path.isdir(k[n]) for n in ("spinava", "zive", "data", "nova")))
over("nový soubor při skrytém hlášení a úprava se skip-worktree zůstaly",
     os.path.isfile(os.path.join(k["nesledovane"], "nova.txt")) and os.path.isfile(os.path.join(k["skryte"], "a.txt")))
over("zamčená kopie zůstala v seznamu kopií", "zamcena" in g(r, "worktree", "list"))
over("vlákno vzniklé během běhu: kopie zůstala i s větví",
     os.path.isdir(k["pozdni"]) and ref(r, "refs/heads/k-pozdni") is not None
     and radky(v)[("kopie", "pozdni")] == ("nechat", "používá ji neuzavřené vlákno"))
with open(os.path.join(k["spinava"], "a.txt"), encoding="utf-8") as f:
    over("neuložená práce nedotčena", f.read() == "rozdělaná práce\n")
over("hotová kopie odstraněna a její větev smazána",
     not os.path.exists(k["hotova"]) and ref(r, "refs/heads/k-hotova") is None)
over("archivovaná kopie: značka na jejím commitu, kopie pryč, čerstvá větev zůstala",
     ref(r, "refs/tags/archiv/k-archiv") == sha["k-archiv"] and not os.path.exists(k["archiv"])
     and ref(r, "refs/heads/k-archiv") == sha["k-archiv"])
over("odpojená HEAD: značka archiv/wt-<složka>",
     ref(r, "refs/tags/archiv/wt-odpojena") == sha["odpojena"] and not os.path.exists(k["odpojena"]))
over("chybějící kopie pročištěna", "chybi" not in g(r, "worktree", "list"))
over("smazány jen záznamy prostředí odstraněných kopií (ne hlavní složky ani řízené)",
     sorted(smazana_prostredi) == ["env_chybi", "env_hotova"])
over("značky jen lokálně: repo nemá žádný remote", g(r, "remote") == "")
g(r, "branch", "posunuta", sha["predek"])
puvodni_git_text = u.git_text


def posun_pred_smazanim(repo, *args):
    if args[:2] == ("update-ref", "-d") and args[2] == "refs/heads/posunuta":
        g(r, "branch", "-f", "posunuta", "cerstva")  # někdo mezitím větev posunul
    return puvodni_git_text(repo, *args)


u.git_text = posun_pred_smazanim
v = u.uklid_repa(r, True, TED, vlakna, prostredi)
u.git_text = puvodni_git_text
over("větev posunutá mezi posouzením a smazáním zůstala", ref(r, "refs/heads/posunuta") == sha["cerstva"]
     and radky(v)[("vetev", "posunuta")][0] == "chyba")
g(r, "tag", "stejne-jmeno", sha["predek"])
g(r, "branch", "stejne-jmeno", sha["cerstva"])
over("větev se jménem jako značka se posoudí pod svým jménem",
     radky(u.uklid_repa(r, False, TED, vlakna, prostredi))[("vetev", "stejne-jmeno")][0] == "nechat")

# --- room-cli nedostupné ---
smazana_prostredi.clear()
shutil.rmtree(r, ignore_errors=True)
TMP2 = os.path.join(TMP, "bez-room")
os.makedirs(TMP2)
r = novy_repo(os.path.join("bez-room", "repo"))
sha_stara = vetev(r, "stara", "c.txt", "stará\n", timedelta(days=60))
vetev(r, "sloucena", "j.txt", "j\n", timedelta(days=60))
commit(r, "j.txt", "j\n", pred=timedelta(days=59))  # stejný obsah v main (jako squash) → merge-tree
hotova = kopie(r, "hotova", "k-hotova")
u.gh_sloucene = lambda cesta: None
u.room_vlakna = lambda: None
v = u.uklid_repa(r, True, TED, None, None)
vys = radky(v)
over("bez room-cli: čistou kopii nemaže", os.path.isdir(hotova)
     and vys[("kopie", "hotova")] == ("nechat", "room-cli nedostupné (nejde ověřit vlákna a prostředí)"))
over("bez room-cli: nesloučenou starou větev nechá", ref(r, "refs/heads/stara") == sha_stara
     and ref(r, "refs/tags/archiv/stara") is None)
over("bez room-cli: větev s obsahem v main smaže", ref(r, "refs/heads/sloucena") is None)
over("bez room-cli: větev kopie zůstala", ref(r, "refs/heads/k-hotova") is not None)

# --- Rozdělaný rebase/bisect: kopie hlásí odpojenou HEAD, ale její větev je otevřená (Brixyy/agent-kit#178) ---
rb = novy_repo(os.path.join("bez-room", "rebase"))
a_sha = g(rb, "rev-parse", "HEAD")
commit(rb, "m.txt", "main\n", pred=timedelta(days=100))  # main se posunul, větve je potřeba přeskládat
for jmeno in ("k-rebase", "k-bisect", "k-rebase-jina"):
    g(rb, "checkout", "-q", "-b", jmeno, a_sha)
    for i in range(1, 5):
        commit(rb, f"{jmeno}-{i}.txt", f"{i}\n", pred=timedelta(days=60))
    g(rb, "checkout", "-q", "main")
sha_rebase = g(rb, "rev-parse", "k-rebase")
kr = os.path.join(rb, ".claude", "worktrees", "rebase")
kb = os.path.join(rb, ".claude", "worktrees", "bisect")
g(rb, "worktree", "add", "-q", kr, "k-rebase")
g(rb, "worktree", "add", "-q", kb, "k-bisect")
# Rebase zastavený na `exec` (čistá kopie, bez konfliktu) a bisect uprostřed hledání.
p = subprocess.run(["git", "-C", kr, "rebase", "-q", "-x", "exit 1", "main"], capture_output=True, text=True,
                   env={**os.environ, "GIT_SEQUENCE_EDITOR": "true"})
over("příprava: rebase zastavený na exec", p.returncode != 0 and os.path.isdir(g(kr, "rev-parse", "--absolute-git-dir") + "/rebase-merge")
     and g(kr, "status", "--porcelain") == "")
g(kb, "bisect", "start", "HEAD", "k-bisect~3")
over("příprava: bisect rozdělaný, HEAD odpojená", os.path.isfile(g(kb, "rev-parse", "--absolute-git-dir") + "/BISECT_START")
     and g(kb, "branch", "--show-current") == "")
over("příprava: obě kopie jsou v seznamu odpojené", g(rb, "worktree", "list", "--porcelain").count("detached") == 2)
sha_bisect = g(rb, "rev-parse", "k-bisect")
u.room_vlakna, u.room_prostredi = (lambda: []), (lambda: [])
v = u.uklid_repa(rb, False, TED, [], [])
vys = radky(v)
over("výpis: kopie v rebase → nechat s důvodem", vys[("kopie", "rebase")] == ("nechat", "rozdělaný rebase/bisect"))
over("výpis: kopie v bisectu → nechat s důvodem", vys[("kopie", "bisect")] == ("nechat", "rozdělaný rebase/bisect"))
over("výpis: větev rebase i bisectu je otevřená",
     vys[("vetev", "k-rebase")] == ("nechat", "otevřená v ponechané kopii (checkout, rebase nebo bisect)")
     and vys[("vetev", "k-bisect")] == ("nechat", "otevřená v ponechané kopii (checkout, rebase nebo bisect)"))
over("výpis: větev bez rozdělané operace se posoudí", vys[("vetev", "k-rebase-jina")][0] == "archivovat")
v = u.uklid_repa(rb, True, TED, [], [])
over("provedení: kopie v rebase i bisectu zůstaly a rebase stále běží",
     os.path.isdir(kr) and os.path.isdir(kb) and not v.chyby
     and os.path.isdir(g(kr, "rev-parse", "--absolute-git-dir") + "/rebase-merge"))
over("provedení: větve rebase a bisectu nesmazány ani archivovány",
     ref(rb, "refs/heads/k-bisect") == sha_bisect and ref(rb, "refs/tags/archiv/k-bisect") is None
     and ref(rb, "refs/heads/k-rebase") is not None and ref(rb, "refs/tags/archiv/k-rebase") is None)
over("provedení: větev bez rozdělané operace archivována a smazána",
     ref(rb, "refs/heads/k-rebase-jina") is None and ref(rb, "refs/tags/archiv/k-rebase-jina") is not None)
# Kontrola těsně před smazáním větve: rebase se rozdělá mezi posouzením a smazáním.
g(rb, "branch", "k-pozdni-rebase", sha_rebase)
puvodni_obsah = u.Repo.obsah_ve_vychozi


def rozdelej_behem_behu(self, sha_, jmeno=None):
    if jmeno == "k-pozdni-rebase":
        kp = os.path.join(TMP, "pozdni-rebase")
        g(rb, "worktree", "add", "-q", kp, "k-pozdni-rebase")
        subprocess.run(["git", "-C", kp, "rebase", "-q", "-x", "exit 1", "main"], capture_output=True,
                       env={**os.environ, "GIT_SEQUENCE_EDITOR": "true"})
    return puvodni_obsah(self, sha_, jmeno)


u.Repo.obsah_ve_vychozi = rozdelej_behem_behu
v = u.uklid_repa(rb, True, TED, [], [])
u.Repo.obsah_ve_vychozi = puvodni_obsah
over("větev rebase rozdělaného během běhu zůstala",
     ref(rb, "refs/heads/k-pozdni-rebase") is not None and ref(rb, "refs/tags/archiv/k-pozdni-rebase") is None)

# BISECT_START z odpojené HEAD obsahuje SHA: větev to není.
bs = u.rozdelano(kb)
over("bisect: BISECT_START s názvem existující větve je větev", bs == "k-bisect")
with open(g(kb, "rev-parse", "--absolute-git-dir") + "/BISECT_START", "w", encoding="utf-8") as f:
    f.write(sha_bisect + "\n")
over("bisect: BISECT_START se SHA není větev", u.rozdelano(kb) == "")

# Hlavní složka zastavená v rebase: její větev je otevřená (otevrene_vetve(hlavni)).
rh = novy_repo(os.path.join("bez-room", "hlavni-rebase"))
rh_a = g(rh, "rev-parse", "HEAD")
commit(rh, "m.txt", "main\n", pred=timedelta(days=100))
g(rh, "checkout", "-q", "-b", "k-hlavni", rh_a)
for i in range(1, 5):
    commit(rh, f"h-{i}.txt", f"{i}\n", pred=timedelta(days=60))
subprocess.run(["git", "-C", rh, "rebase", "-q", "-x", "exit 1", "main"], capture_output=True, text=True,
               env={**os.environ, "GIT_SEQUENCE_EDITOR": "true"})
over("příprava: hlavní složka v rebase, HEAD odpojená", g(rh, "branch", "--show-current") == ""
     and os.path.isdir(g(rh, "rev-parse", "--absolute-git-dir") + "/rebase-merge"))
over("hlavní složka v rebase: výpis větev ponechá s důvodem",
     radky(u.uklid_repa(rh, False, TED, [], []))[("vetev", "k-hlavni")]
     == ("nechat", "otevřená v ponechané kopii (checkout, rebase nebo bisect)"))
v = u.uklid_repa(rh, True, TED, [], [])
over("hlavní složka v rebase: její větev zůstala",
     radky(v)[("vetev", "k-hlavni")][0] == "nechat" and ref(rh, "refs/heads/k-hlavni") is not None
     and ref(rh, "refs/tags/archiv/k-hlavni") is None)

# --- Prázdné složky Cloudroomu ---
koren = os.path.join(TMP, ".gui-cloudroom", "plugins", "environment-git-worktree", "host-data", "worktrees")
for jmeno in ("thr_aaa-1", "thr_bbb-1", "thr_ccc-1", "thr_ddd-1", ".spare-1"):
    os.makedirs(os.path.join(koren, jmeno, "repo"))
zapis(os.path.join(koren, "thr_ccc-1", "repo", "soubor.txt"), "x\n")
vlakna = [{"id": "thr_aaa", "archivedAt": 1, "environmentPath": os.path.join(koren, "thr_aaa-1", "repo")},
          {"id": "thr_jine", "archivedAt": None, "environmentPath": os.path.join(koren, "thr_bbb-1", "repo")}]
v = u.slozky_cloudroomu(False, None)
over("složky Cloudroomu bez room-cli: nic", all(r_[2] == "nechat" for r_ in v.radky) and os.path.isdir(koren + "/thr_aaa-1"))
v = u.slozky_cloudroomu(True, vlakna)
over("prázdná složka archivovaného vlákna smazána", not os.path.exists(os.path.join(koren, "thr_aaa-1")))
over("prázdná složka vlákna, které v seznamu chybí, zůstala", os.path.isdir(os.path.join(koren, "thr_ddd-1")))
over("prázdná složka s neuzavřeným vláknem zůstala", os.path.isdir(os.path.join(koren, "thr_bbb-1", "repo")))
over("složka se souborem a .spare zůstaly", os.path.isfile(os.path.join(koren, "thr_ccc-1", "repo", "soubor.txt"))
     and os.path.isdir(os.path.join(koren, ".spare-1")))

# Složku drží jiný proces (WinError 32): ponechat bez chyby; jiná chyba mazání je chyba.
for jmeno in ("thr_eee-1", "thr_fff-1"):
    os.makedirs(os.path.join(koren, jmeno, "repo"))
vlakna = [{"id": "thr_eee", "archivedAt": 1}, {"id": "thr_fff", "archivedAt": 1}]
puvodni_rmdir = u.os.rmdir


def zamceno(cesta):
    e = PermissionError(13, "Proces nemá přístup k souboru", cesta)
    e.winerror = 32 if "thr_eee" in cesta else None
    raise e


u.os.rmdir = zamceno
try:
    v = u.slozky_cloudroomu(True, vlakna)
finally:
    u.os.rmdir = puvodni_rmdir
akce = {r_[1]: r_[2] for r_ in v.radky}
over("složka držená jiným procesem: ponechána bez chyby",
     akce.get("thr_eee-1") == "nechat" and not any("thr_eee" in c for c in v.chyby))
over("jiná chyba mazání složky zůstává chybou", akce.get("thr_fff-1") == "chyba" and any("thr_fff" in c for c in v.chyby))

# --- main: argumenty a návratový kód ---
with contextlib.redirect_stderr(io.StringIO()):
    over("neznámý přepínač → 2", u.main(["--smaz"]) == 2)
    over("neexistující cesta → 2", u.main([os.path.join(TMP, "neni")]) == 2)
u.room_vlakna, u.room_prostredi = (lambda: []), (lambda: [])
vystup = io.StringIO()
with contextlib.redirect_stdout(vystup):
    kod = u.main([r])
over("výpis nad repem → 0 a souhrn", kod == 0 and "## repo:" in vystup.getvalue()
     and "Jen výpis" in vystup.getvalue())

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'Vše OK' if not chyby else f'Chyb: {chyby}'}")
sys.exit(1 if chyby else 0)
