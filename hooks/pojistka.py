"""PreToolUse pojistka: zastaví nevratné a produkční akce v jakémkoli režimu oprávnění.

Akci pustí jen tehdy, když existuje čerstvé potvrzení ~/.agents/potvrzeno.txt
(max. 15 minut staré). Agent ho smí vytvořit jedině poté, co uživatel akci
výslovně schválil v chatu; v Claude Code pojistka v zápisu vlákna ověří, že odpověď uživatele opravdu přišla
(potvrzeni_bez_odpovedi, Brixyy/agent-kit#361). Dva druhy:
- jednorázové (bez řádků „krok:“): pustí jednu akci a smaže se;
- dávka (řádky „krok: <text>“): 15 minut pustí každou akci, jejíž příkaz nebo volání
  nástroje obsahuje text některého kroku jako celá slova; jiná riziková akce se zastaví. Krok musí být
  konkrétní: víc slov, nebo jedno slovo s cestou či názvem nástroje (ne jen „git“, audit Brixyy/agent-kit#275).
Potvrzení chce i vypnutí vlastních kontrol: úprava pojistky a hooků, hooky v nastavení
agenta, vypnutí nebo smazání GitHub workflow (Brixyy/asistent#105).
Stejně pro nástroj Edit/Write i pro zápis z terminálu (přesměrování, sed -i, cp, Set-Content, python -c,
heredoc pro python/node/perl, Brixyy/agent-kit#162). Obsah hotového skriptu (python skript.py) pojistka nevidí.
Potvrzení chce i správa Cloudroomu přes room-cli: Loops (create, delete; update projde), instrukce agentů,
nastavení cloudu a pluginů a archivace cizího vlákna. Bez potvrzení projde archivace --self a vlastních dětí
(když je nejde rozlišit, i ostatní: je vratná), smazání proběhlého jednorázového Loopu (poslední běh uspěl,
nebo místní mrtvý budík: přeskočený kvůli archivovanému cílovému vláknu aspoň před hodinou, #199)
a `room-cli secret request`.
Se zákazem a návodem (navod_prikazu, navod_souboru): sledování CI bez intervalu aspoň 15 s a smyčky s gh, pod-vlákno
na Opusu mimo scripts/bez_1m.py a zápis tajemství do VITE_*/NEXT_PUBLIC_*.
Sloučení PR (gh pr merge, gh api …/merge, MCP merge_pull_request) pustí jen se zeleným CI, jedním štítkem rizika,
dokladem review, bez „riziko: vysoké“ a „nesloučit“ a se zelenou cílovou větví (riziko_slouceni).
Otevírání a vypisování souborů .env se blokuje vždy, bez možnosti potvrzení.
Načíst je do procesu (source, --env-file) se smí; tajemství od uživatele přes `room-cli secret request`, záložně skriptem scripts/env_nastav.py.
U produkce platí „čtení projde, ostatní chce souhlas“ (uživatel 1. 12. 2026, Brixyy/agent-kit#123, #124, #125):
konektory a příkazy railway/vercel pustí jen čtení, databáze jen SELECT (i v transakci READ ONLY)
a push bez cílové větve se posuzuje podle aktuální větve.
Příkazy git, gh, vercel, railway, curl a mazání rozebírá jeden rozbor shellu (spolecne.prikazy) a tabulka podpříkazů:
čtení a běžná vratná práce projdou, neznámý podpříkaz chce souhlas (audit Brixyy/agent-kit#275, krok 4).

Výstup: Claude Code dostane JSON s permissionDecision. S argumentem --exit-code
(Codex a další agenti) se zákaz hlásí kódem 2 a důvodem na stderr.
"""
import bisect
import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse

# Společný modul háčků (hooks/spolecne.py; install.py ho kopíruje vedle pojistky do ~/.agents/hooks).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from spolecne import SHELLY, cervene_behy, nazev_programu, prikazy, program_room_cli, spust, zabij_strom  # noqa: E402
    CHYBA_MODULU = None
except BaseException as _chyba:  # noqa: BLE001 – chybějící, poškozený i ukončující modul: main akci zakáže, nespadne
    CHYBA_MODULU = f"{type(_chyba).__name__}: {_chyba}"

POTVRZENI = os.path.join(os.path.expanduser("~"), ".agents", "potvrzeno.txt")
EXIT_KOD = "--exit-code" in sys.argv
PLATNOST_S = 15 * 60
# Úmyslně sestavený příkaz (i krátký: „sudo -u -u …“) může rozbor protáhnout přes limit hooku (10 s);
# po vypršení by Claude Code příkaz pustil bez kontroly. Každý příkaz se proto rozebírá v podprocesu
# s časovým limitem a nestihnutý rozbor znamená zákaz (uživatel 30. 11. 2026, Brixyy/agent-kit#117).
CAS_ROZBORU_S = 6
CAS_PUSHU_S = 2  # ověření aktuální větve gitem po rozboru, celkem (6 + 2 s < 10 s)

# Projektové výjimky (audit Brixyy/agent-kit#275, krok 17): soubor .agents/pojistka.json v kořeni repozitáře projektu
# (hledá se od složky příkazu ze vstupu háčku, u Edit/Write od složky souboru, nahoru po kořen repa; mimo repo jen
# v ní; krok 4). Veřejná pojistka nezná servery
# ani moduly projektů. Soubor je sám vlastní kontrolou (úprava chce potvrzení) a povolí jen omezené tvary:
# - "ssh_cteni": [{"host": "vps", "prikaz": "sudo -u x /cesta/skript.sh", "rezimy": ["sql"], "cesta_api": true}]
#   čtecí skript na serveru: se vstupem ze souboru (ssh host 'skript rezim' < dotaz.rezim) nebo s cestou API;
# - "nejsou_kontroly": ["src/modul/pojistka.py"] stejnojmenný soubor projektu, který vlastní kontrolou není.
# Neplatný soubor nebo položka se nepoužije (pojistka je pak přísnější).
NASTAVENI_PROJEKTU = os.path.join(".agents", "pojistka.json")


