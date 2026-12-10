"""Pauza koordinátorů: uživatel řekne „pauza“ a koordinátoři dotáhnou rozběhnutou práci, ale nic nového nezačnou.

Uživatel 10. 12. 2026: koordinátoři pálí předplatné a chce si část nechat; „dneska už nechci nic dělat, dodělat jen
práci, která je rozdělená, a nic nového nezačínat“. Pauza platí do nejbližších 8:00 (ranní koordinátor dne pak jede
normálně) a týká se jen koordinátorů, rutiny běží dál (uživatel 10. 12. 2026).

Stav je soubor `~/.agents/pauza.txt` s koncem pauzy (`2026-12-11T08:00`); po konci se nepočítá. Platí jen na tomto PC
(koordinátoři běží lokálně, cloudové vlákno soubor nevidí).
- UserPromptSubmit (`pauza.py` bez argumentů): zpráva uživatele přesně „pauza“ pauzu zapne a pošle pokyn všem otevřeným
  koordinátorům, „konec pauzy“ ji vypne; agent dostane výsledek jako kontext. Jiná zpráva nic nedělá.
- `koordinator.py` během pauzy nikoho nevrací k práci.
- Ručně: `python -I hooks/pauza.py zapni|vypni|stav`.
Test: python -I tests/test_pauza.py
"""
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spolecne import spust, zapis_chybu  # noqa: E402

SOUBOR = os.environ.get("AGENT_KIT_PAUZA") or os.path.join(os.path.expanduser("~"), ".agents", "pauza.txt")
KONEC_HODINA = 8
LIMIT_S = 8  # jedno volání room-cli; hook má limit 60 s
PRACOVNIK = re.compile(r"#\d+\b")
MIN_DETI = 2  # jako `koordinator.py`: jednorázové delegování z běžného vlákna nestačí

ZPRAVA = (
    "⏸️ PAUZA od uživatele do {konec}: nic nového.\n"
    "- Nezačínej žádný nový ticket ani nové pracovní pod-vlákno a nedoplňuj kapacitu.\n"
    "- Dotáhni jen rozběhnutou práci: běžící pod-vlákna, jejich už otevřená PR (review, CI, sloučení podle pravidel), "
    "ověření nasazení. Rozhodnutí, na kterém rozběhnutá práce stojí, polož uživateli hned, ne ráno.\n"
    "- Nenastavuj budíky na hledání nové práce; budíky `wake`, které čekají jen na novou práci, smaž.\n"
    "- Až rozběhnutá práce doběhne, zapiš stav do ticketů (prace-workflow, bod 6) a skonči tah kartou se slovem „pauza“.\n"
    "- Pauza platí do {konec}, nebo dokud uživatel výslovně neřekne pokračovat (zpráva „konec pauzy“)."
)


def konec_pauzy(ted):
    """Nejbližší 8:00 po `ted`."""
    konec = ted.replace(hour=KONEC_HODINA, minute=0, second=0, microsecond=0)
    return konec if ted < konec else konec + datetime.timedelta(days=1)


def aktivni(ted=None, soubor=None):
    """Konec platné pauzy (datetime), jinak None. Chybějící, rozbitý nebo prošlý soubor = bez pauzy."""
    try:
        with open(soubor or SOUBOR, encoding="utf-8") as f:
            konec = datetime.datetime.fromisoformat(f.read().strip())
        konec = konec.replace(tzinfo=None)
    except (OSError, ValueError):
        return None
    return konec if (ted or datetime.datetime.now()) < konec else None


def koordinatori(vlakna, sam=None):
    """Id otevřených koordinátorů kromě `sam`: vlákno bez rodiče, které založilo aspoň MIN_DETI pod-vláken `#<č> …` (i archivovaných,
    jako `koordinator.py`), nebo se jmenuje „Koordinátor…“."""
    deti = {}
    for v in vlakna:
        if PRACOVNIK.match(str(v.get("title", ""))):
            deti[v.get("parentThreadId")] = deti.get(v.get("parentThreadId"), 0) + 1
    return [v["id"] for v in vlakna
            if not v.get("parentThreadId") and not v.get("archivedAt") and v.get("id") != sam
            and (deti.get(v["id"], 0) >= MIN_DETI or str(v.get("title", "")).startswith("Koordinátor"))]


