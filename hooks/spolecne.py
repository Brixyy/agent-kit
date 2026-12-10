"""Společné funkce háčků agent-kitu.

Háček se spouští přes `python -I`, takže adresář skriptu není v sys.path; háček si ho přidá sám
(`sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))`) a teprve pak importuje tento modul.
"""
import os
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