def nastaveni_projektu(slozka):
    """Nastavení z .agents/pojistka.json: od složky nahoru po kořen repozitáře; mimo repozitář jen v ní."""
    slozka = os.path.abspath(slozka)
    v_repu = _v_repu(slozka)
    while True:
        try:
            with open(os.path.join(slozka, NASTAVENI_PROJEKTU), encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            pass
        nadrazena = os.path.dirname(slozka)
        if not v_repu or os.path.exists(os.path.join(slozka, ".git")) or nadrazena == slozka:
            return {}
        slozka = nadrazena


def _v_repu(slozka):
    """Složka leží v repozitáři (ona nebo některá nadřazená má .git)."""
    while True:
        if os.path.exists(os.path.join(slozka, ".git")):
            return True
        nadrazena = os.path.dirname(slozka)
        if nadrazena == slozka:
            return False
        slozka = nadrazena


try:
    PROJEKT = nastaveni_projektu(os.getcwd())
except OSError:
    PROJEKT = {}


def _nejsou_kontroly(nastaveni):
    """Rodičovské složky stejnojmenných souborů projektu (src/modul/pojistka.py → modul); ne hooks ani skrytá složka."""
    polozky = nastaveni.get("nejsou_kontroly")
    slozky = set()
    for cesta in polozky if isinstance(polozky, list) else []:
        m = isinstance(cesta, str) and re.fullmatch(r"([\w.-]+/)*([A-Za-z0-9_-]+)/pojistka\.py", cesta.replace("\\", "/"))
        if m and m.group(2).lower() != "hooks":
            slozky.add(m.group(2))
    return sorted(slozky)


NEJSOU_KONTROLY = _nejsou_kontroly(PROJEKT)
# Soubory, kterými agent vypíná vlastní kontroly: pojistka, hooky pluginu, nastavení s hooky, projektové výjimky
# (pojistka.json i bez cesty a celá složka .agents, ať nejde přepsat po cd .agents ani kopií složky; review #304).
# Spouštěč spust.sh se hlídá v hooks/ nebo bez cesty (jiné projekty můžou mít vlastní scripts/spust.sh).
def vlastni_kontroly(nejsou):
    """Vzor souborů vlastních kontrol; `nejsou` jsou složky stejnojmenných souborů projektu (_nejsou_kontroly)."""
    return VZOR_KONTROL.replace("{NEJSOU}", "".join(r"(?<!" + re.escape(n) + r"[\\/])" for n in nejsou))


VZOR_KONTROL = (
    r"(?<![\w-])({NEJSOU}pojistka\.py"
    r"|pojist~\d+\.py|pojistka\.json(?![\w.])|\.agents(?=[\\/]?[\"']?(\s|$))"
    r"|hooks[\\/]spust\.sh|(?<![\w-][\\/])spust\.sh|hooks[\\/]hooks\.json|\.codex[\\/]hooks\.json"
    # Společný modul, který pojistka při startu načítá (krok 21, review #306): v hooks/ nebo bez cesty.
    r"|hooks[\\/]spolecne\.py|(?<![\w-][\\/])spolecne\.py)"
)
VLASTNI_KONTROLY = vlastni_kontroly(NEJSOU_KONTROLY)
NASTAVENI = re.compile(r"/\.claude/settings(\.local)?\.json$", re.I)
# Nastavení Cloudroomu: profil účtu (…/.gui-cloudroom/…/profiles/<id>/settings.json) a složka CLAUDE_CONFIG_DIR.
NASTAVENI_CLOUDROOM = re.compile(r"/\.gui-cloudroom/(.*/)?settings(\.local)?\.json$", re.I)


def je_nastaveni_agenta(cesta):
    """Nastavení Claude Code s hooky: ~/.claude, projektové .claude, profil Cloudroomu, CLAUDE_CONFIG_DIR."""
    cesta = cesta.replace("\\", "/")
    if NASTAVENI.search(cesta) or NASTAVENI_CLOUDROOM.search(cesta):
        return True
    slozka = os.environ.get("CLAUDE_CONFIG_DIR")
    if slozka:
        zaklad = os.path.normcase(os.path.normpath(slozka))
        return os.path.normcase(os.path.normpath(os.path.dirname(cesta))) == zaklad and bool(
            re.fullmatch(r"settings(\.local)?\.json", os.path.basename(cesta), re.I))
    return False


# Příkazy, které soubor mažou, přesouvají, přepisují nebo vrací do jiné verze.
MENI_SOUBOR = (
    r"(?<![\w-])(rm|rmdir|rd|del|erase|Remove-Item|mv|move|Move-Item|ren|rni|Rename-Item|tee|truncate|patch"
    # Úprava na místě: sed -i, sed -ni, sed -E -i.bak, sed --in-place, perl -pi, ruby -i (Brixyy/agent-kit#162).
    r"|sed\s+(-\S+\s+)*(-[a-zA-Z]*i[\w.]*|--in-place\S*)|(perl|ruby)\s+(-\S+\s+)*-[a-zA-Z]*i[\w.]*"
    r"|git\s+(rm|mv|checkout|restore))\b"
)
# Zápis obsahu v PowerShellu (i zkratky); hlídá se jen u vlastních kontrol, nové workflow v PR projdou.
ZAPISUJE = r"(?<![\w-])(Set-Content|Add-Content|Clear-Content|Out-File|New-Item|sc|ac|clc|ni)\b"
# Kopírování a odkazy: soubor přepíše jen cíl (každý argument kromě zdroje), čtení zdroje je v pořádku.
# „install“ jen jako samostatný příkaz, ne „npm install“.
KOPIRUJE = r"((?<![\w-])(cp|copy|cpi|Copy-Item|rsync|ln)\b|(^|(?<=[;&|(\n]))\s*install\b)"
# Složka hooks agent-kitu: bez cesty, ./hooks, agent-kit/hooks nebo nainstalovaná verze …/2.15.4/hooks.
# Ne .git/hooks ani src/hooks jiných projektů.
HOOKS_AK = (
    r"(^|(?<=[\s='\"])|(?<=\./)|(?<=\.\\)|(?<=agent-kit[\\/])|(?<=\.\d[\\/])|(?<=\.\d\d[\\/])"
    r"|(?<=CLAUDE_PLUGIN_ROOT[\\/])|(?<=CLAUDE_PLUGIN_ROOT}[\\/]))hooks"
)
CIL_KONTROLY = r"(" + VLASTNI_KONTROLY + r"|" + HOOKS_AK + r"([\\/]|\s|$))"
# Zástupné znaky, které zasáhnou pojistku nebo hooky (rm hooks/*, rm pojist*.py).
GLOB_KONTROLY = r"(" + HOOKS_AK + r"[\\/]\S*[*?\[]|(?<![\w-])((pojist|spust)\S*|spolec(n(e(\.(py?)?)?)?)?)[*?\[])"
# Instalace pluginu: smazáním cache zmizí pojistka i hooky (lokálně i v cloudu).
INSTALACE = (
    r"(\.claude([\\/](plugins([\\/](cache|marketplaces))?))?[\\/]?(\*|\s|$)|\.claude[\\/]plugins[\\/]\S*agent-kit"
    r"|\.agents([\\/]agent-kit)?[\\/]?(\*|\s|$)|(?<![\w./\\-])agent-kit[\\/]?(\*|\s|$))"
)
# Globální přepínače gitu před podpříkazem (git -C . push, git -c a=b push, git --no-pager push,
# Brixyy/agent-kit#95). Přepínače s hodnotou v dalším slově jsou vyjmenované, ostatní jsou bez hodnoty
# nebo s ní za „=“.
HODNOTA = r"""('[^']*'|"[^"]*"|\S+)"""
GIT_PREPINACE = re.compile(
    r"\bgit(\.exe)?((\s+(-C|-c|--git-dir|--work-tree|--namespace|--super-prefix|--config-env|--attr-source)"
    r"(\s+|=)" + HODNOTA + r"|\s+--?[\w-]+(=" + HODNOTA + r")?))*(?=\s)",
    re.I,
)


def bez_prepinacu_gitu(prikaz):
    """git <globální přepínače> <podpříkaz> → git <podpříkaz>, aby vzory push viděly podpříkaz hned za gitem.
    Pokračování řádku (\\ + nový řádek) se spojí. Upravený text se kontroluje navíc k původnímu, protože
    slovo „git“ jako argument jiného příkazu (find … -name git -delete) by jinak smazalo přepínače za ním."""
    return GIT_PREPINACE.sub("git", re.sub(r"\\\r?\n", " ", prikaz))


# Vzdálené servery (audit Brixyy/agent-kit#96). Pojistka chytá běžné chyby agenta, ne záměrné
# obcházení: rozbor shellu regulárními výrazy nikdy není úplný. Skutečnou ochranu dávají práva
# na serveru (agent má klíč, který smí jen číst). Pojistka nezná jména serverů (soubor je veřejný),
# proto hlídá každý server kromě GitHubu: ssh, scp, rsync a podobné na pozici příkazu chtějí
# potvrzení, pokud volání přesně neodpovídá bezpečnému tvaru (čtení logů a stavu, tunel, stažení
# ze serveru, místní kopie). Slovo ssh jako argument (grep ssh, ssh://) se nehlídá.
SSH_NAZVY = r"(?P<nazev>ssh|scp|rsync|sftp|ssh-copy-id|autossh|plink|mosh)(\.exe)?"
PSQL_NAZEV = r"psql(\.exe)?"


def _volani(nazev):
    """Volání programu na místě příkazu (i za sudo, env, PROMENNA=…, s cestou nebo v uvozovkách)."""
    return re.compile(
        r"(^|(?<=[;&|(\n`{\"']))[ \t]*"
        r"((nohup|time|command|exec|if|then|do|else|xargs|nice|!)[ \t]+|timeout[ \t]+\S+[ \t]+|env[ \t]+"
        r"|sudo([ \t]+-[a-zA-Z]*[ugCDhpr][ \t]+\S+|[ \t]+-[a-zA-Z-]+)*[ \t]+"
        # Obálky, které spustí příkaz s produkčním prostředím nebo v kontejneru.
        r"|(railway|doppler|infisical|op)[ \t]+run([ \t]+-\S+([ \t]+[^\s-]\S*)?)*([ \t]+--)?[ \t]+"
        r"|((npx|pnpm|yarn)[ \t]+)?(dotenv|dotenv-cli)\b[^\n;&|]*?[ \t]--[ \t]+"
        r"|(kubectl|oc)[ \t]+exec\b[^\n;&|]*?[ \t]--[ \t]+"
        r"|\w+=\S*[ \t]+|&[ \t]*|\$\w+[ \t]*=[ \t]*)*"
        # Cesta nejvýš 300 znaků: neomezené \S* četlo od každé uvozovky až na konec slova (Brixyy/agent-kit#117).
        # Delší cesta k programu se nepozná; v praxi nehrozí a pojistka nechrání proti záměrnému obcházení.
        r"(?P<q>[\"']?)(\S{0,300}[\\/])?" + nazev + r"(?P=q)(?=[ \t]|$)",
        re.I | re.M,
    )


SSH_VOLANI = _volani(SSH_NAZVY)
PSQL_VOLANI = _volani(PSQL_NAZEV)
SSH_ZA = r"(?=[ \t]*($|\n|&|\|\|?|;|[12]?>))"
SLOVO = r"[\w./\\~:@=,+%*-]+"
SSH_BEZPECNE = re.compile(
    r"ssh(\.exe)?(?P<prep>([ \t]+-[NTqvCtnf46]+|[ \t]+-[NTqvCtnf46]*[pilFJLRDE][ \t]*" + SLOVO +
    r"|[ \t]+-o[ \t]*(BatchMode|ConnectTimeout|StrictHostKeyChecking|ServerAliveInterval|ServerAliveCountMax"
    r"|LogLevel|ConnectionAttempts)=[\w-]+))*"
    r"[ \t]+(?P<host>[\w.@-]+)"
    r"([ \t]+(?P<cmd>'[^'\n]*'|\"[^\"\n]*\"|[^'\"\n;&|<>]+?))?" + SSH_ZA,
    re.I,
)
SSH_VERZE = re.compile(r"ssh(\.exe)?[ \t]+-V" + SSH_ZA, re.I)
# Čtecí skripty projektu na serveru (.agents/pojistka.json, "ssh_cteni"; poprvé Elyon, Brixyy/elyon#1986, #1926,
# Brixyy/agent-kit#212). Skript na serveru musí jen číst; pojistka hlídá jen přesný tvar volání:
# - vstup ze souboru: ssh host 'skript rezim' < dotaz.rezim; soubor jen s příponou režimu, bez síťové cesty
#   a tajných složek (.env, .ssh, .agents), žádná předpona, roura, přepínač, proměnná ani další znak shellu;
# - cesta API: ssh host 'skript /cesta'; cesta bez tečky, % a // (skrytá místa), ? jen v dvojitých uvozovkách.
#   Bez &: PowerShell 5.1 vnitřní uvozovky zahodí a vzdálený bash by za & spustil další příkaz (review #213).
SSH_CTECI_SKRIPT = re.compile(r"(sudo -u [\w-]+ )?/[\w./-]+\.sh")
SSH_CTECI_SOUBOR = (r"(?![\w./:-]*//)(?i:(?![\w./:-]*(\.env|\.ssh|\.agents)))[\w./:-]+\.(?P=rezim)[ \t]*\Z")
SSH_CTECI_CESTA = r" (?!\S*//)(/[A-Za-z0-9/_=,:+-]*|\"/[A-Za-z0-9/_?=,:+-]*\")'" + SSH_ZA


def ssh_cteci_vzory(nastaveni):
    vzory = []
    polozky = nastaveni.get("ssh_cteni")
    for v in polozky if isinstance(polozky, list) else []:
        if not isinstance(v, dict):
            continue
        host, skript = str(v.get("host", "")), str(v.get("prikaz", ""))
        if not re.fullmatch(r"[\w.-]+", host) or ".." in skript or not SSH_CTECI_SKRIPT.fullmatch(skript):
            continue
        zaklad = "ssh " + re.escape(host) + " '" + re.escape(skript)
        rezimy = v.get("rezimy")
        rezimy = [r for r in rezimy if isinstance(r, str) and re.fullmatch(r"\w+", r)] if isinstance(rezimy, list) else []
        if rezimy:
            vzory.append(re.compile(zaklad + r" (?P<rezim>" + "|".join(rezimy) + r")'[ \t]*<[ \t]*" + SSH_CTECI_SOUBOR))
        if v.get("cesta_api") is True:
            vzory.append(re.compile(zaklad + SSH_CTECI_CESTA))
    return vzory


SSH_CTECI = ssh_cteci_vzory(PROJEKT)
# Čtecí skript smí stát jen na začátku příkazu: na začátku textu, za novým řádkem, ; nebo &&
# (ne za \, uvozovkou, rourou ani předponou jako xargs, sudo, X=1).
SSH_CTECI_PRED = re.compile(r"(\A|(?<!\\)(\n|;|&&))[ \t]*\Z")
STAZENI = re.compile(
    r"(scp|rsync)(\.exe)?([ \t]+-(?![a-zA-Z]*[eoFSJ])[a-zA-Z]+|[ \t]+-P[ \t]+\d+"
    r"|[ \t]+--(archive|verbose|compress|progress|partial|human-readable|dry-run|stats|checksum|times|recursive"
    r"|list-only|delete|ignore-existing|update|itemize-changes|size-only|(info|exclude|include)=" + SLOVO + r"))*"
    r"[ \t]+[\w.@-]+:" + SLOVO + r"[ \t]+(?![\w.@-]{2,}:)(" + SLOVO + r"|[A-Za-z]:[\\/]" + SLOVO + r")" + SSH_ZA,
    re.I,
)
ARG = r"([ \t]+(?!-)" + SLOVO + r"|[ \t]+-" + SLOVO + r"|[ \t]+(" + SLOVO + r")?('[^']*'|\"[^\"$`\\]*\"))*"
CTENI_VZDALENE = re.compile(
    r"[ \t]*(sudo([ \t]+-n)?[ \t]+)?("
    r"(tail|head|cat|ls|ll|df|du|free|uptime|wc|stat|whoami|uname|pwd|nproc|id|lsblk|findmnt|ps|pgrep|grep|egrep"
    r"|realpath|which|echo|cd|true|test)" + ARG +
    r"|hostname|rg(?![^|;&]*--pre)" + ARG +
    r"|journalctl(?![^|;&]*--(vacuum|rotate|flush|sync|relinquish|setup-keys))" + ARG +
    r"|systemctl([ \t]+--no-pager)?[ \t]+(status|is-active|is-enabled|is-failed|list-units|list-timers|show|cat)\b" + ARG +
    r"|docker[ \t]+(ps|logs|inspect|stats|images|version|info|top)\b" + ARG +
    r"|docker[ \t]+compose[ \t]+(ps|logs|ls|top|images|version)\b" + ARG +
    r"|git([ \t]+-C[ \t]+" + SLOVO + r")?([ \t]+--no-pager)?[ \t]+(status|log|show|rev-parse|describe)\b"
    r"(?![^|;&]*--output)" + ARG +
    r"|(ss|netstat)(?![^|;&]*(-\w*K|--kill))" + ARG +
    r")[ \t]*",
    re.I,
)


# Obsah, který shell spustí jako příkaz (sh -c '…', eval, iex).
# Shell s přepínači před -c (bash -lc, bash -e -c, sh -xc) také (agent-kit#116).
SPOUSTI_OBSAH = (r"(?:\b(?:sh|bash|zsh|pwsh|powershell|cmd)(?:\.exe)?(?:\s+-o\s+\w+|\s+--?[a-zA-Z-]+|\s+/[a-zA-Z])*?"
                 r"\s+(?:-Command|-[a-zA-Z]*c|/c)"  # i bash -o pipefail -c, --login, cmd /d /c (agent-kit#116)
                 r"|\beval|\biex|\bInvoke-Expression)"
                 r"\s+('([^']*)'|\"((?:\\.|[^\"\\])*)\")")  # i s \" uvnitř (agent-kit#116)


def obsah_spusteni(prikaz):
    """Texty, které shell spustí jako příkaz (sh -c, eval, iex); v dvojitých uvozovkách bez escapování."""
    return [m[1] or re.sub(r"\\([\"\\$`])", r"\1", m[2]) for m in re.findall(SPOUSTI_OBSAH, prikaz, re.I)]


def bez_rozdeleni_slov(prikaz):
    """Program zapsaný po kouskách, který shell spojí do jednoho slova: s\\sh, s''sh, 's'sh (agent-kit#116)."""
    for _ in range(4):  # pevný počet kol: rychlé i na dlouhém textu (agent-kit#116)
        prikaz = re.sub(r"(?<=\w)\\(?=\w)", "", prikaz)  # ne \dt v psql -c
        prikaz = re.sub(r"(?<=\w)(['\"])(\w*)\1|(['\"])(\w*)\3(?=\w)", lambda m: m.group(2) or m.group(4) or "", prikaz)
    return prikaz


def _maskuj(text):
    """Text v uvozovkách s mezerou nahradí mezerami stejné délky (pozice zůstanou). Apostrofy jen
    v rámci řádku, aby „don't“ v komentáři neschovalo další řádky. Cesta k ssh (C:\\Program Files\\…\\ssh.exe)
    zůstane vidět."""
    def nahrad(m):
        obsah = m.group(0)
        if re.search(r"[\\/](" + SSH_NAZVY + r"|" + PSQL_NAZEV + r"|git(\.exe)?|gh(\.exe)?|(vercel|railway|room-cli)(\.cmd|\.exe)?)[\"']$",
                     obsah, re.I):
            return re.sub(r"\s", "_", obsah)
        return obsah[0] + re.sub(r"[^\n]", " ", obsah[1:-1]) + obsah[-1] if re.search(r"\s", obsah) else obsah
    text = re.sub(r"@'[\s\S]*?\n'@|@\"[\s\S]*?\n\"@", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    return re.sub(r"(?<![^\s=(])'[^']*'|'[^'\n]*'|\"(\\.|[^\"\\])*\"", nahrad, text)


def _vzdaleny_jen_cte(cmd):
    if cmd[:1] in "'\"":
        cmd = cmd[1:-1]
    cmd = re.sub(r"[ \t]*(2>&1|[12]?>[ \t]*/dev/null(?=[ \t]|$))", " ", cmd)
    # Nahrazení a komentáře ($(), ``, ${}, #, \, přesměrování) se nepouští, ať je rozbor jistý.
    if re.search(r"[`$#\\<>(){}!\n]", cmd):
        return False
    # Rozdělit podle ; && || | mimo uvozovky.
    casti, cast = [], ""
    for t in re.findall(r"'[^']*'|\"[^\"]*\"|&&|\|\||[;|]|[^'\"&|;]+|.", cmd):
        if t in ("&&", "||", ";", "|"):
            casti.append(cast)
            cast = ""
        else:
            cast += t
    casti.append(cast)
    return all(CTENI_VZDALENE.fullmatch(c) for c in casti)


def ssh_riziko(prikaz, maskovat=True):
    """Vrátí popis rizika pro ssh/scp/rsync/… na server, nebo None."""
    ma_cr = "\r" in prikaz  # \r mění dělení na slova v bash: výjimka pro čtecí skript pak neplatí
    prikaz = prikaz.replace("\r", "")
    hledany = _maskuj(prikaz) if maskovat else prikaz
    # find -exec ssh … spustí ssh bez oddělovače příkazů, SSH_VOLANI ho nevidí (agent-kit#116).
    # Přepínače a obálky mezi xargs / parallel / find -exec a ssh (xargs -n1 sudo ssh …, agent-kit#116).
    obalky = (r"(\s+(-[nLPIdEsajS]\s+\S+|--(max-args|max-lines|max-procs|replace|delimiter|arg-file|eof|jobs)\s+\S+"
              r"|--[\w-]+(=\S+)?|-\S+|\d+|sudo|env|nohup|nice|stdbuf|time"  # (agent-kit#116)
              r"|command|exec|timeout\s+\S+|\w+=\S*))*?\s+[\"']?(\S*[\\/])?" + SSH_NAZVY + r"[\"']?(\s|$)")
    m = re.search(r"(^|\s)-(exec|execdir|ok|okdir)" + obalky, hledany, re.I)
    if m:
        return "příkaz na vzdáleném serveru (" + m.group("nazev").lower() + " z find -exec)"
    m = re.search(r"\b(xargs|parallel)(\.exe)?" + obalky, hledany, re.I)
    if m:
        return "příkaz na vzdáleném serveru (" + m.group("nazev").lower() + " přes " + m.group(1).lower() + ")"
    for m in SSH_VOLANI.finditer(hledany):
        nastroj, zacatek = m.group("nazev").lower(), m.start("nazev")
        if re.search(r"\b(xargs|parallel)\b", prikaz[m.start():zacatek], re.I):
            # xargs přidá obsah vstupu jako argumenty: vzdálený příkaz nejde posoudit (agent-kit#116).
            return "příkaz na vzdáleném serveru (" + nastroj + " přes xargs)"
        if nastroj in ("scp", "rsync"):
            # Kopie mezi místními složkami (bez host:) a stažení ze serveru projdou.
            volani = re.match(r"[^\n;&|]*", prikaz[zacatek:]).group(0)
            if not re.search(r"(?<![\w.@-])[\w.@-]{2,}:", volani) or STAZENI.match(prikaz, zacatek):
                continue
            return "nahrání souborů na server nebo změna na serveru (" + nastroj + ")"
        if nastroj != "ssh":
            return "příkaz na vzdáleném serveru (" + nastroj + ")"
        if SSH_VERZE.match(prikaz, zacatek):
            continue
        if (not ma_cr and any(v.match(prikaz, zacatek) for v in SSH_CTECI)
                and SSH_CTECI_PRED.search(prikaz[:zacatek])):
            continue
        b = SSH_BEZPECNE.match(prikaz, zacatek)
        if not b:
            return "příkaz na vzdáleném serveru (ssh)"
        if re.search(r"(^|@)github\.com$", b.group("host"), re.I):
            continue
        cmd = (b.group("cmd") or "").strip()
        if not cmd:
            if re.search(r"\s-\w*N", prikaz[zacatek:b.start("host")]):
                continue  # tunel bez příkazu
            return "interaktivní přihlášení na server (ssh)"
        if not _vzdaleny_jen_cte(cmd):
            return "příkaz, který mění vzdálený server (ssh)"
    return None


# psql: bez potvrzení projde čtení (-c se SELECT, SHOW, EXPLAIN, \d…), výpis databází a místní databáze.
# Soubor (-f), standardní vstup a neznámý obsah ($PROMENNA) se berou jako zápis (audit Brixyy/agent-kit#96).
PSQL_SLOVO = re.compile(r"\\\n|`\n|'[^']*'|\"(?:\\.|[^\"\\])*\"|(?:[^\s'\";&|<>\\`]|[\\`](?!\n))+|[<>]|[ \t]+|.", re.S)
PSQL_HODNOTA = set("cdfhLoUpPTvFR")
PSQL_DLOUHE = {"--command", "--file", "--host", "--dbname", "--port", "--username", "--variable", "--set",
               "--output", "--log-file", "--field-separator", "--record-separator", "--pset", "--table-attr"}
MISTNI_HOST = r"(localhost|127\.0\.0\.1|::1|\[::1\])"
SQL_CTENI = re.compile(r"\s*((select|show|explain|table|values|with)\b|\\(d[a-z]*\+?|l\+?|conninfo|x|timing)(\s+[\w.*\"']+)*\s*$)", re.I)
# Příkaz musí začínat čtením; hledají se jen zápisy, které se do čtení dají schovat (CTE, INTO, EXPLAIN, funkce).
SQL_ZAPIS = re.compile(
    r"\b(insert|update|delete|merge|create|execute|into|nextval|setval"
    r"|pg_terminate_backend|pg_cancel_backend|pg_reload_conf|set_config|lo_\w+|dblink\w*"
    r"|pg_(read|ls|stat_reset|switch|promote|logical|create|drop|replication|advisory|notify|sleep|file)\w*|notify)\b",
    re.I,
)
# Transakce jen pro čtení (BEGIN READ ONLY … COMMIT): databáze v ní zápis odmítne (audit Brixyy/agent-kit#125).
SQL_TRANSAKCE = re.compile(
    r"\s*((begin|start\s+transaction)(\s+(transaction|work))?(\s+isolation\s+level\s+(serializable|repeatable\s+read"
    r"|read\s+committed)\s*,?)?\s+read\s+only(\s*,?\s*(not\s+)?deferrable)?|set\s+transaction\s+read\s+only"
    r"|commit|rollback|end|abort)(\s+(transaction|work))?\s*$",
    re.I,
)
# Místní databáze jen na výchozím portu (5432, místní Supabase 54322): jiný port bývá ssh tunel na server.
MISTNI_PORTY = {"", "5432", "54322"}


# Funkce, které nic nezapisují: SELECT jen s nimi projde i mimo transakci READ ONLY. Jiná funkce
# (vlastní rpc, cron.schedule, net.http_post) zapisovat může; projde jen v BEGIN READ ONLY … COMMIT,
# kde zápis odmítne databáze (review PR Brixyy/agent-kit#131).
SQL_FUNKCE_CTENI = frozenset("""
count sum avg min max coalesce nullif greatest least now date_trunc date_part extract age to_char to_date
to_timestamp to_number lower upper length char_length trim ltrim rtrim substring substr left right split_part
replace regexp_replace regexp_match concat concat_ws round floor ceil abs mod md5 array_agg string_agg json_agg
jsonb_agg json_build_object jsonb_build_object json_object_agg jsonb_object_agg jsonb_array_length
jsonb_array_elements json_array_elements jsonb_each jsonb_typeof unnest row_number rank dense_rank lag lead
first_value last_value ntile percentile_cont percentile_disc bool_and bool_or every generate_series
pg_size_pretty pg_total_relation_size pg_relation_size pg_database_size pg_table_size pg_indexes_size
current_setting pg_typeof format to_jsonb to_json row_to_json array_length cardinality
as in exists any all some over filter from join where and or not on using values select with case when then
else lateral within group by partition order cast distinct is between like ilike similar interval date time
timestamp numeric decimal varchar char int integer bigint explain analyze verbose buffers costs version
current_database current_user current_schema jsonb_path_query jsonb_path_exists obj_description col_description
""".split())
SQL_TRIKY = re.compile(r"\$\w*\$|\b[eE]'|--|/\*")  # tělo funkce, escapované řetězce a komentáře schovají ; i zápis


def _sql_jen_cte(sql, transakce_plati=True):
    """SQL jen čte: SELECT/WITH/SHOW/EXPLAIN bez zápisu. Funkce mimo SQL_FUNKCE_CTENI jen v transakci
    READ ONLY (BEGIN … READ ONLY na začátku), za jejím koncem už nic. Konektor může dotaz sám obalit
    transakcí, ve které vnořený BEGIN READ ONLY neplatí: pak transakce_plati=False a funkce jen ze seznamu."""
    if SQL_TRIKY.search(sql):
        return False
    # Řetězce zmizí; identifikátor v uvozovkách ("cron"."schedule") zůstane slovem, aby šla poznat funkce.
    # Jeden průchod: apostrof v identifikátoru ("x'") ani uvozovka v řetězci nesmí spojit okolní text (review #131).
    sql = re.sub(r"'(?:[^']|'')*'|\"([^\"]*)\"",
                 lambda m: "''" if m.group(1) is None else re.sub(r"\W", "_", m.group(1)) or "x", sql)
    prikazy = [p for p in sql.split(";") if p.strip()]
    jen_cteni, konec, zacatek = False, False, False
    for i, p in enumerate(prikazy):
        if konec:
            return False  # za COMMIT/ROLLBACK už transakce jen pro čtení neplatí
        if i == 0 and re.fullmatch(r"\s*(begin|start\s+transaction)(\s+(transaction|work))?\s*", p, re.I):
            zacatek = True  # BEGIN; SET TRANSACTION READ ONLY
            continue
        if SQL_TRANSAKCE.fullmatch(p):
            if re.match(r"\s*(commit|rollback|end|abort)\b", p, re.I):
                konec = True
            elif re.match(r"\s*set\b", p, re.I):
                jen_cteni = jen_cteni or (zacatek and i == 1)
            else:
                jen_cteni = jen_cteni or i == 0
            continue
        if not (SQL_CTENI.match(p) and not SQL_ZAPIS.search(p) and "\\" not in p.strip()[1:]):
            return False
        funkce = [re.sub(r"^pg_catalog\.", "", f.lower()) for f in re.findall(r"([\w.]+)\s*\(", p)]
        if not (jen_cteni and transakce_plati) and any(f not in SQL_FUNKCE_CTENI for f in funkce):
            return False
    return bool(prikazy) and not (zacatek and not jen_cteni)


def _psql_slova(text):
    """Slova volání psql až po konec příkazu (; & | nový řádek). Vrátí (slova, čte ze vstupu)."""
    slova, slovo, vstup = [], None, False
    for t in PSQL_SLOVO.findall(text):
        if t in (";", "&", "|", "\n"):
            break
        if t == "<":
            vstup = True
        if t in ("\\\n", "`\n") or t.isspace() or t in "<>":
            if slovo is not None:
                slova.append(slovo)
            slovo = None
            continue
        slovo = (slovo or ("", False))
        promenna = t[:1] == '"' and re.search(r"[$`]", t) or t[:1] not in "'\"" and "$" in t
        slovo = (slovo[0] + (t[1:-1] if t[:1] in "'\"" else t), slovo[1] or bool(promenna))
    if slovo is not None:
        slova.append(slovo)
    return slova, vstup


def _hosty(text, promenna):
    """Servery z adresy postgres://…@server nebo z „host=…“; neznámá hodnota ($PROMENNA) je cizí server."""
    if promenna:
        return ["$"]
    if "://" not in text and "=" not in text:
        return []  # jméno databáze, ne adresa
    hosty = [a or b for a, b in re.findall(r"@\[?([^:/?\]@]+)|host(?:addr)?=([^\s&]+)", text)]
    porty = re.findall(r"@[^/?\s]*:(\d+)|port=(\d+)", text)
    return hosty + ["port:" + (a or b) for a, b in porty]


def psql_riziko(prikaz, maskovat=True):
    """Vrátí popis rizika pro zápis do databáze přes psql, nebo None."""
    prikaz = prikaz.replace("\r", "")
    hledany = _maskuj(prikaz) if maskovat else prikaz
    for m in PSQL_VOLANI.finditer(hledany):
        slova, vstup = _psql_slova(prikaz[m.end():])
        sql, soubor, info, hosty, i = [], vstup, False, [], 0
        while i < len(slova):
            s, promenna = slova[i]
            dalsi = slova[i + 1] if i + 1 < len(slova) else ("", False)
            if s.startswith("--"):
                nazev, je_rovno, hodnota = s.partition("=")
                if not je_rovno and nazev in PSQL_DLOUHE:
                    hodnota, promenna, i = dalsi[0], dalsi[1], i + 1
                if nazev == "--command":
                    sql.append((hodnota, promenna))
                elif nazev == "--file":
                    soubor = True
                elif nazev == "--host":
                    hosty.append("$" if promenna else hodnota)
                elif nazev == "--port":
                    hosty.append("port:" + ("$" if promenna else hodnota))
                elif nazev == "--dbname":
                    hosty += _hosty(hodnota, promenna)
                elif nazev in ("--list", "--version", "--help"):
                    info = True
            elif s.startswith("-") and len(s) > 1:
                for k, znak in enumerate(s[1:], 1):
                    if znak in "lV?":
                        info = True
                    if znak in PSQL_HODNOTA:
                        hodnota, prom = (s[k + 1:], promenna) if s[k + 1:] else (dalsi[0], dalsi[1])
                        if not s[k + 1:]:
                            i += 1
                        if znak == "c":
                            sql.append((hodnota, prom))
                        elif znak == "f":
                            soubor = True
                        elif znak == "h":
                            hosty.append("$" if prom else hodnota)
                        elif znak == "p":
                            hosty.append("port:" + ("$" if prom else hodnota))
                        elif znak == "d":
                            hosty += _hosty(hodnota, prom)
                        break
            else:
                # Pozice: databáze, adresa postgres://… nebo „host=… dbname=…“.
                hosty += _hosty(s, promenna)
            i += 1
        servery = [h for h in hosty if not h.startswith("port:")]
        if servery and all(re.fullmatch(MISTNI_HOST, h, re.I) or h.startswith("/") and "cloudsql" not in h.lower()
                           for h in servery) and all(h[5:] in MISTNI_PORTY for h in hosty if h.startswith("port:")):
            continue  # místní databáze (vývoj) na výchozím portu
        if info and not sql and not soubor:
            continue
        if not soubor and sql and all(not prom and _sql_jen_cte(text) for text, prom in sql):
            continue
        return "zápis do databáze přes psql (neznámý obsah, soubor nebo vstup se bere jako zápis)"
    return None


# Začátek příkazu: začátek řádku nebo za ; & | ( (volitelně sudo).
ZACATEK_PRIKAZU = r"(^|(?<=[;&|(\n]))\s*(sudo\s+)?"
# Totéž i se sudo s přepínači (sudo -u postgres dropdb …).
ZACATEK_SUDO = r"(^|(?<=[;&|(\n]))\s*(sudo(\s+-[a-zA-Z]*[ugCDhpr]\s+\S+|\s+-[a-zA-Z-]+)*\s+)?"
# Příkazy, které find spustí nad nalezenými soubory a které soubor mění.
FIND_MENI = r"(rm|mv|cp|tee|truncate|sed\s+-i|ln|shred|dd|Remove-Item)\b"

RIZIKOVE_PRIKAZY = [
    (r"\bgit\s+push\b[^\n;&|]*\b(main|master)\b", "push do main/master"),
    (r"\bgit\s+push\b[^\n;&|]*(\s--force\b|\s-f\b|\s--delete\b|\s:\S|\s\+\S)", "force push nebo mazání větve na GitHubu"),
    # Díry z auditu Brixyy/agent-kit#125: databáze a svazky dockeru. Příkazy git, gh, vercel, railway, curl
    # a mazání posuzuje tabulka_riziko (rozbor po příkazech: čtení projde, ostatní se ptá; #275, krok 4).
    (ZACATEK_SUDO + r"(\w+=\S*\s+)*(\S*[\\/])?(dropdb|dropuser)(\.exe)?\b", "mazání databáze"),
    (ZACATEK_SUDO + r"(\w+=\S*\s+)*(\S*[\\/])?pg_restore(\.exe)?\b(?![^\n;&|]*\s(-l|--list)\b)",
     "obnova databáze ze zálohy (pg_restore přepíše data)"),
    (r"\bdocker(-compose|\s+compose)\b[^\n;&|]*\sdown\b[^\n;&|]*\s(-v|--volumes|--rmi)\b", "smazání dat kontejnerů (docker compose down -v)"),
    (r"\bdocker\s+(volume\s+(rm|remove|prune)|system\s+prune\b[^\n;&|]*--volumes)\b", "smazání svazků dockeru"),
    (r"\bsupabase\s+(db\s+(push|reset)|functions\s+deploy|migration\s+repair|secrets\s+(set|unset))\b", "změna v Supabase"),
    (r"\bprisma\s+(migrate\s+(deploy|reset)|db\s+push)\b", "migrace databáze"),
    (r"\b(poe|npm\s+run|pnpm|yarn)\s+[^\n]*\b(deploy|release)[:\w-]*\b", "deploy/release skript"),
    # Agent nesmí potichu vypnout vlastní kontroly (Brixyy/asistent#105). Úpravy workflow v PR projdou, hlídá je audit testování.
    (MENI_SOUBOR + r"[^\n;&|]*(?<![\w-])\.github([\\/]workflows)?([\\/]?\s|[\\/]?$)", "smazání kontroly (GitHub workflow)"),
    (MENI_SOUBOR + r"[^\n;&|]*\.github[\\/]workflows[\\/]", "smazání kontroly (GitHub workflow)"),
    (MENI_SOUBOR + r"[^\n;&|]*(" + VLASTNI_KONTROLY + r"|" + HOOKS_AK + r"[\\/]?(\s|$)|" + GLOB_KONTROLY + r")"
     r"|" + ZAPISUJE + r"[^\n;&|]*" + VLASTNI_KONTROLY + r"|>\s*\S*" + VLASTNI_KONTROLY,
     "úprava pojistky nebo hooků"),
    (KOPIRUJE + r"(\s+-\S+)*\s+[^\s-]\S*[^\n;&|]*?[\s=]\S*?" + CIL_KONTROLY
     + r"|" + KOPIRUJE + r"[^\n;&|]*-(Destination|-?target-directory)[\s=]+\S*" + CIL_KONTROLY,
     "úprava pojistky nebo hooků"),
    # Kopie celé složky .agents (i jako zdroj): cp -r ../jiny/.agents . přepíše projektové výjimky (review #304).
    (KOPIRUJE + r"[^\n;&|]*(?<![\w-])\.agents[\\/]?[\"']?(\s|$)", "úprava pojistky nebo hooků"),
    (r"(?<![\w-])dd\b[^\n;&|]*\bof=\S*" + CIL_KONTROLY, "úprava pojistky nebo hooků"),
    # PowerShell přes .NET: [IO.File]::WriteAllText('hooks\pojistka.py', …) (Brixyy/agent-kit#162).
    (r"File\]::(Write|Append|Copy|Move|Delete|Replace|Create|OpenWrite|SetAttributes)\w*[^\n;&|]*("
     + VLASTNI_KONTROLY + r"|" + HOOKS_AK + r"[\\/])", "úprava pojistky nebo hooků"),
    (r"(?<![\w-])find\b[^\n;&|]*(" + VLASTNI_KONTROLY + r"|" + GLOB_KONTROLY + r"|" + HOOKS_AK + r"\b)[^\n;&|]*"
     r"\s(-delete\b|-(exec|execdir|ok)\s+" + FIND_MENI + r")", "úprava pojistky nebo hooků"),
    (r"(?<![\w-])find\b[^\n;&]*(" + VLASTNI_KONTROLY + r"|" + GLOB_KONTROLY + r"|" + HOOKS_AK + r"\b)[^\n;&]*"
     r"\|\s*xargs\b[^\n;&|]*\b" + FIND_MENI, "úprava pojistky nebo hooků"),
    (MENI_SOUBOR + r"[^\n;&|]*" + INSTALACE, "smazání pluginu agent-kit (pojistka)"),
    # Stažení nebo rozbalení přes pojistku či do složky hooks (Brixyy/agent-kit#41).
    # Jen jako příkaz (ne „rg curl -o …“); velikost písmen přepínačů rozhoduje (curl -O, tar -c jen čtou).
    (ZACATEK_PRIKAZU + r"(curl\b[^\n;&|]*\s((?-i:-[a-zA-Z]*o)|--output|--output-dir)"
     r"|wget\b[^\n;&|]*\s((?-i:-O|-P)|--output-document|--directory-prefix)"
     r"|(Invoke-WebRequest|iwr|Invoke-RestMethod|irm)\b[^\n;&|]*\s-Out(File)?)[\s=]*\S*" + CIL_KONTROLY,
     "úprava pojistky nebo hooků"),
    (ZACATEK_PRIKAZU + r"(tar\b(?=\s+-?(?-i:[a-zA-Z]*x[a-zA-Z]*)\b|[^\n;&|]*\s(--extract|--get)\b)[^\n;&|]*\s((?-i:-C)|--directory)|unzip\b[^\n;&|]*\s(?-i:-d)"
     r"|Expand-Archive\b[^\n;&|]*\s-Dest\w*)[\s=]*\S*" + CIL_KONTROLY, "úprava pojistky nebo hooků"),
    (r"\bclaude\s+plugins?\s+(disable|uninstall|remove)\b[^\n;&|]*agent-kit", "vypnutí pluginu agent-kit (pojistka)"),
    (r"\bdisableAllHooks\W*[:=]\s*true", "vypnutí hooků"),
]

# Nástroje MCP (Brixyy/agent-kit#124): názvy se porovnávají bez ohledu na velikost písmen, „-“ a „_“
# (Railway má delete-volume, Vercel delete_drive). Pravidlo „čtení projde, ostatní chce souhlas“ platí
# pro produkční konektory: server se jménem služby (plugin_supabase_supabase, hostinger…) nebo nástroj
# ze známé sady Railway, Vercelu a Supabase (konektory claude.ai mají místo jména jen identifikátor).
# Mazání a migrace chtějí souhlas u každého serveru.
RIZIKOVE_MCP = re.compile(
    r"^(apply_migration|execute_sql|deploy_edge_function|merge_branch|reset_branch|rebase_branch|restore_project"
    r"|pause_project|unpause_project|create_deployment|request_promote|request_rollback|redeploy"
    r"|delete(_\w+)?|create_project|update_project|edit_project_env|create_project_env|set_variables"
    r"|add_project_domain|buy_domain|replace_domain_dns_records|update_record|create_record)$|(^|_)delete(_|$)"
)
# Konektor s identifikátorem místo jména (review #131): změna = sloveso + produkční pojem v názvu
# (create_environment, link_service, add_ip_to_allow_list) nebo samotné nasazení (deploy, rollback).
# Úpravy issues a komentářů jiných konektorů (add_comment, link_issues) tím zůstávají volné.
SERVER_IDENTIFIKATOR = re.compile(r"^[0-9a-f]{4,}(_[0-9a-f]{4,})+$")
MCP_PRODUKCNI_SLOVESO = re.compile(
    r"(^|_)(add|create|update|set|deploy|redeploy|promote|rollback|restart|toggle|remove|link|unlink|assign|upsert"
    r"|purge|revoke|rotate|transfer|scale|suspend|destroy|drop|reset|restore|migrate|trigger|pause|unpause|stop|resize)(_|$)")
MCP_PRODUKCNI_POJEM = re.compile(
    r"(^|_)(deploy|deployment|deployments|service|services|volume|volumes|environment|environments|domain|domains"
    r"|variable|variables|env|project|bucket|build|alias|firewall|dns|secret|secrets|cron|function|ip|allow|token)(_|$)")
MCP_NASAZENI = re.compile(r"^(deploy|redeploy|rollback|promote|toggle)(_|$)")
PRODUKCNI_SERVER = re.compile(r"railway|vercel|supabase|hostinger|netlify|cloudflare|heroku|digitalocean|fly_?io"
                              r"|neon|planetscale|upstash|turso|render|aws|azure|gcp|google_cloud", re.I)
MCP_CTENI = re.compile(
    r"^(list|get|search|describe|fetch|web_fetch|read|count|aggregate|check|whoami|wait_for|filter"
    r"|git_namespaces|generate_typescript_types)(_|$)"
    r"|(^|_)(status|logs?|metrics?|list|docs|documentation|usage|trace|traces|transcript|diagnosis)$"
    r"|^http_(requests|error_rate|response_time)$")
# Názvy ve tvaru oblast_slovesoPodstatné (VPS_getVirtualMachinesV1, domains_getDomainListV1).
MCP_CTENI_OBLAST = re.compile(r"^[A-Za-z0-9]+_(get|list|search|fetch|describe|check)[A-Z0-9]")
# Čtecí název, který přesto mění, spouští nebo ukazuje tajné hodnoty (get_or_create_drive, get_bucket_credentials).
MCP_CTENI_NE = re.compile(
    r"(^|_)(create|delete|update|set|add|remove|reset|change|toggle|clear|purge|rotate|flush|drop|kill|stop|cancel|restart"
    r"|run|execute|exec|apply|sql|eval|credentials?|secrets?|tokens?|env|env_var)(_|$)")
# Změnové nástroje konektorů Railway, Vercel a Supabase (stav 1. 12. 2026). Nový nástroj těchto
# konektorů bez slova z RIZIKOVE_MCP projde, dokud ho sem někdo nepřidá; čtecí nástroje se nevypisují.
PRODUKCNI_NASTROJE = frozenset("""
accept_deploy accept_project_transfer_request activate_kms_signing_key add_project_domain add_route
apply_migration approve_rolling_release_stage assign_alias authorize_team_access authorize_team_sso buy_domain
cancel_cloud_agent_task cancel_deployment change_toolbar_thread_resolve_status complete_rolling_release
confirm_cost connect_service_source create_ai_gateway_api_key create_ai_gateway_rule
create_ai_gateway_virtual_model create_branch create_bucket create_deployment create_drain create_edge_config
create_edge_config_token create_edge_function_secret create_flag create_flags_project_connection create_function
create_git_project create_kms_issuer create_kms_issuer_policy create_kms_signing_key create_monitor
create_or_transfer_domain create_project create_project_env create_record create_sandboxes_v2
create_sandboxes_v3 create_sandboxes_v4 create_sdk_key create_service create_storage_stores_blob
create_tcp_proxy create_volume create_webhook deploy_edge_function deploy_template discard_staged_changes
edit_project_env edit_route execute_sql fork_create fork_drive fork_exec fork_push
generate_ai_gateway_decision generate_ai_gateway_extraction generate_ai_gateway_image generate_ai_gateway_text
generate_domain generate_route get_bucket_credentials get_edge_config_token get_edge_config_tokens
get_or_create_drive get_project_env get_shared_env_var invalidate_by_src_images invalidate_by_tags issue_cert
kill_session_command merge_branch patch_edge_config_items patch_url_protection_bypass pause_project
purge_cdn_cache put_firewall_config railway_agent rebase_branch redeploy release_fork rename_service
replace_domain_dns_records request_promote request_rollback rerequest_check reset_branch reset_bucket_credentials
respond_cloud_agent_task restart_service restore_edge_config_backup restore_project restore_redirects
retry_domain_certificate retry_vercel_ci_invocation revoke_kms_signing_key run_cloud_agent_task run_cron
run_notebook run_session_command sandbox_desktop_run set_beta_feature set_feature_flag set_service_tracing
set_variables stage_redirects stage_routes start_rolling_release stop_session test_drain test_webhook
unpause_project update_ai_gateway_rule update_ai_gateway_virtual_model update_attack_challenge_mode update_bucket
update_bulk_redirect_version update_connector update_domain update_drain update_edge_config
update_firewall_config update_flag update_flag_segment update_flag_settings update_function_source_code
update_kms_issuer update_kms_issuer_policy update_monitor update_project update_project_protection_bypass
update_record update_rolling_release_config update_route_versions update_sandbox update_service
update_session_network_policy update_volume update_webhook upload_artifact upload_file upsert_ai_gateway_budget
upsert_ai_gateway_budget_default upsert_connector_project_connection verify_project_domain write_session_files
""".split())
# Plánované úlohy agent spravuje sám (uživatel 22. 10. 2026: „chci, aby sis nastavoval tyhle rutiny“).
VOLNE_MCP = re.compile(r"^scheduled_tasks$")
# Nástroje aplikace Claude (sessions, okna): stejnojmenné nástroje Vercelu (stop_session) se jich netýkají.
MISTNI_MCP = re.compile(r"^ccd_")


# Zápis souborů přes MCP GitHubu (i GitLabu) do hlavní větve obchází PR (audit Brixyy/agent-kit#275, nález 3).
# Bez větve jde zápis do výchozí větve. Sloučení PR (merge_pull_request) je trvale povolené jako gh pr merge,
# po zeleném CI (riziko_slouceni).
MCP_ZAPIS_SOUBORU = {"push_files", "create_or_update_file", "delete_file"}


def mcp_riziko(nastroj, vstup):
    """Popis rizika volání nástroje MCP (mcp__server__nástroj), nebo None."""
    casti = nastroj.split("__", 2)
    if len(casti) < 3:
        return None
    server = casti[1].lower().replace("-", "_")
    nazev = casti[2].lower().replace("-", "_")
    slova = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", casti[2]).lower().replace("-", "_")
    if VOLNE_MCP.search(server):
        return None
    if nazev in MCP_ZAPIS_SOUBORU:
        vetev = re.sub(r"^refs/heads/", "", str(vstup.get("branch") or "").strip())
        if not vetev or vetev in HLAVNI_VETVE:
            return f"zápis do {vetev or 'výchozí větve'} přes {casti[2]} (mimo PR)"
    if nazev == "execute_sql":
        sql = vstup.get("query") or vstup.get("sql")
        if isinstance(sql, str) and _sql_jen_cte(sql, transakce_plati=False):
            return None  # SELECT, WITH, EXPLAIN… bez zápisu (audit Brixyy/agent-kit#125)
    if (MCP_CTENI.search(nazev) or MCP_CTENI_OBLAST.search(casti[2])) and not MCP_CTENI_NE.search(slova):
        return None
    if SERVER_IDENTIFIKATOR.match(server) and (MCP_NASAZENI.search(slova) or (
            MCP_PRODUKCNI_SLOVESO.search(slova) and MCP_PRODUKCNI_POJEM.search(slova))):
        return "produkční akce přes " + casti[2]
    if (RIZIKOVE_MCP.search(slova) or PRODUKCNI_SERVER.search(server)
            or nazev in PRODUKCNI_NASTROJE and not MISTNI_MCP.search(server)):
        return "produkční akce přes " + casti[2]
    return None


# Příkazy railway a vercel (Brixyy/agent-kit#124): projde jen čtení, ostatní chce souhlas.
# Hodnota je množina povolených druhých slov (None = podpříkaz jen čte celý).
VERCEL_CTENI = {
    "ls": None, "list": None, "inspect": None, "logs": None, "whoami": None, "help": None, "login": None,
    "logout": None, "link": None, "pull": None, "dev": None, "build": None, "switch": None, "curl": None,
    "httpstat": None, "telemetry": None, "completion": None, "api": None, "open": None, "metrics": None,
    "usage": None, "env": {"ls", "list", "pull"}, "domains": {"ls", "list", "inspect"}, "domain": {"ls", "list", "inspect"},
    "dns": {"ls", "list"}, "alias": {"ls", "list"}, "aliases": {"ls", "list"}, "certs": {"ls", "list"},
    "project": {"ls", "list", "inspect"}, "projects": {"ls", "list", "inspect"}, "teams": {"ls", "list"},
    "target": {"ls", "list"}, "blob": {"ls", "list", "get"}, "integration": {"ls", "list"},
}
VERCEL_HODNOTA = {"--scope", "-S", "--token", "-t", "--cwd", "--local-config", "-A", "--global-config", "-Q",
                  "--team", "-T", "--env", "-e", "--build-env", "-b", "--meta", "-m", "--target", "--regions",
                  "--name", "-n"}
RAILWAY_CTENI = {
    "status": None, "logs": None, "whoami": None, "list": None, "help": None, "docs": None, "open": None,
    "link": None, "unlink": None, "login": None, "logout": None, "completion": None, "version": None,
    "variables": "promenne", "variable": "promenne", "vars": "promenne", "environment": "prostredi",
    "env": "prostredi", "service": "sluzba", "run": "spusteni", "volume": {"list", "ls"},
    "deployment": {"list", "ls"},
}
RAILWAY_HODNOTA = {"--service", "-s", "--environment", "-e", "--project", "-p"}
INFO_PREPINACE = {"--version", "-v", "-V", "--help", "-h"}
CLI_OBECNE = re.compile(
    r"(?<![\w-])(?P<vercel>vercel)\b(?=[^\n;&|]*\s--prod\b|(\.\w+)?\s+(deploy|redeploy|promote|rollback|remove|rm"
    r"|alias\s+set|env\s+(add|rm|remove|update)|domains?\s+(add|rm|remove|buy|transfer)|dns\s+(add|rm|remove))\b)"
    r"|(?<![\w-])(?P<railway>railway)\b(?=(\.\w+)?\s+(up|deploy|redeploy|down|delete|remove|connect|ssh|domain"
    r"|volume|add)\b)",
    re.I,
)


def _slova(text):
    """Slova příkazu bez uvozovek; druhá hodnota říká, jestli slovo obsahuje proměnnou nebo $( )."""
    vysledek = []
    for m in re.finditer(r"""(?:'[^']*'|"(?:\\.|[^"\\])*"|[^\s'"])+""", text):
        t = m.group(0)
        promenna = bool(re.search(r"[$`]", re.sub(r"'[^']*'", "", t)))
        # V "…" ruší shell jen \" \\ \$ \` (cesta C:\Users v uvozovkách zůstane cestou, review #131).
        t = re.sub(r"""'([^']*)'|"((?:\\.|[^"\\])*)\"""",
                   lambda x: x.group(1) if x.group(1) is not None else re.sub(r"\\([\"\\$`])", r"\1", x.group(2)), t)
        vysledek.append((t, promenna))
    return vysledek


# Přesměrování výstupu (2>&1, >/dev/null) není argument příkazu; rozbor by ho jinak vzal za ID, podpříkaz nebo
# větev (Brixyy/agent-kit#153). Vyplní se mezerami jen pevný seznam jednoduchých tvarů, které stojí samostatně jako
# slovo. Cokoli jiného (soubor, uvozovky, komentář #, nesoulad uvozovek, jiné mezery než mezera/tab/nový řádek,
# zbylé < nebo >) nechá text beze změny a rozbor se zastaví u < nebo > jako vždy: pojistka se tak nikdy neoslabí,
# nejvýš zbytečně zeptá. Seznam je záměrně krátký, každý další tvar je nová cesta, jak pojistku obejít.
# Příkazy railway a psql se posuzují odděleně, proto rozbor_prikazu kontroluje i tvar bez přesměrování.
PRESMEROVANI = re.compile(r"(?<![^ \t\n;&|()])(?:[12]?>&[12]|[12]?>>?[ \t]*/dev/null)(?=[ \t\n;&|)]|$)")


def _bez_presmerovani(text):
    # Po řádcích: heredoc nebo přesměrování na jiném řádku nesmí zabránit úpravě řádku s room-cli (Brixyy/agent-kit#162).
    if "\n" in text:
        return "\n".join(_bez_presmerovani(radek) for radek in text.split("\n"))
    maskovany = _maskuj(text)
    if "#" in maskovany or maskovany.count("'") % 2 or maskovany.count('"') % 2 or re.search(r"[^\S \t\n]", text):
        return text
    znaky = list(text)
    for m in PRESMEROVANI.finditer(maskovany):
        for i in range(m.start(), m.end()):
            znaky[i] = " "
    vysledek = "".join(znaky)
    # Značka vynechaného heredocu (bez_heredocu) není přesměrování výstupu; rozbor se u ní zastaví jako u „<“.
    return text if re.search(r"[<>]", _maskuj(vysledek).replace("<<HEREDOC", "")) else vysledek


def _konec_prikazu(maskovany, od):
    return od + re.match(r"[^\n;&|)`<>]*", maskovany[od:]).end()


def _cli_slova(cli, slova):
    """Popis rizika příkazu railway nebo vercel (slova za programem), který jen nečte, nebo None."""
    hodnota = VERCEL_HODNOTA if cli == "vercel" else RAILWAY_HODNOTA
    pozice, prepinace, metoda, i = [], [], None, 0
    while i < len(slova):
        s, prom = slova[i]
        if s == "--" and cli == "railway" and pozice[:1] == [("run", False)]:
            pozice += slova[i + 1:]
            break
        if s.startswith("-") and len(s) > 1:
            nazev, rovna, za = s.partition("=")
            prepinace.append(nazev)
            if nazev in ("--method", "--request", "-X") or re.match(r"-X\w", s):
                dalsi = slova[i + 1][0] if i + 1 < len(slova) else ""
                metoda = za if rovna else s[2:] if re.match(r"-X\w", s) else dalsi
                i += 0 if rovna or re.match(r"-X\w", s) else 1
            elif s in hodnota:
                i += 1
        else:
            pozice.append((s, prom))
        i += 1
    if not pozice:
        if set(prepinace) & INFO_PREPINACE or cli == "railway":
            return None  # vercel --version, railway --help; samotné railway jen vypíše nápovědu
        return "produkční deploy na Vercel (vercel bez podpříkazu nasazuje)"
    if any(prom for _, prom in pozice[:2]):
        return f"příkaz {cli} s proměnnou (nejde ověřit, že jen čte)"
    prvni = pozice[0][0].lower()
    druhe = pozice[1][0].lower() if len(pozice) > 1 else None
    if cli == "vercel" and prvni in ("api", "curl") and (metoda or "").upper() in ("POST", "PATCH", "PUT", "DELETE"):
        return "zápis přes Vercel API"
    povolene = (VERCEL_CTENI if cli == "vercel" else RAILWAY_CTENI).get(prvni, False)
    if povolene is None:
        return None
    if povolene == "promenne":
        if not ({"--set", "--set-from-stdin", "--remove", "--delete"} & set(prepinace)
                or druhe in ("set", "delete", "rm", "remove")):
            return None
    elif povolene == "prostredi":
        if druhe not in ("new", "create", "delete", "rm", "remove", "edit", "config"):
            return None
    elif povolene == "sluzba":
        if druhe not in ("delete", "rm", "remove", "redeploy", "restart", "scale", "up", "down", "create", "new"):
            return None
    elif povolene == "spusteni":
        # railway run psql …: psql posoudí psql_riziko; jiný program běží s produkčními proměnnými.
        if len(pozice) > 1 and nazev_programu(pozice[1][0]) == "psql":
            return None
    elif povolene is not False and druhe in povolene:
        return None
    return f"změna přes {cli} {prvni} (bez potvrzení projde jen čtení)"


def cli_obecne_riziko(text, prikazy_textu):
    """Volání vercel/railway, které rozbor nepozná jako program (node …/vercel/dist/index.js --prod, neznámá obálka):
    obecné tvary nasazení chtějí souhlas jako dřív (review #131)."""
    maskovany = _maskuj(text)
    for m in CLI_OBECNE.finditer(maskovany):
        cli = "vercel" if m.group("vercel") else "railway"
        if not any(cli in _jmena(p.slova[0][0]) for p in prikazy_textu if p.slova):
            return f"změna přes {cli} (příkaz, který pojistka nerozebrala)"
    return None


# Zápis přes HTTP do API produkčních služeb (audit Brixyy/agent-kit#275, nález 3): curl, wget a PowerShell
# s daty nebo metodou zápisu na Supabase (Management API i REST projektu), Vercel a Railway. Railway má jen GraphQL
# (vždy POST): projde dotaz bez „mutation“ zapsaný přímo v příkazu.
PRODUKCNI_API = re.compile(r"^(https?://)?([^/@\s]*@)?(?P<host>api\.supabase\.com|[\w-]+\.supabase\.co"
                           r"|api\.vercel\.com|backboard\.railway\.(app|com))(?=[:/?]|$)", re.I)
HTTP_DATA = {"--data", "--data-raw", "--data-binary", "--data-urlencode", "--data-ascii", "--json", "--form",
             "--form-string", "--upload-file", "--post-data", "--post-file", "--body-data", "--body-file"}
# Krátké přepínače curl s hodnotou (zbytek slova nebo další slovo). Spojené přepínače (-sX POST, -sd '{}') se
# procházejí po znacích; X je metoda, d/F/T data, K nastavení ze souboru (může přidat cokoli). U curl je -x proxy.
CURL_S_HODNOTOU = set("AbCcDdEeFHKmoPQrTtUuwXxYyz")


# Přepínače s hodnotou (hodnota není adresa): dlouhé u curl a wget, krátké u wget.
HTTP_S_HODNOTOU = {"--header", "--user", "--user-agent", "--output", "--output-dir", "--cookie", "--cookie-jar",
                   "--cert", "--key", "--cacert", "--capath", "--connect-timeout", "--max-time", "--retry",
                   "--retry-delay", "--retry-max-time", "--proxy", "--resolve", "--referer", "--write-out",
                   "--oauth2-bearer", "--url-query", "--variable", "--range", "--limit-rate", "--interface",
                   "--dns-servers", "--connect-to", "--aws-sigv4", "--post-data", "--post-file", "--body-data",
                   "--body-file", "--output-document", "--directory-prefix", "--password", "--http-user",
                   "--http-password", "--timeout", "--tries", "--wait", "--input-file", "--append-output",
                   "--level", "--quota", "--execute"}
WGET_S_HODNOTOU = set("OoPUTteiaBDlQw")
MISTNI_URL = re.compile(r"^[\"']?(https?://)?([^/@\s]*@)?(localhost|127\.0\.0\.1|\[::1\])(?=[:/?\"']|$)", re.I)


def _http_slova(program, slova):
    """Popis rizika zápisu přes HTTP (curl, wget, PowerShell), nebo None. Chce souhlas: zápis do API Supabase,
    Vercelu a Railway, metoda DELETE/PUT/PATCH kamkoli mimo místní počítač a zápis na adresu v proměnné
    (cíl nejde ověřit; audit Brixyy/agent-kit#275, krok 4)."""
    ps, curl = program not in ("curl", "wget"), program == "curl"
    hosty, adresy, metoda, data, ziskej, konfigurace, i = [], [], None, [], False, False, 0
    while i < len(slova):
        s, prom = slova[i]
        dalsi = slova[i + 1] if i + 1 < len(slova) else ("", False)
        # PowerShell zapisuje hodnotu i dvojtečkou (-Method:Delete), curl a wget rovnítkem (--request=DELETE).
        nazev, rovna, za = (s.partition(":") if ps and s.startswith("-") else
                            s.partition("=") if s.startswith("--") else (s, "", ""))
        mala = nazev.lower()
        hodnota = (za, prom) if rovna else dalsi
        if curl and re.match(r"-[^-]", s):  # krátké přepínače curl, i spojené (-sSX DELETE, -sd '{}')
            for j in range(1, len(s)):
                if s[j] == "G":
                    ziskej = True
                if s[j] in CURL_S_HODNOTOU:
                    h = (s[j + 1:], prom) if j + 1 < len(s) else dalsi
                    i += 0 if j + 1 < len(s) else 1
                    if s[j] == "X":
                        metoda = h[0]
                    elif s[j] in "dFT":
                        data.append(h)
                    elif s[j] == "K":
                        konfigurace = True
                    break
        elif (not ps and nazev in ("--request", "--method")
              or ps and len(mala) > 2 and "-method".startswith(mala)):
            metoda = hodnota[0]
            i += 0 if rovna else 1
        elif not ps and nazev in HTTP_DATA or ps and mala in ("-body", "-infile"):
            data.append(hodnota)
            i += 0 if rovna else 1
        elif curl and nazev == "--get":
            ziskej = True
        elif curl and nazev == "--config":
            konfigurace = True
            i += 0 if rovna else 1
        elif not ps and nazev == "--url" or ps and len(mala) > 1 and "-uri".startswith(mala):
            adresy.append(hodnota)
            i += 0 if rovna else 1
        elif not ps and nazev in HTTP_S_HODNOTOU:
            i += 0 if rovna else 1
        elif program == "wget" and re.fullmatch(r"-[A-Za-z]", s) and s[1] in WGET_S_HODNOTOU:
            i += 1
        elif s.startswith("-"):
            if ps and not rovna and mala in ("-headers", "-contenttype", "-outfile", "-credential", "-websession",
                                             "-sessionvariable", "-timeoutsec", "-useragent", "-form"):
                i += 1
        elif not re.search(r"\s", s):
            adresy.append((s, prom))
        i += 1
    for adresa, _ in adresy:
        h = PRODUKCNI_API.match(adresa.strip("\"'"))
        if h:
            hosty.append(h.group("host").lower())
    if konfigurace and hosty:
        return f"zápis přes HTTP do API {hosty[0]} (nastavení curl ze souboru -K)"
    metoda = (metoda or ("POST" if data and not ziskej else "GET")).upper()
    if metoda in ("GET", "HEAD", "OPTIONS") or not adresy or all(MISTNI_URL.match(a) for a, _ in adresy):
        return None
    if hosty:
        if metoda == "POST" and all(h.startswith("backboard.railway.") for h in hosty) and data and all(
                not prom and not d.startswith("@") and not re.search(r"\bmutation\b", d, re.I) for d, prom in data):
            return None  # Railway GraphQL: dotaz bez mutation jen čte
        return f"zápis přes HTTP do API {hosty[0]} ({metoda})"
    if metoda in ("DELETE", "PUT", "PATCH"):
        return f"zápis nebo mazání přes HTTP ({program} {metoda})"
    if any(prom and not MISTNI_URL.match(a) for a, prom in adresy):
        return f"zápis přes HTTP na adresu v proměnné ({program} {metoda}; cíl nejde ověřit)"
    return None


# Místní mazání (audit Brixyy/agent-kit#275, nález 2): rekurzivní rm, Remove-Item -Recurse, rd /s, del /s chtějí
# potvrzení, když některý cíl není v dočasné složce ani výstupem buildu. Cíl z proměnné nebo z roury se nedá ověřit.
VYSTUPY_BUILDU = {"node_modules", "dist", "build", "out", ".next", ".nuxt", ".svelte-kit", ".turbo", ".cache",
                  ".parcel-cache", ".vite", ".expo", ".output", "coverage", "htmlcov", "__pycache__", ".pytest_cache",
                  ".mypy_cache", ".ruff_cache", ".tox", ".nox", "target", "storybook-static"}
DOCASNA_SLOZKA = re.compile(
    r"^(/tmp/|/var/tmp/|/private/tmp/|\$\{?(TMPDIR|TEMP|TMP|RUNNER_TEMP)\}?/|\$env:(TEMP|TMP)/|%(TEMP|TMP)%/"
    r"|([a-z]:|/[a-z])/Users/[^/]+/AppData/Local/Temp/|~/AppData/Local/Temp/)", re.I)
PS_HODNOTA = {"erroraction", "ea", "include", "exclude", "filter", "credential", "stream", "warningaction", "wa",
              "informationaction", "infa", "errorvariable", "ev", "outvariable", "ov"}


def _smazatelna_cesta(cesta):
    """Cesta v dočasné složce (ne celá dočasná složka) nebo výstup buildu, bez „..“. Výstup buildu musí být
    relativní cesta a její poslední část (dist, apps/web/.next, node_modules/.cache, dist/*), ne složka uprostřed."""
    c = cesta.replace("\\", "/")
    casti = [x for x in c.split("/") if x not in ("", ".")]
    if not casti or ".." in casti:
        return False
    if DOCASNA_SLOZKA.match(c):
        return bool(DOCASNA_SLOZKA.sub("", c).strip("/*"))
    if re.match(r"[/~$%\\]|[A-Za-z]:", c):
        return False  # výstup buildu jen relativně ke složce projektu (ne ~/.cache, C:/Dev/out; review #297)
    while len(casti) > 1 and casti[-1] == "*":
        casti.pop()
    posledni = casti[-1].lower()
    return posledni in VYSTUPY_BUILDU or posledni.endswith(".egg-info")


MAZE = {"rm", "remove-item", "ri", "del", "erase", "rd", "rmdir"}


def _mazani_slova(nazev, slova, z_roury):
    """Popis rizika mazání, nebo None: rekurzivní mazání mimo dočasné složky a výstupy buildu, a mazání cílů
    z roury nebo xargs (find | xargs rm, Get-ChildItem | Remove-Item), které nejde ověřit."""
    rekurze, cile, i = False, [], 0
    while i < len(slova):
        s, prom = slova[i]
        mala = s.lower()
        if s == "--":
            cile += slova[i + 1:]
            break
        if nazev in ("rd", "del", "erase", "rmdir") and re.fullmatch(r"/[a-z]", mala):
            rekurze |= mala == "/s"
        elif mala.startswith("--"):
            rekurze |= mala == "--recursive"
        elif mala.startswith("-") and len(s) > 1:
            jmeno = mala[1:].split(":", 1)[0]
            if "recurse".startswith(jmeno):  # PowerShell -r, -Rec, -Recurse (i rm -r, rm -R)
                rekurze = True
            elif nazev == "rm" and re.fullmatch(r"[rRfivdI]+", s[1:]) and re.search(r"[rR]", s):
                rekurze = True  # rm -rf, rm -fR
            elif jmeno in PS_HODNOTA or jmeno in ("path", "literalpath", "lp"):
                if jmeno in ("path", "literalpath", "lp") and i + 1 < len(slova):
                    cile += [(c, slova[i + 1][1]) for c in slova[i + 1][0].split(",") if c]
                i += 1
        else:
            cile += [(c, prom) for c in s.split(",") if c]
        i += 1
    if z_roury and not cile:
        return f"mazání souborů z roury nebo xargs ({nazev}; cíle nejde ověřit)"
    if rekurze and (not cile or not all(_smazatelna_cesta(c) for c, _ in cile)):
        return f"mazání složky ({nazev} rekurzivně) mimo dočasné složky a výstupy buildu"
    return None


FIND_MAZE = {"rm", "remove-item", "del", "rmdir", "rd", "unlink", "shred", "trash"}


def _find_slova(slova):
    """find -delete / -exec rm: chce souhlas, když některá výchozí složka není dočasná ani výstupem buildu."""
    starty, maze, i = [], False, 0
    while i < len(slova) and not re.match(r"[-(!]", slova[i][0]):
        starty.append(slova[i])
        i += 1
    for j in range(i, len(slova)):
        s = slova[j][0]
        if s == "-delete" or s in ("-exec", "-execdir", "-ok", "-okdir") and j + 1 < len(slova) and (
                nazev_programu(slova[j + 1][0]) in FIND_MAZE or nazev_programu(slova[j + 1][0]) in SHELLY):
            maze = True
    if maze and not (starty and all(_smazatelna_cesta(c) for c, _ in starty)):
        return "mazání souborů přes find (-delete, -exec rm) mimo dočasné složky a výstupy buildu"
    return None


# GitHub API přes gh api (audit Brixyy/agent-kit#275, nález 1): rozbor po slovech, ne jeden vzor. Metoda v každém
# zápisu (-X DELETE, -XDELETE, -X=DELETE, --method=DELETE); pole (-f, -F, --field, --raw-field) nebo --input bez
# metody znamenají POST (gh api --help). Projde čtení (GET), úpravy issues a sloučení PR (vratné nebo trvale povolené),
# POST jinam než na sloučení, větve, soubory a pravidla repa; GraphQL jen bez mutation. Posuzuje se každý příkaz
# zvlášť: výjimka pro issues v jednom příkazu nepustí jiný příkaz v řetězu.
# Program i podpříkaz smí být v uvozovkách („gh“ api, gh 'api', „C:\Program Files\GitHub CLI\gh.exe“ api);
# zápis po kouskách (gh"" api) posoudí tvar bez_rozdeleni_slov (review #293).
GH_API_HODNOTA = {"-H", "--header", "-q", "--jq", "-t", "--template", "--hostname", "--cache", "-p", "--preview"}
GH_API_KRATKE_HODNOTA = "XfFHqtp"
CESTA_REPA = r"^repos/([^/\s]+/[^/\s]+|[^/\s]*\$[^/\s]*)"
GH_API_VRATNE = [  # (cesta, povolené metody; None = všechny)
    (re.compile(CESTA_REPA + r"/issues/comments/\d+$", re.I), {"POST", "PATCH"}),  # komentář ne smazat
    (re.compile(CESTA_REPA + r"/(issues(/(?!comments/\d+$)|$)|pulls/[^/\s]+/merge$)", re.I), None),
    (re.compile(CESTA_REPA + r"/pulls(/|$)", re.I), {"POST"}),  # úprava a mazání se ptá jako dřív
    (re.compile(CESTA_REPA + r"/labels$", re.I), {"POST"}),
    (re.compile(CESTA_REPA + r"/actions/runs/\d+/(rerun|rerun-failed-jobs|cancel)$", re.I), {"POST"}),
]
# „..“ nebo zakódovaná tečka v cestě: výjimka pro issues by šla obejít (repos/o/r/issues/5/../../../hooks/1).
GH_API_SKOK = re.compile(r"\.\.|%2e", re.I)
# Vratné mutace GraphQL bez souhlasu: komentář do Diskuzí (deníky rutin, uživatel 11. 12. 2026, Brixyy/agent-kit#326;
# komentář jde smazat). Jiná mutace ve stejném dotazu se ptá dál.
GQL_VRATNE_MUTACE = {"addDiscussionComment"}


def _gql_bez_textu(dotaz):
    """Dotaz GraphQL bez řetězců a komentářů podle specifikace: v dlouhém řetězci (tři uvozovky) je jediná
    dvojice se zpětným lomítkem lomítko + tři uvozovky, komentář končí i znakem CR (review PR #341)."""
    return re.sub(r'"""(?:\\"""|(?!""")[\s\S])*"""|"(?:\\.|[^"\\\n\r])*"|#[^\n\r]*', " ", dotaz)


def _gql_mutace(dotaz):
    """Názvy polí nejvyšší úrovně všech mutací v dotazu GraphQL (bez řetězců a komentářů), nebo None, když dotaz
    nejde spolehlivě rozebrat (fragment ve výběru mutace, nesedící závorky). Direktiva (@include) se počítá jako
    pole, takže dotaz s ní se ptá dál."""
    dotaz = _gql_bez_textu(dotaz)
    nazvy, hloubka, zavorky, operace = [], 0, 0, None
    for m in re.finditer(r"\.\.\.|[A-Za-z_]\w*|[{}()]", dotaz):
        t = m.group()
        if t in "()":
            zavorky += 1 if t == "(" else -1
        elif zavorky:
            continue
        elif t in "{}":
            hloubka += 1 if t == "{" else -1
            operace = operace if hloubka else None
        elif hloubka == 0:
            operace = operace or t  # první slovo definice: mutation, query, subscription, fragment
        elif hloubka == 1 and operace == "mutation":
            if t == "...":
                return None
            if not re.match(r"\s*:", dotaz[m.end():]):  # alias „x: pole“: počítá se pole za dvojtečkou
                nazvy.append(t)
        if hloubka < 0 or zavorky < 0:
            return None
    return nazvy if hloubka == 0 and zavorky == 0 else None


def _gh_api_prikaz(slova):
    """Rozbor slov za „gh api“: (metoda nebo None, metoda v proměnné, pole [(název, hodnota, proměnná)], --input,
    cesta, cesta v proměnné)."""
    metoda, metoda_prom, pole, vstup, cesta, cesta_prom = None, False, [], False, None, False
    i = 0
    while i < len(slova):
        s, prom = slova[i]
        dalsi = slova[i + 1] if i + 1 < len(slova) else ("", False)
        hodnota = None
        if s == "--":
            if cesta is None and i + 1 < len(slova):
                cesta, cesta_prom = dalsi
            break
        if s.startswith("--"):
            nazev, rovna, za = s.partition("=")
            if nazev in ("--method", "--field", "--raw-field", "--input") or nazev in GH_API_HODNOTA:
                hodnota, hodnota_prom = (za, prom) if rovna else dalsi
                i += 0 if rovna else 1
            if nazev == "--method":
                metoda, metoda_prom = hodnota, hodnota_prom
            elif nazev in ("--field", "--raw-field"):
                pole.append((hodnota, hodnota_prom))
            elif nazev == "--input":
                vstup = True
        elif s.startswith("-") and len(s) > 1:
            # Krátké přepínače lze spojit (-iX DELETE, -XDELETE, -X=DELETE, -fbase=main).
            for k, znak in enumerate(s[1:], 1):
                if znak in GH_API_KRATKE_HODNOTA:
                    za = s[k + 1:]
                    hodnota, hodnota_prom = (za[1:] if za.startswith("=") else za, prom) if za else dalsi
                    i += 0 if za else 1
                    if znak == "X":
                        metoda, metoda_prom = hodnota, hodnota_prom
                    elif znak in "fF":
                        pole.append((hodnota, hodnota_prom))
                    break
        elif cesta is None:
            cesta, cesta_prom = s, prom
        i += 1
    return metoda, metoda_prom, pole, vstup, cesta, cesta_prom


def _gh_api_slova(slova):
    """Popis rizika gh api (slova za „api“), nebo None. Projde čtení (GET), issues a PR (vratné nebo trvale povolené)
    a GraphQL bez mutation; jiný zápis chce souhlas (čtení projde, ostatní se ptá; audit Brixyy/agent-kit#275, krok 4)."""
    metoda, metoda_prom, pole, vstup, cesta, cesta_prom = _gh_api_prikaz(slova)
    if metoda_prom:
        return "zápis přes GitHub API (metoda v proměnné, nejde ověřit, že jen čte)"
    metoda = (metoda or ("POST" if pole or vstup else "GET")).upper()
    cesta = re.sub(r"^https?://[^/]+/|^/|\?.*$|/+$", "", cesta or "")
    if cesta.lower() == "graphql":
        for hodnota, prom in pole:
            nazev, _, obsah = (hodnota or "").partition("=")
            if nazev != "query":
                continue
            mutace = None if prom or obsah.startswith("@") else _gql_mutace(obsah)
            if mutace is None or not set(mutace) <= GQL_VRATNE_MUTACE or (
                    not mutace and re.search(r"\bmutation\b", _gql_bez_textu(obsah), re.I)):
                return "změna přes GitHub GraphQL (mutation nebo dotaz, který nejde ověřit)"
        if vstup:
            return "změna přes GitHub GraphQL (dotaz ze souboru nebo vstupu nejde ověřit)"
        return None
    if metoda in ("GET", "HEAD") or not GH_API_SKOK.search(cesta) and any(
            vzor.search(cesta) and (metody is None or metoda in metody) for vzor, metody in GH_API_VRATNE):
        return None
    return f"zápis přes GitHub API ({metoda} {cesta or '?'}; bez potvrzení projde jen čtení, issues, PR a štítky)"


# Podpříkazy gitu: čtení a běžná vratná práce projdou, ostatní (gc, filter-branch, update-ref, alias…) chce souhlas.
GIT_PROJDE = frozenset("""
status log diff show blame annotate grep ls-files ls-tree ls-remote rev-parse rev-list describe shortlog cat-file
for-each-ref merge-base name-rev show-ref show-branch cherry count-objects var version help check-ignore check-attr
check-ref-format whatchanged range-diff diff-tree diff-files diff-index verify-commit verify-tag fetch fsck column
request-pull format-patch archive bundle get-tar-commit-id
add commit push pull merge rebase cherry-pick revert tag branch init clone mv am apply bisect notes submodule
sparse-checkout lfs mergetool difftool stage config remote update-index maintenance
checkout switch restore reset clean rm stash worktree reflog
""".split())
GIT_HODNOTA = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--attr-source", "--super-prefix",
               "--config-env", "--exec-path", "--list-cmds"}


def _prepinace(arg):
    """Přepínače: krátké spojené se rozloží (-rf → -r, -f), dlouhé bez hodnoty (--force=x → --force)."""
    vysledek = set()
    for a in arg:
        if a.startswith("--"):
            vysledek.add(a.split("=", 1)[0])
        elif re.fullmatch(r"-[a-zA-Z]+", a):
            vysledek |= {"-" + z for z in a[1:]}
    return vysledek


def _ma(prep, *nazvy):
    """Přepínač z `nazvy`, i zkrácený dlouhý (git přijímá jednoznačné zkratky: --har → --hard)."""
    return any(p in nazvy or p.startswith("--") and len(p) >= 3 and any(n.startswith(p) for n in nazvy if
                                                                       n.startswith("--")) for p in prep)


# Nastavení, kterým git spustí jiný program (pager, editor, ssh, alias, hooky, filtry, ovladače diffu a merge).
GIT_NASTAVENI_SPOUSTI = re.compile(
    r"^(core\.(pager|editor|sshcommand|hookspath|fsmonitor|askpass|gitproxy|alternaterefscommand)|pager\.|alias\."
    r"|sequence\.editor|credential\.|gpg\.|diff\..+\.(textconv|command)|merge\..+\.driver|filter\."
    r"|uploadpack\.|receive\.|remote\..+\.(uploadpack|receivepack|proxy)|protocol\.|url\.|include"
    r"|diff\.external|(diff|merge)tool\.|submodule\..+\.update|init\.templatedir|browser\.|web\.browser|man\.)", re.I)
# Proměnné prostředí se stejným účinkem (GIT_PAGER=x git log; review #312, kolo 3); PAGER a EDITOR jen u gitu.
GIT_PROMENNE = re.compile(r"GIT_(PAGER|EDITOR|SEQUENCE_EDITOR|SSH|SSH_COMMAND|EXTERNAL_DIFF|CONFIG\w*|ASKPASS"
                          r"|EXEC_PATH|TEMPLATE_DIR|PROXY_COMMAND)$", re.I)
PROMENNE_PROGRAMU = re.compile(r"(PAGER|EDITOR|VISUAL|LESSOPEN|LESSCLOSE)$", re.I)
# Přepínače podpříkazů, které spustí zadaný příkaz (--upload-pack, difftool -x, grep -O, archive --exec).
GIT_SPOUSTI = {"--upload-pack", "--receive-pack", "--exec", "--extcmd", "--open-files-in-pager", "--exec-path"}
# Neškodné hodnoty pageru a editoru (GIT_EDITOR=true git rebase --continue, -c core.pager=cat; review #312, kolo 4).
NESKODNY_PROGRAM = {"", "cat", "true", ":", "less", "more", "less -r", "less -fr"}
GIT_SPOUSTI_KRATKE = {"clone": "u", "ls-remote": "u", "difftool": "x", "grep": "O"}


def _git_spousti(pod, arg, globalni):
    """Spustí git přes přepínač nebo nastavení jiný program? Vrátí popis, nebo None."""
    for k, a in enumerate(globalni):
        hodnota = a[2:] if a.startswith("-c") and len(a) > 2 else globalni[k + 1] if a == "-c" and k + 1 < len(
            globalni) else a.split("=", 1)[1] if a.startswith("--config-env=") else globalni[k + 1] \
            if a == "--config-env" and k + 1 < len(globalni) else None
        if a.split("=", 1)[0] == "--exec-path" or hodnota and GIT_NASTAVENI_SPOUSTI.match(hodnota) and not (
                re.match(r"(core\.(pager|editor)|pager\.\w+|sequence\.editor)=", hodnota, re.I)
                and hodnota.split("=", 1)[1].strip().strip("'\"").lower() in NESKODNY_PROGRAM):
            return f"git s nastavením, které spouští jiný program ({hodnota or a})"
    if pod == "clone":
        for k, a in enumerate(arg):
            hodnota = a.split("=", 1)[1] if a.startswith("--config=") else arg[k + 1] if a in ("-c", "--config") \
                and k + 1 < len(arg) else a[2:] if a.startswith("-c") and len(a) > 2 else None
            if hodnota and GIT_NASTAVENI_SPOUSTI.match(hodnota):
                return f"git clone s nastavením, které spouští jiný program ({hodnota})"
    pozice = [a for a in arg if not a.startswith("-")]
    if pod == "config" and pozice[:1] not in (["get"], ["list"]) and any(GIT_NASTAVENI_SPOUSTI.match(a) for a in pozice) \
            and not any(a in ("--get", "--get-all", "--get-regexp", "-l", "--list", "--unset", "--show-origin")
                        for a in arg):
        return "git config s nastavením, které spouští jiný program (pager, editor, alias, hooky…)"
    if pod in ("clone", "init") and any(a.split("=", 1)[0] == "--template" for a in arg):
        return f"git {pod} --template (hooky ze šablony se spustí)"
    kratke = GIT_SPOUSTI_KRATKE.get(pod, "")
    for a in arg:
        if a.startswith("--") and any(n.startswith(a.split("=", 1)[0]) for n in GIT_SPOUSTI) and len(a.split("=")[0]) > 3 \
                or kratke and re.match(r"-[a-zA-Z]*" + kratke, a):
            return f"git {pod} {a.split('=', 1)[0]} spouští zadaný příkaz"
    return None


def _git_slova(slova, cwd):
    """Popis rizika příkazu git (slova za programem), nebo None. Push posuzuje riziko_pushe a vzory RIZIKOVE_PRIKAZY."""
    i = 0
    while i < len(slova) and slova[i][0].startswith("-"):
        i += 2 if slova[i][0] in GIT_HODNOTA else 1
    globalni = [s for s, _ in slova[:i]]
    if i >= len(slova):
        return None
    if slova[i][1]:
        return "příkaz git s podpříkazem v proměnné (nejde ověřit)"
    pod, arg = slova[i][0].lower(), [s for s, _ in slova[i + 1:]]
    prep = _prepinace(arg)
    pozice = [a for a in arg if not a.startswith("-")]
    if pod not in GIT_PROJDE:
        return f"git {pod} (bez potvrzení projde jen čtení a běžná vratná práce)"
    popis = _git_spousti(pod, arg, globalni)
    if popis:
        return popis
    # Podpříkazy, které spustí libovolný příkaz shellu (review #312): obsah se nedá ověřit tabulkou gitu.
    if pod == "bisect" and pozice[:1] == ["run"] or pod == "submodule" and "foreach" in pozice[:2] \
            or pod == "rebase" and _ma(prep, "-x", "--exec"):
        return f"git {pod} spouští příkaz shellu (bisect run, submodule foreach, rebase --exec)"
    if pod == "reset" and _ma(prep, "--hard"):
        return "zahození neuložených změn (git reset --hard)"
    if pod == "clean" and _ma(prep, "-f", "--force") and not _ma(prep, "-n", "--dry-run"):
        return "smazání nesledovaných souborů (git clean -f)"
    if pod == "restore" and (not _ma(prep, "-S", "--staged") or _ma(prep, "-W", "--worktree")):
        return "zahození neuložených změn (git restore)"
    if pod == "switch" and _ma(prep, "-f", "--force", "--discard-changes"):
        return "zahození neuložených změn (git switch -f / --discard-changes)"
    if pod == "stash" and pozice[:1] == ["clear"]:
        return "smazání všech uložených změn (git stash clear)"
    if pod == "worktree" and pozice[:1] == ["remove"] and _ma(prep, "-f", "--force"):
        return "smazání pracovní kopie i s neuloženými změnami (git worktree remove --force)"
    if pod == "reflog" and pozice[:1] in (["expire"], ["delete"]):
        return f"git reflog {pozice[0]} (maže záchrannou historii)"
    if pod == "rm" and _ma(prep, "-f", "--force") and not _ma(prep, "--cached"):
        return "smazání souborů i s neuloženými změnami (git rm -f)"
    if pod == "checkout":
        return _checkout(arg, prep, cwd)
    return None


def _checkout(arg, prep, cwd):
    """git checkout: přepnutí větve projde; obnova souborů (--, ., -f, -p, commit + soubor, existující soubor) ne."""
    if "--" in arg or "." in arg or _ma(prep, "-f", "--force", "-p", "--patch", "--ours", "--theirs", "-m", "--merge",
                                          "--overlay"):
        return "zahození neuložených změn (git checkout -- / -f / soubor)"
    if _ma(prep, "-b", "-B", "--orphan"):
        return None
    pozice = [a for a in arg if not a.startswith("-")]
    if len(pozice) > 1:
        return "zahození neuložených změn (git checkout <commit> <soubor> přepíše soubor)"
    if pozice and pozice[0] != "-" and cwd and re.search(r"[./\\*]", pozice[0]) \
            and os.path.exists(os.path.join(cwd, pozice[0])):
        return "zahození neuložených změn (git checkout <soubor> přepíše soubor)"
    return None


# Podpříkazy gh: (skupina, sloveso) nebo skupina celá. Projde čtení a vratná práce s issues, PR, štítky a běhy CI;
# ostatní (repo delete/edit/create, secret set, release, gist, extension install…) chce souhlas.
GH_CELE = {"search", "browse", "status", "help", "version", "completion", "co", "accessibility"}
GH_SLOVESA = {
    "pr": {"view", "list", "status", "diff", "checks", "create", "edit", "comment", "ready", "merge", "close",
           "reopen", "checkout", "review", "lock", "unlock", "update-branch"},
    "issue": {"view", "list", "status", "create", "edit", "comment", "close", "reopen", "pin", "unpin", "lock",
              "unlock", "develop"},
    "label": {"list", "create", "edit", "clone"},
    "run": {"view", "list", "watch", "download", "rerun", "cancel"},
    "workflow": {"view", "list", "enable"},  # run umí nasadit do produkce (review #312)
    "repo": {"view", "list", "clone", "fork", "set-default"},
    "release": {"view", "list", "download", "verify", "verify-asset"},
    "secret": {"list"}, "variable": {"list", "get"}, "gist": {"view", "list", "clone"}, "cache": {"list"},
    "ruleset": {"list", "view", "check"}, "auth": {"status", "setup-git", "login", "refresh", "switch"},
    "config": {"get", "list", "set", "clear-cache"}, "alias": {"list", "set", "delete", "import"},
    "extension": {"list", "search", "browse"}, "ext": {"list", "search", "browse"}, "ssh-key": {"list"},
    "gpg-key": {"list"}, "org": {"list"}, "project": {"list", "view", "field-list", "item-list"},
    "codespace": {"list", "view", "logs"}, "attestation": {"verify", "download", "trusted-root"},
    "agent-task": {"list", "view"},
}
GH_HODNOTA = {"-R", "--repo", "--hostname"}


def _gh_slova(slova):
    """Popis rizika příkazu gh (slova za programem), nebo None."""
    pozice, i = [], 0
    while i < len(slova) and len(pozice) < 2:
        s, prom = slova[i]
        if s.startswith("-"):
            i += 2 if s in GH_HODNOTA else 1
            continue
        pozice.append((s.lower(), prom, i))
        i += 1
    if not pozice:
        return None
    if pozice[0][1]:
        return "příkaz gh s podpříkazem v proměnné (nejde ověřit)"
    skupina = pozice[0][0]
    if skupina == "api":
        return _gh_api_slova(slova[pozice[0][2] + 1:])
    if skupina in GH_CELE:
        return None
    sloveso = pozice[1][0] if len(pozice) > 1 else ""
    if skupina == "pr" and sloveso == "merge" and any(s.split("=")[0] == "--admin" for s, _ in slova):
        return "sloučení PR mimo povinné kontroly (gh pr merge --admin)"
    if skupina == "auth" and any(s.split("=")[0] in ("-t", "--show-token") or re.fullmatch(r"-[a-zA-Z]*t[a-zA-Z]*", s)
                                 for s, _ in slova):
        return "gh auth s výpisem tokenu (-t, --show-token)"
    if skupina == "repo" and sloveso == "edit":  # nastavení repa je vratné; zveřejnění ne (#275, nález 3)
        return "změna viditelnosti repozitáře (gh repo edit --visibility)" if any(
            s.split("=")[0] == "--visibility" for s, _ in slova) else None
    if skupina in GH_SLOVESA and (sloveso in GH_SLOVESA[skupina] or not sloveso):
        return None
    return f"gh {skupina} {sloveso}".rstrip() + " (bez potvrzení projde jen čtení a vratná práce s issues, PR a CI)"


# Kopie, přesun a rozbalení do chráněné složky (audit Brixyy/agent-kit#275, krok 4): cíl „.“ nebo složka bez názvu
# souboru (cd hooks && cp x .), robocopy, xcopy, tar a unzip. Chráněná je složka s pojistkou nebo hooks.json
# (hooks agent-kitu, ~/.agents/hooks) a složka .agents; cíl s názvem vlastní kontroly hlídají vzory RIZIKOVE_PRIKAZY.
KOPIE = {"cp", "copy", "cpi", "copy-item", "mv", "move", "move-item", "mi", "ln", "install", "rsync", "xcopy",
         "robocopy", "tar", "unzip", "expand-archive", "7z", "bsdtar"}
CD = {"cd", "chdir", "pushd", "set-location", "sl", "push-location"}
KOPIE_HODNOTA = {"-t", "--target-directory", "-destination", "-destinationpath", "-d", "-C", "--directory", "-o",
                 "-f", "--file", "-m", "-g", "-S", "--suffix", "-e", "--exclude", "--include", "-literalpath",
                 "-path", "-filter", "-include", "-exclude"}


def chranena_slozka(cesta):
    """Složka s pojistkou, spouštěčem nebo hooks.json, nebo složka .agents."""
    cesta = os.path.normpath(cesta)
    if os.path.basename(cesta).lower() == ".agents":
        return True
    return any(os.path.exists(os.path.join(cesta, n)) for n in ("pojistka.py", "hooks.json", "spust.sh"))


def _cile_kopie(jmeno, slova):
    """Cíle zápisu příkazu kopie (seznam slov); None = cíl je aktuální složka."""
    pozice, cile, mod, i = [], [], "", 0
    while i < len(slova):
        s, _ = slova[i]
        mala = s.lower()
        nazev, rovna, za = s.partition("=") if s.startswith("--") else s.partition(":") if jmeno in (
            "copy-item", "cpi", "move-item", "mi", "expand-archive") else (s, "", "")
        if jmeno in ("tar", "bsdtar") and i == 0 and re.fullmatch(r"-?[a-zA-Z]+", s) and not s.startswith("--"):
            mod = s.lstrip("-")
            if "f" in mod and i + 1 < len(slova):
                pozice.append(("-f", slova[i + 1][0]))
                i += 1
        elif nazev.lower() in ("-t", "--target-directory", "-destination", "-destinationpath") or (
                jmeno == "unzip" and s == "-d") or (jmeno in ("tar", "bsdtar") and nazev in ("-C", "--directory")) or (
                jmeno == "7z" and s.startswith("-o")):
            cile.append(za if rovna else s[2:] if jmeno == "7z" else slova[i + 1][0] if i + 1 < len(slova) else "")
            i += 0 if rovna or jmeno == "7z" else 1
        elif jmeno in ("tar", "bsdtar") and nazev in ("-f", "--file"):
            pozice.append(("-f", za if rovna else slova[i + 1][0] if i + 1 < len(slova) else ""))
            i += 0 if rovna else 1
        elif s.startswith("-") or jmeno in ("robocopy", "xcopy") and s.startswith("/"):
            if mala in KOPIE_HODNOTA and not rovna:
                i += 1
            if jmeno in ("tar", "bsdtar") and not s.startswith("--"):
                mod += s.lstrip("-")
        else:
            pozice.append(("", s))
        i += 1
    if jmeno in ("tar", "bsdtar"):
        if "c" in mod or "r" in mod or "u" in mod:  # tar -cf cíl: archiv je zápis
            return [c for d, c in pozice if d == "-f"]
        return cile or None if "x" in mod or "--extract" in mod else cile
    if jmeno in ("unzip", "7z"):
        return cile or None
    holo = [c for d, c in pozice if not d]
    if cile:
        return cile
    if jmeno == "robocopy":
        return holo[1:2] or None
    if jmeno == "expand-archive":
        return holo[1:2] or None
    if len(holo) >= 2 or jmeno in ("ln", "install") and holo:
        return holo[-1:]
    if jmeno in ("xcopy", "copy", "cpi", "copy-item", "move", "move-item", "mi") and len(holo) == 1:
        return None  # copy x bez cíle kopíruje do aktuální složky
    return []


def kopie_riziko(seznam, cwd):
    """Popis rizika kopie do chráněné složky, nebo None. Sleduje cd v témže příkazu."""
    slozka = cwd or os.getcwd()
    for p in seznam:
        if not p.slova:
            continue
        jmeno = nazev_programu(p.slova[0][0])
        if jmeno in CD and p.argumenty and not p.argumenty[0][1]:
            slozka = os.path.join(slozka, os.path.expanduser(p.argumenty[0][0]))
            continue
        if jmeno not in KOPIE:
            continue
        cile = _cile_kopie(jmeno, p.argumenty)
        for cil in [None] if cile is None else cile:
            cesta = slozka if cil is None else os.path.join(slozka, os.path.expanduser(cil))
            if cil is not None and re.search(r"[$%`]", cil):
                continue
            try:
                # Soubor jiného jména do .agents projde (.agents/jiny.json); do složky hooků ne.
                if chranena_slozka(cesta) or cil is not None and not os.path.isdir(cesta) \
                        and os.path.basename(os.path.dirname(os.path.normpath(cesta))).lower() != ".agents" \
                        and chranena_slozka(os.path.dirname(cesta)):
                    return f"úprava pojistky nebo hooků ({jmeno} do chráněné složky)"
            except (OSError, ValueError):
                return f"úprava pojistky nebo hooků ({jmeno}; cíl nejde ověřit)"
    return None


def _jmena(slovo):
    """Možné názvy programu: i zápis po kouskách se zpětným lomítkem (g\\h → gh), který shell spojí."""
    jmena = {nazev_programu(slovo)}
    if "\\" in slovo and "/" not in slovo:
        jmena.add(nazev_programu(slovo.replace("\\", "")))
    return jmena


def _jen_ssh(promenna, hodnota):
    """GIT_SSH_COMMAND="ssh -i klíč -o …" (běžné nastavení klíče) projde; ProxyCommand a LocalCommand spouští program."""
    return promenna.upper() in ("GIT_SSH_COMMAND", "GIT_SSH") and bool(
        re.fullmatch(r"(\S*[\\/])?ssh(\.exe)?(\s+[^;&|`$()<>]*)?", hodnota.strip(), re.I)) and not re.search(
        r"(proxy|local)command|permitlocalcommand|knownhostscommand|match\s+exec", hodnota, re.I)


def tabulka_riziko(seznam, cwd=None):
    """Rozbor po příkazech (audit Brixyy/agent-kit#275, krok 4): git, gh, vercel, railway, curl a spol., mazání a find.
    Vrátí popis rizika, nebo None."""
    for p in seznam:
        if p.skryty:
            return "příkaz, jehož obsah pojistka nevidí (eval nebo iex s proměnnou, -EncodedCommand)"
        if not p.slova:
            continue
        slova = p.argumenty
        jmena = _jmena(p.slova[0][0])
        nastavene = list(p.prirazeni)
        if jmena & {"export", "declare", "typeset", "set", "setx", "set-item", "set-variable"}:
            nastavene += [(re.sub(r"^(env:|\$env:)", "", s.split("=", 1)[0], flags=re.I), s.partition("=")[2])
                          for s, _ in slova if not s.startswith("-")]
        for promenna, hodnota in nastavene:
            if (GIT_PROMENNE.match(promenna) or "git" in jmena and PROMENNE_PROGRAMU.match(promenna)) \
                    and not _jen_ssh(promenna, hodnota) and not (re.search(r"PAGER|EDITOR|VISUAL", promenna, re.I)
                                                                 and hodnota.strip().lower() in NESKODNY_PROGRAM):
                return f"proměnná {promenna}, kterou git spustí jiný program"
        for jmeno in jmena:
            popis = None
            if jmeno == "git":
                popis = _git_slova(slova, cwd)
            elif jmeno == "gh":
                popis = _gh_slova(slova)
            elif jmeno in ("vercel", "railway"):
                popis = _cli_slova(jmeno, slova)
            elif jmeno in ("curl", "wget", "invoke-restmethod", "irm", "invoke-webrequest", "iwr"):
                popis = _http_slova(jmeno, slova)
            elif jmeno in MAZE:
                popis = _mazani_slova(jmeno, slova, p.z_roury)
            elif jmeno == "find":
                popis = _find_slova(slova)
            if popis:
                return popis
    return None


# Správa Cloudroomu přes room-cli (Brixyy/agent-kit, revize 2. 12. 2026): Loops, instrukce agentů, nastavení cloudu
# a pluginů a archivace cizího vlákna chtějí souhlas. Volá se i přes $ROOM_CLI, $env:ROOM_CLI_CMD nebo cestu
# k programu. Projde: room-cli secret request, vlákna (spawn, wait, …), loop pause/resume/run/show, wake
# a jednorázová kontrola loop create --at/--in (Brixyy/agent-kit#155).
ROOM_VOLANI = _volani(r"(?P<nazev>room-cli|\$\{?(env:)?ROOM_CLI(_CMD)?\}?)(\.cmd|\.exe)?")
ROOM_HODNOTA = {"--project", "--provider", "--model", "--name", "--cron", "--timezone", "--at", "--in", "--prompt",
                "--prompt-file", "--priority", "--script", "--script-file", "--host", "--agent", "--reasoning",
                "--every"}
LOOP_SE_SOUHLASEM = {"--cron", "--every", "--webhook", "--template", "--script", "--script-file", "--jev", "--act", "--act-file"}
CAS_ROOM_CLI_S = 2  # jeden dotaz na Cloudroom
CAS_ROOM_CLI_CELKEM_S = 3  # všechny dotazy jednoho rozboru dohromady (rozbor má limit 6 s, vypršení by znamenalo zákaz)
MRTVY_BUDIK_PO_MS = 60 * 60 * 1000  # mrtvý budík jde smazat bez potvrzení až hodinu po přeskočeném běhu (#199)
_room_cli = {"konec": None, "odpovedi": {}}


def _room_cli_json(argumenty):
    """Odpověď room-cli jako JSON, nebo None (program není k dispozici, selhal nebo nestihl).
    Odpovědi se pamatují po dobu rozboru a všechny dotazy sdílejí společný časový rozpočet."""
    klic = tuple(argumenty)
    if klic in _room_cli["odpovedi"]:
        return _room_cli["odpovedi"][klic]
    program = program_room_cli()
    if _room_cli["konec"] is None:
        _room_cli["konec"] = time.monotonic() + CAS_ROOM_CLI_CELKEM_S
    zbyva = min(CAS_ROOM_CLI_S, _room_cli["konec"] - time.monotonic())
    odpoved = None
    if program and zbyva > 0:
        try:
            proces = subprocess.Popen([program, *argumenty, "--json"], stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      start_new_session=(os.name != "nt"))
            try:
                vystup, _ = proces.communicate(timeout=zbyva)
                odpoved = json.loads(vystup.decode("utf-8", "replace")) if proces.returncode == 0 else None
            except subprocess.TimeoutExpired:
                zabij_strom(proces, cas=2)
                try:
                    proces.communicate(timeout=1)
                except (subprocess.TimeoutExpired, OSError):
                    pass
        except (OSError, ValueError):
            odpoved = None
    _room_cli["odpovedi"][klic] = odpoved
    return odpoved


def _loop_show(id_loopu, projekt):
    """Loop jako slovník z room-cli loop show, nebo None. Proměnná s projektem tohoto vlákna ($ROOM_PROJECT_ID,
    ${ROOM_PROJECT_ID}, $env:ROOM_PROJECT_ID) se dosadí; jiná proměnná se nerozvine a Loop se nenajde (#155).
    Jeden dotaz (živé room-cli 3. 12. 2026, #201): místní Loop chce --project, bez něj „Missing required option
    --project“; cloudový se najde s jakýmkoli --project i bez něj. Bez známého projektu se tak najde jen cloudový."""
    if not id_loopu:
        return None
    if projekt and re.fullmatch(r"\$(\{(env:)?ROOM_PROJECT_ID\}|(env:)?ROOM_PROJECT_ID)", projekt):
        projekt = None
    projekt = projekt or os.environ.get("ROOM_PROJECT_ID")
    loop = _room_cli_json(["loop", "show", id_loopu, *(["--project", projekt] if projekt else [])])
    return loop if isinstance(loop, dict) else None


def _mrtvy_budik(loop, id_loopu):
    """True, jen když poslední běh místního Loopu (room-cli loop runs) byl přeskočen, protože jeho cílové vlákno
    je archivované, a skončil aspoň před hodinou (#199). Tvar dat z živého room-cli 3. 12. 2026: běh má status
    `skipped`, skipReason „target thread thr_… is archived“ a časy v ms; co nesedí nebo chybí, je False."""
    vykon, projekt = loop.get("execution"), loop.get("projectId")
    cil = vykon.get("targetThreadId") if isinstance(vykon, dict) else None
    if not (isinstance(cil, str) and cil and isinstance(projekt, str) and projekt):
        return False
    behy = _room_cli_json(["loop", "runs", id_loopu, "--project", projekt, "--limit", "1"])
    behy = behy.get("runs") if isinstance(behy, dict) else None
    beh = behy[0] if isinstance(behy, list) and behy and isinstance(behy[0], dict) else {}
    konec = beh.get("finishedAt")
    return (beh.get("status") == "skipped" and beh.get("skipReason") == f"target thread {cil} is archived"
            and beh.get("startedAt") == loop.get("lastRunAt") and type(konec) is int
            and time.time() * 1000 - konec >= MRTVY_BUDIK_PO_MS)


def _pozastaveny_budik(loop):
    """True, jen když místní jednorázový Loop Cloudroom pozastavil kvůli archivovanému vláknu dřív, než běžel
    (`pause.reason` archived, žádný běh), a jeho čas spuštění je aspoň hodinu pryč (Brixyy/asistent#633, krok 6).
    Tvar z živého room-cli loop show (auto_3bttwafezhm, 12. 12. 2026); co nesedí nebo chybí, je False."""
    pauza, spustit = loop.get("pause"), loop.get("trigger", {}).get("runAt")
    return (isinstance(pauza, dict) and pauza.get("reason") == "archived" and loop.get("enabled") is False
            and type(loop.get("runCount")) is int and loop["runCount"] == 0 and "lastRunAt" in loop
            and loop["lastRunAt"] is None and loop.get("lastRunStatus") is None and type(spustit) is int
            and time.time() * 1000 - spustit >= MRTVY_BUDIK_PO_MS)


def _probehly_jednorazovy_loop(id_loopu, projekt):
    """True, jen když Loop je jednorázový, už nepoběží a poslední běh uspěl (smazat ho je úklid), nebo je to místní
    mrtvý budík (poslední běh přeskočen kvůli archivovanému cílovému vláknu, aspoň před hodinou, #199, nebo budík
    pozastavený kvůli archivovanému vláknu bez jediného běhu, aspoň hodinu po plánovaném čase).
    Místní Loop (`trigger`, camelCase) i cloudový (plochý JSON, snake_case); co nejde zjistit, je False.
    Cloudový Loop stav ani důvod přeskočení běhu nehlásí, mrtvý budík proto platí jen pro místní."""
    loop = _loop_show(id_loopu, projekt)
    if loop is None:
        return False
    spoust = loop.get("trigger")
    if isinstance(spoust, dict):  # místní
        if not (spoust.get("triggerType") == "once" and loop.get("nextRunAt") is None):
            return False
        if loop.get("lastRunAt") is None:
            return _pozastaveny_budik(loop)
        if loop.get("lastRunStatus") == "succeeded":
            return not loop.get("lastError")
        return loop.get("lastRunStatus") == "skipped" and _mrtvy_budik(loop, id_loopu)
    return (loop.get("cron") is None and loop.get("run_at") is not None and loop.get("next_run_at") is None  # cloudový
            and loop.get("last_run_at") is not None and not loop.get("last_error") and not loop.get("failures"))


def _deti_vlakna():
    """ID dětí tohoto vlákna, nebo None (nejde zjistit)."""
    vlastni = os.environ.get("ROOM_THREAD_ID")
    deti = vlastni and _room_cli_json(["thread", "list", "--parent-thread", vlastni, "--include-archived", "--include-hidden"])
    return {d.get("id") for d in deti if isinstance(d, dict)} if isinstance(deti, list) else None


def _cizi_vlakno(id_vlakna):
    """True, jen když jde ověřit, že vlákno není tohle ani jeho dítě. Co nejde rozlišit, projde (archivace je vratná)."""
    if id_vlakna == os.environ.get("ROOM_THREAD_ID"):
        return False
    deti = _deti_vlakna()
    return deti is not None and id_vlakna not in deti and not _predchudce_z_rutiny(id_vlakna)


def _predchudce_z_rutiny(id_vlakna):
    """True, jen když vlákno založil dřívější běh opakované rutiny, jejíž poslední běh je toto vlákno: koordinátor
    dne archivuje včerejšího koordinátora (skill koordinator, Převzetí; Brixyy/asistent, 12. 12. 2026).
    Tvar z živého room-cli loop list a loop runs (auto_hijpr_bwvro, 12. 12. 2026); co nesedí nebo chybí, je False."""
    vlastni, projekt = os.environ.get("ROOM_THREAD_ID"), os.environ.get("ROOM_PROJECT_ID")
    loopy = vlastni and projekt and _room_cli_json(["loop", "list", "--project", projekt])
    if not isinstance(loopy, list):
        return False
    for loop in loopy:
        if not (isinstance(loop, dict) and loop.get("lastRunThreadId") == vlastni and isinstance(loop.get("id"), str)
                and isinstance(loop.get("trigger"), dict) and loop["trigger"].get("triggerType") != "once"):
            continue
        behy = _room_cli_json(["loop", "runs", loop["id"], "--project", projekt, "--limit", "3"])
        behy = behy.get("runs") if isinstance(behy, dict) else None
        vlakna = [b.get("threadId") for b in behy if isinstance(b, dict)] if isinstance(behy, list) else []
        if vlastni in vlakna and id_vlakna in vlakna[vlakna.index(vlastni) + 1:]:
            return True
    return False


def _budik_vlastniho_vlakna(id_loopu, projekt):
    """True, jen když Loop je místní jednorázový budík agenta (room-cli wake, `origin: agent`) a jde ověřit, že míří
    do tohoto vlákna nebo jeho dítěte; i neproběhlý. Koordinátor ho před archivací dítěte převádí na samostatnou
    kontrolu (#155). Loop založený uživatelem nebo bez pole origin je False."""
    loop = _loop_show(id_loopu, projekt)
    if not loop or loop.get("origin") != "agent":
        return False
    spoust = loop.get("trigger")
    vykon = loop.get("execution")
    cil = vykon.get("targetThreadId") if isinstance(vykon, dict) else None
    if not (isinstance(spoust, dict) and spoust.get("triggerType") == "once" and isinstance(cil, str) and cil):
        return False
    if os.environ.get("ROOM_THREAD_ID") and cil == os.environ.get("ROOM_THREAD_ID"):
        return True
    deti = _deti_vlakna()
    return deti is not None and cil in deti


def room_riziko(text):
    """Popis rizika příkazu room-cli, který spravuje Cloudroom, nebo None."""
    # Značka heredocu není konec příkazu: argumenty za <<EOF na stejném řádku patří k příkazu (review #170).
    text = _bez_presmerovani(text).replace("<<HEREDOC", " " * len("<<HEREDOC"))
    maskovany = _maskuj(text)
    for m in ROOM_VOLANI.finditer(maskovany):
        konec = _konec_prikazu(maskovany, m.end())
        slova = _slova(text[m.end():konec])
        # Čistý konec: konec textu, ; & | nebo nový řádek bez pokračování (\ na konci). Za < > ` ) může pokračovat
        # tentýž příkaz (2>err.log --cron …, $(…) --cron …), tam rozbor nevidí všechny přepínače (review #176).
        cisty_konec = konec == len(maskovany) or maskovany[konec] in ";&|" or (
            maskovany[konec] == "\n" and not maskovany[m.end():konec].rstrip(" \t\r").endswith("\\"))
        pozice, prepinace, projekt, prom_prepinac, i = [], set(), None, False, 0
        napoveda = oddelovac = False
        while i < len(slova):
            s, prom = slova[i]
            if s == "--":
                oddelovac = True
            # Nápověda je jen celé slovo --help / -h před `--` a mimo hodnotu přepínače: `--help=1` room-cli
            # nebere jako nápovědu a příkaz provede, `-- --help` je argument (review PR #211).
            if s in ("--help", "-h") and not prom and not oddelovac:
                napoveda = True
            if s.startswith("-") and len(s) > 1:
                nazev, _, hodnota = s.partition("=")
                prepinace.add(nazev)
                prom_prepinac = prom_prepinac or bool(re.search(r"[$`]", nazev))
                if nazev in ROOM_HODNOTA and not hodnota and i + 1 < len(slova):
                    hodnota = slova[i + 1][0]
                    i += 1
                if nazev == "--project":
                    projekt = hodnota
            else:
                pozice.append((s, prom))
            i += 1
        if any(prom for _, prom in pozice[:2]):
            return "příkaz room-cli s proměnnou (nejde ověřit, že nespravuje Cloudroom)"
        p = [s for s, _ in pozice]
        if p[:1] == ["automation"]:
            p[0] = "loop"
        # Nápověda jen vypisuje (room-cli loop create --help): pojistka ji nezastaví, jinak agenta odradí od správné
        # cesty (jednorázový Loop) k budíku ve vlákně (audit budíků 4. 12. 2026).
        if napoveda and cisty_konec and not prom_prepinac:
            continue
        # Jednorázová kontrola agentem (--at/--in) projde (uživatel 2. 12. 2026, Brixyy/agent-kit#155); opakovaný,
        # webhook, šablona a skript chtějí souhlas. Proměnná mimo hodnotu známého přepínače může skrývat --cron.
        # Drobná změna existujícího Loopu (loop update: zadání, čas, model) projde (#166); přepnutí na opakovaný,
        # webhook nebo skript chce souhlas, jinak by šla jednorázová kontrola bez ptaní změnit na rutinu (review #176).
        opakovani = (prepinace & LOOP_SE_SOUHLASEM or prom_prepinac or not cisty_konec
                     or any(prom for _, prom in pozice[2:]))
        if p[:2] == ["loop", "create"]:
            if prepinace & {"--at", "--in"} and not opakovani:
                continue
            return "založení opakovaného Loopu nebo Loopu se skriptem (room-cli loop create; jednorázová kontrola --at/--in projde)"
        if p[:2] == ["loop", "update"] and opakovani:
            return "změna Loopu na opakovaný, webhook nebo skript (room-cli loop update; zadání, čas a model projdou)"
        if p[:2] == ["loop", "delete"]:
            if len(p) > 2 and not any(prom for _, prom in pozice[2:]) and all(
                    _probehly_jednorazovy_loop(i, projekt) or _budik_vlastniho_vlakna(i, projekt) for i in p[2:]):
                continue
            return ("smazání Loopu (room-cli loop delete; proběhlý jednorázový, budík archivovaného vlákna hodinu"
                    " po přeskočeném běhu a budík vlastního vlákna či dítěte projdou)")
        if p[:1] == ["instructions"] and p[1:2] and p[1] in ("set", "clear", "set-rule", "clear-rule"):
            return f"změna instrukcí agentů v Cloudroomu (room-cli instructions {p[1]})"
        if p[:3] == ["cloud", "setup", "set"]:
            return "změna skriptu cloudu (room-cli cloud setup set)"
        if p[:2] == ["plugin", "config"] and len(p) > 3 and p[3] in ("set", "unset"):
            return f"změna nastavení pluginu Cloudroomu (room-cli plugin config … {p[3]})"
        if p[:2] == ["thread", "archive"]:
            # I při --self se kontrolují všechna výslovně uvedená ID; proměnnou nejde rozlišit, ta projde.
            if any(_cizi_vlakno(s) for s, prom in pozice[2:] if not prom):
                return ("archivace cizího vlákna (room-cli thread archive; --self, vlastní děti a předchůdce"
                        " z téže rutiny projdou)")
    return None


# Push bez výslovné cílové větve (git push, git push -u origin HEAD) jde do aktuální větve; tu zjistí
# git ve složce příkazu (cwd, cd …, git -C …). --all a --mirror pošlou i main (Brixyy/agent-kit#123).
HLAVNI_VETVE = ("main", "master")
CD_VOLANI = re.compile(r"(?:^|(?<=[;&|(\n{]))[ \t]*(?:cd|chdir|pushd|Set-Location|sl|Push-Location)(?=[ \t]|$)",
                       re.I | re.M)
GIT_PUSH = re.compile(
    r"(?<![\w./\\-])(?:[\"']?\S*[\\/])?git(?:\.exe)?[\"']?(?P<prep>(?:\s+(?:-C|-c|--git-dir|--work-tree|--namespace"
    r"|--super-prefix|--config-env|--attr-source)(?:\s+|=)" + HODNOTA + r"|\s+--?[\w-]+(?:=" + HODNOTA + r")?)*)"
    r"\s+(?P<podprikaz>push|branch)(?=[\s;&|)<>]|$)",
    re.I,
)
PUSH_HODNOTA = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
# Složku nebo cíl pushe mění i prostředí a nastavení: popd, env -C, GIT_DIR=…, git -c push.default=… (review #131).
PUSH_NEZNAMA = re.compile(r"(?<![\w-])(popd|Pop-Location)\b|(?<![\w-])env\s+(-C|--chdir)\b|\bGIT_(DIR|WORK_TREE)=", re.I)
PUSH_NASTAVENI = re.compile(r"^(push\.|remote\.|branch\.|include\.|includeif\.)", re.I)


def _v_podshellu(maskovany, od, do):
    """True: cd na pozici od je v podshellu ( … ), který se před do zavřel (složku pushe nemění).
    None: závorky nesedí (echo ')', case x in x) …), složka pushe nejde určit (review #131). Jinak False."""
    pred = maskovany[:od].count("(") - maskovany[:od].count(")")
    hloubka, nejmene = pred, pred
    for znak in maskovany[od:do]:
        hloubka += (znak == "(") - (znak == ")")
        nejmene = min(nejmene, hloubka)
    if nejmene < 0 or pred < 0:
        return None
    return nejmene < pred


def _pushe_textu(text):
    text = _bez_presmerovani(text)
    maskovany = _maskuj(text)
    vysledek = []
    for m in GIT_PUSH.finditer(maskovany):
        slozky = []
        neznama = bool(PUSH_NEZNAMA.search(maskovany, 0, m.start()))
        for c in CD_VOLANI.finditer(maskovany, 0, m.start()):
            podshell = _v_podshellu(maskovany, c.end(), m.start())
            if podshell is None:
                neznama = True
            if podshell is not False:
                continue
            arg = [s for s in _slova(text[c.end():_konec_prikazu(maskovany, c.end())]) if not s[0].startswith("-")]
            slozky.append(list(arg[0]) if arg else ["~", False])
        prep = _slova(text[m.start("prep"):m.end("prep")])
        for i, (s, prom) in enumerate(prep):
            if s == "-C" and i + 1 < len(prep):
                slozky.append(list(prep[i + 1]))
            elif s.split("=", 1)[0] in ("--git-dir", "--work-tree"):
                neznama = True
            elif s == "-c" and i + 1 < len(prep) and PUSH_NASTAVENI.match(prep[i + 1][0]):
                neznama = True
        args = _slova(text[m.end():_konec_prikazu(maskovany, m.end())])
        if m.group("podprikaz").lower() == "branch":
            vetve = _smazani_vetvi(args)
            if vetve is not None:
                vysledek.append({"vetve": vetve, "slozky": slozky, "neznama": neznama})
            continue
        vzdaleny, refspecy, vse, tagy, i = None, [], False, False, 0
        while i < len(args):
            s, prom = args[i]
            if s in ("--all", "--mirror", "--branches"):
                vse = True
            elif s == "--tags":
                tagy = True
            elif s in PUSH_HODNOTA:
                i += 1
            elif s.startswith("-"):
                pass
            elif vzdaleny is None:
                vzdaleny = s
            else:
                refspecy.append((s, prom))
            i += 1
        if vse:
            vysledek.append({"popis": "push všech větví včetně main (git push --all / --mirror)"})
            continue
        if any(prom or "\\" in r for r, prom in refspecy):
            vysledek.append({"popis": "push do větve z proměnné (nejde ověřit, že nejde do main/master)"})
            continue
        if any(r.lstrip("+") == ":" or "*" in r for r, _ in refspecy):
            vysledek.append({"popis": "push více větví najednou (git push origin : nebo vzor s *)"})
            continue
        cile = [r.lstrip("+").split(":", 1)[-1] for r, _ in refspecy]
        if any(re.sub(r"^refs/heads/", "", c) in HLAVNI_VETVE for c in cile):
            vysledek.append({"popis": "push do main/master"})
            continue
        if any(c in ("HEAD", "@") for c in cile) or not refspecy and not tagy:
            vysledek.append({"slozky": slozky, "neznama": neznama, "vychozi": not refspecy})
    return vysledek


def _smazani_vetvi(args):
    """Větve, které git branch smaže násilím (-D, -d -f, --delete --force), jako [(název, proměnná)], jinak None.
    Smazání bez síly (-d) git sám odmítne u nesloučené větve; vzdálené sledovací větve (-r) jdou znovu stáhnout."""
    smazat = sila = vzdalene = False
    nazvy = []
    for s, prom in args:
        if s.startswith("--"):
            smazat |= s == "--delete"
            sila |= s == "--force"
            vzdalene |= s == "--remotes"
        elif s.startswith("-") and len(s) > 1:
            smazat |= "d" in s or "D" in s
            sila |= "D" in s or "f" in s
            vzdalene |= "r" in s
        else:
            nazvy.append((s, prom))
    return nazvy if smazat and sila and not vzdalene else None


def pushe_k_overeni(prikaz):
    """Pushe, jejichž cíl závisí na aktuální větvi, a násilná smazání lokálních větví (nebo hotový popis rizika);
    ověří je riziko_pushe ve složce příkazu."""
    if not re.search(r"push|branch", prikaz, re.I):
        return []
    vnejsi = bez_heredocu(prikaz)
    pushe = _pushe_textu(vnejsi)
    # bash -c 'git push' za cd …: vnitřní text o složce neví, proto se složka bere jako neznámá.
    meni_slozku = bool(CD_VOLANI.search(_maskuj(vnejsi)) or PUSH_NEZNAMA.search(vnejsi))
    for text in obsah_spusteni(prikaz):
        pushe += [dict(p, neznama=True) if meni_slozku and "slozky" in p else p for p in _pushe_textu(text)]
    return pushe


def _git(slozka, *args, cas=1.0):
    v = spust(["git", "-C", slozka, *args], max(0.1, cas))
    return v.strip() if v is not None else None


def _slozka(cesta, zaklad):
    if cesta == "~" or cesta.startswith(("~/", "~\\")):
        cesta = os.path.expanduser(cesta)
    if os.name == "nt":
        cesta = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:", cesta)  # Git Bash: /c/Users → C:/Users
    return os.path.normpath(os.path.join(zaklad, cesta))


def _vychozi_vetev(slozka, konec_casu):
    vychozi = _git(slozka, "rev-parse", "--abbrev-ref", "origin/HEAD", cas=konec_casu - time.monotonic())
    if vychozi and vychozi != "origin/HEAD":
        return vychozi
    for kandidat in ("origin/main", "origin/master", "main", "master"):
        if _git(slozka, "rev-parse", "--verify", "--quiet", kandidat + "^{commit}", cas=konec_casu - time.monotonic()):
            return kandidat
    return None


def riziko_smazani_vetvi(slozka, vetve, konec_casu):
    """git branch -D smí bez potvrzení jen větev, jejíž obsah je ve výchozí větvi: sloučení do výchozí větve
    nic nezmění (git merge-tree), i po squash sloučení. Tak to chce úklid (global/podrobnosti/uklid.md)."""
    vychozi = _vychozi_vetev(slozka, konec_casu)
    if vychozi is None:
        return "smazání lokální větve (git branch -D), výchozí větev nejde zjistit"
    strom = _git(slozka, "rev-parse", vychozi + "^{tree}", cas=konec_casu - time.monotonic())
    for nazev, prom in vetve:
        if prom:
            return "smazání lokální větve z proměnné (nejde ověřit, že je sloučená)"
        if nazev in HLAVNI_VETVE or nazev == vychozi.split("/")[-1]:
            return f"smazání lokální větve {nazev} (výchozí větev)"
        if time.monotonic() > konec_casu:
            return "příliš mnoho větví ke smazání k ověření"
        sloucena = _git(slozka, "merge-tree", "--write-tree", vychozi, nazev, cas=konec_casu - time.monotonic())
        if not strom or not sloucena or sloucena.splitlines()[0] != strom:
            return (f"smazání lokální větve {nazev}, jejíž obsah není ve výchozí větvi {vychozi} (git branch -D); "
                    "je-li PR sloučené, spusť nejdřív git fetch a zkus znovu")
    return None


def riziko_pushe(pushe, cwd):
    """Popis rizika pro push, který jde do aktuální větve, když je jí main/master, a pro násilné smazání
    nesloučené lokální větve, nebo None. Každá složka se ověří jednou; ověřování má strop CAS_PUSHU_S,
    aby hook stihl svůj limit (review #131)."""
    konec_casu, overene = time.monotonic() + CAS_PUSHU_S, set()
    for p in pushe:
        if p.get("popis"):
            return p["popis"]
        akce = "smazání větve" if "vetve" in p else "push bez cílové větve"
        if p.get("neznama"):
            return f"{akce} se složkou nebo cílem z prostředí (nejde ověřit větev)"
        slozka = cwd
        for cesta, prom in p.get("slozky", []):
            if prom or cesta == "-":
                return f"{akce} ze složky, kterou nejde zjistit (proměnná, cd -)"
            slozka = _slozka(cesta, slozka)
        if "vetve" in p:
            popis = riziko_smazani_vetvi(slozka, p["vetve"], konec_casu)
            if popis:
                return popis
            continue
        if (slozka, p.get("vychozi")) in overene:
            continue
        if time.monotonic() > konec_casu:
            return "příliš mnoho pushů bez cílové větve k ověření"
        overene.add((slozka, p.get("vychozi")))
        vetev = _git(slozka, "rev-parse", "--abbrev-ref", "HEAD", cas=konec_casu - time.monotonic())
        if vetev is None:
            return "push bez cílové větve, aktuální větev nejde zjistit (mimo repozitář nebo bez commitu)"
        if vetev in HLAVNI_VETVE:
            return f"push do {vetev} (aktuální větev; push bez cílové větve jde do ní)"
        if p.get("vychozi"):
            cil = _git(slozka, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{push}",
                       cas=konec_casu - time.monotonic())
            if cil and cil.split("/", 1)[-1] in HLAVNI_VETVE:
                return f"push do {cil} (nastavený cíl pushe aktuální větve)"
    return None

# Sloučení PR jen se zeleným CI (Brixyy/asistent#633, krok 4): 12 ze 140 PR asistenta se sloučilo bez zeleného CI
# (Brixyy/asistent#604 ve stejné sekundě, kdy CI startovalo; #551 po červeném). Ochranu větve tarif Free v soukromých
# repech neumí, proto gh pr merge (i gh api …/pulls/N/merge a MCP merge_pull_request) pustí pojistka, jen když
# gh pr checks vrací aspoň jednu kontrolu pass a žádnou jinou než pass nebo skipping (samé skipping je běh z konceptu,
# global/podrobnosti/riziko-a-slouceni.md, Sloučení PR, bod 2). Repo bez CI (nikdy neběželo CI na PR) projde: tam se
# slučuje po místním ověření. --auto projde bez dotazu na CI jen tam, kde GitHub kontroly vynucuje (pravidlo
# required_status_checks cílové větve); v soukromém repu na Free by --auto sloučil hned. Výpadek gh je zákaz.
GH_MERGE_HODNOTA = {"-R", "--repo", "-b", "--body", "-F", "--body-file", "-t", "--subject", "-A", "--author-email",
                    "--match-head-commit", "--hostname"}
CESTA_SLOUCENI = re.compile(r"^repos/(\S+)/pulls/([^/\s]+)/merge$", re.I)
ADRESA_PR = re.compile(r"^https?://[^/]+/([^/\s]+/[^/\s]+)/pull/(\d+)", re.I)
CAS_HOOKU_S = 9  # celý hook má limit 10 s (hooks/hooks.json); dotazy na GitHub ho nesmí přetáhnout
CAS_GH_S = 4  # jeden dotaz gh
ZACATEK = time.monotonic()


def _gh_slouceni(slova):
    """Sloučení PR v příkazu gh (slova za programem): {"vyber", "repo", "auto"}, {"popis"} pro tvar, který nejde
    ověřit, nebo None (jiný příkaz než sloučení)."""
    pozice, repo, i = [], None, 0
    while i < len(slova):
        s, prom = slova[i]
        nazev, rovna, za = s.partition("=")
        if nazev in ("-R", "--repo"):
            repo = (za, prom) if rovna else (slova[i + 1] if i + 1 < len(slova) else ("", False))
        if s.startswith("-"):
            i += 2 if (s in GH_HODNOTA or len(pozice) > 1 and s in GH_MERGE_HODNOTA) else 1
            continue
        pozice.append((s.lower(), prom, i))
        i += 1
    if not pozice:
        return None
    if pozice[0][0] == "api":
        metoda, _, pole, vstup, cesta, cesta_prom = _gh_api_prikaz(slova[pozice[0][2] + 1:])
        cesta = re.sub(r"^https?://[^/]+/|^/|\?.*$|/+$", "", cesta or "")
        m = CESTA_SLOUCENI.match(cesta)
        if not m or (metoda or ("POST" if pole or vstup else "GET")).upper() in ("GET", "HEAD"):
            return None
        if cesta_prom or "$" in cesta or m.group(1).count("/") != 1:
            return {"popis": "sloučení PR přes GitHub API s repem nebo číslem v proměnné (nejde ověřit CI)"}
        repo_api = None if m.group(1).lower() == "{owner}/{repo}" else m.group(1)
        return {"vyber": m.group(2), "repo": repo_api, "auto": False}
    if pozice[0][0] != "pr" or len(pozice) < 2 or pozice[1][0] != "merge":
        return None
    nazvy = {s.split("=")[0] for s, _ in slova}
    if "--disable-auto" in nazvy:
        return None
    vyber = slova[pozice[2][2]] if len(pozice) > 2 else (None, False)  # větev nebo adresa bez změny velikosti písmen
    if vyber[1] or repo and repo[1]:
        return {"popis": "sloučení PR s číslem nebo repem v proměnné (nejde ověřit CI)"}
    return {"vyber": vyber[0], "repo": repo[0] if repo else None, "auto": "--auto" in nazvy}


def slouceni_k_overeni(prikaz, ps=False, _hloubka=0):
    """Sloučení PR v příkazu (i v sh -c, $( ) a v kódu interpretu); ověří je riziko_slouceni."""
    if not re.search(r"merge", prikaz, re.I):
        return []
    vysledek = []
    # Složku příkazu mění cd, pushd, env -C, GIT_DIR=…: repo bez --repo by se ověřilo ve špatné složce (review #349).
    jina_slozka = bool(any(CD_VOLANI.search(_maskuj(t)) for t in (bez_heredocu(prikaz), *obsah_spusteni(prikaz)))
                       or PUSH_NEZNAMA.search(prikaz) or re.search(r"\bGH_REPO\b", prikaz))
    for p in prikazy(prikaz, ps):
        if p.slova and "gh" in _jmena(p.slova[0][0]):
            s = _gh_slouceni(p.argumenty)
            if s and (jina_slozka or p.prirazeni) and not s.get("popis") and not s.get("repo") \
                    and not ADRESA_PR.match(s.get("vyber") or ""):
                s = {"popis": "sloučení PR po změně složky nebo repa (cd, GH_REPO) bez --repo: nejde ověřit, "
                              "ve kterém repu je CI; přidej --repo owner/repo"}
            if s:
                vysledek.append(s)
    if _hloubka < 2:
        for kod in prikazy_v_kodu(prikaz):
            vysledek += slouceni_k_overeni(kod, False, _hloubka + 1)
    return vysledek


def _gh(argumenty, cwd, repo=None):
    """(kód, stdout, stderr) příkazu gh, nebo None: gh chybí nebo nestihl (strop CAS_GH_S a zbytek limitu hooku)."""
    cas = min(CAS_GH_S, ZACATEK + CAS_HOOKU_S - time.monotonic())
    if cas <= 0.2:
        return None
    prostredi = dict(os.environ, GH_PROMPT_DISABLED="1", NO_COLOR="1", GH_PAGER="")
    if repo:
        prostredi["GH_REPO"] = repo
    try:
        proces = subprocess.Popen(["gh", *argumenty], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, cwd=cwd if cwd and os.path.isdir(cwd) else None,
                                  env=prostredi, start_new_session=(os.name != "nt"))
    except (OSError, ValueError):
        return None
    try:
        vystup, chyba = proces.communicate(timeout=cas)
    except subprocess.TimeoutExpired:
        zabij_strom(proces)
        return None
    return proces.returncode, vystup.decode("utf-8", "replace"), chyba.decode("utf-8", "replace")


def _vynucene_kontroly(zaklad, cwd, repo):
    """True, když cílová větev PR má pravidlo povinných kontrol (--auto pak na CI počká sám)."""
    if not zaklad:
        return False
    v = _gh(["api", "repos/{owner}/{repo}/rules/branches/" + urllib.parse.quote(zaklad, safe=""),
             "--jq", "[.[].type]"], cwd, repo)
    return bool(v and v[0] == 0 and "required_status_checks" in v[1])


# Pravidla sloučení z global/podrobnosti/riziko-a-slouceni.md (audit Brixyy/asistent#637, Brixyy/agent-kit#360):
# text je jen předepisoval a PR se slučovala bez štítku rizika a dokladu review. Doklad review je komentář nebo
# review v PR, který začíná slovem „Review“ (nebo „Doklad review“). Rozhoduje poslední kolo s verdiktem a musí být OK
# (i „OK s výhradami“; review PR #364). Kolo začíná řádkem „Review…“ nebo „Kolo <číslo>“ (i jako odrážka). Verdikt
# je hodnota na prvním řádku kola, který začíná „Verdikt“ (nečitelná hodnota = neprošlo), bez takového řádku první
# verdikt v kole. NEPROCHÁZÍ a „změny nutné“ v jakékoli velikosti písmen, i bez diakritiky. PR jen s texty má řádek „Review: vynecháno (jen texty)“ v popisu
# nebo komentáři; platí jen s `riziko: nízké` a samými .md/.txt mimo pokyny pro agenty (skill reviewer, krok 0).
# Červenou cílovou větev smí sloučit jen PR s řádkem „Opravuje hlavní větev“.
STITEK_RIZIKA = re.compile(r"^riziko:", re.I)
DOKLAD_REVIEW = re.compile(r"^[\s#*_>]*(doklad\s+)?review\b(?!:\s*vynecháno)", re.I)
VERDIKT = re.compile(r"(?<!\w)(OK|(?i:neproch[aá]z[ií]|zm[eě]ny\s+nutn[eé]))(?!\w)")
VERDIKT_RADEK = re.compile(r"^[\s#*_>-]*verdikt[\s:*_]*(.*)$", re.I | re.M)
KOLO_REVIEW = re.compile(r"^(?=[\s#*_>]*(doklad\s+)?review\b|[\s#*_>-]*kolo\s*\d)", re.I | re.M)
REVIEW_VYNECHANO = re.compile(r"^[\s*_>-]*Review:\s*vynecháno \(jen texty\)", re.I | re.M)
JEN_TEXT = re.compile(r"\.(md|txt)$", re.I)
POKYNY_AGENTUM = re.compile(r"(^|/)(AGENTS|CLAUDE|GEMINI|KOORDINACE|DESIGN|pro-agenty)\.md$|(^|/)(hooks|skills|"
                            r"global|output-styles|cloudroom|loops|\.claude|\.github|\.agents|\.codex|\.cursor)/", re.I)
OPRAVA_VETVE = re.compile(r"^[\s*_>-]*Opravuje hlavní větev\b", re.I | re.M)
MIGRACE = re.compile(r"(^|/)migrations/", re.I)
SE_SOUHLASEM = ("riziko: vysoké", "nesloučit")
CEKEJ_NA_CI = ("PR se slučuje až po zeleném CI. Počkej na doběhnutí: najdi běh (gh run list --commit <sha> "
               "--event pull_request) a sleduj ho `gh run watch <id> --exit-status -i 60`, nebo nastav room-cli wake; "
               "pak slučuj znovu. Spadlou kontrolu oprav v PR")


def _verdikt_kola(kolo):
    """„OK“, jiný verdikt kola review (i „nečitelný“), nebo None, když kolo verdikt nemá."""
    radek = VERDIKT_RADEK.search(kolo)
    m = VERDIKT.match(radek.group(1)) if radek else VERDIKT.search(kolo)
    if radek and not m:
        return "nečitelný: " + radek.group(1).strip()[:40]
    return m and m.group(1)


def _pravidla_pr(nazev, vyber, cwd, repo):
    """(popis porušení pravidel nebo None, cílová větev, PR opravuje hlavní větev) z jednoho gh pr view."""
    v = _gh(["pr", "view", *([vyber] if vyber else []), "--json",
             "labels,comments,reviews,body,files,changedFiles,baseRefName"], cwd, repo)
    try:
        pr = json.loads(v[1]) if v and v[0] == 0 else None
    except ValueError:
        pr = None
    if not isinstance(pr, dict):
        return f"{nazev}: štítky a doklad review nejde ověřit (gh pr view selhal nebo nestihl odpovědět)", "", False
    zaklad, popis_pr = str(pr.get("baseRefName") or ""), str(pr.get("body") or "")
    oprava = bool(OPRAVA_VETVE.search(popis_pr))
    stitky = [str(s.get("name", "")) for s in pr.get("labels") or [] if isinstance(s, dict)]
    rizika = [s for s in stitky if STITEK_RIZIKA.match(s)]
    if len(rizika) != 1:
        stav = f"má víc štítků rizika ({', '.join(rizika)})" if rizika else "nemá štítek rizika"
        return (f"{nazev} {stav}. Nech právě jeden podle global/podrobnosti/riziko-a-slouceni.md, Riziko úkolu "
                f"(gh pr edit <č> --add-label 'riziko: …')"), zaklad, oprava
    soubory = [str(f.get("path", "")) for f in pr.get("files") or [] if isinstance(f, dict)]
    if isinstance(pr.get("changedFiles"), int) and pr["changedFiles"] > len(soubory):  # gh vrátí nejvýš 100
        d = _gh(["pr", "diff", *([vyber] if vyber else []), "--name-only"], cwd, repo)
        if not d or d[0] != 0:
            return f"{nazev}: změněné soubory nejde ověřit (gh pr diff selhal nebo nestihl)", zaklad, oprava
        soubory = d[1].splitlines()
    migrace = [f for f in soubory if MIGRACE.search(f.replace("\\", "/"))]
    if migrace and rizika[0].lower() != SE_SOUHLASEM[0]:
        return (f"{nazev} mění migrace databáze ({', '.join(migrace[:3])}) a má štítek „{rizika[0]}“. Migrace "
                f"zvedá riziko na vysoké (riziko-a-slouceni.md, Riziko podle obsahu PR): vyměň štítek v PR i issue "
                f"za „riziko: vysoké“, v popisu PR uveď pořadí migrace a nasazení a zopakuj review v rozsahu "
                f"pro vysoké riziko"), zaklad, oprava
    zaznamy = sorted(((str(k.get("createdAt") or k.get("submittedAt") or ""), str(k.get("body") or ""))
                      for k in (pr.get("comments") or []) + (pr.get("reviews") or []) if isinstance(k, dict)))
    ostatni = [t for _, t in zaznamy]
    kola = [k for t in ostatni if DOKLAD_REVIEW.match(t) for k in KOLO_REVIEW.split(t) if k]
    verdikty = [v for v in map(_verdikt_kola, kola) if v]
    jen_texty = rizika[0].lower() == "riziko: nízké" and bool(soubory) and all(
        JEN_TEXT.search(f) and not POKYNY_AGENTUM.search(f.replace("\\", "/")) for f in soubory)
    vynechano = jen_texty and any(REVIEW_VYNECHANO.search(t) for t in [popis_pr, *ostatni])
    if not vynechano and (not verdikty or verdikty[-1] != "OK"):
        stav = (f"má poslední verdikt review „{verdikty[-1]}“: nálezy oprav a nech udělat další kolo review"
                if verdikty else "nemá doklad review s verdiktem")
        return (f"{nazev} {stav}. Doklad je komentář v PR, který začíná „Review“ a nese řádek „Verdikt: OK“ "
                f"(nebo OK s výhradami), riziko, vlákno a model a nálezy (skill reviewer, krok 5). Řádek „Review: "
                f"vynecháno (jen texty)“ platí jen u PR s nízkým rizikem a samými .md/.txt mimo pokyny pro agenty"
                ), zaklad, oprava
    souhlas = [s for s in stitky if s.lower() in SE_SOUHLASEM]
    if souhlas:
        return (f"{nazev} má štítek „{souhlas[0]}“: sloučí se až po výslovném „ano“ uživatele. Napiš mu (pod-vlákno "
                f"koordinátorovi) číslo PR a jednou větou, co mění, a počkej na souhlas"), zaklad, oprava
    return None, zaklad, oprava


def _riziko_ci(nazev, vyber, cwd, repo):
    """Popis, proč CI PR není zelené (nedoběhlo, spadlo, nejde ověřit), nebo None."""
    v = _gh(["pr", "checks", *([vyber] if vyber else []), "--json", "bucket,name"], cwd, repo)
    if v is None:
        return f"{nazev}: stav CI nejde ověřit (gh chybí nebo nestihl odpovědět)"
    kod, vystup, chyba = v
    try:
        kontroly = json.loads(vystup) if vystup.strip() else None
    except ValueError:
        kontroly = None
    if not isinstance(kontroly, list) or not kontroly:
        if not re.search(r"no checks reported", chyba, re.I) and kontroly != []:
            radek = (chyba.strip().splitlines() or [f"kód {kod}"])[0][:200]
            return f"{nazev}: stav CI nejde ověřit (gh pr checks: {radek})"
        # Bez kontrol: repo, kde CI na PR nikdy neběželo, je repo bez CI (slučuje se po místním ověření).
        b = _gh(["api", "repos/{owner}/{repo}/actions/runs?event=pull_request&per_page=1", "--jq", ".total_count"],
                cwd, repo)
        if b is None or b[0] != 0 or not b[1].strip().isdigit():
            return f"{nazev}: CI zatím nenahlásilo žádnou kontrolu a nejde ověřit, jestli repo CI má"
        if int(b[1]) == 0:
            return None
        return f"{nazev}: CI zatím nenahlásilo žádnou kontrolu (běh ještě nezačal)"
    skupiny = {}
    for k in kontroly:
        b = str(k.get("bucket", "")) if isinstance(k, dict) else ""
        skupiny.setdefault(b, []).append(str(k.get("name", "?")) if isinstance(k, dict) else "?")
    spadlo = skupiny.get("fail", []) + skupiny.get("cancel", [])
    ceka = skupiny.get("pending", []) + [n for b, j in skupiny.items()
                                         if b not in ("pass", "skipping", "fail", "cancel", "pending") for n in j]
    if spadlo or ceka:
        casti = ([f"spadlo: {', '.join(spadlo)}"] if spadlo else []) + ([f"běží: {', '.join(ceka)}"] if ceka else [])
        return f"{nazev} nemá zelené CI ({'; '.join(casti)})"
    if not skupiny.get("pass") and not _zelene_na_commitu(vyber, cwd, repo):
        return f"{nazev}: všechny kontroly jsou přeskočené (běh z konceptu; běh po gh pr ready ještě nezačal)"
    return None


def _zelene_na_commitu(vyber, cwd, repo):
    """True, když na posledním commitu PR doběhly kontroly zeleně, i když gh pr checks ukazuje jen přeskočený běh
    z konceptu (Brixyy/agent-kit#356: zelený běh pro `labeled` po konceptu gh pr checks neukázal). Rozhoduje
    nejnovější nepřeskočený běh každé kontroly; cokoli nejasného je False."""
    v = _gh(["pr", "view", *([vyber] if vyber else []), "--json", "headRefOid", "--jq", ".headRefOid"], cwd, repo)
    sha = v[1].strip() if v and v[0] == 0 else ""
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        return False
    v = _gh(["api", f"repos/{{owner}}/{{repo}}/commits/{sha}/check-runs?per_page=100"], cwd, repo)
    try:
        odpoved = json.loads(v[1]) if v and v[0] == 0 else {}
        behy, celkem = odpoved.get("check_runs"), odpoved.get("total_count")
    except (ValueError, AttributeError):
        behy, celkem = None, None
    # Víc běhů, než vrátila jedna stránka: nejnovější může chybět, proto raději zákaz.
    if not isinstance(behy, list) or isinstance(celkem, int) and celkem > len(behy):
        return False
    posledni = {}
    for b in behy:
        if not isinstance(b, dict) or b.get("conclusion") in ("skipped", "neutral"):
            continue
        jmeno, cas = str(b.get("name", "")), str(b.get("started_at") or "")
        if jmeno not in posledni or cas >= str(posledni[jmeno].get("started_at") or ""):
            posledni[jmeno] = b
    return bool(posledni) and all(b.get("status") == "completed" and b.get("conclusion") == "success"
                                  for b in posledni.values())


def _cervena_vetev(nazev, zaklad, cwd, repo):
    """Popis, když je cílová větev PR červená (stejně jako hooks/hlavni_vetev.py), nebo None."""
    v = _gh(["run", "list", "--branch", zaklad, "--limit", "30", "--json",
             "workflowName,event,status,conclusion,url"], cwd, repo)
    cervene = cervene_behy(v[1]) if v and v[0] == 0 else None
    if cervene is None:
        return f"{nazev}: stav cílové větve {zaklad} nejde ověřit (gh run list selhal nebo nestihl)"
    if not cervene:
        return None
    return (f"cílová větev {zaklad} je červená ({', '.join(b['workflow'] + ': ' + b['url'] for b in cervene)}). "
            f"Na červeném základu zelené PR nic nedokazuje: nejdřív oprav větev; PR s opravou má v popisu řádek "
            f"„Opravuje hlavní větev“ (cekani-a-rychlost.md, Zelená hlavní větev jako první)")


def riziko_slouceni(slouceni, cwd):
    """Popis, proč sloučení PR čeká (pravidla PR, CI, červená cílová větev, nejde ověřit), nebo None."""
    for s in slouceni:
        if s.get("popis"):
            return s["popis"]
        vyber, repo = s.get("vyber"), s.get("repo")
        m = ADRESA_PR.match(vyber or "")
        if m and not repo:
            repo = m.group(1)
        nazev = f"PR {vyber}" if vyber else "PR aktuální větve"
        popis, zaklad, oprava = _pravidla_pr(nazev, vyber, cwd, repo)
        if popis:
            return popis
        if not (s.get("auto") and _vynucene_kontroly(zaklad, cwd, repo)):
            popis = _riziko_ci(nazev, vyber, cwd, repo)
            if popis:
                return f"{popis}. {CEKEJ_NA_CI}"
        popis = None if oprava or not zaklad else _cervena_vetev(nazev, zaklad, cwd, repo)
        if popis:
            return popis
    return None


# Každý soubor .env* kromě šablon (.env.example, .env.sample, .env.template) — i zálohy a .env.staging.
ENV_SOUBOR = r"\.env(?!\.(example|sample|template)\b)[\w.-]*"
ENV_CTENI = re.compile(
    r"\b(cat|type|less|more|head|tail|Get-Content|gc|bat|xxd|strings|grep|rg|findstr|Select-String|sed|awk|"
    # Konec názvu i ; & | ) < > `; glob (.env*) jen bez uvozovek, '.env*' je vzor (agent-kit#116).
    r"base64|sort|nl|diff)\b[^\n|;&]*((^|[\\/\s<])" + ENV_SOUBOR + r"([\s\"';&|)<>`*?[{},]|$)"
    r"|[\"']" + ENV_SOUBOR + r"([\s\"';&|)<>`]|$))"
)


def _uvozovky(m):
    """Text v uvozovkách zahodí; cestu (jedno slovo nebo cesta k vlastní kontrole) ponechá bez uvozovek."""
    obsah = m.group(0)[1:-1].strip()
    if re.search(r"\||\.\*", obsah):  # regulární výraz (grep), ne cesta, glob ani $PROMENNA
        return "''"
    if not re.search(r"\s", obsah):
        return obsah
    if re.search(VLASTNI_KONTROLY + r"$", obsah, re.I):
        # Cesta s mezerou (C:\Program Files\…): spojit bez mezer, aby se z věty nestaly příkazy.
        return re.sub(r"\s+", "", obsah)
    return "''"


HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")


# Heredoc, který čte shell jako skript (agent-kit#116).
SHELL_CTE_HEREDOC = re.compile(r"(^|[;&|(]|\bsudo)\s*(\S*[\\/])?(bash|sh|zsh|dash|ksh)(\.exe)?(\s+-[a-zA-Z]+)*\s*<<(?!<)"
                               r"|\|\s*(sudo\s+)?(\S*[\\/])?(bash|sh|zsh|dash|ksh)(\.exe)?\b", re.I)


def _zacatek_heredocu(radek, stav):
    """Najde začátek heredocu (<<EOF) jen tam, kde ho shell opravdu bere (agent-kit#116): ne v uvozovkách
    (i přes více řádků), v komentáři, za \\, v $((…)) ani <<<. Stav uvozovek a $( ) nese mezi řádky."""
    nalez, j, n = None, 0, len(radek)
    while j < n:
        c, vrch = radek[j], stav[-1]
        if vrch == "'":
            if c == "'":
                stav.pop()
        elif vrch in ('"', "$'"):
            if c == "\\":
                j += 1
            elif c == vrch[-1]:
                stav.pop()
            elif vrch == '"' and radek.startswith("$(", j) and not radek.startswith("$((", j):
                stav.append("n")
                j += 1
        elif c == "\\":
            j += 1
        elif c == "#" and (j == 0 or radek[j - 1] in " \t;&|()"):
            break
        elif radek.startswith("$((", j):
            konec = radek.find("))", j)
            if konec < 0:
                break
            j = konec + 1
        elif radek.startswith("$'", j):
            stav.append("$'")
            j += 1
        elif c in "'\"":
            stav.append(c)
        elif c == "(":
            stav.append("n")
        elif c == ")" and len(stav) > 1:
            stav.pop()
        elif radek.startswith("<<<", j):
            j += 2
        elif radek.startswith("<<", j):
            m = HEREDOC.match(radek, j)
            if m and nalez is None:
                nalez = m
            if m:
                j = m.end() - 1
        j += 1
    return nalez


def bez_heredocu(prikaz, telesa=None):
    """Vynechá těla heredoců (po řádek začínající ukončovacím slovem). Zbytek prvního řádku
    (cat <<EOF > soubor) zůstává ke kontrole. Po řádcích a přes rejstřík, aby dlouhý text
    s „<<“ (C++, bitový posun) nebyl pomalý a nepřekročil časový limit hooku.
    Do seznamu telesa (je-li zadán) přidá dvojice (první řádek, tělo) vynechaných heredoců."""
    radky = prikaz.split("\n")
    zacatky = {}
    for i, radek in enumerate(radky):
        m = re.match(r"\s*(\w+)", radek)
        if m:
            zacatky.setdefault(m.group(1), []).append(i)
    vysledek, i, stav = [], 0, ["n"]
    while i < len(radky):
        m = _zacatek_heredocu(radky[i], stav)
        if m and SHELL_CTE_HEREDOC.search(radky[i]):
            m = None  # bash <<'EOF' / cat <<EOF | bash: tělo je příkaz, kontroluje se (agent-kit#116)
        indexy = zacatky.get(m.group(2), []) if m else []
        k = bisect.bisect_right(indexy, i)
        if k < len(indexy):
            if telesa is not None:
                telesa.append((radky[i], "\n".join(radky[i + 1:indexy[k]])))
            vysledek.append(radky[i][:m.start()] + "<<HEREDOC" + radky[i][m.end():])
            i = indexy[k] + 1
            continue
        vysledek.append(radky[i])
        i += 1
    return "\n".join(vysledek)


def bez_textu(prikaz):
    """Odstraní obsah heredoců a řetězců v uvozovkách, aby pojistka nereagovala na text (popis PR, echo)."""
    prikaz = bez_heredocu(prikaz)
    prikaz = re.sub(r"'[^']*'", _uvozovky, prikaz)
    return re.sub(r'"(\\.|[^"\\])*"', _uvozovky, prikaz)


# Zápis do vlastních kontrol kódem interpretu (python -c, node -e, heredoc pro python/perl…) chce stejné potvrzení
# jako nástroj Edit (Brixyy/agent-kit#162: Edit byl zablokovaný, skript přes Bash prošel). Kontroluje se jen kód,
# který je vidět v příkazu (-c/-e, heredoc); obsah hotového skriptu (python skript.py) pojistka nevidí.
INTERPRET = _volani(r"(?P<nazev>((uv|poetry|pipenv|pdm|hatch|rye)[ \t]+run[ \t]+(-\S+[ \t]+)*)?"
                    r"(python[\d.]*|pythonw|py|node(js)?|deno|bun|perl|ruby|php|lua|Rscript))(\.exe)?")
# Volání, které zapisuje, přesouvá, maže nebo spouští jiný program. Čtení (open(p).read(), read_text,
# readFileSync) projde; při pochybnosti (subprocess, os.system) se ptá.
ZAPIS_KODEM = re.compile(
    r"\.\s*(write\w*|append\w*|truncate\w*|unlink\w*|rename\w*|chmod\w*|touch|rmtree|rmdir\w*|rm\w*|remove\w*"
    r"|copy\w*|cp\w*|move\w*|symlink\w*|hardlink\w*|link\w*|createWriteStream|syswrite)\s*\("
    r"|(?<![\w.])(unlink|rename|truncate|system|exec\w*|spawn\w*|Popen|syswrite)\s*\("
    r"|\b(shutil|subprocess|child_process|fileinput|os\s*\.\s*(remove|rename|replace|unlink|system|popen|exec\w*"
    r"|spawn\w*|truncate|chmod|write|open))\b"
    # Režim zápisu: open(p, "w"), open(p, mode="a+"), Path(p).open("wb"), File.open(p, "w"), fs.openSync(p, "w").
    # Uvozovky i escapované (\"w\" v textu pro jq nebo echo).
    r"|\bopen\w*\s*\(([^()]*?(,|mode\s*=))?\s*[fbr]?\\?['\"][rbtU]*[wax+][bt+]*\\?['\"]"
    # Perl: open(F, ">soubor"), open(my $f, '>', $p), open(F, "| příkaz").
    r"|\bopen\s*\([^()]*,\s*['\"]\s*(\+<|>|\|)"
)


def _do_konce_prikazu(text, od):
    """Text jednoho příkazu od pozice do ; & | ) ` nebo nového řádku mimo uvozovky (kód v uvozovkách celý)."""
    uvozovka, i = None, od
    while i < len(text):
        c = text[i]
        if uvozovka:
            if c == "\\" and uvozovka == '"':
                i += 1
            elif c == uvozovka:
                uvozovka = None
        elif c in "'\"":
            uvozovka = c
        elif c == "\\":
            i += 1
        elif c in ";&|)`\n" or c == "#" and (i == od or text[i - 1] in " \t"):  # i shellový komentář
            break
        i += 1
    return text[od:i]


# Cíl zápisu v kódu: jen cesta k vlastní kontrole, ne holé slovo „hooks“ (React hooks, git hooks; review #170).
CIL_V_KODU = re.compile(r"(" + VLASTNI_KONTROLY + r"|" + HOOKS_AK + r"[\\/]|\.agents[\\/]?[\"'`])", re.I)


def _zapis_do_kontrol(kod, prikaz):
    """Kód zapisuje do vlastní kontroly. Nastavení s hooky: složka (.claude, profil Cloudroomu, CLAUDE_CONFIG_DIR)
    kdekoli v kódu nebo v celém příkazu (Path.home() / '.claude' / 'settings.json', cd ~/.claude && …; review #170)."""
    if not ZAPIS_KODEM.search(kod):
        return False
    return bool(CIL_V_KODU.search(kod) or (
        re.search(r"settings(\.local)?\.json", kod, re.I)
        and re.search(r"\.claude|\.gui-cloudroom|CLAUDE_CONFIG_DIR", kod + "\n" + prikaz, re.I)
        and re.search(r"\bhooks\b|disableAllHooks|PreToolUse|agent-kit@", kod)))


# Příkazy, které do roury jen vypisují (grep "os.remove" pojistka.py | python …): jejich argumenty nejsou kód.
# Ne s textem z příkazu (cat <<< "…", git log --format="…"); jq vypisuje vlastní text vždy (review #170, kolo 3).
VYPIS_DO_ROURY = re.compile(r"\s*(sudo\s+)?(grep|egrep|fgrep|rg|git|cat|head|tail|wc|Get-Content|gc|type)(\.exe)?(\s|$)", re.I)
VYPIS_S_TEXTEM = re.compile(r"<<<|--format|--pretty|\bformat:", re.I)
BEZ_UVOZOVEK = re.compile(r"'[^']*'|\"(\\.|[^\"\\])*\"")


def kody_interpretu(prikaz, hloubka=0):
    """Kód interpretu v příkazu (-c/-e, heredoc, roura do interpretu, i uvnitř sh -c do hloubky 2)."""
    telesa = []
    text = bez_heredocu(prikaz, telesa)
    maskovany = _maskuj(text)
    kody = []
    for m in INTERPRET.finditer(maskovany):
        kody.append(_do_konce_prikazu(text, m.end()))
        # Kód z roury (echo "…" | python): posoudí se text předchozích příkazů téže roury, kromě výpisů (grep, cat…).
        pred = maskovany[:m.start()].rstrip()
        if pred.endswith("|") and not pred.endswith("||"):
            bez_uvozovek = BEZ_UVOZOVEK.sub(lambda u: " " * len(u.group(0)), pred[:-1])
            zacatek = max(bez_uvozovek.rfind(z) for z in ";&\n(") + 1
            hranice = [zacatek] + [i + 1 for i, z in enumerate(bez_uvozovek) if z == "|" and i >= zacatek] + [len(pred)]
            for od, do in zip(hranice, hranice[1:]):
                usek = text[od:do].rstrip("|")
                if not VYPIS_DO_ROURY.match(usek) or VYPIS_S_TEXTEM.search(usek):
                    kody.append(usek)
    kody += [telo for prvni, telo in telesa if INTERPRET.search(_maskuj(prvni))]
    if hloubka < 2:
        for t in obsah_spusteni(prikaz):
            kody += kody_interpretu(t, hloubka + 1)
    return kody


def zapis_interpretem(prikaz):
    """True, když kód interpretu v příkazu zapisuje do vlastních kontrol."""
    return any(_zapis_do_kontrol(k, prikaz) for k in kody_interpretu(prikaz))


# Rekurzivní mazání kódem: Python a Perl rmtree, Perl remove_tree, Ruby FileUtils, Node fs.rm s recursive.
MAZANI_KODEM = re.compile(r"\b(rmtree|remove_tree|rm_rf|rm_r|remove_dir|remove_entry(_secure)?)\s*\("
                          r"|\bFileUtils\.(rm_rf|rm_r|remove_dir|remove_entry(_secure)?)\b"
                          r"|\b(rmSync|rm|rmdirSync|rmdir)\s*\((?=[^;]{0,300}?\brecursive\s*:\s*true)")
CESTA_V_KODU = re.compile(r"\s*\(?\s*[rbfu]?(['\"`])([^'\"`]*)\1")


# Příkaz shellu spuštěný z kódu (audit Brixyy/agent-kit#275, krok 4): os.system("…"), subprocess.run([…]),
# execSync("…"), spawnSync("rm", […]). Řetězce a seznamy řetězců se složí do příkazu a posoudí jako příkaz v terminálu.
VOLANI_SHELLU = re.compile(r"(?:\bos\s*\.\s*(?:system|popen|exec\w*|spawn\w*)|\bsubprocess\s*\.\s*\w+"
                           r"|[\w)\]]\s*\.\s*(?:run|call|check_call|check_output|Popen|system|popen|exec\w*|spawn\w*)"
                           r"|(?<![\w.])(?:system|exec(?:Sync|File|FileSync)?|spawn(?:Sync)?|Popen|qx|run|call|check_call"
                           r"|check_output))\s*\(\s*")
RETEZEC_V_KODU = re.compile(r"[rbfu]?('(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`[^`]*`)")


def _retezec(text):
    return re.sub(r"\\(.)", r"\1", text[1:-1])


def prikazy_v_kodu(prikaz):
    """Příkazy shellu, které kód interpretu v příkazu spouští (jen zapsané řetězcem nebo seznamem řetězců)."""
    vysledek = []
    for kod in kody_interpretu(prikaz):
        for m in VOLANI_SHELLU.finditer(kod):
            casti, i = [], m.end()
            for _ in range(2):  # spawnSync("rm", ["-rf", x]): program a pak seznam argumentů
                r = RETEZEC_V_KODU.match(kod, i)
                if r:
                    casti.append(_retezec(r.group(1)) if len(casti) == 0 and not kod[i:].startswith("[") else
                                 shlex_quote(_retezec(r.group(1))))
                    i = r.end()
                elif kod.startswith("[", i):
                    konec = kod.find("]", i)
                    polozky = RETEZEC_V_KODU.findall(kod[i:konec if konec > 0 else len(kod)])
                    casti += [shlex_quote(_retezec(p)) for p in polozky] + (["$PROMENNA"] if re.search(
                        r"[\[,]\s*[A-Za-z_]", kod[i:konec if konec > 0 else len(kod)]) else [])
                    i = konec + 1 if konec > 0 else len(kod)
                else:
                    break
                n = re.match(r"\s*,\s*", kod[i:])
                if not n:
                    break
                i += n.end()
            if casti:
                vysledek.append(" ".join(casti))
    return vysledek


def shlex_quote(slovo):
    return slovo if re.fullmatch(r"[\w./:=@%+-]+", slovo) else "'" + slovo.replace("'", "'\"'\"'") + "'"


def mazani_kodem(prikaz):
    """Popis rizika, když kód interpretu maže složku jinde než v dočasné složce nebo výstupu buildu, jinak None."""
    for kod in kody_interpretu(prikaz):
        for m in MAZANI_KODEM.finditer(kod):
            cesta = CESTA_V_KODU.match(kod, m.end())
            if not (cesta and _smazatelna_cesta(cesta.group(2))):
                return "mazání složky kódem (rmtree, rm_rf, fs.rm) mimo dočasné složky a výstupy buildu"
    return None


def vystup(rozhodnuti, duvod):
    if EXIT_KOD:
        print(duvod, file=sys.stderr)
        sys.exit(2)
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": rozhodnuti,
        "permissionDecisionReason": duvod,
    }}, ensure_ascii=False))
    sys.exit(0)


