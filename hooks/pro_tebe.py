"""Stop: delší závěrečná zpráva musí končit kartou shrnutí (`::inline-vis` se souborem `karty/…` ze scripts/karta.py), nebo tabulkou s řádky ✅ Výsledek, 👉 Na tobě, 💡 Příležitost, ⏳ Dělám dál a 📦 Archivace; buňka nejvýš BUNKA znaků a nad ní nejvýš NAD znaků prostého textu (output style `pro-tebe`).

Uživatel 14. 11. 2026 (Brixyy/agent-kit#31): v session je moc obsahu a část „pro mě“ zapadne.
Uživatel 5. 12. 2026: odpověď je jen tabulka; text nad ní (kromě obrázku, vizuálu a bloku kódu) delší než NAD znaků vrátí,
protože ho uživatel četl dvakrát („musím číst stejně oboje dvoje“). Výsledek smí být delší (BUNKA_VYSLEDEK, body přes `<br>`).
Jen když je zapnutý styl STYL: zprávu delší než LIMIT znaků bez těchto řádků na konci vrátí jednou agentovi,
aby tabulku na konci doplnil (bez opakování podrobností). Zpráva začínající kódem nebo JSON projde.
Uživatel 5. 12. 2026 (Brixyy/agent-kit#224): karta místo tabulky; tabulka zůstává náhradou mimo Cloudroom.
Uživatel 5.–8. 12. 2026 (Brixyy/asistent#514): agent čeká na připomínky, ale nepošle odkaz na věc k posouzení; karta, jejíž
Na tobě žádá posouzení, musí mít nad sebou obrázek, vizuál, odkaz na soubor nebo složku, adresu nebo blok draft.
Uživatel 7. 12. 2026 (Brixyy/asistent#509: „Nikdy nevidím jako A, B nebo C. Nevím, co tím přesně myslíš.“): Na tobě s písmeny
variant (A, B nebo C) smí být jen s obrázkem nebo vizuálem nad kartou; jinak patří volba do klikací otázky.
Uživatel 9. 12. 2026 (Brixyy/asistent#572): Archivace „ne:“ s důvodem, že práce běží jinde (Loop, ticket, pilot, jiné vlákno),
se vrátí; Archivace se týká jen tohoto vlákna.
Uživatel 10. 12. 2026 (Brixyy/asistent#614: „Tabulku nikdy nevidím“): vrací-li hook zprávu s Markdown tabulkou mimo kartu, připíše,
že ji má agent převést na vizuál (`inline-vis`) nad kartou ve stejné zprávě.
Uživatel 11. 12. 2026 (Brixyy/agent-kit#344: „jak mám odpovědět, když nevidím, že na mě čeká?“): Cloudroom ukáže štítek
„Needs you“ jen u klikací otázky. Na tobě, které čeká na uživatele (mimo posouzení s podkladem a písmena variant s obrázkem),
se vrátí, když agent v této odpovědi nepoložil AskUserQuestion (zápis vlákna transcript_path; bez zápisu pustí).
Uživatel 11. 12. 2026 (Brixyy/asistent#631: „Ten postup pro zákazníka zmizel.“): blok draft napsaný v tomto kole jinde než
v poslední zprávě Cloudroom sbalí, proto se odpověď vrátí, dokud není v poslední zprávě; stejně karta, která slibuje text
k odeslání, bez bloku draft v poslední zprávě. Klikací otázku, kterou Cloudroom zrušil („Cloudroom cancelled this tool call“),
uživatel neviděl; zrušení je vždy v minulém kole (zprávu uživatele Cloudroom pošle až po zastavení vlákna). Po něm Na tobě
projde i s otázkou napsanou větou nad kartou (řádek končící „?“), klikací okno se nevynucuje.
Podruhé (stop_hook_active) už pustí, aby se agent nezacyklil. Při jakékoli chybě pustí.
Nastavení stylu se čte z CLAUDE_CONFIG_DIR (Cloudroom dává každému účtu vlastní složku), jinak z ~/.claude.
Test: python -I tests/test_pro_tebe.py
"""
import html
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spolecne import zapis_chybu  # noqa: E402

