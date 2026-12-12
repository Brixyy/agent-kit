"""Testy semaforu v hooku (hooks/semafor.py, volá ho budik.py): python -I tests/test_semafor.py

Rozpoznání Local spawnu a těžkých příkazů, rozhodnutí podle stavu semaforu (měření podstrčené)
a napojení na hook budik.py (ten je v seznamu hooků PreToolUse na Bash a PowerShell).
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
KOREN = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".semafor-test.log")
os.environ["AGENT_KIT_LOG"] = LOG  # před importem: spolecne.LOG se čte při načtení
sys.path.insert(0, os.path.join(KOREN, "hooks"))
import semafor  # noqa: E402

chyby = 0


def over(nazev, ok):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + nazev)


S = 'room-cli thread spawn --parent-self --project "$ROOM_PROJECT_ID" --prompt-file zadani.md'
PRIPADY = [
    # Local spawn
    (S, "spawn"),
    (S + " --new-environment worktree", "spawn"),
    (S + " --machine local", "spawn"),
    ("& $env:ROOM_CLI_CMD thread spawn --parent-self --prompt x", "spawn"),
    ("room-cli.cmd thread spawn --prompt x", "spawn"),
    ("cd /x && python -I scripts/bez_1m.py && room-cli thread spawn --prompt x", "spawn"),
    # Cloud spawn a jiné příkazy room-cli
    (S + " --machine cloud --base-branch main", None),
    (S + " --machine=cloud", None),
    (S + ' --machine "cloud"', None),
    ("room-cli thread spawn --help", None),
    ("room-cli thread list --json", None),
    ("room-cli wake 5m 'zkontroluj CI'", None),
    ('echo "room-cli thread spawn --prompt x"', None),
    ('git commit -m "room-cli thread spawn"', None),
    # těžké příkazy
    ("npm test", "tezke"),
    ("npm run build", "tezke"),
    ("pnpm build", "tezke"),
    ("yarn test:e2e", "tezke"),
    ("bun run test", "tezke"),
    ("pytest", "tezke"),
    ("python -m pytest tests", "tezke"),
    ("npx vitest run", "tezke"),
    ("npx next build", "tezke"),
    ("cargo build --release", "tezke"),
    ("dotnet test", "tezke"),
    ("npx playwright test", "tezke"),
    # lehké příkazy
    ("npm run lint", None),
    ("npm install", None),
    ("npm run dev", None),
    ("python -I tests/test_uklid.py", None),
    ("git status", None),
    ("ls -la", None),
]
for prikaz, cekano in PRIPADY:
    vysledek = semafor.druh(prikaz)
    over(f"{prikaz!r} → {vysledek}", vysledek == cekano)
over("PowerShell: Local spawn", semafor.druh("& $env:ROOM_CLI_CMD thread spawn --prompt x", ps=True) == "spawn")


def mereni(stav, duvody=("14 sessions agentů (červená od 10)",)):
    return lambda vzorek: {"stav": stav, "duvody": list(duvody) if stav != "zelena" else []}


cervena = semafor.odpoved(S, zmer=mereni("cervena"))
over("červená + Local spawn = zastavit s důvodem a cestou do cloudu",
     cervena["hookSpecificOutput"]["permissionDecision"] == "deny"
     and "PC je přetížené (14 sessions" in cervena["hookSpecificOutput"]["permissionDecisionReason"]
     and "--machine cloud" in cervena["hookSpecificOutput"]["permissionDecisionReason"])
zluta = semafor.odpoved(S, zmer=mereni("zluta"))
over("žlutá + Local spawn = jen upozornit",
     "permissionDecision" not in zluta["hookSpecificOutput"] and "žlutý" in zluta["hookSpecificOutput"]["additionalContext"])
over("zelená + Local spawn = nic", semafor.odpoved(S, zmer=mereni("zelena")) is None)
tezke = semafor.odpoved("npm run build", zmer=mereni("cervena"))
over("červená + těžký příkaz = jen upozornit",
     "permissionDecision" not in tezke["hookSpecificOutput"] and "CI" in tezke["systemMessage"])
over("žlutá + těžký příkaz = nic", semafor.odpoved("npm run build", zmer=mereni("zluta")) is None)
over("Cloud spawn se neměří", semafor.odpoved(S + " --machine cloud", zmer=lambda v: 1 / 0) is None)
over("lehký příkaz se neměří", semafor.odpoved("git status", zmer=lambda v: 1 / 0) is None)
over("chyba měření nic neblokuje a zapíše se do logu",
     semafor.odpoved(S, zmer=lambda v: 1 / 0) is None and "ZeroDivisionError" in open(LOG, encoding="utf-8").read())
os.remove(LOG)
over("vzorek CPU v hooku nechá rezervu v limitu 5 s", semafor.VZOREK_S <= 2)

budik = open(os.path.join(KOREN, "hooks", "budik.py"), encoding="utf-8").read()
over("budik.py volá semafor", "from semafor import odpoved as semafor" in budik and "semafor(prikaz, ps)" in budik)
hooky = json.load(open(os.path.join(KOREN, "hooks", "hooks.json"), encoding="utf-8"))["hooks"]["PreToolUse"]
limit = [h["timeout"] for s in hooky if s["matcher"] == "Bash|PowerShell" for h in s["hooks"] if "budik.py" in h["command"]]
over(f"budik.py v PreToolUse na Bash|PowerShell s limitem aspoň 5 s ({limit})", limit and limit[0] >= 5)

print("VŠE OK" if not chyby else f"{chyby} CHYB")
sys.exit(1 if chyby else 0)