def pouzito_pro(tool_use_id):
    try:
        return bool(tool_use_id) and open(POTVRZENI + ".pouzito", encoding="utf-8").read().strip() == tool_use_id
    except OSError:
        return False


def kroky_davky():
    try:
        with open(POTVRZENI, encoding="utf-8") as f:
            radky = f.read().splitlines()
    except OSError:
        return []
    return [r.split(":", 1)[1].strip() for r in radky if r.lower().startswith("krok:") and r.split(":", 1)[1].strip()]


def jednotne(text):
    return re.sub(r"\s+", " ", text).strip().lower()


def bez_uvozovek(text):
    return jednotne(re.sub(r"[\"']", " ", text))


def text_akce(nastroj, vstup):
    """Akce k porovnání s kroky dávky: název nástroje a hodnoty vstupu tak, jak je agent napsal. Ne JSON, ten by
    dvojité uvozovky v příkazu escapoval a krok by nikdy neseděl (Brixyy/agent-kit#354)."""
    return " ".join([nastroj] + [v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) for v in vstup.values()])


def konkretni_krok(krok):
    """Krok dávky: aspoň 10 znaků a buď víc slov s písmeny (supabase db push, vercel --prod), nebo jedno slovo
    s cestou či názvem nástroje (execute_sql, hooks/pojistka.py). Odmítne jen zjevně obecné kroky (git, vercel.cmd,
    git push, gh api, rm -rf); význam nehodnotí, takže „git push origin“ projde a pustí i --force. Krok proto piš
    celý, včetně přepínačů (audit Brixyy/agent-kit#275)."""
    krok = krok.strip()
    if len(krok) < 10:
        return False
    if len([s for s in krok.split() if re.search(r"[^\W_]", s)]) > 1:
        return True
    return len(krok.split()) == 1 and bool(re.search(r"[_/\\]|\.(?!(exe|cmd|ps1|bat|sh)$)\w", krok, re.I))