# Řádek jen s odkazem na soubor nebo složku (`📄 [název](<C:/…>)`, i v odrážce) se do textu nad kartou nepočítá:
# odkazy musí být v poslední zprávě, jinak je Cloudroom sbalí a nejdou kliknout (uživatel 5. 12. 2026).
VLAKNO = re.compile(r"^↗\s*@thread:thr_[A-Za-z0-9_-]+$")  # odkaz na vlákno, který karta.py vypíše nad kartu (#262)
ADRESA = re.compile(r"^(?:[-*+]|\d+\.)?\s*<?https?://\S+>?\s*$")  # řádek jen s adresou se do textu nad kartou nepočítá
ODKAZ = re.compile(r"^(?:[-*+]|\d+\.)?\s*(?:📄|📁)\s*\[[^\]]{1,120}\]\((?:<[^>]*>|[^)\s]*)\)\s*$")

LIMIT = 500  # kratší odpověď (krátká otázka, potvrzení) tabulku na konci nepotřebuje
KONEC = 7  # tolik posledních neprázdných řádků se hledá (záhlaví, oddělovač, ✅, 👉, 💡, ⏳, 📦)
BUNKA = 250  # nejdelší text buňky; uživatel čte jen tabulku, chce v ní krátké věty (2. 12. 2026)
BUNKA_VYSLEDEK = 500  # ✅ Výsledek nese celou odpověď: až 3 krátké body oddělené `<br>` (5. 12. 2026)
NAD = 200  # nejvýš tolik znaků prostého textu nad tabulkou (jedna krátká věta); obrázky, vizuály a bloky kódu se nepočítají
ZNAKY = ("✅", "👉", "💡", "⏳", "📦")  # 📦 Archivace vždy „ano/ne + proč“ (uživatel 3. 12. 2026: řádek často chyběl)
# Co uživatel vidí, když má něco posoudit: obrázek, vizuál, odkaz na soubor či složku, adresa, blok draft (#514).
DOKAZ = re.compile(r"!\[[^\]\n]*\]\(\s*[^)\s]|::inline-vis\{|(?:📄|📁)\s*\[[^\]\n]+\]\(\s*[^)\s]|https?://\S|```draft")
OBRAZ = re.compile(r"!\[[^\]\n]*\]\(\s*[^)\s]|::inline-vis\{")  # varianty se ukazují obrázkem nebo vizuálem (#509)
PISMENA = re.compile(r"[Nn]apiš\s+[A-D]\b|(?<!\w)[A-D]\s*/\s*[A-D]\s*/\s*[A-D](?!\w)|(?<!\w)[A-D](?:\s*,\s*[A-D])*\s*(?:,|nebo|či)\s*[A-D](?!\w)")  # „A, B nebo C“
POSUDEK = re.compile(r"posu[dď]|posou[dz]|připomín|kontrol|podívej|podívat|prohlédn|ohodno[ťt]|okomentuj|vyzkouš", re.I)
# Archivace „ne:“ kvůli práci mimo toto vlákno (#572): běžící Loop, ticket, pilot, jiné vlákno. Vlastní čekání vlákna (CI, budík) projde.
ARCHIVACE_JINE_VLAKNO = re.compile(r"\bjin\w+\s+vlákn", re.I)  # vždy práce jinde
ARCHIVACE_JINDE = re.compile(r"běž\w*\s+(?:jako\s+)?(?:loop|rutin)|\bloop\w*\s+běž|v\s+ticketu|do\s+ticketu|\bpilot", re.I)
# Vlákno, do kterého Loop píše opakovaně, nebo vlákno s vlastním budíkem se archivovat nesmí: „ne“ je správně (rutiny.md, uklid.md).
# Výjimka platí jen pro Loop, ticket a pilot; zmínka jiného vlákna vždy vrací.
ARCHIVACE_VLASTNI = re.compile(r"same-thread|(?:v|do)\s+tomto\s+vlákn|budík|wake", re.I)
KARTA = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts", "karta.py"))
STYL = "agent-kit:Pro tebe"  # hodnota outputStyle; jinde (cloudové rutiny, jiný styl) hook nic nevynucuje

