"""Testy semaforu zátěže (scripts/zatez.py): python -I tests/test_zatez.py

1. Vyhodnocení prahů a rozpoznání sessions na smyšlených hodnotách (všude).
2. Skutečné měření: tvar JSON (stabilní pro rutinu v Brixyy/asistent) a doba do ~3 s.
"""
import json
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KOREN, "scripts"))
import zatez  # noqa: E402

chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


v = zatez.vyhodnot
over("zelená: vše pod prahy", v(40, 30, 3) == ("zelena", []))
over("žlutá od 70 % CPU", v(70, 30, 3)[0] == "zluta")
over("žlutá pod 16 GB volné RAM", v(10, 15.9, 3)[0] == "zluta")
over("žlutá od 7 sessions", v(10, 30, 7)[0] == "zluta")
over("červená od 85 % CPU", v(85, 30, 3)[0] == "cervena")
over("červená pod 8 GB volné RAM", v(10, 7.9, 3)[0] == "cervena")
over("sessions samy nejvýš žlutá (13 sessions, CPU 20 %, 27 GB volné)", v(20, 27.6, 13)[0] == "zluta")
over("sessions přes červený práh + CPU žluté = červená", v(72, 30, 10)[0] == "cervena")
over("sessions přes červený práh + RAM žlutá = červená", v(20, 12, 10)[0] == "cervena")
over("sessions jen žluté + CPU žluté = žlutá", v(72, 30, 8)[0] == "zluta")
stav, duvody = v(90, 7, 12)
over(f"červená vypíše všechny důvody ({duvody})", stav == "cervena" and len(duvody) == 3)
over("červená přebije žlutou (CPU červená, RAM žlutá)", v(90, 12, 3) == ("cervena", ["CPU 90 % (červená od 85 %)"]))
over("nezměřená hodnota stav nezhorší", v(None, None, None) == ("zelena", []))
over("prahy jsou jen v PRAHY", v(50, 30, 3, {"cervena": {"cpu_procent": 50, "ram_volna_gb": 0, "sessions": 99},
                                             "zluta": {"cpu_procent": 99, "ram_volna_gb": 0, "sessions": 99}})[0]
     == "cervena")

s = zatez.je_session
over("session: claude CLI", s("claude.exe", r"C:\Users\Admin\.local\bin\claude.exe", "node.exe"))
over("session: codex CLI", s("codex.exe", r"C:\Users\Admin\AppData\Roaming\npm\codex.exe", "pwsh.exe"))
over("není session: aplikace Claude", not s("claude.exe", r"C:\Users\Admin\AppData\Local\AnthropicClaude\app\claude.exe", ""))
over("není session: aplikace Codex (WindowsApps)",
     not s("codex.exe", r"C:\Program Files\WindowsApps\OpenAI.Codex_1\app\resources\codex.exe", ""))
over("není session: pod-proces claude.exe pod claude.exe", not s("claude.exe", r"C:\x\claude.exe", "claude.exe"))
over("není session: jiný program", not s("node.exe", r"C:\x\node.exe", "claude.exe"))
over("session na Linuxu (jméno bez .exe)", s("claude", "", "bash"))

zacatek = time.time()
beh = subprocess.run([sys.executable, "-I", os.path.join(KOREN, "scripts", "zatez.py"), "--json"],
                     capture_output=True, text=True, encoding="utf-8")
trvani = time.time() - zacatek
try:
    vysledek = json.loads(beh.stdout)
except ValueError:
    vysledek = {}
KLICE = {"verze", "stav", "duvody", "cpu_procent", "ram_volna_gb", "ram_celkem_gb", "sessions", "prahy", "mereni_s"}
over(f"--json: stabilní klíče ({sorted(vysledek)})", KLICE <= set(vysledek) and vysledek.get("verze") == 1)
over("--json: stav je zelena/zluta/cervena", vysledek.get("stav") in ("zelena", "zluta", "cervena"))
over("--json: na tomto stroji změří CPU i RAM",
     isinstance(vysledek.get("cpu_procent"), float) and isinstance(vysledek.get("ram_volna_gb"), float))
over(f"měření do 3 s ({trvani:.2f} s)", trvani < 3.0)
print("   ", vysledek)
radek = zatez.radek(dict(vysledek, cpu_procent=None)) if vysledek else ""
over(f"řádek pro člověka snese nezměřenou hodnotu ({radek})", "CPU ? %" in radek)

print("VŠE OK" if not chyby else f"{chyby} CHYB")
sys.exit(1 if chyby else 0)