def potvrzeno_davkou(akce):
    """Dávka: platí 15 minut na všechny vyjmenované kroky, nespotřebuje se. Soubor jen s nekonkrétními kroky
    neplatí ani jako jednorázové potvrzení (False)."""
    kroky = kroky_davky()
    if not kroky:
        return None
    try:
        if time.time() - os.path.getmtime(POTVRZENI) > PLATNOST_S:
            os.remove(POTVRZENI)
            return False
    except OSError:
        return False
    # Uvozovky se při porovnání nepočítají: krok `gh label delete "odloženo"` i `gh label delete odloženo` sedí na
    # příkaz s uvozovkami i bez nich (Brixyy/agent-kit#354).
    akce = bez_uvozovek(akce)
    # Celá slova: „krok: git push --force“ nepustí „legit push --forced“. Podtržítko je hranice slova, ať krok
    # execute_sql platí i pro nástroj mcp__plugin_supabase_supabase__execute_sql.
    return any(re.search(r"(?<![^\W_])" + re.escape(bez_uvozovek(k)) + r"(?![^\W_])", akce)
               for k in kroky if konkretni_krok(k))


def potvrzeno(tool_use_id):
    # Potvrzení se spotřebuje pro jedno konkrétní volání nástroje; další hook nad stejným voláním ho uzná také.
    if pouzito_pro(tool_use_id):
        return True
    try:
        cerstve = time.time() - os.path.getmtime(POTVRZENI) <= PLATNOST_S
        os.remove(POTVRZENI)
    except OSError:
        # Souběžný hook nad stejným voláním mohl potvrzení právě spotřebovat; chvíli počkej na jeho zápis.
        for _ in range(10):
            time.sleep(0.05)
            if pouzito_pro(tool_use_id):
                return True
        return False
    if cerstve and tool_use_id:
        with open(POTVRZENI + ".pouzito", "w", encoding="utf-8") as f:
            f.write(tool_use_id)
    return cerstve


