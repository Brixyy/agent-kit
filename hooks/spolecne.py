"""Společné funkce háčků agent-kitu.

Háček se spouští přes `python -I`, takže adresář skriptu není v sys.path; háček si ho přidá sám
(`sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))`) a teprve pak importuje tento modul.
"""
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


def ucet(cas=5):
    """Účet GitHubu: $AGENT_KIT_UCET, jinak přihlášený uživatel gh (`gh api user`); při chybě None. Účet se nebere
    natvrdo (krok 21), skripty tak fungují i pro jiného uživatele agent-kitu."""
    vystup = os.environ.get("AGENT_KIT_UCET") or spust(["gh", "api", "user", "--jq", ".login"], cas)
    return vystup.strip() if vystup and vystup.strip() else None
