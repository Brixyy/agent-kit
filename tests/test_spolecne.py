"""Test společného modulu háčků (log chyb, spouštění, repozitář, účet, rozbor shellu): python -I tests/test_spolecne.py"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8")
HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
DOMOV = tempfile.mkdtemp(prefix="spolecne-")
chyby = []


def zapis(ok, popis):
    print(("OK    " if ok else "CHYBA ") + popis)
    if not ok:
        chyby.append(popis)


_spec = importlib.util.spec_from_file_location("spolecne", os.path.join(HOOKS, "spolecne.py"))
spolecne = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spolecne)
spolecne.LOG = os.path.join(DOMOV, "logs", "hooky.log")

# 1. Zápis: čas, háček, typ chyby, zpráva a místo; víceřádková zpráva zůstane na jednom řádku.
try:
    raise ValueError("rozbitý\nvstup")
except ValueError as chyba:
    spolecne.zapis_chybu("zkouska", chyba)
with open(spolecne.LOG, encoding="utf-8") as f:
    radky = f.read().splitlines()
zapis(len(radky) == 1 and "zkouska: ValueError: rozbitý vstup (test_spolecne.py:" in radky[0], "zápis chyby: " + str(radky))

# 2. Velký log se přesune do zálohy.
with open(spolecne.LOG, "a", encoding="utf-8") as f:
    f.write("x" * (spolecne.MAX_LOG + 1))
spolecne.zapis_chybu("zkouska", RuntimeError("po rotaci"))
with open(spolecne.LOG, encoding="utf-8") as f:
    obsah = f.read()
zapis(os.path.exists(spolecne.LOG + ".1") and obsah.count("\n") == 1 and "po rotaci" in obsah, "rotace logu")

# 3. Log v nezapisovatelném místě háček neshodí.
spolecne.LOG = os.path.join(DOMOV, "soubor", "hooky.log")
with open(os.path.join(DOMOV, "soubor"), "w") as f:
    f.write("")
try:
    spolecne.zapis_chybu("zkouska", OSError("bez logu"))
    zapis(True, "nezapisovatelný log nespadne")
except Exception as chyba:  # noqa: BLE001
    zapis(False, f"nezapisovatelný log spadl: {chyba!r}")

# 4. Háček s rozbitým vstupem skončí 0, nic nevypíše na stdout a chybu zapíše do logu (dřív ji tiše spolkl).
for hacek in ("hlavni_vetev", "koordinator", "obrazky", "otazka", "pro_tebe", "verze"):
    domov = tempfile.mkdtemp(prefix=hacek + "-", dir=DOMOV)
    prostredi = dict(os.environ, HOME=domov, USERPROFILE=domov, PYTHONIOENCODING="utf-8")
    prostredi.pop("AGENT_KIT_LOG", None)
    vysledek = subprocess.run([sys.executable, "-I", os.path.join(HOOKS, hacek + ".py")], input="{rozbitý json",
                              capture_output=True, text=True, encoding="utf-8", env=prostredi, timeout=30)
    log = os.path.join(domov, ".agents", "logs", "hooky.log")
    obsah = open(log, encoding="utf-8").read() if os.path.exists(log) else ""
    zapis(vysledek.returncode == 0 and not vysledek.stdout and f" {hacek}: JSONDecodeError" in obsah
          and "hooky.log" in vysledek.stderr, f"{hacek}: rozbitý vstup → log ({vysledek.returncode}, {obsah.strip()[:80]})")



def beh(hacek, vstup, cwd=None, log=None):
    """Spustí háček s dočasným domovem; vrátí obsah logu (výchozího, nebo $AGENT_KIT_LOG)."""
    domov = tempfile.mkdtemp(prefix=hacek + "-", dir=DOMOV)
    prostredi = dict(os.environ, HOME=domov, USERPROFILE=domov, PYTHONIOENCODING="utf-8")
    prostredi.pop("AGENT_KIT_LOG", None)
    if log:
        prostredi["AGENT_KIT_LOG"] = log
    subprocess.run([sys.executable, "-I", os.path.join(HOOKS, hacek + ".py")], input=vstup, capture_output=True, text=True,
                   encoding="utf-8", env=prostredi, cwd=cwd, timeout=60)
    cesta = log or os.path.join(domov, ".agents", "logs", "hooky.log")
    return open(cesta, encoding="utf-8").read() if os.path.exists(cesta) else ""


# 5. kontext: rozbitý vstup při startu session.
zapis(" kontext: JSONDecodeError" in beh("kontext", "{rozbitý json"), "kontext: rozbitý vstup → log")
# 6. pro_tebe: chybějící nastavení projektu se přeskočí potichu, neplatné se zapíše.
projekt = tempfile.mkdtemp(prefix="projekt-", dir=DOMOV)
vstup = json.dumps({"hook_event_name": "Stop", "cwd": projekt, "transcript_path": ""})
zapis("pro_tebe" not in beh("pro_tebe", vstup), "pro_tebe: chybějící nastavení projektu nic nezapíše")
os.makedirs(os.path.join(projekt, ".claude"))
with open(os.path.join(projekt, ".claude", "settings.json"), "w", encoding="utf-8") as f:
    f.write("{rozbité")
zapis(" pro_tebe: JSONDecodeError" in beh("pro_tebe", vstup), "pro_tebe: neplatné nastavení projektu → log")
# 7. $AGENT_KIT_LOG přesměruje log (testy háčků ho používají, ať nepíšou do skutečného logu).
jiny = os.path.join(DOMOV, "jiny", "hooky.log")
zapis(" otazka: JSONDecodeError" in beh("otazka", "{x", log=jiny), "AGENT_KIT_LOG přesměruje log")

# 8. Společné spouštění (krok 21): výstup, chyba, vypršení času se zabitím stromu, repozitář z origin, účet.
zapis(spolecne.spust([sys.executable, "-I", "-c", "print('ahoj')"], 10).strip() == "ahoj", "spust: výstup")
zapis(spolecne.spust([sys.executable, "-I", "-c", "import sys; sys.exit(3)"], 10) is None, "spust: chybový kód → None")
zapis(spolecne.spust(["neexistujici-program-xyz"], 5) is None, "spust: chybějící program → None")
zacatek = time.time()
vysledek = spolecne.spust([sys.executable, "-I", "-c", "import time; time.sleep(30)"], 0.5)
zapis(vysledek is None and time.time() - zacatek < 10, f"spust: vypršení času ({time.time() - zacatek:.1f} s)")
for adresa, ocekavano in [("https://github.com/Brixyy/agent-kit.git\n", ("Brixyy/agent-kit", None)),
                          ("git@github.com:Brixyy/asistent.git", ("Brixyy/asistent", None)),
                          ("https://gitlab.com/a/b.git", None), (None, None)]:
    zapis(spolecne.repozitar("x", lambda prikaz, cwd, a=adresa: a, s_korenem=False) == ocekavano, f"repozitar: {adresa!r}")
zapis(spolecne.repozitar("x", lambda prikaz, cwd: "C:/repo" if "rev-parse" in prikaz else "https://github.com/a/b")
      == ("a/b", "C:/repo"), "repozitar: s kořenem")
os.environ["AGENT_KIT_UCET"] = "nekdo"
zapis(spolecne.ucet() == "nekdo", "ucet: z AGENT_KIT_UCET")


# Rozbor shellu pro pojistku a budík (krok 4): program na prvním místě, obálky pryč, text v uvozovkách není příkaz.
def _rozbor(text, ps=False):
    return [[s for s, _ in p.slova] for p in spolecne.prikazy(text, ps) if p.slova]


for text, ps, ocekavano in [
    ("sudo -u x env A=1 timeout 5 git status", False, [["git", "status"]]),
    ("echo 'a; git gc' && gh pr list", False, [["echo", "a; git gc"], ["gh", "pr", "list"]]),
    ('sh -c "git gc"', False, [["git", "gc"]]),
    ("bash <<'EOF'\ngit gc\nEOF", False, [["git", "gc"]]),
    ("cat <<EOF\ngit gc\nEOF", False, [["cat"]]),
    ("x=$(git gc) ; echo ok", False, [["git", "gc"], ["echo", "ok"]]),
    ("git -C 'my repo' log 2>&1 | tail -1", False, [["git", "-C", "my repo", "log"], ["tail", "-1"]]),
    ('cmd /c "rd /s /q x"', False, [["rd", "/s", "/q", "x"]]),
    ("g''h pr list # komentář", False, [["gh", "pr", "list"]]),
    ("$r = gh pr list", True, [["gh", "pr", "list"]]),
    ("& \"C:\\Program Files\\gh.exe\" pr list", True, [["C:\\Program Files\\gh.exe", "pr", "list"]]),
    ("@'\ngit gc\n'@ | Out-File x", True, [["git gc"], ["Out-File", "x"]]),
]:
    zapis(_rozbor(text, ps) == ocekavano, f"prikazy: {text!r} → {_rozbor(text, ps)}")
roura = spolecne.prikazy("find . | xargs -0 rm")
zapis(roura[-1].program == "rm" and roura[-1].z_roury, "prikazy: xargs předá cíle z roury")
zapis(any(p.skryty for p in spolecne.prikazy('eval "$X"')), "prikazy: eval s proměnnou nejde rozebrat")
zapis(spolecne.nazev_programu("C:\\bin\\GH.EXE") == "gh" and spolecne.nazev_programu("vercel@latest") == "vercel",
      "nazev_programu: cesta, přípona a verze")

shutil.rmtree(DOMOV, ignore_errors=True)
print("Vše prošlo" if not chyby else f"Selhalo: {len(chyby)}")
sys.exit(1 if chyby else 0)