# Návyky, které pravidla jen předepisovala (audit Brixyy/asistent#637, Brixyy/agent-kit#362). Zákaz s návodem;
# potvrzení uživatele ho pustí jako ostatní.
# - Sledování CI s intervalem aspoň 15 s a žádné smyčky s gh: limit GitHub API 5 000 dotazů/h sdílí celý účet
#   (global/podrobnosti/ci-a-testy.md, Levné CI, bod 5). Smyčka while/until s gh je hlídání vždy; for/foreach
#   a while read jen se sleep (průchod seznamem PR jedním dotazem na položku hlídání není).
# - Opus v pod-vlákně jen přes scripts/bez_1m.py: spawn s Opusem dostane 1M kontext (Brixyy/agent-kit#346).
# - Tajemství v proměnné, která končí v prohlížeči (VITE_*, NEXT_PUBLIC_*), global/podrobnosti/pojistka-a-tajemstvi.md;
#   veřejné klíče (ANON_KEY, PUBLISHABLE_KEY a veřejný MAPBOX_ACCESS_TOKEN) vzor nechytí.
MIN_INTERVAL_S = 15
GH_SLEDOVANI = {("run", "watch"), ("pr", "checks")}
SMYCKA_WHILE = re.compile(r"(^|[;&|(){\n])\s*(while|until)\b(?!\s+(IFS=\S*\s+)?read\b)", re.I)
SMYCKA_FOR = re.compile(r"(^|[;&|(){\n])\s*(for|foreach|while)\b|\bForEach-Object\b|%\s*\{", re.I)
SPANI = {"sleep", "start-sleep"}
TAJNE_V_PROHLIZECI = re.compile(r"(?<![A-Za-z0-9])(VITE_|NEXT_PUBLIC_)\w*"
                                r"(SECRET|PRIVATE|SERVICE_ROLE|PASSWORD|(?<!MAPBOX_ACCESS_)TOKEN)\w*")
