"""Test hooku rámečku „Pro tebe“: python -I tests/test_pro_tebe.py"""
import json
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "pro_tebe.py")
DLOUHY = "Podrobnost. " * 60
KOD = "```draft\n" + DLOUHY + "\n```"  # dlouhý obsah, který se do textu nad tabulkou nepočítá
TABULKA = "| | |\n|---|---|\n| ✅ **Výsledek** | hotovo |\n| 👉 **Na tobě** | schval PR |\n| 💡 **Příležitost** | nic |\n| ⏳ **Dělám dál** | nic |\n| 📦 **Archivace** | ne: čeká PR |"
KOD_BEZ = "```\n" + DLOUHY + "\n```"  # dlouhý blok kódu, který není věc k posouzení
KARTA = '::inline-vis{source="thread-storage" file="karty/karta-20261205-150818-2cc6.html"}'
ULOZISTE = tempfile.mkdtemp()  # složka vlákna se souborem karty
os.makedirs(os.path.join(ULOZISTE, "karty"))
open(os.path.join(ULOZISTE, "karty", "karta-20261205-150818-2cc6.html"), "w").close()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import karta  # noqa: E402  (skutečná šablona karty, aby test četl totéž, co píše skript)
# Háčky s rozbitým vstupem zapisují chybu do logu: v testech do dočasného, ne do ~/.agents/logs/hooky.log.
os.environ["AGENT_KIT_LOG"] = os.path.join(tempfile.mkdtemp(prefix="hooky-log-"), "hooky.log")


def karta_s(na_tobe, archivace="ne: x"):
    """Řádek karty se souborem ve složce vlákna, jehož pruh Na tobě nese daný text (#514) a Archivace daný text (#572)."""
    nazev = f"karty/karta-test-{len(os.listdir(os.path.join(ULOZISTE, 'karty')))}.html"
    with open(os.path.join(ULOZISTE, *nazev.split("/")), "w", encoding="utf-8") as f:
        f.write(karta.karta_html({"vysledek": "x", "archivace": archivace, "na_tobe": na_tobe}))
    return f'::inline-vis{{source="thread-storage" file="{nazev}"}}'


ZAPNUTO = tempfile.mkdtemp()  # projekt se zapnutým stylem; má přednost před ~/.claude/settings.json
VYPNUTO = tempfile.mkdtemp()  # projekt s jiným stylem
for slozka, styl in [(ZAPNUTO, "agent-kit:Pro tebe"), (VYPNUTO, "default")]:
    os.makedirs(os.path.join(slozka, ".claude"))
    with open(os.path.join(slozka, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
        json.dump({"outputStyle": styl}, f)


# Uživatelské nastavení: dočasný domov (~/.claude) a CLAUDE_CONFIG_DIR; test nesmí číst skutečné.
PRAZDNY = tempfile.mkdtemp()  # projekt bez nastavení: rozhoduje uživatelské nastavení
DOMOV = tempfile.mkdtemp()
CONFIG = tempfile.mkdtemp()
os.makedirs(os.path.join(DOMOV, ".claude"))
with open(os.path.join(DOMOV, ".claude", "settings.json"), "w", encoding="utf-8") as f:
    json.dump({"outputStyle": "default"}, f)
with open(os.path.join(CONFIG, "settings.json"), "w", encoding="utf-8") as f:
    json.dump({"outputStyle": "agent-kit:Pro tebe"}, f)


def prostredi(config=None, uloziste=None):
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "ROOM_THREAD_STORAGE")}
    env.update(HOME=DOMOV, USERPROFILE=DOMOV)
    if config:
        env["CLAUDE_CONFIG_DIR"] = config
    if uloziste:
        env["ROOM_THREAD_STORAGE"] = uloziste
    return env


def spust(vstup, config=None, uloziste=None):
    if isinstance(vstup, dict):
        vstup = {"cwd": ZAPNUTO, **vstup}
    data = vstup if isinstance(vstup, str) else json.dumps(vstup, ensure_ascii=False)
    p = subprocess.run([sys.executable, "-I", HOOK], input=data, capture_output=True, text=True, encoding="utf-8",
                       env=prostredi(config, uloziste))
    return p.returncode, p.stdout.strip()