DUVOD_ARCHIVACE = (
    "Archivace říká „ne“ kvůli práci, která běží jinde (Loop, ticket, pilot, jiné vlákno). Archivace se týká jen tohoto vlákna; "
    "Director archivuje podle karty a hotová vlákna by se hromadila (Brixyy/asistent#572). Napiš kartu znovu: je-li práce "
    "tohoto vlákna hotová, dej „ano: archivuji se“ a samo se archivuj, jinak jmenuj, co chybí tomuto vláknu. `postup` jen za práci "
    "tohoto vlákna. Nic dalšího nedělej."
)
POKYN_KARTA = (
    "Pošli data jako JSON na stdin skriptu `python -I \"" + KARTA.replace("\\", "/") + "\"` (pole vysledek, body, "
    "na_tobe, dela_dal, prilezitost, archivace, postup; popis v hlavičce skriptu) a celý jeho výstup (odkazy `↗ @thread:…` "
    "a řádek `::inline-vis{…}`) napiš na konec odpovědi. "
)
DUVOD = (
    "Závěrečná zpráva nekončí kartou shrnutí. " + POKYN_KARTA + "Nad kartou nic neopakuj. Mimo Cloudroom (skript vypíše tabulku) "
    "vlož tabulku, kterou vypsal. Nic dalšího nedělej."
)
DUVOD_DELKA = (
    "Buňka závěrečné tabulky je delší než " + str(BUNKA) + " znaků. Napiš teď jen tabulku znovu (záhlaví `| | |`, "
    "`|---|---|` a řádky ✅ Výsledek, 👉 Na tobě, 💡 Příležitost, ⏳ Dělám dál, 📦 Archivace), každou buňku nejvýš dvěma krátkými "
    "větami, ✅ Výsledek nejvýš " + str(BUNKA_VYSLEDEK) + " znaků (až 3 krátké body oddělené `<br>`). Nic dalšího nedělej."
)
DUVOD_NAD = (
    "Nad závěrečnou kartou je prostý text; uživatel čte jen kartu a jinak čte všechno dvakrát. Napiš teď odpověď "
    "znovu jen jako kartu: obsah textu přesuň do pole vysledek a až 3 bodů (body). " + POKYN_KARTA +
    "Obrázek nebo vizuál nad kartou nech. Nic dalšího nedělej."
)

