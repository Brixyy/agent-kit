"""Test volby modelu pro review: python -I tests/test_model_review.py (bez sítě, podvržené room-cli)."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KOREN, "scripts"))
import model_review  # noqa: E402

chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


with open(model_review.ORCHESTRACE, encoding="utf-8") as f:
    TEXT = f.read()
HLAVNI, ZALOHA = model_review.modely(TEXT)
over("orchestrace.md: řádek Review má hlavní model a zálohu u jiného providera",
     model_review.provider(HLAVNI) != model_review.provider(ZALOHA))

# rozpoznání chyby a výpočet konce limitu (skutečná chyba z vlákna thr_gc5n89yqbh)
CHYBA = ("Provider error: Individual quota reached. Please upgrade your subscription to increase your limits. "
         "Resets in 75h38m30s.")
CAS = 1_796_990_303_671
over("konec limitu = čas chyby + 75h38m30s",
     model_review.konec_limitu(CHYBA, CAS) == CAS + (75 * 3600 + 38 * 60 + 30) * 1000)
over("jen minuty", model_review.konec_limitu("quota reached ... Resets in 5m", 0) == 300_000)
over("jiná chyba není limit", model_review.konec_limitu("Provider error: not signed in", CAS) is None)
over("bez chyby není limit", model_review.konec_limitu(None, CAS) is None)


def podvrh(chyba, cas):
    def cli(*a):
        if a[:2] == ("thread", "list"):
            return [{"id": "thr_a", "lastActivityAt": cas}]
        return {"thread": {"lastActivityAt": cas}, "lastError": chyba}
    return cli


ted = CAS + 3600 * 1000
argumenty, duvod = model_review.vyber(TEXT, ted, podvrh(CHYBA, CAS))
over("během limitu rovnou záloha s důvodem", argumenty == ZALOHA and "limit" in duvod)
argumenty, _ = model_review.vyber(TEXT, CAS + 76 * 3600 * 1000, podvrh(CHYBA, CAS))
over("po obnovení limitu zase hlavní model", argumenty == HLAVNI)
argumenty, _ = model_review.vyber(TEXT, ted, podvrh("Provider error: timeout", CAS))
over("jiná chyba vlákna zálohu nezapne", argumenty == HLAVNI)
argumenty, _ = model_review.vyber(TEXT, ted, lambda *a: None)
over("bez room-cli hlavní model", argumenty == HLAVNI)

sys.exit(1 if chyby else 0)