def blokuje(vstup, config=None, uloziste=None):
    kod, out = spust(vstup, config, uloziste)
    return kod == 0 and out != "" and json.loads(out)["decision"] == "block"


def pusti(vstup, config=None, uloziste=None):
    kod, out = spust(vstup, config, uloziste)
    return kod == 0 and out == ""


def duvod(vstup, uloziste=None):
    """Text zpětné vazby, kterou hook vrátil (prázdný, když zprávu pustil)."""
    kod, out = spust(vstup, uloziste=uloziste)
    return json.loads(out)["reason"] if kod == 0 and out else ""


def prepis(*zaznamy):
    """Zápis vlákna (JSONL) s danými záznamy; vrátí cestu k souboru."""
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
    for z in zaznamy:
        f.write(json.dumps(z, ensure_ascii=False) + "\n")
    f.close()
    return f.name


UZIVATEL = {"type": "user", "message": {"content": "Pokračuj."}}
OTAZKA = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}
VYSLEDEK = {"type": "user", "message": {"content": [{"type": "tool_result", "content": "odpověď"}]}}
TEXT = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Hotovo."}]}}
BEZ_OTAZKY = prepis(OTAZKA, VYSLEDEK, UZIVATEL, TEXT)  # otázka padla jen v minulé odpovědi
S_OTAZKOU = prepis(UZIVATEL, OTAZKA, VYSLEDEK, TEXT)
META = {"type": "user", "isMeta": True, "message": {"content": [{"type": "text", "text": "Base directory for this skill: x"}]}}
S_META = prepis(UZIVATEL, OTAZKA, VYSLEDEK, META, TEXT)  # po otázce agent zavolal skill
PING = {"type": "user", "message": {"content": "[Director ping] jak to jde?"}}
VLAKNO = {"type": "user", "message": {"content": "[message from thread:thr_abc] hotovo"}}
PO_PROBUZENI = prepis(UZIVATEL, OTAZKA, VYSLEDEK, TEXT, PING, TEXT, VLAKNO, TEXT)  # otázka padla jen v dřívějším kole
JEN_PROBUZENI = prepis(VLAKNO, TEXT, PING, TEXT)  # vlákno z Loopu bez uživatele, otázka nikdy nepadla
# Brixyy/asistent#631: otázku zrušil Cloudroom (uživatel ji neviděl); draft jen v dřívější zprávě kola zapadne
OTAZKA_Q1 = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {}}]}}
ZRUSENA = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "q1", "is_error": True, "content":
           "Cloudroom cancelled this tool call; the user did not reject it. Reason: Thread stopped while awaiting permission approval"}]}}
S_ZRUSENOU = prepis(UZIVATEL, OTAZKA_Q1, ZRUSENA, TEXT)
NEODPOVED = {"type": "assistant", "message": {"content": [{"type": "text", "text": "No response requested."}]}}
ZRUSENA_MINULE = prepis(UZIVATEL, OTAZKA_Q1, ZRUSENA, NEODPOVED, UZIVATEL, TEXT)  # skutečný průběh incidentu #631
DRAFT = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Postup:\n```draft\nDobrý den, …\n```"}]}}
DRAFT_V_KOLE = prepis(UZIVATEL, DRAFT, VYSLEDEK, TEXT)
DRAFT_DRIV = prepis(DRAFT, UZIVATEL, TEXT)  # draft byl v minulé odpovědi, uživatel ho viděl


def ceka(na_tobe, cesta, uvod=""):
    return {"last_assistant_message": uvod + karta_s(na_tobe), "transcript_path": cesta}


TAB_DAT = "| Projekt | Tokeny |\n|---|---|\n| Elyon | 120 |\n| Hub | 80 |"  # tabulka s daty, ne karta
HINT = "převeď na vizuál"