ZAPISUJICI = {"tee", "set-content", "add-content", "out-file", "sc", "ac"}
NAVOD_TAJNE = ("{nazev}: tajemství v proměnné VITE_*/NEXT_PUBLIC_* skončí v kódu pro prohlížeč, kde ho vidí kdokoli "
               "(global/podrobnosti/pojistka-a-tajemstvi.md). Dej ho do proměnné bez této předpony a čti ho jen na "
               "serveru (API route, server action, edge funkce); do prohlížeče patří jen veřejné klíče (ANON, "
               "PUBLISHABLE)")


def _interval(slova):
    """Interval -i/--interval v sekundách, nebo None, když chybí nebo není číslo."""
    for i, (s, _) in enumerate(slova):
        nazev, rovna, hodnota = s.partition("=")
        if nazev in ("-i", "--interval"):
            hodnota = hodnota if rovna else (slova[i + 1][0] if i + 1 < len(slova) else "")
        elif s.startswith("-i") and s[2:].isdigit():
            hodnota = s[2:]
        else:
            continue
        return int(hodnota) if hodnota.isdigit() else None
    return None


def navod_prikazu(prikaz, ps=False):
    """Popis návyku, který pojistka zakazuje s návodem (sledování CI, Opus, tajemství v prohlížeči), nebo None."""
    seznam = prikazy(prikaz, ps)
    maskovany = bez_textu(prikaz)
    gh = [p for p in seznam if p.slova and p.program == "gh"]
    for p in gh:
        pozice = []
        i = 0
        while i < len(p.argumenty):
            s = p.argumenty[i][0]
            if s.startswith("-"):
                i += 2 if s in GH_HODNOTA else 1
                continue
            pozice.append(s.lower())
            i += 1
        if tuple(pozice[:2]) in GH_SLEDOVANI and (pozice[:2] == ["run", "watch"]
                                                  or any(s[0] == "--watch" for s in p.argumenty)):
            interval = _interval(p.argumenty)
            if interval is None or interval < MIN_INTERVAL_S:
                return (f"sledování CI (gh {' '.join(pozice[:2])}) bez intervalu aspoň {MIN_INTERVAL_S} s: výchozí "
                        f"3–10 s vyčerpává limit GitHub API celého účtu (ci-a-testy.md, Levné CI, bod 5). Přidej "
                        f"`-i 60` (`gh run watch <id> --exit-status -i 60`, `gh pr checks <č> --watch -i 60`) "
                        f"a strop `timeout`")
    if gh and (SMYCKA_WHILE.search(maskovany) or SMYCKA_FOR.search(maskovany)
               and any(p.program in SPANI for p in seznam if p.slova)):
        return ("smyčka, která opakovaně volá gh: vyčerpává limit GitHub API celého účtu (ci-a-testy.md, Levné CI, "
                "bod 5). Na CI čekej jedním `gh run watch <id> --exit-status -i 60` se stropem `timeout`, nebo nastav "
                "`room-cli wake`")
    for m in ROOM_VOLANI.finditer(_maskuj(prikaz)):
        slova = _slova(prikaz[m.end():_konec_prikazu(_maskuj(prikaz), m.end())])
        pozice = [s.lower() for s, _ in slova if not s.startswith("-")]
        modely = [s.partition("=")[2] if "=" in s else (slova[i + 1][0] if i + 1 < len(slova) else "")
                  for i, (s, _) in enumerate(slova) if s.partition("=")[0] == "--model"]
        if pozice[:2] == ["thread", "spawn"] and any("opus" in m.lower() for m in modely):
            return ("pod-vlákno na Opusu přímo přes room-cli thread spawn: Cloudroom mu dá 1M kontext (cena, "
                    "Brixyy/agent-kit#346; orchestrace.md, Volba modelů). Spusť ho `python -I <klon agent-kitu>/"
                    "scripts/bez_1m.py <soubor zadání> <tytéž argumenty bez --prompt/--prompt-file>`")
    zapis = any(p.vystupy and any(not re.fullmatch(r"/dev/null|\$null|nul", str(v), re.I) for v in p.vystupy)
                or p.program in ZAPISUJICI or p.program == "sed" and any(s.startswith("-i") for s, _ in p.argumenty)
                for p in seznam if p.slova)
    if zapis and TAJNE_V_PROHLIZECI.search(prikaz):
        return NAVOD_TAJNE.format(nazev=f"zápis {TAJNE_V_PROHLIZECI.search(prikaz).group(0)}")
    return None