DUVOD_TABULKA = (
    "Ve zprávě je Markdown tabulka; Cloudroom text nad kartou sbalí a uživatel tabulku neuvidí (Brixyy/asistent#614). "
    "Tabulku převeď na vizuál (`inline-vis`) a dej ji nad kartu ve stejné zprávě."
)
DUVOD_ODKAZ = (
    "Na tobě žádá uživatele o posouzení, ale nad kartou není věc, kterou má posoudit (uživatel ji jinak nevidí a neví, na co "
    "reagovat, Brixyy/asistent#514). Napiš odpověď znovu: nad kartu vlož obrázek, vizuál nebo odkaz na aktuální verzi "
    "(`📄 [název](<C:/…>)`, adresa `https://…`) a kartu doplň znovu. Nic dalšího nedělej."
)
DUVOD_OTAZKA = (
    "Na tobě čeká na uživatele, ale v této odpovědi jsi nepoložil klikací otázku. Cloudroom ukáže štítek „Needs you“ jen "
    "u klikací otázky; text v kartě uživatel v seznamu vláken nevidí a nedozví se, že na něj čekáš (Brixyy/agent-kit#344). "
    "Polož teď otázku nástrojem AskUserQuestion (doporučená volba první, slovy, s kontextem) a po odpovědi pokračuj; "
    "u kroku mimo chat (platba, přihlášení) dej volbu „Hotovo“. Nic dalšího nedělej."
)
DUVOD_ZRUSENA = (
    "Cloudroom klikací otázku zrušil, uživatel ji neviděl (Brixyy/asistent#631). Neopakuj ji oknem: napiš ji jednou krátkou "
    "větou s volbami slovy nad kartu v této poslední zprávě a kartu vlož znovu. Nic dalšího nedělej."
)
DUVOD_DRAFT = (
    "Blok draft (text k odeslání) je v dřívější zprávě tohoto kola nebo ho karta slibuje, ale v poslední zprávě není; "
    "Cloudroom text mezi kroky sbalí a uživatel ho neuvidí "
    "(Brixyy/asistent#631). Napiš odpověď znovu: blok draft dej nad kartu v této poslední zprávě a kartu vlož znovu. "
    "Nic dalšího nedělej."
)
DUVOD_PISMENA = (
    "Na tobě žádá o písmeno varianty (A, B, C), ale nad kartou není obrázek ani vizuál s variantami; písmena bez obrázku nic "
    "neukazují (Brixyy/asistent#509). Buď nad kartu vlož obrázek nebo vizuál s variantami označenými velkým A, B, C, nebo "
    "polož klikací otázku (`AskUserQuestion`) s volbami slovy. Nic dalšího nedělej."
)


def slozka_nastaveni():
    """Složka uživatelského nastavení Claude Code: CLAUDE_CONFIG_DIR (Cloudroom dává každému účtu vlastní), jinak ~/.claude."""
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def aktivni_styl(cwd):
    """outputStyle podle priority nastavení: projekt lokální > projekt > uživatel."""
    soubory = []
    if cwd:
        soubory += [os.path.join(cwd, ".claude", "settings.local.json"), os.path.join(cwd, ".claude", "settings.json")]
    soubory.append(os.path.join(slozka_nastaveni(), "settings.json"))
    for cesta in soubory:
        try:
            with open(cesta, encoding="utf-8") as f:
                hodnota = json.load(f).get("outputStyle")
        except OSError:
            continue  # soubor nastavení nemusí existovat
        except (ValueError, AttributeError) as chyba:
            zapis_chybu("pro_tebe", chyba)
            continue
        if hodnota:
            return hodnota
    return None


def ma_ramecek(text):
    radky = [r.strip() for r in text.splitlines() if r.strip()]
    konec = [r.lstrip("|* ") for r in radky[-KONEC:] if r.startswith("|")]
    oddelovac = any(r.startswith(("---", ":--")) for r in konec)  # bez něj Markdown tabulku nevykreslí
    if oddelovac and all(any(r.startswith(z) for r in konec) for z in ZNAKY):
        return True
    for radek in text.splitlines():
        radek = radek.strip()
        if radek:
            return radek.startswith(("```", "{", "["))
    return False


def ma_kartu(text):
    """Končí zpráva řádkem karty shrnutí (`::inline-vis{…file="karty/…"}` ze scripts/karta.py)?"""
    radky = [r.strip() for r in text.splitlines() if r.strip()]
    if not radky or not radky[-1].startswith("::inline-vis{") or 'file="karty/' not in radky[-1]:
        return False
    slozka = os.environ.get("ROOM_THREAD_STORAGE")  # ručně napsaný řádek bez souboru (karta jen předstíraná) neplatí
    soubor = radky[-1].split('file="', 1)[1].split('"', 1)[0]
    return not slozka or os.path.isfile(os.path.join(slozka, *soubor.split("/")))


