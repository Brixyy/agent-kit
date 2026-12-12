"""Společné funkce háčků agent-kitu.

Háček se spouští přes `python -I`, takže adresář skriptu není v sys.path; háček si ho přidá sám
(`sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))`) a teprve pak importuje tento modul.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback

# $AGENT_KIT_LOG přesměruje log (testy háčků ho nastaví, ať falešné chyby nekončí ve skutečném logu).
LOG = os.environ.get("AGENT_KIT_LOG") or os.path.join(os.path.expanduser("~"), ".agents", "logs", "hooky.log")
MAX_LOG = 256 * 1024  # větší log se přesune do hooky.log.1 (jedna záloha)


def zapis_chybu(hacek, chyba):
    """Chybu háčku zapíše do ~/.agents/logs/hooky.log a krátce na stderr (audit Brixyy/agent-kit#275, krok 20).
    Háček dál nic neblokuje; rozbitá kontrola ale už nemlčí. Zápis sám nikdy nespadne."""
    radek = traceback.extract_tb(chyba.__traceback__)[-1:] if chyba.__traceback__ else []
    misto = f" ({os.path.basename(radek[0].filename)}:{radek[0].lineno})" if radek else ""
    popis = f"{hacek}: {type(chyba).__name__}: {chyba}".replace("\r", " ").replace("\n", " ")
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > MAX_LOG:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {popis}{misto}\n")
    except OSError:
        pass  # log je jen pomůcka; háček kvůli němu nesmí spadnout
    try:
        print(f"agent-kit {popis} (podrobnosti v {LOG})", file=sys.stderr)
    except Exception:  # noqa: BLE001 – stderr může být zavřený
        pass


# Spouštění programů (audit Brixyy/agent-kit#275, krok 21: dřív zvlášť v budik, koordinator, hlavni_vetev a pojistka).
# GitHub repozitář v adrese origin (https i ssh, s .git i bez).
GITHUB = re.compile(r"github\.com[:/]+([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def program_room_cli():
    """Cesta k room-cli (PATH, pak $ROOM_CLI_CMD a $ROOM_CLI), nebo None."""
    return shutil.which("room-cli") or os.environ.get("ROOM_CLI_CMD") or os.environ.get("ROOM_CLI")


def zabij_strom(proces, cas=1):
    """Ukončí proces i s potomky a nečeká na roury: room-cli.cmd na Windows spouští node, který drží roury
    i po konci cmd. Bez toho by háček přesáhl svůj limit a Claude Code ho přeskočil (review PR #211)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proces.pid)], capture_output=True, timeout=cas)
        else:
            os.killpg(proces.pid, 9)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        proces.kill()
    except OSError:
        pass


def spust(prikaz, cas, cwd=None):
    """Výstup programu jako text (UTF-8), nebo None: program chybí, skončil s chybou nebo nestihl `cas` sekund.
    „room-cli“ na začátku se dosadí přes program_room_cli(); po vypršení se zabije celý strom procesů."""
    if prikaz and prikaz[0] == "room-cli":
        prikaz = [program_room_cli() or "room-cli", *prikaz[1:]]
    if cas <= 0:
        return None
    try:
        proces = subprocess.Popen(prikaz, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  cwd=cwd, start_new_session=(os.name != "nt"))
    except (OSError, ValueError):
        return None
    try:
        vystup, _ = proces.communicate(timeout=cas)
    except subprocess.TimeoutExpired:
        zabij_strom(proces)
        try:
            proces.communicate(timeout=1)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        return None
    return vystup.decode("utf-8", "replace") if proces.returncode == 0 else None


def repozitar(cwd, spoust, s_korenem=True):
    """(owner/repo, kořen checkoutu) pro GitHub repozitář ve `cwd`, jinak None; bez `s_korenem` je kořen None
    (o jedno volání gitu méně). `spoust(prikaz, cwd)` vrací výstup nebo None (každý háček si hlídá svůj strop)."""
    if not cwd:
        return None
    adresa = spoust(["git", "remote", "get-url", "origin"], cwd)
    shoda = adresa and GITHUB.search(adresa.strip())
    if not shoda:
        return None
    koren = None
    if s_korenem:
        koren = (spoust(["git", "rev-parse", "--show-toplevel"], cwd) or "").strip()
        if not koren:
            return None
    return shoda.group(1) + "/" + shoda.group(2), koren


CERVENE = {"failure", "timed_out", "startup_failure"}
ZELENE = {"success", "neutral"}
UDALOSTI = {"push", "schedule"}  # běhy, které ukazují stav kódu na větvi


def cervene_behy(vystup):
    """Červená workflow větve z výstupu `gh run list --json workflowName,event,status,conclusion,url`
    ([{"workflow", "url"}]), nebo None pro nečitelný výstup. Červené = poslední rozhodnutý běh z pushe nebo plánu
    je červený; zrušené a přeskočené běhy stav nemění. Hlásí hooks/hlavni_vetev.py, sloučení hlídá pojistka."""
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
    return [{"workflow": b.get("workflowName") or "CI", "url": b.get("url") or ""}
            for b in posledni.values() if b.get("conclusion") in CERVENE]


def ucet(cas=5):
    """Účet GitHubu: $AGENT_KIT_UCET, jinak přihlášený uživatel gh (`gh api user`); při chybě None. Účet se nebere
    natvrdo (krok 21), skripty tak fungují i pro jiného uživatele agent-kitu."""
    vystup = os.environ.get("AGENT_KIT_UCET") or spust(["gh", "api", "user", "--jq", ".login"], cas)
    return vystup.strip() if vystup and vystup.strip() else None


# Jeden rozbor shellu pro pojistku i budík (audit Brixyy/agent-kit#275, krok 4): text příkazu → jednoduché příkazy
# (slova bez uvozovek, program na prvním místě). Bash i PowerShell; obálky (sudo, env, timeout, npx, xargs…) se
# odloupnou, obsah sh -c / eval / pwsh -Command, $( ), `…` a heredoc pro shell se rozebere jako další příkazy.
# Rozbor nikdy nevyhodí výjimku; co nepozná, nechá jako slova (pojistka pak spíš zbytečně zeptá).
class Prikaz:
    """slova: [(text, proměnná)], proměnná = slovo obsahuje $X, $( ) nebo `…` (hodnota nejde ověřit);
    z_roury: argumenty dostane z roury nebo xargs; telo: text heredocu nebo here-stringu na vstupu;
    vystupy: cíle přesměrování > a >>; skryty: obsah, který nejde rozebrat (pwsh -EncodedCommand, eval $X);
    prirazeni: proměnné nastavené pro příkaz [(název, hodnota)] (GIT_PAGER=x git log, env A=1 …, $env:A = …)."""
    __slots__ = ("slova", "z_roury", "telo", "vystupy", "skryty", "prirazeni")

    def __init__(self):
        self.slova, self.z_roury, self.telo, self.vystupy, self.skryty = [], False, None, [], False
        self.prirazeni = []

    @property
    def program(self):
        return nazev_programu(self.slova[0][0]) if self.slova else ""

    @property
    def argumenty(self):
        return self.slova[1:]

    def __repr__(self):
        return f"Prikaz({[s for s, _ in self.slova]!r}, roura={self.z_roury})"


def nazev_programu(slovo):
    """Název programu bez cesty, přípony a verze balíčku (C:\\bin\\GH.EXE → gh, vercel@latest → vercel)."""
    jmeno = re.split(r"[\\/]", slovo)[-1].lower()
    jmeno = re.sub(r"\.(exe|cmd|bat|ps1|com)$", "", jmeno)
    return re.sub(r"(?<=.)@[^@]*$", "", jmeno)


SHELLY = {"sh", "bash", "zsh", "dash", "ksh", "ash", "busybox"}
POWERSHELLY = {"pwsh", "powershell"}
KLICOVA = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "fi", "done", "esac",
           "begin", "process", "end", "try", "finally"}
SUDO_HODNOTA = set("ugCDhprUTg")
OBALKY_RUN = {"railway", "doppler", "infisical", "op", "uv", "poetry", "pipenv", "pdm", "hatch", "rye"}


def prikazy(text, ps=False, _hloubka=0):
    """Seznam Prikaz z textu shellu (ps=True: PowerShell). Vnořené (sh -c, $( ), heredoc pro shell) jsou v seznamu taky."""
    vysledek = []
    try:
        _Rozbor(text, ps, vysledek, _hloubka).cely()
    except RecursionError:
        p = Prikaz()
        p.skryty = True
        vysledek.append(p)
    return vysledek


class _Rozbor:
    def __init__(self, text, ps, vysledek, hloubka):
        self.t = text.replace("\r\n", "\n")
        self.ps, self.vysledek, self.hloubka = ps, vysledek, hloubka
        self.i = 0
        self.heredocy = []  # (ukončení, odsazení tabem, příkaz) čekající na konec řádku

    # --- lexer ---
    def cely(self):
        self.prikazy(None)

    def vnoreny(self, text, ps=None):
        if self.hloubka < 4:
            self.vysledek.extend(prikazy(text, self.ps if ps is None else ps, self.hloubka + 1))
        else:
            p = Prikaz()
            p.skryty = True
            self.vysledek.append(p)

    def prikazy(self, konec):
        """Čte příkazy do znaku `konec` (')' u $( ) nebo None = konec textu). Vrací pozici za koncem."""
        t = self.t
        aktualni = Prikaz()
        slova = []  # surová slova aktuálního příkazu
        z_roury = False

        def uzavri():
            nonlocal aktualni, slova, z_roury
            if slova or aktualni.telo is not None or aktualni.vystupy:
                aktualni.slova = slova
                aktualni.z_roury = z_roury
                self.zarad(aktualni)
            aktualni, slova = Prikaz(), []
            z_roury = False

        while self.i < len(t):
            c = t[self.i]
            if konec and c == konec:
                self.i += 1
                uzavri()
                return
            if c in " \t\r":
                self.i += 1
            elif c == "\\" and t.startswith("\\\n", self.i) or c == "`" and t.startswith("`\n", self.i):
                self.i += 2
            elif c == "\n":
                self.i += 1
                if self.heredocy:
                    self.tela()
                uzavri()
            elif c == "#" and (self.i == 0 or t[self.i - 1] in " \t\n;&|(){}"):
                konec_radku = t.find("\n", self.i)
                self.i = len(t) if konec_radku < 0 else konec_radku
            elif t.startswith("&&", self.i) or t.startswith("||", self.i):
                self.i += 2
                uzavri()
            elif c == "|" or (c == "&" and not t.startswith("&>", self.i)):
                roura = c == "|"
                self.i += 2 if t.startswith("|&", self.i) else 1
                uzavri()
                z_roury = roura
            elif c in ";(){}" and (c not in "{}" or self.ps or self.samostatne(c)):
                if c == ")" and konec is None:
                    pass
                self.i += 1
                uzavri()
            elif self.presmerovani(aktualni, slova):
                pass
            else:
                slova.append(self.slovo(konec))
        uzavri()

    def samostatne(self, c):
        """{ a } v bashi oddělují jen jako samostatné slovo."""
        t, i = self.t, self.i
        pred = i == 0 or t[i - 1] in " \t\n;&|("
        za = i + 1 >= len(t) or t[i + 1] in " \t\n;&|)"
        return pred and za

    def presmerovani(self, aktualni, slova):
        t = self.t
        m = re.compile(r"(\d*|&)(<<<|<<-|<<|>>|>\||>&|<&|&>>|&>|>|<)").match(t, self.i)
        if not m or (m.group(1) == "&" and m.group(2) not in (">", ">>")):
            return False
        if self.ps and m.group(2) == "<":  # PowerShell < nemá; text nech slovem
            return False
        op = m.group(2)
        self.i = m.end()
        while self.i < len(t) and t[self.i] in " \t":
            self.i += 1
        if op in (">&", "<&") and re.match(r"\d+|-", t[self.i:]):
            self.i += re.match(r"\d+|-", t[self.i:]).end()
            return True
        if op in ("<<", "<<-"):
            zacatek = self.i
            cil = self.slovo(None)
            uvozena = any(z in t[zacatek:self.i] for z in "'\"\\")
            self.heredocy.append((cil[0], op == "<<-", aktualni, uvozena))
            return True
        if self.i >= len(t) or t[self.i] in "\n;&|()":
            return True
        cil = self.slovo(None)
        if op == "<<<":
            aktualni.telo = cil[0]
        elif op in (">", ">>", ">|", "&>", "&>>", ">&"):
            aktualni.vystupy.append(cil)
        return True

    def tela(self):
        """Na začátku řádku po příkazech s heredocem: přečte jejich těla."""
        t = self.t
        for ukonceni, tab, prikaz, uvozena in self.heredocy:
            radky = []
            while self.i < len(t):
                konec = t.find("\n", self.i)
                radek = t[self.i:] if konec < 0 else t[self.i:konec]
                self.i = len(t) if konec < 0 else konec + 1
                if (radek.lstrip("\t") if tab else radek) == ukonceni:
                    break
                radky.append(radek)
            telo = "\n".join(radky)
            prikaz.telo = telo
            if not uvozena:
                for m in re.finditer(r"\$\(", telo):  # $( ) v neuvozeném heredocu shell spustí
                    pod = _Rozbor(telo[m.end():], self.ps, self.vysledek, self.hloubka + 1)
                    pod.prikazy(")")
        self.heredocy = []

    def slovo(self, konec):
        """Jedno slovo od self.i: (text bez uvozovek, obsahuje proměnnou)."""
        t, ps = self.t, self.ps
        casti, prom = [], False
        while self.i < len(t):
            c = t[self.i]
            if c in " \t\n;|&" or (c in "()" and not (casti and ps and c == "(")) or (konec and c == konec):
                if c == "(" and not casti:
                    break
                break
            if c in "<>" and not ps:
                break
            if c in "{}" and ps and not casti:  # repos/{owner}/{repo} je jedno slovo
                break
            if ps and t.startswith(("@'\n", "@\"\n"), self.i):
                uvozovka = t[self.i + 1]
                konec_hs = t.find("\n" + uvozovka + "@", self.i + 3)
                konec_hs = len(t) if konec_hs < 0 else konec_hs
                obsah = t[self.i + 3:konec_hs]
                prom |= uvozovka == '"' and "$" in obsah
                casti.append(obsah)
                self.i = konec_hs + 3
            elif c == "'":
                if ps:
                    m = re.compile(r"'((?:[^']|'')*)'?").match(t, self.i)
                    casti.append(m.group(1).replace("''", "'"))
                else:
                    konec_u = t.find("'", self.i + 1)
                    konec_u = len(t) if konec_u < 0 else konec_u
                    casti.append(t[self.i + 1:konec_u])
                    m = None
                self.i = m.end() if m else konec_u + 1
            elif c == "$" and t.startswith("$'", self.i) and not ps:
                m = re.compile(r"\$'((?:\\.|[^'\\])*)'?").match(t, self.i)
                casti.append(re.sub(r"\\(.)", r"\1", m.group(1)))
                self.i = m.end()
            elif c == '"':
                self.i += 1
                obsah, p = self.dvojite()
                casti.append(obsah)
                prom |= p
            elif c == "$":
                text, p = self.dolar()
                casti.append(text)
                prom |= p
            elif c == "`" and not ps:
                text = self.zpetne()
                casti.append(text)
                prom = True
            elif c == "`" and ps:
                casti.append(t[self.i + 1:self.i + 2])
                self.i += 2
            elif c == "\\" and not ps:
                dalsi = t[self.i + 1:self.i + 2]
                # Windows cesta (C:\Users) zůstane; shell by \U četl jako U, proto obě podoby programu hlídá nazev_programu.
                casti.append(dalsi if dalsi in " \t\"'$`\\;&|<>(){}*?[]#~" else "\\" + dalsi)
                self.i += 2
            elif c == "%" and re.compile(r"%\w+%").match(t, self.i):
                m = re.compile(r"%\w+%").match(t, self.i)
                casti.append(m.group(0))
                prom = True
                self.i = m.end()
            else:
                m = re.compile(r"[^\s;|&()<>'\"$`\\%{}]+").match(t, self.i)
                if not m:
                    casti.append(c)
                    self.i += 1
                else:
                    casti.append(m.group(0))
                    self.i = m.end()
        return "".join(casti), prom

    def dvojite(self):
        t, ps = self.t, self.ps
        casti, prom = [], False
        while self.i < len(t):
            c = t[self.i]
            if c == '"':
                if ps and t.startswith('""', self.i):
                    casti.append('"')
                    self.i += 2
                    continue
                self.i += 1
                break
            if c == "\\" and not ps:
                dalsi = t[self.i + 1:self.i + 2]
                casti.append(dalsi if dalsi in '"\\$`\n' else "\\" + dalsi)
                self.i += 2
            elif c == "`" and ps:
                casti.append(t[self.i + 1:self.i + 2])
                self.i += 2
            elif c == "`":
                casti.append(self.zpetne())
                prom = True
            elif c == "$":
                text, p = self.dolar()
                casti.append(text)
                prom |= p
            else:
                casti.append(c)
                self.i += 1
        return "".join(casti), prom

    def dolar(self):
        """$X, ${X}, $env:X, $( ) nebo $(( )); vrací (text, proměnná)."""
        t = self.t
        if t.startswith("$((", self.i):
            konec = t.find("))", self.i)
            konec = len(t) if konec < 0 else konec + 2
            text = t[self.i:konec]
            self.i = konec
            return text, True
        if t.startswith("$(", self.i):
            zacatek = self.i
            self.i += 2
            pod = _Rozbor(t, self.ps, self.vysledek, self.hloubka + 1)
            pod.i = self.i
            if self.hloubka < 4:
                pod.prikazy(")")
                self.i = pod.i
            else:
                self.i = len(t)
            return t[zacatek:self.i], True
        m = re.compile(r"\$(\{[^}]*\}?|env:\w+|\w+|[?#@*!$-])").match(t, self.i)
        if m:
            self.i = m.end()
            return m.group(0), True
        self.i += 1
        return "$", False

    def zpetne(self):
        t = self.t
        konec = t.find("`", self.i + 1)
        if konec < 0:
            self.i += 1
            return "`"
        obsah = t[self.i + 1:konec]
        self.vnoreny(obsah)
        self.i = konec + 1
        return t[self.i - len(obsah) - 2:self.i]

    # --- obálky a vnořené shelly ---
    def zarad(self, p):
        slova, z_roury = p.slova, p.z_roury
        i = 0
        while i < len(slova):
            s, prom = slova[i]
            jmeno = nazev_programu(s) if not prom else ""
            if re.fullmatch(r"[A-Za-z_]\w*\+?=.*", s, re.S) and not (i == 0 and self.ps):
                nazev, _, hodnota = s.partition("=")
                p.prirazeni.append((nazev.rstrip("+"), hodnota))
                i += 1  # PROMENNA=hodnota
            elif (self.ps or s.lower().startswith("$env:")) and prom and s.startswith("$") and (
                    s.endswith("=") or i + 1 < len(slova) and slova[i + 1][0] == "="):
                hodnota = slova[i + 1][0] if s.endswith("=") and i + 1 < len(slova) else slova[i + 2][0] \
                    if i + 2 < len(slova) else ""
                p.prirazeni.append((re.sub(r"^\$(env:)?", "", s.rstrip("=").strip()), hodnota))
                i += 1 if s.endswith("=") else 2  # $x = …
            elif jmeno in KLICOVA or s in ("{", "}"):
                i += 1
            elif jmeno == "sudo" or jmeno == "doas":
                i += 1
                while i < len(slova) and slova[i][0].startswith("-"):
                    i += 2 if len(slova[i][0]) == 2 and slova[i][0][1] in SUDO_HODNOTA else 1
            elif jmeno == "env":
                i += 1
                while i < len(slova) and (slova[i][0].startswith("-") or "=" in slova[i][0]):
                    if not slova[i][0].startswith("-"):
                        p.prirazeni.append(tuple(slova[i][0].split("=", 1)))
                    i += 2 if slova[i][0] in ("-u", "-C", "--unset", "--chdir", "-S") else 1
            elif jmeno in ("nohup", "exec", "command", "setsid", "stdbuf", "nice", "ionice", "call", "start-process",
                           "busybox") \
                    and not (jmeno == "command" and i + 1 < len(slova) and slova[i + 1][0] in ("-v", "-V")):
                i += 1
                while i < len(slova) and slova[i][0].startswith("-"):
                    i += 2 if slova[i][0] in ("-n", "-c") else 1
            elif jmeno == "timeout":
                i += 1
                while i < len(slova) and slova[i][0].startswith("-"):
                    i += 2 if slova[i][0] in ("-s", "-k", "--signal", "--kill-after") else 1
                i += 1  # doba
            elif jmeno == "xargs":
                i += 1
                z_roury = True
                while i < len(slova) and slova[i][0].startswith("-"):
                    # Jen přepínače s povinnou samostatnou hodnotou (-i, --replace, --eof a --max-lines mají hodnotu
                    # jen připojenou; review #312, kolo 3); -J a -R jsou z BSD/macOS.
                    i += 2 if re.fullmatch(r"-[0prtx]*[IdLnPsEaJR]|--(arg-file|delimiter|max-args|max-procs|max-chars"
                                           r"|process-slot-var)", slova[i][0]) else 1
            elif jmeno in ("npx", "bunx", "pnpx"):
                i += 1
                while i < len(slova) and slova[i][0].startswith("-"):
                    i += 2 if slova[i][0] in ("-p", "--package") else 1
            elif jmeno in ("pnpm", "yarn", "bun", "npm") and i + 1 < len(slova) and slova[i + 1][0] in ("dlx", "exec", "x"):
                i += 2
                if i < len(slova) and slova[i][0] == "--":
                    i += 1
            elif jmeno == "yarn" and i + 1 < len(slova) and slova[i + 1][0] in ("vercel", "railway", "gh", "supabase"):
                i += 1
            elif jmeno in OBALKY_RUN and i + 1 < len(slova) and slova[i + 1][0] == "run" and jmeno != "railway":
                j = i + 2
                while j < len(slova) and slova[j][0].startswith("-") and slova[j][0] != "--":
                    j += 1
                if j < len(slova) and slova[j][0] == "--":
                    j += 1
                i = j
            elif jmeno == "railway" and i + 1 < len(slova) and slova[i + 1][0] == "run":
                # railway run X: railway posoudí tabulka railway, X běží s produkčními proměnnými
                j = i + 2
                while j < len(slova) and slova[j][0].startswith("-") and slova[j][0] != "--":
                    j += 2 if slova[j][0] in ("-s", "-e", "--service", "--environment") else 1
                if j < len(slova) and slova[j][0] == "--":
                    j += 1
                if j < len(slova):
                    vnitrni = Prikaz()
                    vnitrni.slova, vnitrni.telo = slova[j:], p.telo
                    self.zarad(vnitrni)
                break
            elif jmeno in ("dotenv", "dotenv-cli") or jmeno in ("kubectl", "oc") and i + 1 < len(slova) and slova[i + 1][0] == "exec":
                konec = next((j for j in range(i + 1, len(slova)) if slova[j][0] == "--"), None)
                if konec is None:
                    break
                i = konec + 1
            elif jmeno == "cmd" and any(s2.lower() in ("/c", "/k") for s2, _ in slova[i + 1:i + 6]):
                j = next(j for j in range(i + 1, len(slova)) if slova[j][0].lower() in ("/c", "/k"))
                self.vnoreny(" ".join(s2 for s2, _ in slova[j + 1:]), ps=False)
                return
            elif jmeno in SHELLY or jmeno in POWERSHELLY or jmeno in ("eval", "iex", "invoke-expression"):
                if self.vnoreny_shell(jmeno, slova[i:], p, z_roury):
                    return
                break
            else:
                break
        p.slova, p.z_roury = slova[i:], z_roury
        if p.slova or p.telo is not None or p.vystupy:
            self.vysledek.append(p)

    def vnoreny_shell(self, jmeno, slova, p, z_roury):
        """sh -c TEXT, bash <<EOF, pwsh -Command, eval TEXT: rozebere obsah. True = příkaz je tím vyřízen."""
        ps = jmeno in POWERSHELLY or jmeno in ("iex", "invoke-expression")
        if jmeno in ("eval", "iex", "invoke-expression"):
            argumenty = slova[1:]
            if not argumenty and z_roury or any(prom for _, prom in argumenty):
                skryty = Prikaz()
                skryty.slova, skryty.skryty = slova, True
                self.vysledek.append(skryty)
                return True
            self.vnoreny(" ".join(s for s, _ in argumenty), ps=ps if jmeno != "eval" else self.ps)
            return True
        j = 1
        while j < len(slova):
            s = slova[j][0]
            mala = s.lower()
            if ps and mala in ("-encodedcommand", "-enc", "-ec", "-e"):
                skryty = Prikaz()
                skryty.slova, skryty.skryty = slova, True
                self.vysledek.append(skryty)
                return True
            if ps and mala in ("-command", "-c") or not ps and re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", s):
                if j + 1 < len(slova):
                    self.vnoreny(" ".join(x for x, _ in slova[j + 1:]) if ps else slova[j + 1][0], ps=ps)
                    if slova[j + 1][1]:
                        skryty = Prikaz()
                        skryty.slova, skryty.skryty = slova, True
                        self.vysledek.append(skryty)
                return True
            if ps and mala in ("-file", "-f") or not s.startswith("-") and not (ps and s.startswith("/")):
                return False  # skript ze souboru: program je shell, obsah pojistka nevidí
            if s in ("-o", "+o", "--rcfile", "--init-file") or ps and mala in ("-executionpolicy", "-ep", "-workingdirectory", "-wd"):
                j += 1
            j += 1
        if p.telo is not None:
            self.vnoreny(p.telo, ps=ps)  # bash <<'EOF'
            return True
        if z_roury and self.vysledek:
            predchozi = self.vysledek[-1]  # cat <<EOF | bash, echo "…" | sh
            if predchozi.telo is not None:
                self.vnoreny(predchozi.telo, ps=ps)
            elif predchozi.program in ("echo", "printf", "cat", "write-output") and predchozi.argumenty:
                self.vnoreny(" ".join(s for s, _ in predchozi.argumenty), ps=ps)
            return False
        return False