def navod_souboru(vstup):
    """Popis, když zápis souboru (Edit/Write) přidává tajemství do VITE_*/NEXT_PUBLIC_*, nebo None."""
    novy = " ".join(str(vstup.get(k) or "") for k in ("new_string", "content"))
    stary = str(vstup.get("old_string") or "")
    nove = TAJNE_V_PROHLIZECI.findall(novy)
    if len(nove) > len(TAJNE_V_PROHLIZECI.findall(stary)):
        return NAVOD_TAJNE.format(nazev=f"zápis {TAJNE_V_PROHLIZECI.search(novy).group(0)}")
    return None


# Potvrzení jen se skutečnou odpovědí uživatele (audit Brixyy/asistent#637, Brixyy/agent-kit#361): soubor
# potvrzení vytvoří agent sám, takže dřív stačilo, aby ho napsal. Nově ho pojistka uzná, jen když v zápisu vlákna
# Claude Code (transcript_path) je zpráva uživatele nebo jeho odpověď na klikací otázku (AskUserQuestion) nejvýš
# 15 minut před vytvořením souboru a soubor vznikl až po ní. Nepočítá se první zpráva vlákna (zadání od rodiče nebo
# Loopu), zpráva začínající „[…]“ (jiná vlákna, probuzení, Director, oznámení a automatické zprávy Cloudroomu,
# přerušení; review PR #366), hromadné probuzení „keep working“ ani zrušená otázka. Jedna odpověď odemkne jen
# jeden soubor potvrzení: čas použité odpovědi si pojistka zapíše (~/.agents/stav, mimo dosah úklidu
# potvrzeno.txt*) a další soubor chce novější odpověď. Bez zápisu vlákna
# (Codex a jiní agenti s --exit-code, chybějící soubor) platí potvrzení jako dřív.
CTENI_ZAPISU = 4 * 1024 * 1024  # z dlouhého zápisu vlákna stačí konec; odpověď je nejvýš 15 minut stará
CIZI_ZPRAVA = re.compile(r"\s*(\[[^\]\n]{1,200}\]|<|This session is being continued|keep working\s*$)", re.I)
POUZITA_ODPOVED = os.path.join(os.path.expanduser("~"), ".agents", "stav", "potvrzeni_odpoved.json")
ZRUSENA_OTAZKA = "Cloudroom cancelled this tool call"
ODPOVED_PRED_S = 2  # rezerva mezi časem v zápisu a časem souboru