def dlouha_bunka(text):
    """Má některý řádek závěrečné tabulky (✅ 👉 💡 ⏳ 📦) text delší než BUNKA (✅ Výsledek BUNKA_VYSLEDEK)?"""
    radky = [r.strip() for r in text.splitlines() if r.strip()][-KONEC:]
    for r in radky:
        bunky = [b.strip() for b in r.strip("|").split("|")]
        if len(bunky) < 2 or not bunky[0].lstrip("* ").startswith(ZNAKY):
            continue
        limit = BUNKA_VYSLEDEK if bunky[0].lstrip("* ").startswith("✅") else BUNKA
        if len("|".join(bunky[1:])) > limit:
            return True
    return False


def text_nad(text):
    """Délka prostého textu mimo tabulky (nad i pod nimi); bloky kódu, obrázky (`![`), vizuály (`::`) a HTML se nepočítají."""
    delka, plot = 0, None
    for r in text.splitlines():
        r = r.strip()
        if plot is None and r.startswith(("```", "~~~")):
            plot = r[: len(r) - len(r.lstrip(r[0]))]  # otevírací plot (``` nebo ````, ~~~); zavírá jen stejný
            continue
        if plot is not None:
            if r.startswith(plot) and r.strip(plot[0]) == "":
                plot = None
            continue
        if not r or r.startswith(("|", "![", "::", "<")) or ODKAZ.match(r) or VLAKNO.match(r) or ADRESA.match(r):
            continue
        delka += len(r)
    return delka


def na_tobe(zprava):
    return pruh(zprava, "Na tobě", "👉")


def pruh(zprava, jmeno, znak):
    """Text pruhu karty (soubor ve složce vlákna) nebo řádku náhradní tabulky; "" když ho nejde zjistit nebo je „nic“."""
    radky = [r.strip() for r in zprava.splitlines() if r.strip()]
    slozka = os.environ.get("ROOM_THREAD_STORAGE")
    hodnota = ""
    if radky and radky[-1].startswith("::inline-vis{") and 'file="karty/' in radky[-1]:
        if slozka:
            soubor = radky[-1].split('file="', 1)[1].split('"', 1)[0]
            try:
                with open(os.path.join(slozka, *soubor.split("/")), encoding="utf-8") as f:
                    nalez = re.search(r"<b>" + jmeno + r"</b> · (.*?)</div>", f.read(), re.S)
            except OSError:
                nalez = None
            hodnota = html.unescape(nalez.group(1)) if nalez else ""
    else:
        for r in radky[-KONEC:]:
            bunky = [b.strip() for b in r.strip("|").split("|")]
            if r.startswith("|") and len(bunky) > 1 and bunky[0].lstrip("* ").startswith(znak):
                hodnota = "|".join(bunky[1:])
    holy = hodnota.strip().strip(".—–-").strip().lower()
    return "" if not holy or re.match(r"(nic\b|žádn)", holy) else hodnota


CTENI = 4 * 1024 * 1024  # z dlouhého zápisu vlákna se čtou jen poslední 4 MB


ZRUSENO = "Cloudroom cancelled this tool call"  # výsledek nástroje, který Cloudroom zrušil (uživatel ho neviděl)


def zaznamy_kola(cesta, kol=1):
    """Záznamy posledních `kol` kol od nejnovějšího (druh, bloky obsahu; bez meta záznamů) a příznak, jestli jsou celá;
    (None, False) bez zápisu vlákna. Kolo začíná zprávou uživatele, probuzením nebo zprávou jiného vlákna (ne výsledkem nástroje)."""
    if not cesta or not os.path.isfile(cesta):
        return None, False
    with open(cesta, "rb") as f:
        f.seek(max(0, os.path.getsize(cesta) - CTENI))
        cely = f.tell() == 0
        radky = f.read().decode("utf-8", "replace").splitlines()
    kolo = []
    for radek in reversed(radky):
        try:
            zaznam = json.loads(radek)
        except ValueError:
            continue
        if not isinstance(zaznam, dict) or zaznam.get("isMeta") or zaznam.get("isCompactSummary"):
            continue
        obsah = (zaznam.get("message") or {}).get("content")
        if zaznam.get("type") == "user":
            texty = [obsah] if isinstance(obsah, str) else [b.get("text", "") for b in obsah or []
                                                           if isinstance(b, dict) and b.get("type") == "text"]
            vysledek_nastroje = isinstance(obsah, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in obsah)
            if texty and not vysledek_nastroje:  # zpráva, která začala kolo (uživatel, probuzení, zpráva vlákna)
                kol -= 1
                if not kol:
                    return kolo, True
                continue
        if isinstance(obsah, list):
            kolo.append((zaznam.get("type"), [b for b in obsah if isinstance(b, dict)]))
    return kolo, cely