pripady = [
    ("dlouhá zpráva bez tabulky se vrátí", blokuje({"last_assistant_message": DLOUHY})),
    ("tabulka na konci projde", pusti({"last_assistant_message": KOD + "\n\n" + TABULKA})),
    ("Příležitost s obsahem projde", pusti({"last_assistant_message": KOD + "\n\n| | |\n|---|---|\n"
                                            "| ✅ **Výsledek** | hotovo |\n| 👉 **Na tobě** | nic |\n| 💡 **Příležitost** | x |\n| ⏳ **Dělám dál** | nic |\n| 📦 **Archivace** | ano: hotovo |"})),
    ("bez řádku Příležitost se vrátí", blokuje({"last_assistant_message": DLOUHY + "\n\n| | |\n|---|---|\n"
                                              "| ✅ **Výsledek** | hotovo |\n| 👉 **Na tobě** | nic |\n| ⏳ **Dělám dál** | nic |"})),
    ("bez řádku Výsledek se vrátí", blokuje({"last_assistant_message": DLOUHY + "\n\n| | |\n|---|---|\n"
                                           "| 👉 **Na tobě** | nic |\n| 💡 **Příležitost** | nic |\n| ⏳ **Dělám dál** | nic |"})),
    ("bez řádku Archivace se vrátí", blokuje({"last_assistant_message": DLOUHY + "\n\n" + TABULKA.rsplit("\n", 1)[0]})),
    ("dlouhá buňka Archivace se vrátí", blokuje({"last_assistant_message": DLOUHY + "\n\n" + TABULKA.replace("ne: čeká PR", "x" * 260)})),
    ("dlouhá buňka se vrátí", blokuje({"last_assistant_message": DLOUHY + "\n\n" + TABULKA.replace("schval PR", "x" * 260)})),
    ("buňka do limitu projde", pusti({"last_assistant_message": KOD + "\n\n" + TABULKA.replace("schval PR", "x" * 240)})),
    ("jen 👉 bez Dělám dál se vrátí", blokuje({"last_assistant_message": DLOUHY + "\n\n| | |\n|---|---|\n| ✅ **Výsledek** | hotovo |\n| 👉 **Na tobě** | nic |"})),
    ("řádky bez oddělovače |---| se vrátí (nevykreslí se jako tabulka)",
     blokuje({"last_assistant_message": DLOUHY + "\n\n| 👉 **Na tobě** | nic |\n| ⏳ **Dělám dál** | nic |"})),
    ("emoji uvnitř tučného písma projde", pusti({"last_assistant_message": KOD + "\n\n| | |\n|---|---|\n"
                                                "| **✅ Výsledek** | hotovo |\n| **👉 Na tobě** | nic |\n| **💡 Příležitost** | nic |\n| **⏳ Dělám dál** | nic |\n| **📦 Archivace** | ne: x |"})),
    ("tabulka jen nahoře nestačí", blokuje({"last_assistant_message": TABULKA + "\n" + DLOUHY + "\n" + "Další řádek.\n" * 5})),
    ("staré řádky mimo tabulku už nestačí", blokuje({"last_assistant_message": DLOUHY + "\n👉 nic\n💡 `Příležitost` x\n⏳ `Dělám dál` nic"})),
    ("zpráva nad limitem bez tabulky se vrátí", blokuje({"last_assistant_message": "Podrobnost. " * 50})),
    ("starý nadpis sekce už nestačí", blokuje({"last_assistant_message": "### ✅ Hotovo, PR je sloučené\n" + DLOUHY})),
    ("starý rámeček Pro tebe už nestačí", blokuje({"last_assistant_message": "> 📌 **Pro tebe:** x\n" + DLOUHY})),
    ("prostý text nad tabulkou se vrátí", blokuje({"last_assistant_message": DLOUHY + "\n\n" + TABULKA})),
    ("krátká věta nad tabulkou projde", pusti({"last_assistant_message": "Hotovo.\n\n" + KOD + "\n\n" + TABULKA})),
    ("obrázek a vizuál nad tabulkou projdou", pusti({"last_assistant_message": "::inline-vis{file=\"a.html\"}\n![x](<C:/a.png>)\n"
                                                    + KOD + "\n\n" + TABULKA})),
    ("delší Výsledek do limitu projde", pusti({"last_assistant_message": TABULKA.replace("| hotovo |", "| " + "x" * 450 + " |")})),
    ("Výsledek nad limitem se vrátí", blokuje({"last_assistant_message": TABULKA.replace("| hotovo |", "| " + "x" * 520 + " |")})),
    ("text pod tabulkou se počítá a vrátí", blokuje({"last_assistant_message": DLOUHY + "\n\n" + TABULKA + "\n\nPoznámka."})),
    ("~~~ blok s vnořeným ``` se nepočítá", pusti({"last_assistant_message": "~~~\n```\n" + DLOUHY + "\n~~~\n\n" + TABULKA})),
    ("karta na konci projde", pusti({"last_assistant_message": KOD + "\n\n" + KARTA})),
    ("jen karta projde", pusti({"last_assistant_message": KARTA})),
    ("karta se souborem ve složce vlákna projde", pusti({"last_assistant_message": DLOUHY[:150] + "\n\n" + KARTA}, uloziste=ULOZISTE)),
    ("ručně napsaná karta bez souboru se vrátí", blokuje({"last_assistant_message": KOD + "\n\n" + KARTA.replace("2cc6", "ffff")},
                                                         uloziste=ULOZISTE)),
    ("odkazy na soubory nad kartou projdou", pusti({"last_assistant_message": "\n".join(
        f"{i}. 📄 [soubor {i} s dlouhým názvem](<C:/Users/Admin/Dev/projekt/slozka/soubor-{i}.md>)" for i in range(1, 6))
        + "\n📁 [složka](<C:/Users/Admin/Dev/projekt>)\n\n" + KARTA})),
    ("závorka v cestě odkazu projde", pusti({"last_assistant_message": "\n".join(
        f"📄 [faktura ({i}).pdf](<C:/Program Files (x86)/doklady/faktura ({i}).pdf>)" for i in range(1, 6)) + "\n\n" + KARTA})),
    ("odstavec zabalený do odkazu bez ikony se vrátí", blokuje({"last_assistant_message": "- [" + "Podrobnost. " * 25 + "](x)\n\n"
                                                              + KARTA})),
    ("věta s odkazem uprostřed se počítá jako text", blokuje({"last_assistant_message": ("Viz [soubor](<C:/a.md>) a dál. " * 8)
                                                            + "\n\n" + KARTA})),
    ("odkazy na vlákna nad kartou se nepočítají (#262)", pusti({"last_assistant_message": "Hotovo.\n" + "\n".join(
        f"↗ @thread:thr_abcdefgh{i}" for i in range(12)) + "\n" + KARTA})),
    ("text za odkazem na vlákno se počítá", blokuje({"last_assistant_message": "↗ @thread:thr_a " + "Podrobnost. " * 25 + "\n" + KARTA})),
    # Brixyy/asistent#614: tabulka s daty v textu zmizí ve sbaleném textu, hláška řekne, kam s ní
    ("zpráva s tabulkou dat bez karty: hláška radí převést na vizuál", HINT in duvod({"last_assistant_message": DLOUHY + "\n\n" + TAB_DAT})),
    ("zpráva bez tabulky: hláška o vizuálu není", duvod({"last_assistant_message": DLOUHY}) != "" and HINT not in duvod({"last_assistant_message": DLOUHY})),
    ("tabulka dat a karta s textem nad ní: hláška radí převést na vizuál",
     HINT in duvod({"last_assistant_message": DLOUHY + "\n\n" + TAB_DAT + "\n\n" + KARTA})),
    ("závěrečná tabulka karty sama hlášku o vizuálu nevyvolá", duvod({"last_assistant_message": DLOUHY + "\n\n" + TABULKA}) != ""
     and HINT not in duvod({"last_assistant_message": DLOUHY + "\n\n" + TABULKA})),
    ("tabulka dat nad závěrečnou tabulkou karty: hláška radí převést na vizuál",
     HINT in duvod({"last_assistant_message": DLOUHY + "\n\n" + TAB_DAT + "\n\n" + TABULKA})),
    ("stavová tabulka s ✅ ve sloupci se za kartu nepovažuje: hláška radí vizuál",
     HINT in duvod({"last_assistant_message": DLOUHY + "\n\n| Krok | Stav |\n|---|---|\n| Testy | ✅ |\n| Nasazení | ⏳ |"})),
    ("tabulka v bloku kódu hlášku o vizuálu nevyvolá",
     duvod({"last_assistant_message": DLOUHY + "\n\n```\n" + TAB_DAT + "\n```"}) != ""
     and HINT not in duvod({"last_assistant_message": DLOUHY + "\n\n```\n" + TAB_DAT + "\n```"})),
    ("dlouhá buňka a tabulka dat: hláška radí převést na vizuál",
     HINT in duvod({"last_assistant_message": DLOUHY + "\n\n" + TAB_DAT + "\n\n" + TABULKA.replace("schval PR", "x" * 260)})),
    # Brixyy/asistent#572: Archivace „ne“ kvůli práci, která běží jinde
    ("Archivace ne kvůli Loopu se vrátí", blokuje({"last_assistant_message": karta_s("", "ne: běží jako Loop")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli ticketu se vrátí", blokuje({"last_assistant_message": karta_s("", "ne: zbývající měření v ticketu")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli pilotu se vrátí", blokuje({"last_assistant_message": karta_s("", "ne: pilot běží na 50 %")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli jinému vláknu se vrátí", blokuje({"last_assistant_message": karta_s("", "ne: práce v jiném vlákně")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli vlastnímu CI projde", pusti({"last_assistant_message": karta_s("", "ne: čeká CI u PR #12")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli budíku vlákna projde", pusti({"last_assistant_message": karta_s("", "ne: čeká budík na ověření po nasazení")}, uloziste=ULOZISTE)),
    ("Archivace ne u vlákna, do kterého Loop píše (same-thread), projde", pusti({"last_assistant_message": karta_s("", "ne: běží Loop, který píše do tohoto vlákna (same-thread)")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli budíku tohoto vlákna z Loopu projde", pusti({"last_assistant_message": karta_s("", "ne: čeká budík, běží Loop")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli Loopu bez vazby na toto vlákno se vrátí", blokuje({"last_assistant_message": karta_s("", "ne: Loop běží opakovaně každý den")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli práci jiného vlákna se vrátí", blokuje({"last_assistant_message": karta_s("", "ne: čeká na výsledek jiného vlákna")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli budíku v jiném vlákně se vrátí", blokuje({"last_assistant_message": karta_s("", "ne: čeká budík v jiném vlákně")}, uloziste=ULOZISTE)),
    ("Archivace ano s Loopem v důvodu projde", pusti({"last_assistant_message": karta_s("", "ano: běh Loopu je hotový, archivuji se")}, uloziste=ULOZISTE)),
    ("Archivace ne kvůli Loopu v náhradní tabulce se vrátí", blokuje({"last_assistant_message": KOD + "\n\n" + TABULKA.replace("ne: čeká PR", "ne: běží Loop")})),
    # Brixyy/asistent#514: Na tobě žádá posouzení, ale nad kartou chybí věc k posouzení
    ("posouzení bez odkazu se vrátí", blokuje({"last_assistant_message": karta_s("Podívej se na PDF a napiš připomínky.")}, uloziste=ULOZISTE)),
    ("posouzení s odkazem na soubor projde", pusti({"last_assistant_message": "📄 [vystup.pdf](<C:/a/vystup.pdf>)\n\n"
                                                   + karta_s("Podívej se na PDF a napiš připomínky.")}, uloziste=ULOZISTE)),
    ("posouzení s obrázkem projde", pusti({"last_assistant_message": "![návrh](<C:/a/navrh.png>)\n\n"
                                           + karta_s("Posuď návrh.")}, uloziste=ULOZISTE)),
    ("posouzení s adresou projde", pusti({"last_assistant_message": "https://example.com/stranka\n\n"
                                          + karta_s("Zkontroluj stránku.")}, uloziste=ULOZISTE)),
    ("odkaz na vlákno posouzení nenahradí", blokuje({"last_assistant_message": "↗ @thread:thr_abc\n\n"
                                                    + karta_s("Posuď výsledek.")}, uloziste=ULOZISTE)),
    ("Na tobě bez žádosti o posouzení projde", pusti({"last_assistant_message": karta_s("Odpověz na otázku výše.")}, uloziste=ULOZISTE)),
    ("Na tobě „nic“ projde", pusti({"last_assistant_message": karta_s("")}, uloziste=ULOZISTE)),
    ("posouzení v náhradní tabulce bez odkazu se vrátí", blokuje({"last_assistant_message": KOD_BEZ + "\n\n"
                                                                + TABULKA.replace("schval PR", "zkontroluj výstup")})),
    ("krátká náhradní tabulka s posouzením bez odkazu se vrátí", blokuje({"last_assistant_message": TABULKA.replace("schval PR", "Podívej se na PDF a napiš připomínky.")})),
    ("krátká náhradní tabulka s odkazem projde", pusti({"last_assistant_message": "📄 [a.pdf](<C:/a.pdf>)\n\n" + TABULKA.replace("schval PR", "Podívej se na PDF.")})),
    ("„K posouzení“ se pozná", blokuje({"last_assistant_message": karta_s("K posouzení: nové PDF.")}, uloziste=ULOZISTE)),
    ("„Čekám na kontrolu“ se pozná", blokuje({"last_assistant_message": karta_s("Čekám na kontrolu PDF.")}, uloziste=ULOZISTE)),
    ("znak | v Na tobě v tabulce text neořízne", blokuje({"last_assistant_message": TABULKA.replace("schval PR", "A \\| podívej se na PDF")})),
    ("dlouhá adresa nad kartou se nepočítá jako text", pusti({"last_assistant_message": "https://example.com/" + "a" * 230 + "\n\n"
                                                          + karta_s("Zkontroluj stránku.")}, uloziste=ULOZISTE)),
    ("prázdný odkaz na soubor důkazem není", blokuje({"last_assistant_message": "📄 [soubor]()\n\n" + karta_s("Posuď PDF.")}, uloziste=ULOZISTE)),
    # Brixyy/asistent#509: písmena variant jen s obrázkem nebo vizuálem nad kartou
    ("„napiš A, B nebo C“ bez obrázku se vrátí", blokuje({"last_assistant_message": karta_s("Vyber variantu: napiš A, B nebo C")}, uloziste=ULOZISTE)),
    ("„A nebo B“ bez obrázku se vrátí", blokuje({"last_assistant_message": karta_s("Která je lepší, A nebo B?")}, uloziste=ULOZISTE)),
    ("písmena s obrázkem projdou", pusti({"last_assistant_message": "![varianty](<C:/a/varianty.png>)\n\n"
                                          + karta_s("Vyber variantu: napiš A, B nebo C")}, uloziste=ULOZISTE)),
    ("písmena s vizuálem projdou", pusti({"last_assistant_message": '::inline-vis{source="thread-storage" file="navrhy/a.html"}\n\n'
                                          + karta_s("Vyber variantu: napiš A, B nebo C")}, uloziste=ULOZISTE)),
    ("písmena s odkazem na soubor nestačí", blokuje({"last_assistant_message": "📄 [a.pdf](<C:/a.pdf>)\n\n"
                                                    + karta_s("Vyber variantu: napiš A nebo B")}, uloziste=ULOZISTE)),
    ("„Napiš A“ s velkým N se pozná", blokuje({"last_assistant_message": karta_s("Napiš A, případně B.")}, uloziste=ULOZISTE)),
    ("tvar „A/B/C“ se pozná", blokuje({"last_assistant_message": karta_s("Vyber variantu A/B/C.")}, uloziste=ULOZISTE)),
    ("„A/B test“ není volba variant", pusti({"last_assistant_message": karta_s("Spusť A/B test.")}, uloziste=ULOZISTE)),
    ("spojka „a“ není písmeno varianty", pusti({"last_assistant_message": karta_s("Odpověz na otázku a potvrď.")}, uloziste=ULOZISTE)),
    ("písmena v náhradní tabulce bez obrázku se vrátí", blokuje({"last_assistant_message": TABULKA.replace("schval PR", "napiš A, B nebo C")})),
    ("posouzení v náhradní tabulce s odkazem projde", pusti({"last_assistant_message": KOD_BEZ + "\n📄 [a.pdf](<C:/a.pdf>)\n\n"
                                                            + TABULKA.replace("schval PR", "zkontroluj výstup")})),
    # Brixyy/agent-kit#344: čekání na uživatele jen textem v kartě nezobrazí v Cloudroomu „Needs you“
    ("Na tobě s otázkou bez klikací otázky se vrátí", blokuje(ceka("Napiš, jestli je COO26 ukotvené k budově.", BEZ_OTAZKY), uloziste=ULOZISTE)),
    ("Na tobě s položenou klikací otázkou projde", pusti(ceka("Odpověz na otázku výše.", S_OTAZKOU), uloziste=ULOZISTE)),
    ("Na tobě „nic“ bez klikací otázky projde", pusti(ceka("", BEZ_OTAZKY), uloziste=ULOZISTE)),
    ("posouzení s podkladem bez klikací otázky projde", pusti(ceka("Posuď návrh.", BEZ_OTAZKY, "![návrh](<C:/a/navrh.png>)\n\n"),
                                                          uloziste=ULOZISTE)),
    ("písmena s obrázkem bez klikací otázky projdou", pusti(ceka("Vyber variantu: napiš A, B nebo C", BEZ_OTAZKY,
                                                                 "![varianty](<C:/a/v.png>)\n\n"), uloziste=ULOZISTE)),
    ("náhradní tabulka s čekáním bez klikací otázky se vrátí", blokuje({"last_assistant_message": TABULKA, "transcript_path": BEZ_OTAZKY})),
    ("meta záznam skillu po otázce ji neschová", pusti(ceka("Odpověz na otázku výše.", S_META), uloziste=ULOZISTE)),
    ("čekání po probuzení potřebuje otázku v tomto kole", blokuje(ceka("Napiš, jestli je COO26 ukotvené.", PO_PROBUZENI), uloziste=ULOZISTE)),
    ("jen probuzení bez otázky se vrátí", blokuje(ceka("Napiš, jestli je COO26 ukotvené.", JEN_PROBUZENI), uloziste=ULOZISTE)),
    ("pod-vlákno čekající na koordinátora projde", pusti(ceka("Koordinátor rozhodne, kterou variantu.", BEZ_OTAZKY), uloziste=ULOZISTE)),
    ("„Nic.“ a „žádné“ znamenají nic", pusti(ceka("Nic.", BEZ_OTAZKY), uloziste=ULOZISTE) and pusti(ceka("žádné", BEZ_OTAZKY), uloziste=ULOZISTE)
     and pusti(ceka("—", BEZ_OTAZKY), uloziste=ULOZISTE)),
    ("„Nicméně“ není nic", blokuje(ceka("Nicméně potvrď termín.", BEZ_OTAZKY), uloziste=ULOZISTE)),
    ("chybí zápis vlákna → čekání projde", pusti(ceka("Schval PR.", os.path.join(ULOZISTE, "neni.jsonl")), uloziste=ULOZISTE)),
    ("zrušená otázka bez věty s otázkou se vrátí", "zrušil" in duvod(ceka("Odpověz na otázku výše.", S_ZRUSENOU), uloziste=ULOZISTE)),
    ("zrušená otázka napsaná větou nad kartou projde", pusti(ceka("Odpověz na otázku výše.", S_ZRUSENOU,
                                                                  "Sloučit PR, nebo počkat?\n\n"), uloziste=ULOZISTE)),
    ("otázka zrušená v minulém kole: bez věty se vrátí", "zrušil" in duvod(ceka("Odpověz na otázku.", ZRUSENA_MINULE), uloziste=ULOZISTE)),
    ("otázka zrušená v minulém kole: věta s otazníkem projde", pusti(ceka("Odpověz na otázku.", ZRUSENA_MINULE,
                                                                          "Sloučit PR, nebo počkat?\n\n"), uloziste=ULOZISTE)),
    ("tučná otázka větou projde", pusti(ceka("Odpověz na otázku.", ZRUSENA_MINULE, "**Sloučit PR, nebo počkat?**\n\n"),
                                        uloziste=ULOZISTE)),
    ("adresa s otazníkem není otázka", "zrušil" in duvod(ceka("Odpověz na otázku.", ZRUSENA_MINULE,
                                                              "https://a.cz/x?y=1\n\n"), uloziste=ULOZISTE)),
    ("karta slibuje text k odeslání bez draftu se vrátí", "draft" in duvod(ceka("Pošli postup pro zákazníka k odeslání výše.",
                                                                                 S_OTAZKOU), uloziste=ULOZISTE)),
    ("draft jen v dřívější zprávě kola se vrátí", "draft" in duvod({"last_assistant_message": "Hotovo.\n\n" + KARTA,
                                                                  "transcript_path": DRAFT_V_KOLE})),
    ("draft v poslední zprávě projde", pusti({"last_assistant_message": "```draft\nDobrý den\n```\n\n" + KARTA,
                                             "transcript_path": DRAFT_V_KOLE})),
    ("draft z minulé odpovědi nevadí", pusti({"last_assistant_message": "Hotovo.\n\n" + KARTA, "transcript_path": DRAFT_DRIV})),
    ("krátká věta nad kartou projde", pusti({"last_assistant_message": "Hotovo.\n\n" + KARTA})),
    ("prostý text nad kartou se vrátí i v kratší zprávě", blokuje({"last_assistant_message": "Podrobnost. " * 25 + "\n\n" + KARTA})),
    ("jiný vizuál než karta nenahradí tabulku", blokuje({"last_assistant_message": DLOUHY + "\n\n" + KARTA.replace("karty/", "navrhy/")})),
    ("zpráva jen s blokem kódu bez tabulky projde", pusti({"last_assistant_message": KOD + "\nPoznámka pod blokem."})),
    ("krátká odpověď projde", pusti({"last_assistant_message": "Ano, je to v main."})),
    ("druhý pokus projde (žádná smyčka)", pusti({"last_assistant_message": DLOUHY, "stop_hook_active": True})),
    ("jiný styl → hook nic nevynucuje", pusti({"cwd": VYPNUTO, "last_assistant_message": DLOUHY})),
    ("zpráva začínající JSON projde", pusti({"last_assistant_message": "{\"a\": 1}\n" + DLOUHY})),
    ("chybí zpráva → projde", pusti({})),
    ("rozbitý vstup → projde", pusti("není json")),
    # Styl z uživatelského nastavení: CLAUDE_CONFIG_DIR má přednost před ~/.claude.
    ("CLAUDE_CONFIG_DIR zapíná styl", blokuje({"cwd": PRAZDNY, "last_assistant_message": DLOUHY}, config=CONFIG)),
    ("bez CLAUDE_CONFIG_DIR se čte ~/.claude (jiný styl)", pusti({"cwd": PRAZDNY, "last_assistant_message": DLOUHY})),
    ("projekt má přednost před CLAUDE_CONFIG_DIR", pusti({"cwd": VYPNUTO, "last_assistant_message": DLOUHY}, config=CONFIG)),
]

for soubor in (BEZ_OTAZKY, S_OTAZKOU, S_META, PO_PROBUZENI, JEN_PROBUZENI, S_ZRUSENOU, ZRUSENA_MINULE, DRAFT_V_KOLE, DRAFT_DRIV):
    os.remove(soubor)

chyby = 0
for nazev, ok in pripady:
    print(("OK   " if ok else "CHYBA ") + nazev)
    chyby += not ok
sys.exit(1 if chyby else 0)
