"""Úklid cache pluginu agent-kit (scripts/uklid_lokalni.py, uklid_cache): python -I tests/test_uklid_cache.py"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KOREN, "scripts"))
import uklid_lokalni as u  # noqa: E402

chyby = 0
TMP = tempfile.mkdtemp(prefix="uklid-cache-")
os.environ.update(HOME=TMP, USERPROFILE=TMP)
os.environ.pop("CLAUDE_CODE_PLUGIN_CACHE_DIR", None)
os.environ.pop("CLAUDE_CONFIG_DIR", None)


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


PLUGINY = os.path.join(TMP, ".claude", "plugins")
CACHE = os.path.join(PLUGINY, "cache", "agent-kit", "agent-kit")
PROJEKT = os.path.join(TMP, "projekt")  # existující složka projektu s vlastní instalací
os.makedirs(PROJEKT)


def verze(jmeno, znacky=()):
    slozka = os.path.join(CACHE, jmeno)
    os.makedirs(os.path.join(slozka, ".in_use"), exist_ok=True)
    with open(os.path.join(slozka, "README.md"), "w", encoding="utf-8") as f:
        f.write("x" * 100)
    for jmeno_znacky, obsah in znacky:
        with open(os.path.join(slozka, ".in_use", jmeno_znacky), "w", encoding="utf-8") as f:
            f.write(obsah)


def instalace(uzivatel, projekty=()):
    zaznamy = [{"scope": "user", "installPath": os.path.join(CACHE, uzivatel), "version": uzivatel}]
    zaznamy += [{"scope": "project", "projectPath": cesta, "installPath": os.path.join(CACHE, v).replace("\\", "/"), "version": v}
                for v, cesta in projekty]
    with open(os.path.join(PLUGINY, "installed_plugins.json"), "w", encoding="utf-8") as f:
        json.dump({"version": 2, "plugins": {"agent-kit@agent-kit": zaznamy, "jine@jine": []}}, f)


def stav(r):
    return {radek[1].split(" ")[0]: (radek[2], radek[3]) for radek in r.radky}


def jsou(*nazvy):
    return all(os.path.isdir(os.path.join(CACHE, n)) for n in nazvy)


ZIVA = json.dumps({"pid": 111, "procStartFt": "5"})
MRTVA = json.dumps({"pid": 222, "procStartFt": "5"})
# 12 verzí; 2.10.0 je nejnovější (řazení číselné, ne textové: 2.9.0 < 2.10.0).
for n in ("2.10.0", "2.9.0", "2.8.0", "2.7.0", "2.6.0", "2.5.0", "2.4.0", "2.3.0", "2.2.0", "2.1.0"):
    verze(n)
verze("2.7.0", [("111", ZIVA), ("222", MRTVA)])  # živá session
verze("2.6.0", [("222", MRTVA)])                 # jen skončená session
verze("2.4.0", [("333", "nečitelná značka")])    # značka nejde přečíst
verze("2.3.0")                                   # nainstalovaná pro uživatele
verze("2.2.0")                                   # nainstalovaná pro existující projekt
verze("2.1.0")                                   # projekt, jehož složka už neexistuje
os.makedirs(os.path.join(CACHE, "neverze"))      # cizí složka se nesmí dotknout
instalace("2.3.0", [("2.2.0", PROJEKT), ("2.1.0", os.path.join(TMP, "smazany-projekt"))])
SKUTECNA_BEZI = u._bezi
u._bezi = lambda pid, start: pid == 111

r = u.uklid_cache(False)
s = stav(r)
over("výpis: nic se nesmaže", jsou("2.10.0", "2.5.0", "2.1.0", "2.6.0"))
over("výpis: tři nejnovější zůstanou (číselné řazení)", all(s[n][0] == "nechat" for n in ("2.10.0", "2.9.0", "2.8.0")))
over("výpis: verze s běžící session zůstane", s["2.7.0"] == ("nechat", "používá běžící session"))
over("výpis: verze jen se značkou skončené session jde k smazání", s["2.6.0"][0] == "smazat")
over("výpis: nečitelná značka = používá se", s["2.4.0"][0] == "nechat")
over("výpis: verze nainstalovaná pro uživatele zůstane", s["2.3.0"] == ("nechat", "nainstalovaná pro uživatele"))
over("výpis: verze pro existující projekt zůstane", s["2.2.0"] == ("nechat", "nainstalovaná pro existující projekt"))
over("výpis: verze pro zmizelý projekt jde k smazání", s["2.1.0"][0] == "smazat" and s["2.5.0"][0] == "smazat")
over("výpis: cizí složka není ve výsledku", "neverze" not in s)

r = u.uklid_cache(True)
over("provedeno: smazány jen k tomu určené", not jsou("2.6.0") and not jsou("2.5.0") and not jsou("2.1.0"))
over("provedeno: ostatní zůstaly", jsou("2.10.0", "2.9.0", "2.8.0", "2.7.0", "2.4.0", "2.3.0", "2.2.0") and not r.chyby)
over("provedeno: cizí složka zůstala", os.path.isdir(os.path.join(CACHE, "neverze")))
over("druhý běh nic nemaže", u.uklid_cache(True).radky and all(x[2] == "nechat" for x in u.uklid_cache(True).radky))

# Session začne verzi používat těsně před smazáním: verze zůstane.
verze("2.0.5")
verze("2.0.6")
puvodni = u._pouziva
volani = {}


def _zacala(slozka):
    volani[slozka] = volani.get(slozka, 0) + 1
    return ["999"] if volani[slozka] > 1 and slozka.endswith("2.0.5") else puvodni(slozka)


u._pouziva = _zacala
r = u.uklid_cache(True)
u._pouziva = puvodni
over("session začala během úklidu: verze zůstala", jsou("2.0.5") and not jsou("2.0.6"))

# Bez čitelného installed_plugins.json se nesmaže nic.
verze("1.0.0")
os.remove(os.path.join(PLUGINY, "installed_plugins.json"))
r = u.uklid_cache(True)
over("bez installed_plugins.json zůstane vše", jsou("1.0.0", "2.0.5") and all(x[2] == "nechat" for x in r.radky))

# Chyba mazání je chyba, ne pád.
instalace("2.3.0")
puvodni_smaz = u._smaz_strom


def _nejde(slozka):
    raise PermissionError(13, "Přístup byl odepřen", slozka)


u._smaz_strom = _nejde
r = u.uklid_cache(True)
u._smaz_strom = puvodni_smaz
over("selhání mazání: chyba, složka zůstala", r.chyby and jsou("1.0.0") and any(x[2] == "chyba" for x in r.radky))

# Dva kořeny (profil Cloudroomu) se uklízejí zvlášť, stejný kořen dvakrát jednou.
profil = os.path.join(TMP, ".gui-cloudroom", "plugins", "accounts", "profiles", "p1", "plugins")
os.makedirs(os.path.join(profil, "cache", "agent-kit", "agent-kit", "2.0.1"))
os.makedirs(os.path.join(profil, "cache", "agent-kit", "agent-kit", "2.0.0"))
over("kořeny: ~/.claude/plugins a profil Cloudroomu", u._koreny_pluginu() == [PLUGINY, profil])
os.environ["CLAUDE_CONFIG_DIR"] = os.path.dirname(profil)
over("kořeny: stejný kořen jen jednou", u._koreny_pluginu() == [PLUGINY, profil])
del os.environ["CLAUDE_CONFIG_DIR"]

# Skutečná kontrola procesu: vlastní proces žije, skončený ne, špatný čas vzniku = jiný proces.
u._bezi = SKUTECNA_BEZI
over("vlastní proces žije", u._bezi(os.getpid(), None))
dite = subprocess.Popen([sys.executable, "-I", "-c", "pass"])
dite.wait()
over("skončený proces nežije", not u._bezi(dite.pid, None))
if os.name == "nt":
    over("jiný čas vzniku procesu = jiný proces (znovu použité PID)", not u._bezi(os.getpid(), 1))

# main: cache se uklízí jen bez zadaných cest (je společná pro celý počítač, ne pro jedno repo).
volano = []
u.uklid_cache = lambda provest: volano.append(provest) or u.Vysledek("cache")
u.room_vlakna, u.room_prostredi = (lambda: []), (lambda: [])
os.makedirs(os.path.join(TMP, "Dev"))
os.makedirs(os.path.join(TMP, "repo"))
with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    u.main(["--provest", os.path.join(TMP, "repo")])
over("úklid jen jednoho repa cache nesmaže", volano == [])
with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    u.main(["--provest"])
over("úklid všech repí uklidí i cache (s --provest)", volano == [True])

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'Vše OK' if not chyby else f'Chyb: {chyby}'}")
sys.exit(1 if chyby else 0)