def _cas(zaznam):
    try:
        return datetime.datetime.fromisoformat(str(zaznam.get("timestamp")).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def odpovedi_uzivatele(cesta):
    """Časy skutečných odpovědí uživatele v zápisu vlákna (epoch), nebo None, když zápis není (jiný agent)."""
    if not cesta or not os.path.isfile(cesta):
        return None
    with open(cesta, "rb") as f:
        f.seek(max(0, os.path.getsize(cesta) - CTENI_ZAPISU))
        od_zacatku = f.tell() == 0
        radky = f.read().decode("utf-8", "replace").splitlines()
    casy, otazky, prvni = [], set(), od_zacatku
    for radek in radky:
        try:
            z = json.loads(radek)
        except ValueError:
            continue
        if not isinstance(z, dict) or z.get("isMeta") or z.get("isSidechain"):
            continue
        obsah = (z.get("message") or {}).get("content")
        if z.get("type") == "assistant" and isinstance(obsah, list):
            # Otázka s odpovědí předvyplněnou agentem (vstup answers) odpověď uživatele není.
            otazky.update(b.get("id") for b in obsah if isinstance(b, dict) and b.get("type") == "tool_use"
                          and b.get("name") == "AskUserQuestion" and not (b.get("input") or {}).get("answers"))
        elif z.get("type") == "attachment" and isinstance(z.get("attachment"), dict):
            a = z["attachment"]  # zpráva uživatele poslaná během práce agenta
            if a.get("type") == "queued_command" and isinstance(a.get("prompt"), str) \
                    and not CIZI_ZPRAVA.match(a["prompt"]):
                casy.append(_cas(a) or _cas(z))
        elif z.get("type") == "user":
            if isinstance(obsah, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in obsah):
                if any(isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in otazky
                       and not b.get("is_error") and ZRUSENA_OTAZKA not in json.dumps(b.get("content"), ensure_ascii=False)
                       for b in obsah) and isinstance(z.get("toolUseResult"), dict) and z["toolUseResult"].get("answers"):
                    casy.append(_cas(z))
                continue
            text = obsah if isinstance(obsah, str) else " ".join(
                str(b.get("text", "")) for b in obsah or [] if isinstance(b, dict) and b.get("type") == "text")
            if not text.strip():
                continue
            # První zpráva vlákna je zadání (spawn, Loop), ne odpověď; Cloudroom ji značí turnIndex 1.
            zadani = prvni or (z.get("turnPosition") or {}).get("turnIndex") == 1
            prvni = False
            if not zadani and z.get("promptSource") != "system" and not CIZI_ZPRAVA.match(text):
                casy.append(_cas(z))
    return [c for c in casy if c is not None]


def potvrzeni_bez_odpovedi(cesta_zapisu):
    """Důvod zákazu, když soubor potvrzení nemá za sebou skutečnou odpověď uživatele, jinak None."""
    if EXIT_KOD or not os.path.exists(POTVRZENI):
        return None
    try:
        vznik = os.path.getmtime(POTVRZENI)
        casy = odpovedi_uzivatele(cesta_zapisu)
    except FileNotFoundError:  # potvrzení souběžně spotřebované (rozhodne potvrzeno()), nebo zápis smazaný = bez zápisu
        return None
    except OSError as chyba:
        return f"Pojistka: zápis vlákna nejde přečíst ({chyba}), potvrzení nejde ověřit. {OPRAVA}"
    if casy is None:
        return None
    try:
        with open(POUZITA_ODPOVED, encoding="utf-8") as f:
            pouzita = json.load(f)
        if not isinstance(pouzita, dict):
            pouzita = {}
    except (OSError, ValueError):
        pouzita = {}
    # Odpověď použitá pro jiný soubor (jiný čas vzniku) neplatí; dávka a souběžný hook nad týmž souborem ano.
    stara = pouzita.get("odpoved", 0) if pouzita.get("soubor") != vznik else 0
    platne = [c for c in casy if vznik - PLATNOST_S <= c <= vznik + ODPOVED_PRED_S and c > stara]
    if platne:
        os.makedirs(os.path.dirname(POUZITA_ODPOVED), exist_ok=True)
        with open(POUZITA_ODPOVED, "w", encoding="utf-8") as f:
            json.dump({"odpoved": max(max(platne), pouzita.get("odpoved", 0)), "soubor": vznik}, f)
        return None
    return (f"Pojistka: potvrzení {POTVRZENI} nemá za sebou novou odpověď uživatele v tomto vlákně (jeho zprávu nebo "
            f"odpověď na klikací otázku nejvýš 15 minut před vytvořením souboru, kterou ještě neodemklo jiné "
            f"potvrzení). Zprávy jiných vláken, koordinátora, Directora, probuzení a automatické zprávy souhlas nejsou. "
            f"Zeptej se uživatele v tomto vlákně (klikací otázka, přesně co se stane) a soubor zapiš až po jeho odpovědi.")


ENV = "čtení .env"


def rozbor_prikazu(prikaz, ps=False, cwd=None, _hloubka=0):
    """Vrátí ENV (čtení .env, zakázané bez potvrzení), popis rizika, nebo None. ps: příkaz pro PowerShell;
    cwd: složka příkazu (git checkout <soubor>)."""
    if ENV_CTENI.search(prikaz):
        return ENV
    # Text v uvozovkách se ignoruje, kromě případů, kdy se spouští jako příkaz (sh -c, eval, PowerShell -Command).
    spousti_text = re.search(r"\b(sh|bash|zsh|pwsh|powershell|cmd)(\.exe)?\b[^\n]*\s(-[a-zA-Z]*c|-Command|/c)\b"
                             r"|\b(eval|iex|Invoke-Expression)\b", prikaz, re.I)  # i bash -lc (agent-kit#116)
    kontrolovany = prikaz if spousti_text else bez_textu(prikaz)
    upraveny = bez_prepinacu_gitu(kontrolovany)
    for vzor, nazev in RIZIKOVE_PRIKAZY:
        if re.search(vzor, kontrolovany, re.IGNORECASE) or re.search(vzor, upraveny, re.IGNORECASE):
            return nazev
    if zapis_interpretem(prikaz):
        return "úprava pojistky nebo hooků"
    popis = mazani_kodem(prikaz)
    if popis:
        return popis
    if _hloubka < 2:
        for kod in prikazy_v_kodu(prikaz):
            popis = rozbor_prikazu(kod, False, cwd, _hloubka + 1)
            if popis:
                return popis
    seznam = prikazy(prikaz, ps)
    popis = tabulka_riziko(seznam, cwd) or kopie_riziko(seznam, cwd) or cli_obecne_riziko(bez_textu(prikaz), seznam)
    if popis:
        return popis
    for text in (bez_heredocu(prikaz), *obsah_spusteni(prikaz)):
        popis = room_riziko(text)
        if popis:
            return popis
    # Vzdálený příkaz bývá v uvozovkách: hledá se v textu s maskovanými uvozovkami, posuzuje v původním.
    # Kontroluje se i tvar se spojenými slovy (s\sh, s''sh) a obsah sh -c / eval (agent-kit#116).
    for text in (bez_heredocu(prikaz), *obsah_spusteni(prikaz)):
        # Tvar bez přesměrování: cli_riziko pouští railway run psql, psql_riziko ho tak musí vidět taky (agent-kit#153).
        for tvar in (text, bez_rozdeleni_slov(text), _bez_presmerovani(text), bez_rozdeleni_slov(_bez_presmerovani(text))):
            popis = ssh_riziko(tvar) or psql_riziko(tvar)
            if popis:
                return popis
    return None


def rozbor_v_podprocesu(prikaz, ps=False, cwd=None):
    """Rozbor s časovým limitem. Vrátí (popis, pushe a sloučení PR k ověření, návod). Nestihnutý nebo selhaný rozbor je zákaz:
    s .env v textu bez možnosti potvrzení."""
    # Bajty, ne text: textový režim by převedl konce řádků (\r) a podproces by viděl jiný příkaz než shell.
    duvod = f"příkaz, který pojistka nestihla rozebrat ({len(prikaz)} znaků); příkaz zjednoduš, dlouhý text zapiš do souboru nástrojem Write"
    try:
        argumenty = ["--rozbor"] + (["--ps"] if ps else []) + ([f"--cwd={cwd}"] if cwd else [])
        vysledek = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), *argumenty],
                                  input=prikaz.encode("utf-8", "surrogatepass"), capture_output=True,
                                  timeout=CAS_ROZBORU_S, cwd=cwd if cwd and os.path.isdir(cwd) else None)
        if vysledek.returncode == 0:
            data = json.loads(vysledek.stdout)
            if not isinstance(data["pushe"], list) or not isinstance(data["slouceni"], list):
                raise TypeError
            return data["vysledek"], data["pushe"], data["slouceni"], data["navod"]
        duvod = "příkaz, jehož rozbor selhal (chyba pojistky)"
    except OSError:
        duvod = "příkaz, který pojistka nemohla rozebrat (nejde spustit podproces rozboru)"
    except (subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        pass
    if re.search(ENV_SOUBOR, prikaz, re.I):
        return ENV, [], [], None
    return duvod, [], [], None


ENV_SHELL = ("Pojistka: vypisování souborů .env je zakázané. Hodnoty smíš jen načíst do procesu "
             "(`set -a; . ./.env; set +a`, `--env-file`) a použít, nikdy je nevypisuj.")


def riziko_nastroje(data, v_podprocesu=True):
    """Posoudí volání nástroje. Vrátí (None, None), ("deny", důvod) pro zákaz bez možnosti potvrzení,
    ("potvrzeni", popis) pro akci, která chce souhlas uživatele, ("ci", popis) pro sloučení PR, které nesplňuje
    pravidla sloučení, nebo ("navod", popis) pro návyk se zákazem a návodem (navod_prikazu). Testy volají
    v_podprocesu=False."""
    vstup = data.get("tool_input") or {}
    if not isinstance(vstup, dict):
        vstup = {}
    # Codex a jiní agenti nemusí posílat tool_name; příkaz v tool_input.command znamená shell.
    nastroj = str(data.get("tool_name") or ("Bash" if vstup.get("command") else ""))

    if nastroj == "Grep":
        cil = os.path.basename(str(vstup.get("path", ""))) + " " + str(vstup.get("glob", ""))
        if re.search(r"(^|[\s*/\\])" + ENV_SOUBOR + r"(\s|$)", cil):
            return "deny", "Pojistka: soubory .env se neprohledávají (hodnoty by byly v kontextu). Načti je do procesu a použij."
        return None, None

    if nastroj in ("Read", "Edit", "Write"):
        # Windows zahodí mezery a tečky na konci názvu i proud ::$DATA, „pojistka.py “ je tentýž soubor.
        cela = re.sub(r"::\$DATA$", "", str(vstup.get("file_path", "")).rstrip(" .\t"), flags=re.I).rstrip(" .\t")
        if re.fullmatch(ENV_SOUBOR, os.path.basename(cela)):
            return "deny", ("Pojistka: soubory .env se neotevírají (hodnoty by byly v kontextu). Načti je do procesu "
                            "(`set -a; . ./.env; set +a`, `--env-file`). Tajemství od uživatele zapiš přes "
                            "`room-cli secret request`; skript scripts/env_nastav.py (dělá zálohu) jen jako zálohu.")
        if nastroj == "Read":
            return None, None
        cela = cela.replace("\\", "/")
        text = " ".join(str(vstup.get(k, "")) for k in ("old_string", "new_string", "content"))
        # Projektové výjimky z repozitáře souboru, soubor mimo repozitář ze složky příkazu (#275, krok 4).
        try:
            cwd = data.get("cwd") if isinstance(data.get("cwd"), str) and data.get("cwd") else os.getcwd()
            slozka = os.path.dirname(os.path.abspath(cela)) if _v_repu(os.path.dirname(os.path.abspath(cela))) else cwd
            vlastni = vlastni_kontroly(_nejsou_kontroly(nastaveni_projektu(slozka)))
        except (OSError, ValueError):
            vlastni = VLASTNI_KONTROLY
        if re.search(vlastni + "$", cela, re.I) or (
                je_nastaveni_agenta(cela) and re.search(r"\bhooks\b|disableAllHooks|PreToolUse|pojistka|agent-kit@", text)):
            return "potvrzeni", "úprava pojistky nebo hooků"
        popis = navod_souboru(vstup)
        return ("navod", popis) if popis else (None, None)

    if nastroj in ("Bash", "PowerShell") or (vstup.get("command") and "__" not in nastroj):
        prikaz = str(vstup.get("command", ""))
        ps = nastroj == "PowerShell"
        cwd = data.get("cwd") if isinstance(data.get("cwd"), str) and data.get("cwd") else os.getcwd()
        if v_podprocesu:
            popis, pushe, slouceni, navod = rozbor_v_podprocesu(prikaz, ps, cwd)
        else:
            popis, pushe, slouceni, navod = (rozbor_prikazu(prikaz, ps, cwd), pushe_k_overeni(prikaz),
                                             slouceni_k_overeni(prikaz, ps), navod_prikazu(prikaz, ps))
        if popis == ENV:
            return "deny", ENV_SHELL
        # Push do main/master chce potvrzení v každém repu, i v agent-kitu a šabloně (Brixyy/agent-kit#95).
        # Push bez cílové větve jde do aktuální větve: tu zjistí git ve složce příkazu (Brixyy/agent-kit#123).
        popis = popis or riziko_pushe(pushe, cwd)
        if popis:
            return "potvrzeni", popis
        popis = riziko_slouceni(slouceni, cwd)
        if popis:
            return "ci", popis
        # Návod až nakonec: souhlas s návykem nesmí v témže příkazu pustit nasazení ani sloučení (review PR #365).
        return ("navod", navod) if navod else (None, None)

    if nastroj.startswith("mcp__"):
        popis = mcp_riziko(nastroj, vstup)
        if popis:
            return "potvrzeni", popis
        casti = nastroj.lower().replace("-", "_").split("__", 2)
        if len(casti) == 3 and "github" in casti[1] and casti[2] == "merge_pull_request":
            vlastnik, repo, cislo = vstup.get("owner"), vstup.get("repo"), vstup.get("pullNumber", vstup.get("pull_number"))
            if not (isinstance(vlastnik, str) and isinstance(repo, str) and str(cislo or "").isdigit()):
                return "ci", "sloučení PR přes MCP bez vlastníka, repa nebo čísla PR (nejde ověřit CI)"
            cwd = data.get("cwd") if isinstance(data.get("cwd"), str) and data.get("cwd") else os.getcwd()
            popis = riziko_slouceni([{"vyber": str(cislo), "repo": f"{vlastnik}/{repo}", "auto": False}], cwd)
            return ("ci", popis) if popis else (None, None)
        return None, None
    return None, None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if "--rozbor" in sys.argv:
        prikaz = sys.stdin.buffer.read().decode("utf-8", "surrogatepass")
        cwd = next((a[6:] for a in sys.argv if a.startswith("--cwd=")), None)
        print(json.dumps({"vysledek": rozbor_prikazu(prikaz, "--ps" in sys.argv, cwd), "pushe": pushe_k_overeni(prikaz),
                          "slouceni": slouceni_k_overeni(prikaz, "--ps" in sys.argv),
                          "navod": navod_prikazu(prikaz, "--ps" in sys.argv)}))
        sys.exit(0)
    # Pojistka při vlastní chybě zakazuje (audit Brixyy/agent-kit#275, krok 5): exit(0) při neplatném vstupu
    # akci pustil vždy, pád s kódem 1 tam, kde neplatí „onFailure: block“ (Codex, ~/.agents). V Claude Code
    # pád mimo tento obal (nejde spustit Python, chyba syntaxe, časový limit) zastaví „onFailure: block“
    # v hooks/hooks.json (Claude Code 2.1.295+).
    # Vstup se čte jako bajty v UTF-8: textový stdin by na Windows dekódoval kódováním systému (cp1250).
    try:
        data = json.loads(sys.stdin.buffer.read())
        if not isinstance(data, dict):
            raise ValueError("vstup není objekt JSON")
    except ValueError as chyba:
        vystup("deny", f"Pojistka: neplatný vstup háčku ({chyba}), akce je pro jistotu zakázaná. {OPRAVA}")
    if CHYBA_MODULU:
        vystup("deny", f"Pojistka: společný modul hooks/spolecne.py chybí nebo je poškozený ({CHYBA_MODULU}), akce je pro jistotu "
                       f"zakázaná. Spusť znovu scripts/install.py (agent-kit), nebo to řekni uživateli.")
    try:
        posud(data)
    except Exception as chyba:
        vystup("deny", f"Pojistka selhala ({type(chyba).__name__}: {chyba}), akce je pro jistotu zakázaná. {OPRAVA}")


OPRAVA = "Potvrzení tu nepomůže; řekni to uživateli a nech opravit hooks/pojistka.py (agent-kit)."


def posud(data):
    druh, popis = riziko_nastroje(data)
    if druh == "deny":
        vystup("deny", popis)
    if druh is None:
        sys.exit(0)
    vstup = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    nastroj = str(data.get("tool_name") or ("Bash" if vstup.get("command") else ""))
    duvod = potvrzeni_bez_odpovedi(data.get("transcript_path"))
    if duvod:
        vystup("deny", duvod)
    davka = potvrzeno_davkou(text_akce(nastroj, vstup))
    if davka:
        sys.exit(0)
    if davka is None and potvrzeno(data.get("tool_use_id", "")):
        sys.exit(0)
    if druh == "navod":
        vystup("deny", f"Pojistka: {popis}. Jinak jen po výslovném souhlasu uživatele (potvrzení {POTVRZENI}).")
    if druh == "ci":
        vystup("deny", (
            f"Pojistka: {popis}. Postup sloučení: global/podrobnosti/riziko-a-slouceni.md, Sloučení PR. Sloučit "
            f"jinak smíš jen po výslovném souhlasu uživatele (potvrzení {POTVRZENI})."
        ))
    vystup("deny", (
        f"Pojistka: {popis}. Tohle je nevratná nebo produkční akce. Nejdřív se zeptej uživatele v chatu "
        f"a řekni mu přesně, co se stane. Teprve po jeho výslovném souhlasu vytvoř soubor {POTVRZENI} "
        f"a akci zopakuj (potvrzení platí 15 minut a jednou). U schválené dávky více kroků zapiš do souboru "
        f"pro každý krok řádek „krok: <text, který je v příkazu>“ (konkrétně, víc než název programu) — pak platí "
        f"15 minut na všechny tyto kroky."
    ))


if __name__ == "__main__":
    main()