def zapni(ted=None, room_cli=None):
    """Zapne pauzu a pošle pokyn ostatním koordinátorům; vrátí (konec, počet oslovených, počet neúspěšných, pokyn pro
    vlastní vlákno, když je samo koordinátor, jinak None)."""
    room_cli = room_cli or (lambda prikaz: spust(prikaz, LIMIT_S))
    konec = konec_pauzy(ted or datetime.datetime.now())
    os.makedirs(os.path.dirname(SOUBOR), exist_ok=True)
    with open(SOUBOR, "w", encoding="utf-8") as f:
        f.write(konec.strftime("%Y-%m-%dT%H:%M") + "\n")
    try:
        vlakna = json.loads(room_cli(["room-cli", "thread", "list", "--json", "--all", "--include-archived",
                                         "--fields", "id,title,parentThreadId,archivedAt"]) or "[]")
    except ValueError:
        vlakna = []
    sam = os.environ.get("ROOM_THREAD_ID")
    cil = koordinatori(vlakna, sam)
    text = ZPRAVA.format(konec=f"{konec.day}. {konec.month}. {konec:%H:%M}")
    slozka = tempfile.mkdtemp(prefix="pauza-")
    cesta = os.path.join(slozka, "zprava.md")
    with open(cesta, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        chyby = sum(room_cli(["room-cli", "thread", "tell", v, "--message-file", cesta, "--mode", "queue"]) is None for v in cil)
    finally:
        shutil.rmtree(slozka, ignore_errors=True)
    ja = text if sam and sam in koordinatori(vlakna) else None
    return konec, len(cil), chyby, ja


def vypni():
    try:
        os.remove(SOUBOR)
    except FileNotFoundError:
        pass


def povel(prompt):
    """„zapni“ / „vypni“ podle zprávy uživatele, jinak None."""
    text = re.sub(r"[\s.!]+$", "", str(prompt or "").strip().lower())
    return {"pauza": "zapni", "konec pauzy": "vypni"}.get(text)


def hook(vstup):
    akce = povel(vstup.get("prompt"))
    if akce == "zapni":
        konec, pocet, chyby, ja = zapni()
        kontext = (f"Pauza koordinátorů je zapnutá do {konec.day}. {konec.month}. {konec:%H:%M} (hook agent-kitu `pauza.py`). "
                   f"Pokyn dostalo {pocet - chyby} z {pocet} otevřených koordinátorů; rozběhnutou práci dotáhnou, nic nového nezačnou. "
                   + (f"{chyby} zprávy se nepodařilo poslat, zkus `room-cli thread list` a pošli je ručně. " if chyby else "")
                   + (f"Platí i pro tebe, jsi koordinátor:\n{ja}\nOdpověz uživateli jednou větou a dál se řiď tímto pokynem. "
                      if ja else "Odpověz uživateli jednou větou; nic dalšího nedělej. ")
                   + "Zrušení: zpráva „konec pauzy“.")
    elif akce == "vypni":
        vypni()
        kontext = ("Pauza koordinátorů je vypnutá (hook agent-kitu `pauza.py`). Odpověz uživateli jednou větou. "
                   "Koordinátory sama nerozjede: rozjedou se ranním koordinátorem dne nebo zprávou uživatele.")
    else:
        return None
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": kontext}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    argument = sys.argv[1] if len(sys.argv) > 1 else None
    if argument == "zapni":
        konec, pocet, chyby, _ = zapni()
        print(f"Pauza do {konec:%Y-%m-%d %H:%M}, pokyn {pocet - chyby} z {pocet} koordinátorů.")
    elif argument == "vypni":
        vypni()
        print("Pauza vypnutá.")
    elif argument == "stav":
        konec = aktivni()
        print(f"Pauza do {konec:%Y-%m-%d %H:%M}." if konec else "Bez pauzy.")
    else:
        try:
            sys.stdin.reconfigure(encoding="utf-8")
            vysledek = hook(json.load(sys.stdin))
            if vysledek:
                print(json.dumps(vysledek, ensure_ascii=False))
        except Exception as chyba:
            zapis_chybu("pauza", chyba)
    sys.exit(0)
