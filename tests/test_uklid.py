"""Testy úklidu procesů: python -I tests/test_uklid.py

1. Výběr procesů a kontejnerů na smyšlené tabulce (běží všude, i v CI na Linuxu).
2. Na Windows ve složce projektů navíc živý test na neškodných procesech (python -c sleep)
   v dočasných složkách ~/Dev/.uklid-test-*: osiřelý proces ze složky se ukončí; proces jiné živé
   session, osiřelý proces ve složce s čerstvým přepisem session a proces mimo ~/Dev zůstanou.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KOREN, "scripts"))
import uklid  # noqa: E402

chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


# --- 1. smyšlená tabulka ---------------------------------------------------------------
DEV = r"C:\Users\Admin\Dev"
STARY = 10_000_000  # vznik (FILETIME) dávno; rodiče vznikli dřív než potomci
APP = r"C:\Users\Admin\AppData\Local\AnthropicClaude\app-4.1\claude.exe"
CLI = r"C:\Users\Admin\AppData\Roaming\Claude\claude-code\2.1\claude.exe"


def proc(pid, ppid, jmeno, prikaz="", program="", vznik=None):
    return {"pid": pid, "ppid": ppid, "jmeno": jmeno, "prikaz": prikaz, "program": program,
            "vznik": STARY + pid if vznik is None else vznik}


W = r"C:\Users\Admin\Dev\trading\.claude\worktrees\a"
Z = r"C:\Users\Admin\Dev\prove\.claude\worktrees\ziva"  # složka s čerstvým přepisem session
HLAVNI = r"C:\Users\Admin\Dev\trading"
tabulka = {p["pid"]: p for p in [
    proc(1, 0, "explorer.exe"),
    proc(10, 1, "claude.exe", program=APP),                      # aplikace Claude
    proc(20, 10, "claude.exe", program=CLI),                     # končící session
    proc(21, 20, "bash.exe"),
    proc(22, 21, "node.exe", f'node "{W}\\node_modules\\vite\\bin\\vite.js"'),       # naše → ukončit
    proc(23, 22, "esbuild.exe", f"{W}\\node_modules\\esbuild.exe"),                  # potomek 22 (strom)
    proc(30, 10, "claude.exe", program=CLI),                     # jiná živá session
    proc(31, 30, "python.exe", f"python -m uvicorn --app-dir {W} api:app"),          # chráněný
    proc(40, 10, "cmd.exe"),                                     # náhled preview_start
    proc(41, 40, "node.exe", f"node {W}\\node_modules\\.bin\\vite"),                 # aplikace
    proc(45, 10, "powershell.exe"),                              # terminál v aplikaci Claude
    proc(46, 45, "node.exe", f"node {W}\\server.js"),            # server uživatele z terminálu
    proc(50, 999, "python.exe", "uvicorn api.main:app", W + r"\.venv\Scripts\python.exe"),  # sirotek
    proc(51, 999, "node.exe", "node /c/Users/Admin/Dev/trading/.claude/worktrees/a/x.js"),  # sirotek, Git Bash cesta
    proc(52, 999, "node.exe", r"node C:\Users\Admin\Dev\trading\.claude\worktrees\ab\x.js"),  # jiná složka (prefix)
    proc(53, 999, "Code.exe", f"Code.exe {W}"),                  # editor, není server
    proc(54, 999, "node.exe", r"node C:\Users\Admin\AppData\Local\Temp\x.js"),       # mimo Dev
    proc(55, 1, "node.exe", f"node {W}\\x.js"),                  # terminál uživatele (explorer)
    proc(56, 999, "node.exe", f"node {Z}\\node_modules\\vite\\bin\\vite.js"),        # server živé session na pozadí
    proc(60, 70, "node.exe", r"node C:\Users\Admin\Dev\prove\server.js"),            # rodič 70 je novější → sirotek
    proc(70, 1, "bash.exe", vznik=STARY + 10_000),
    proc(80, 999, "node.exe", r"node C:\Users\Admin\Dev\prove\mlady.js",
         vznik=int((time.time() + 11644473600) * 1e7)),          # sirotek právě vzniklý
]}
zive = {uklid.normalizuj(Z)}


def ziva(slozka, krome=None):
    return slozka in zive


def vyber(slozka=None, cli=None):
    return {p["pid"]: kdo for p, kdo in uklid.vyber(tabulka, DEV, slozka, cli, ziva=ziva)}


vybrane = vyber(W, (20, STARY + 20))
over(f"konec session: ukončí svůj server, náhled, sirotky ze složky (vybráno {sorted(vybrane)})",
     vybrane == {22: "nase", 41: "aplikace", 50: "sirotek", 51: "sirotek"})
over("konec session: nechá jinou živou session, editor, cizí složku, terminál uživatele (i v aplikaci)",
     not {31, 46, 52, 53, 55} & set(vybrane))
over("konec session: PID session přidělené jinému procesu (jiný čas vzniku) nic nedokazuje",
     22 not in vyber(W, (20, STARY + 999_999)))
sirotci = set(vyber())
over(f"sirotci: jen staří sirotci v ~/Dev (vybráno {sorted(sirotci)})", sirotci == {50, 51, 52, 60})
over("sirotci: nechá server živé session spuštěný na pozadí (bez rodiče, čerstvý přepis)", 56 not in sirotci)
over("sirotci: nesáhne na náhled aplikace, živé sessions, terminál, proces mimo Dev ani čerstvý proces",
     not {22, 31, 41, 46, 54, 80} & sirotci)
hlavni = set(vyber(HLAVNI, (20, STARY + 20)))
over(f"konec session v hlavním checkoutu: cizí worktree uvnitř jen s důkazem vlastnictví (vybráno {sorted(hlavni)})",
     hlavni == {22})
over("strom potomků: esbuild pod vite", [q["pid"] for q in uklid.potomci(tabulka[22], tabulka)] == [23])
over("pracovní složka z cesty procesu",
     uklid.koreny(uklid.text_procesu(tabulka[51]), DEV) == {uklid.normalizuj(W)})
beh = subprocess.run([sys.executable, "-I", os.path.join(KOREN, "scripts", "uklid.py"), "--slozka", DEV],
                     capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, AGENT_KIT_DEV=DEV))
over("celý kořen projektů jako složka session odmítne", os.name != "nt" or "nic neukončuji" in beh.stdout)
over("cesta z Git Bash se normalizuje", uklid.normalizuj("/c/Users/Admin/Dev/") == r"c:\users\admin\dev")

orchestr = dict(tabulka)
orchestr.update({p["pid"]: p for p in [
    proc(90, 999, "python.exe", f"python {W}\\run_agents.py"),   # osiřelý skript, který pustil session
    proc(91, 90, "claude.exe", program=CLI),
]})
over("skript se session (claude.exe) mezi potomky se neukončí",
     90 not in {p["pid"] for p, _ in uklid.vyber(orchestr, DEV, ziva=ziva)})

# Zbytky po agentech (Brixyy/agent-kit#368): shell nástroje Bash Claude Code bez živé session, starší než 12 h.
SNIMEK = ('"C:\\Program Files\\Git\\usr\\bin\\bash.exe" -c "source /c/Users/Admin/.claude/shell-snapshots/'
          'snapshot-bash-1796398590817-voccdw.sh 2>/dev/null || true && eval \'{}\'"')
DAVNO = int((time.time() - 190 * 3600 + 11644473600) * 1e7)  # před 190 h
NEDAVNO = int((time.time() - 3600 + 11644473600) * 1e7)       # před hodinou
zbytky = {p["pid"]: p for p in [
    proc(1, 0, "explorer.exe"),
    proc(200, 999, "bash.exe", SNIMEK.format("cd $T && python -m http.server 8765 &"), vznik=DAVNO),  # zbytek
    proc(201, 200, "python.exe", r"C:\Python314\python.exe -m http.server 8765", vznik=DAVNO + 1),
    proc(202, 200, "chrome.exe", r"C:\Program Files\Google\Chrome\chrome.exe", vznik=DAVNO + 2),    # start chrome
    proc(210, 999, "bash.exe", SNIMEK.format("sleep 999"), vznik=NEDAVNO),                           # mladý
    proc(220, 1, "claude.exe", program=CLI, vznik=DAVNO),                                           # živá session
    proc(221, 220, "bash.exe", SNIMEK.format("python -m http.server 9000"), vznik=DAVNO + 1),        # její shell
    proc(230, 999, "bash.exe", r'"C:\Program Files\Git\bin\bash.exe" --login -i', vznik=DAVNO),     # bash uživatele
    proc(240, 999, "bash.exe", SNIMEK.format(r"cd /c/Users/Admin/Dev/prove/.claude/worktrees/ziva && npm run dev"),
         vznik=DAVNO),                                                                               # složka živé session
    proc(245, 999, "bash.exe", SNIMEK.format("npm run dev &"), vznik=DAVNO),                       # cd relativně
    proc(246, 245, "node.exe", f"node {Z}\\node_modules\\vite\\bin\\vite.js", vznik=DAVNO + 1),     # server živého vlákna
    proc(250, 999, "Spotify.exe", r"C:\Users\Admin\AppData\Roaming\Spotify\Spotify.exe", vznik=DAVNO),
    proc(260, 999, "bash.exe", SNIMEK.format("python run_agents.py"), vznik=DAVNO),                   # skript se session
    proc(261, 260, "claude.exe", program=CLI, vznik=DAVNO + 1),
]}
vyber_zbytky = {p["pid"]: kdo for p, kdo in uklid.vyber(zbytky, DEV, ziva=ziva)}
over(f"zbytky: jen starý shell agenta bez session (vybráno {vyber_zbytky})", vyber_zbytky == {200: "zbytek"})
over("zbytky: shell živé session, mladý shell, bash uživatele, složka živé session, Spotify a skript se session zůstanou",
     not {201, 210, 220, 221, 230, 240, 250, 260} & set(vyber_zbytky))
over("zbytky: starý shell, pod kterým běží server ve složce živého vlákna, zůstane (review #370)",
     not {245, 246} & set(vyber_zbytky))
over("zbytky: s shellem skončí server pod ním, Chrome spuštěný z shellu ne",
     [q["pid"] for q in uklid.strom_k_ukonceni(zbytky[200], "zbytek", zbytky)] == [201])
over("zbytky: konec session (--slozka) je nebere", not uklid.vyber(zbytky, DEV, W, ziva=ziva))
over("zbytky: práh 12 h", uklid.MIN_STARI_ZBYTKU_S == 12 * 3600
     and 210 in {p["pid"] for p, _ in uklid.vyber(zbytky, DEV, ziva=ziva, min_stari_zbytku=600)})

# Worktree Cloudroomu: <data>\plugins\environment-git-worktree\host-data\worktrees\thr_*\<repozitář> (mimo ~/Dev).
WT = r"C:\Users\Admin\.gui-cloudroom\plugins\environment-git-worktree\host-data\worktrees"
CW = WT + r"\thr_konci-1\agent-kit"      # worktree končící session
CZ = WT + r"\thr_ziva-1\agent-kit"       # worktree živé session (čerstvý přepis)
CJ = WT + r"\thr_jina-1\agent-kit"       # worktree, které nikdo nepoužívá
cloudroom = {p["pid"]: p for p in [
    proc(1, 0, "explorer.exe"),
    proc(100, 1, "claude.exe", program=CLI),                       # končící session
    proc(101, 100, "bash.exe"),
    proc(102, 101, "node.exe", f'node "{CW}\\node_modules\\vite\\bin\\vite.js"'),     # naše → ukončit
    proc(110, 999, "node.exe", f"node {CW}\\server.js"),                              # sirotek ve worktree
    proc(111, 999, "node.exe", "node /c/Users/Admin/.gui-cloudroom/plugins/environment-git-worktree/host-data/"
         "worktrees/thr_konci-1/agent-kit/x.js"),                                     # sirotek, cesta z Git Bash
    proc(120, 999, "node.exe", f"node {CZ}\\server.js"),                              # worktree živé session
    proc(130, 999, "node.exe", f"node {CJ}\\server.js"),                              # opuštěné jiné worktree
    proc(140, 999, "node.exe", f"node {WT}\\thr_konci-1\\jiny\\server.js"),           # jiný repozitář v téže vlákně
]}


def vyber_cr(slozka=None, cli=None):
    ziva_cr = lambda s, krome=None: s == uklid.normalizuj(CZ)  # noqa: E731
    return {p["pid"]: kdo for p, kdo in uklid.vyber(cloudroom, DEV, slozka, cli, ziva=ziva_cr, worktrees=WT)}


konec_cr = vyber_cr(CW, (100, STARY + 100))
over(f"worktree Cloudroomu: konec session ukončí svůj server a sirotky z worktree (vybráno {sorted(konec_cr)})",
     konec_cr == {102: "nase", 110: "sirotek", 111: "sirotek"})
sirotci_cr = set(vyber_cr())
over(f"worktree Cloudroomu: sirotci jen z worktree bez živé session (vybráno {sorted(sirotci_cr)})",
     sirotci_cr == {110, 111, 130, 140})
over("worktree Cloudroomu: sirotci hledá jen s kořenem worktree (bez něj by je nenašel)",
     not set(uklid.vyber(cloudroom, DEV, ziva=lambda s, krome=None: False)))
over("worktree Cloudroomu: pracovní složka z cesty procesu (i Git Bash)",
     uklid.koreny(uklid.text_procesu(cloudroom[111]), DEV, WT) == {uklid.normalizuj(CW)})
over("uvnitr: worktree ano, samotný kořen a jinde ne",
     uklid.uvnitr(CW, DEV, WT) and not uklid.uvnitr(WT, DEV, WT) and not uklid.uvnitr(r"C:\jinde\x", DEV, WT))

# Živost složky podle přepisů v dočasném ~/.claude/projects.
uklid.DEV = DEV
uklid.WORKTREES = WT
projekty = tempfile.mkdtemp()
uklid.PROJEKTY = projekty
ted = time.time()


def prepis(slozka, stari_s=0, jmeno="s.jsonl"):
    adresar = os.path.join(projekty, uklid.kod_slozky(slozka))
    os.makedirs(adresar, exist_ok=True)
    cesta = os.path.join(adresar, jmeno)
    open(cesta, "w").close()
    os.utime(cesta, (ted - stari_s, ted - stari_s))
    return cesta


prepis(DEV + r"\trading\.claude\worktrees\x")
prepis(DEV + r"\my folder")
prepis(DEV + r"\stary", stari_s=uklid.ZIVA_S + 60)
vlastni = prepis(DEV + r"\konci")
prepis(DEV + r"\.claude\worktrees\kd")
prepis(CZ)
uklid._prepisy.clear()


def zije(slozka, krome=None):
    return uklid.ziva_slozka(DEV + slozka, krome, ted)


over("živost: hlavní checkout, jehož worktree má čerstvý přepis", zije(r"\trading"))
over("živost: podsložka worktree se session (štítek po cd backend)", zije(r"\trading\.claude\worktrees\x\backend"))
over("živost: neúplná cesta se mezerou (dev\\my → my folder)", zije(r"\my"))
over("živost: worktree přímo v ~/Dev (kořen dev\\.claude)", zije(r"\.claude"))
over("živost: jiný projekt, starý přepis ani vlastní přepis končící session nic nedokazují",
     not zije(r"\prove") and not zije(r"\stary") and not zije(r"\konci", vlastni))
over("živost: worktree Cloudroomu mimo ~/Dev se čerstvým přepisem (i podsložka); cizí worktree ne",
     uklid.ziva_slozka(CZ, None, ted) and uklid.ziva_slozka(CZ + r"\backend", None, ted)
     and not uklid.ziva_slozka(CJ, None, ted))
prepis(DEV)
uklid._prepisy.clear()
over("živost: session spuštěná přímo v ~/Dev chrání vše pod ~/Dev", zije(r"\prove"))
shutil.rmtree(projekty, ignore_errors=True)

kont = [{"id": "a", "stav": "running", "slozka": W.replace("\\", "/"), "jmeno": "pg"},
        {"id": "b", "stav": "running", "slozka": W + "b", "jmeno": "pg2"},
        {"id": "c", "stav": "exited", "slozka": W, "jmeno": "pg3"},
        {"id": "d", "stav": "running", "slozka": HLAVNI + r"\db", "jmeno": "pg4"},
        {"id": "e", "stav": "running", "slozka": r"C:\jinde\x", "jmeno": "pg5"},
        {"id": "z", "stav": "running", "slozka": Z, "jmeno": "pg6"}]


def kontejnery(slozka=None, ziva_v=lambda slozka, krome=None: False):
    return [k["id"] for k in uklid.vyber_kontejnery(kont, DEV, slozka, ziva=ziva, ziva_v=ziva_v)]


over("kontejnery: konec session jen běžící se štítkem této složky", kontejnery(W) == ["a"])
over("kontejnery: hlavní checkout nezastaví kontejner vnořeného worktree", kontejnery(HLAVNI) == ["d"])
over("kontejnery: konec session nezastaví kontejner, který ve složce používá jiná živá session",
     kontejnery(W, ziva_v=lambda slozka, krome=None: True) == [])
over("kontejnery sirotci: v ~/Dev a složka nepatří živé session", kontejnery() == ["a", "b", "d"])
kont_cr = [{"id": "w", "stav": "running", "slozka": CW, "jmeno": "pg7"},
           {"id": "x", "stav": "running", "slozka": CZ, "jmeno": "pg8"}]
over("kontejnery: worktree Cloudroomu se vybere jen s jeho kořenem",
     [k["id"] for k in uklid.vyber_kontejnery(kont_cr, DEV, CW, ziva=ziva, ziva_v=lambda s, krome=None: False,
                                              worktrees=WT)] == ["w"]
     and not uklid.vyber_kontejnery(kont_cr, DEV, CW, ziva=ziva, ziva_v=lambda s, krome=None: False))

# --- 2. živý test (Windows, v dočasných kořenech; nezávisí na tom, kde leží repozitář) ----
# Test musí běžet pod session (claude.exe nebo okno uživatele nad ním): jinak by se jeho vlastní
# potomek („jiná živá session“) bral za sirotka. V CI (Linux) a bez Windows se přeskočí.
if os.name != "nt" or os.environ.get("CI"):
    print("PŘESKOČENO živý test (jen Windows mimo CI)")
else:
    dev = tempfile.mkdtemp(prefix="uklid-dev-")  # kořen projektů
    wt_koren = tempfile.mkdtemp(prefix="uklid-worktrees-")  # kořen worktree Cloudroomu
    wt_slozka = os.path.join(wt_koren, "thr_test-1", "repo")
    os.makedirs(wt_slozka)
    slozka = os.path.join(dev, f".uklid-test-{os.getpid()}")
    ziva_slozka = os.path.join(dev, f".uklid-ziva-{os.getpid()}")  # jiný prefix: shoda prefixem by chránila i slozka
    venku = os.path.join(tempfile.gettempdir(), f"uklid-test-{os.getpid()}")
    domov = tempfile.mkdtemp()
    for d in (slozka, ziva_slozka):
        os.makedirs(d)
    # Čerstvý přepis session pro ziva_slozka v dočasném ~/.claude (CLAUDE_CONFIG_DIR).
    prepisy = os.path.join(domov, ".claude", "projects",
                           "".join(c if c.isalnum() else "-" for c in uklid.normalizuj(ziva_slozka)))
    os.makedirs(prepisy)
    open(os.path.join(prepisy, "session.jsonl"), "w").close()
    spanek = "import sys, time; time.sleep(120)"
    PRIZNAKY = 0x08000000 | 0x00000200  # bez okna, vlastní skupina; rodič hned skončí = sirotek

    def sirotek(znacka):
        """Spustí spáče přes mezičlánek, který hned skončí: spáč zůstane bez živého rodiče."""
        kod = (f"import subprocess, sys; p = subprocess.Popen([sys.executable, '-c', {spanek!r}, {znacka!r}],"
               f" creationflags={PRIZNAKY}); print(p.pid)")
        return int(subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, check=True).stdout)

    def zije(pid):
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        return str(pid) in r.stdout

    def uklid_slozky(cil, *dalsi):
        beh = subprocess.run([sys.executable, "-I", os.path.join(KOREN, "scripts", "uklid.py"),
                              "--slozka", cil, "--provest", *dalsi],
                             capture_output=True, text=True, encoding="utf-8", env=prostredi)
        print("   ", (beh.stdout + beh.stderr).strip().replace("\n", "\n    "))

    pid_sirotek = sirotek(os.path.join(slozka, "server.py"))
    pid_ziva = sirotek(os.path.join(ziva_slozka, "server.py"))
    pid_venku = sirotek(os.path.join(venku, "server.py"))
    pid_worktree = sirotek(os.path.join(wt_slozka, "server.py"))
    potomek = subprocess.Popen([sys.executable, "-c", spanek, os.path.join(slozka, "jina-session.py")])
    prostredi = dict(os.environ, AGENT_KIT_DEV=dev, AGENT_KIT_WORKTREES=wt_koren, USERPROFILE=domov, HOME=domov,
                     CLAUDE_CONFIG_DIR=os.path.join(domov, ".claude"))
    try:
        time.sleep(2)
        # Potomek tohoto testu patří pod session, která test spustila (claude.exe nad námi) = jiná živá session.
        for pokus in range(3):  # u čerstvého procesu Windows občas ještě nevrátí příkazovou řádku
            uklid_slozky(slozka)
            time.sleep(1)
            if not zije(pid_sirotek):
                break
        uklid_slozky(ziva_slozka)
        time.sleep(1)
        over("živě: osiřelý proces ze složky session je ukončený", not zije(pid_sirotek))
        over("živě: proces jiné živé session ze stejné složky běží dál", potomek.poll() is None)
        over("živě: osiřelý proces ve složce s čerstvým přepisem session běží dál", zije(pid_ziva))
        over("živě: osiřelý proces mimo kořeny běží dál", zije(pid_venku))
        over("živě: osiřelý proces ve worktree Cloudroomu zůstane, dokud se neuklízí jeho složka", zije(pid_worktree))
        for pokus in range(3):
            uklid_slozky(wt_slozka)
            time.sleep(1)
            if not zije(pid_worktree):
                break
        over("živě: osiřelý proces ze worktree Cloudroomu je ukončený", not zije(pid_worktree))
        over("živě: ukončení je zapsané v logu",
             os.path.isfile(os.path.join(domov, ".agents", "logs", "uklid.log")))
        # Stejný potomek se session = tento test (PID a čas vzniku): teď je „náš“ a ukončí se.
        uklid_slozky(slozka, "--cli", f"{os.getpid()}:{uklid.cas_vzniku(os.getpid())}")
        time.sleep(1)
        over("živě: proces vlastní session je ukončený", potomek.poll() is not None)
    finally:
        for pid in (pid_sirotek, pid_ziva, pid_venku, pid_worktree, potomek.pid):
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        for d in (slozka, ziva_slozka, domov, dev, wt_koren, venku):
            shutil.rmtree(d, ignore_errors=True)

print("VŠE OK" if not chyby else f"{chyby} CHYB")
sys.exit(1 if chyby else 0)