def polozil_otazku(cesta):
    """Položil agent v tomto kole klikací otázku (AskUserQuestion)? None, když to ze zápisu vlákna nejde zjistit;
    "zrusena", když nepoložil a poslední otázku minulého nebo tohoto kola Cloudroom zrušil (uživatel ji neviděl, #631).
    Kolo začíná i probuzením nebo zprávou jiného vlákna: otázka z dřívějšího kola je už zodpovězená (okno čeká na odpověď),
    takže čekání na konci tohoto kola potřebuje novou (na skutečném zápisu Statiky by jinak jiná ranní otázka omluvila COO26).
    Otázka položená dřív v tomtéž kole omluví i jiné čekání na konci (vědomě přijato). Meta záznamy (skill, obrázek) se přeskočí."""
    kolo, cele = zaznamy_kola(cesta)
    if kolo is None:
        return None
    dve, _ = zaznamy_kola(cesta, 2)  # toto a minulé kolo
    zrusene = {b.get("tool_use_id") for druh, bloky in dve for b in bloky if druh == "user"
               and b.get("type") == "tool_result" and ZRUSENO in json.dumps(b.get("content"), ensure_ascii=False)}

    def otazky(zaznamy):  # id klikacích otázek od nejnovější
        return [b.get("id") for druh, bloky in zaznamy for b in bloky
                if druh == "assistant" and b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion"]
    if any(i not in zrusene for i in otazky(kolo)):
        return True
    posledni = otazky(dve)[:1]
    if posledni and posledni[0] in zrusene:
        return "zrusena"
    return False if cele else None


SLIB_DRAFTU = re.compile(r"(?:text|zpráv\w*|odpověď|e-?mail|postup)\s+(?:pro \w+\s+)?k odeslání", re.I)


def draft_jinde(cesta, zprava):
    """Chybí v poslední zprávě blok draft, který je v dřívější zprávě tohoto kola nebo který karta slibuje (#631)?"""
    if "```draft" in zprava:
        return False
    if SLIB_DRAFTU.search(pruh(zprava, "Výsledek", "✅") + " " + na_tobe(zprava)):
        return True
    kolo, _ = zaznamy_kola(cesta)
    return any(druh == "assistant" and b.get("type") == "text" and "```draft" in (b.get("text") or "")
               for druh, bloky in kolo or [] for b in bloky)


def chybi_podklad(zprava, prepis=None):
    """Důvod vrácení: Archivace „ne“ kvůli práci jinde (#572), nebo Na tobě žádá posouzení či písmeno varianty a nad kartou
    chybí, co uživatel posoudí (#514, #509)."""
    archivace = pruh(zprava, "Archivace", "📦").strip().lower()
    if archivace.startswith("ne") and (ARCHIVACE_JINE_VLAKNO.search(archivace)
                                       or ARCHIVACE_JINDE.search(archivace) and not ARCHIVACE_VLASTNI.search(archivace)):
        return DUVOD_ARCHIVACE
    pozadavek = na_tobe(zprava)
    if not pozadavek:
        return None
    nad = "\n".join(r for r in zprava.splitlines() if not r.lstrip().startswith("|") and 'file="karty/' not in r)
    if PISMENA.search(pozadavek):
        return None if OBRAZ.search(nad) else DUVOD_PISMENA
    if POSUDEK.search(pozadavek):  # na posouzení odpovídá uživatel zprávou; podklad musí být nad kartou
        return None if DOKAZ.search(nad) else DUVOD_ODKAZ
    if re.search(r"koordinátor", pozadavek, re.I):  # pod-vlákno čeká na koordinátora, ne na uživatele
        return None
    otazka = polozil_otazku(prepis)
    if otazka == "zrusena":  # otázka větou nad kartou: řádek končící otazníkem
        return None if any(r.rstrip(" *_").endswith("?") for r in nad.splitlines()) else DUVOD_ZRUSENA
    return DUVOD_OTAZKA if otazka is False else None


def ma_cizi_tabulku(zprava):
    """Je ve zprávě Markdown tabulka (řádky `|` s oddělovačem `|---|`), která není závěrečná tabulka karty (✅ 👉 💡 ⏳ 📦)?"""
    bloky, blok, plot = [], [], False
    for r in zprava.splitlines() + [""]:
        r = r.strip()
        if r.startswith(("```", "~~~")):  # tabulka v bloku kódu se vykreslí jako kód, nezmizí
            plot = not plot
        if not plot and r.startswith("|"):
            blok.append(r)
        else:
            if blok:
                bloky.append(blok)
            blok = []
    def radek_karty(r):  # první sloupec řádku závěrečné tabulky: ✅ Výsledek, 👉 Na tobě, …
        return r.strip("|").strip().lstrip("* ").startswith(ZNAKY)
    return any(any(re.fullmatch(r"\|[\s|:-]*-[\s|:-]*", r) for r in b) and not any(radek_karty(r) for r in b) for b in bloky)


def vrat(duvod, zprava):
    """Zpětná vazba hooku; obsahuje-li zpráva tabulku mimo kartu, připíše, kam s ní (Brixyy/asistent#614)."""
    if ma_cizi_tabulku(zprava):
        duvod += " " + DUVOD_TABULKA
    return {"decision": "block", "reason": duvod}


def rozhodni(vstup, styl=None):
    if vstup.get("stop_hook_active") or styl != STYL:
        return None
    zprava = vstup.get("last_assistant_message")
    if not isinstance(zprava, str):
        return None
    prepis = vstup.get("transcript_path")
    if draft_jinde(prepis, zprava):
        return vrat(DUVOD_DRAFT, zprava)
    if ma_kartu(zprava):
        if text_nad(zprava) > NAD:
            return vrat(DUVOD_NAD, zprava)
        duvod = chybi_podklad(zprava, prepis)
        return {"decision": "block", "reason": duvod} if duvod else None
    if 'file="karty/' in zprava.rstrip().rsplit("\n", 1)[-1]:  # řádek karty bez souboru: napsaný ručně, ne skriptem
        return vrat(DUVOD, zprava)
    if len(zprava) < LIMIT:  # krátká odpověď tabulku nepotřebuje, ale má-li ji, žádost o posouzení se kontroluje i tak
        duvod = chybi_podklad(zprava, prepis) if any(r.strip().startswith("|") for r in zprava.splitlines()[-KONEC - 3:]) else None
        return {"decision": "block", "reason": duvod} if duvod else None
    if not ma_ramecek(zprava):
        return vrat(DUVOD, zprava)
    if dlouha_bunka(zprava):
        return vrat(DUVOD_DELKA, zprava)
    ma_tabulku = any(r.strip().startswith("|") for r in zprava.splitlines()[-KONEC - 3:])
    if ma_tabulku and text_nad(zprava) > NAD:
        return vrat(DUVOD_NAD, zprava)
    duvod = chybi_podklad(zprava, prepis) if ma_tabulku else None
    return {"decision": "block", "reason": duvod} if duvod else None


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
        vstup = json.load(sys.stdin)
        vysledek = rozhodni(vstup, aktivni_styl(vstup.get("cwd")))
        if vysledek:
            print(json.dumps(vysledek, ensure_ascii=False))
    except Exception as chyba:
        zapis_chybu("pro_tebe", chyba)
    sys.exit(0)
