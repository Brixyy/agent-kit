"""Testy napojení na Cloudroom (Brixyy/agent-kit#137): python -I tests/test_cloudroom.py"""
import os
import shutil
import subprocess
import sys
import tempfile

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CR = os.path.join(KIT, "cloudroom")


def symlinky_jdou(slozka):
    """Windows bez vývojářského režimu nebo práv symbolické odkazy nepustí (WinError 1314)."""
    try:
        os.symlink(sys.executable, os.path.join(slozka, "zkouska"))
        return True
    except (OSError, NotImplementedError):
        return False


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    chyby = 0

    def over(podminka, popis):
        nonlocal chyby
        print(("OK    " if podminka else "CHYBA ") + popis)
        chyby += not podminka

    with open(os.path.join(CR, "instrukce.md"), encoding="utf-8") as f:
        instrukce = f.read()
    over(len(instrukce) < 3000, f"instrukce jsou krátký rozcestník ({len(instrukce)} znaků < 3000)")
    for kus in ("repos/Brixyy/agent-kit/contents/global/AGENTS.md", "repos/Brixyy/asistent/contents/pamet/pro-agenty.md",
                "Globální pravidla pro AI agenty (agent-kit)", "Cloud thread", "Local thread", "PowerShell"):
        over(kus in instrukce, f"instrukce obsahují {kus!r}")
    with open(os.path.join(KIT, "global", "AGENTS.md"), encoding="utf-8") as f:
        over(f.readline().startswith("# Globální pravidla pro AI agenty (agent-kit)"), "nadpis v instrukcích sedí na global/AGENTS.md")

    with open(os.path.join(CR, "setup.sh"), encoding="utf-8") as f:
        setup = f.read()
    over(len(setup) < 20_000, "setup skript pod limitem Cloudroomu 20 000 znaků")
    over("cloudroom/sandbox.sh" in setup, "setup skript spouští cloudroom/sandbox.sh z repa")
    sh = shutil.which("sh")
    if not sh:
        print("PŘESKOČENO kontrola syntaxe a běh sandbox.sh (v tomto prostředí není sh)")
    for skript in ("setup.sh", "sandbox.sh") if sh else ():
        r = subprocess.run([sh, "-n", os.path.join(CR, skript)], capture_output=True)
        over(r.returncode == 0, f"{skript}: syntaxe sh v pořádku")

    # sandbox.sh v čistém domově bez claude a bez gh: pravidla a skills se nakopírují, chybějící výtah se nahlásí.
    with tempfile.TemporaryDirectory() as d:
        if sh and not symlinky_jdou(d):
            print("PŘESKOČENO běh sandbox.sh (symbolické odkazy bez práv, WinError 1314; ověřuje CI)")
            sh = None
        if not sh:
            print("Výsledek:", "vše OK" if not chyby else f"{chyby} chyb")
            sys.exit(1 if chyby else 0)
        domov = os.path.join(d, "domov")
        os.makedirs(os.path.join(domov, ".codex"))
        bin_ = os.path.join(d, "bin")
        os.makedirs(bin_)
        for prikaz in ("python3", "dirname", "grep"):
            cesta = shutil.which(prikaz) or (sys.executable if prikaz == "python3" else None)
            if cesta:
                os.symlink(cesta, os.path.join(bin_, prikaz))
        prostredi = {"HOME": domov, "USERPROFILE": domov, "PATH": bin_, "AGENT_KIT_VYTAH_BEZ_GH": "1",
                     "AGENT_KIT_VYTAH_MISTNE": os.path.join(d, "neni.md")}
        r = subprocess.run([sh, os.path.join(CR, "sandbox.sh")], capture_output=True, env=prostredi)
        vystup = r.stdout.decode("utf-8", "replace")
        over(r.returncode == 0, "sandbox.sh skončí bez chyby")
        for cil in ((".agents", "AGENTS.md"), (".codex", "AGENTS.md"), (".agents", "podrobnosti", "README.md"), (".codex", "podrobnosti", "uklid.md"),
                    (".agents", "skills", "prace-workflow", "SKILL.md")):
            over(os.path.isfile(os.path.join(domov, *cil)), "nakopírováno ~/" + "/".join(cil))
        over(not os.path.exists(os.path.join(domov, ".codex", "hooks.json")), "bez hooku pojistky pro Codex")
        over("setup-failed: agent-kit výtah z paměti" in vystup, "chybějící výtah nahlášen jako setup-failed")
        over("setup-failed: agent-kit pravidla" not in vystup, "pravidla bez selhání")
        over("plugin" not in vystup, "bez claude se plugin nezkouší")

    print("Výsledek:", "vše OK" if not chyby else f"{chyby} chyb")
    sys.exit(1 if chyby else 0)


main()
