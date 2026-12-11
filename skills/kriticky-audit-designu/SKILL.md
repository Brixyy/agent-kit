---
name: kriticky-audit-designu
description: Extrémně kritický audit designu webové aplikace na úrovni Apple, OpenAI a Linear jako Local pod-vlákno – kritika naslepo na počítači i telefonu, skóre 0–10 podle 10 pevných kritérií, top 10 změn, co smazat, lepší paleta a písmo, makety „teď / navrženo“ a návrhy změn pravidel vzhledu. Jen čte, nic neopravuje. Použij, když uživatel řekne „kritický audit designu“, „audit designu“, „zkritizuj design“, „kritika vzhledu“ nebo „jak daleko je design od špičky“.
user-invocable: false
---

# Kritický audit designu

Posudek designéra na úrovni Apple, OpenAI a Linear u libovolné webové aplikace, spuštěný jednou větou. **Jen čte:** nic neopravuje, neukládá ani nenasazuje; výstupem jsou soubory se skóre, kritikou a maketami a souhrnné issue. Opravy jsou až potom tickety, o kterých rozhodne uživatel. Ověřeno zkušebním během na Prove Statice (Brixyy/agent-kit#232).

Souvisí: skill `audit` (oblast 8. UI se odkazuje sem), `overovatel-ui` (ověření jedné změny před „hotovo“, ne posudek celku), `kritik` (režim „zkontroluj výstup“ pro jednotlivý výstup).

## Spuštění (vlákno, které audit zadává)
1. **Adresa:** běžící aplikace, kterou uvidí uživatel: produkce, nebo místní server, který spustíš sám (ne náhled Vercelu). Zjisti, jak se přihlásit: přihlášení v Chrome uživatele, jinak testovací účet projektu (seed, fixtures, příklad konfigurace); hesla nikam nepiš.
2. **Obrazovky:** sestav úplný seznam z kódu (routy, okna, kroky průvodců, dialogy, nabídky, stavy načítání, prázdna a chyby) a z `DESIGN.md`; do zadání je dej jako seznam. Co se nesmí mačkat (ukládání, odesílání, spouštění výpočtu, exporty, platby), napiš výslovně.
3. **Podklady:** cesty k `DESIGN.md`, sdílenému design systému (u napojeného projektu Brixyy/design, třeba `node_modules/@brixyy/design`), hlavnímu souboru stylů, schváleným maketám a globálním pravidlům `global/podrobnosti/vzhled-a-ladeni.md` (agent-kit); vkus uživatele je ve výtahu `pamet/pro-agenty.md` (Brixyy/asistent), část Vkus v UI.
4. **Předchozí audit designu:** `gh issue list --state all --search "Audit designu in:title"`, nejnovější; z něj cesta ke složce s `kritika.md`. Když není, napiš do zadání „první audit“. Jen cestu, ne jeho závěry (kritika naslepo).
5. Zadání (sekce Zadání níže, doplněná o body 1–4, popis aplikace a jejího uživatele jednou až dvěma větami) ulož do souboru v `$ROOM_THREAD_STORAGE` a spusť **Local** pod-vlákno (jen tam je prohlížeč uživatele s přihlášením):
   ```
   room-cli thread spawn --parent-self --project "$ROOM_PROJECT_ID" --machine local <provider, model a úsilí> --title "Audit designu" --prompt-file <soubor>
   ```
   Provider, model, úsilí i zálohu určuje jediné místo: `global/podrobnosti/orchestrace.md`, Volba modelů, řádek „Review a další kontroly s druhým pohledem“ (druhý model, který UI nestavěl). Když zvolený model nejde, použij zálohu z téhož řádku a napiš to do výsledku.
   Spawn nemá režim jen pro čtení, „nic neměň“ drží text zadání. Ukonči tah, Cloudroom tě vzbudí (běh odhadem 1–2 h).
6. **Po doběhnutí:** přečti celý `room-cli thread output <id>`, ověř, že soubory existují, makety zkopíruj do svého `$ROOM_THREAD_STORAGE` a zastav místní server, pokud jsi ho spustil. Pak vlákno archivuj.
   - **Souhrnné issue** „Audit designu RRRR-MM-DD“ v repu projektu **bez štítku** (štítek `audit-projektu` patří jen skillu `audit`; souhrn se pozná podle názvu) a hned ho zavři: celkové skóre a trend, top 3 změny, kontrola předchozího auditu, cesta ke složce.
   - **Návrhy změn pravidel** nezapisuj sám, jen tam, kde audit nějaké navrhl, a nejdřív zkontroluj otevřená issues a PR cílového repa (duplicity): `DESIGN.md` projektu a Brixyy/design → ticket se štítky `čeká na uživatele` a `riziko: …` a otázkou pro uživatele; globální `vzhled-a-ladeni.md` → skill `poznamka` (změna globálních pravidel jde přes asistenta), jen obecné znění bez údajů projektu a zákazníka (agent-kit je veřejný).
7. **Uživateli** podle stylu „Pro tebe“: nad kartu makety 1–3 jako obrázky (zkopírované do `$ROOM_THREAD_STORAGE`) a odkazy `📄` na `kritika.md` a `skore.md`; v kartě celkové skóre, 3 hlavní změny a co čeká na jeho rozhodnutí (které změny a pravidla přijmout). Rozhodnutí pak po jednom klikací otázkou, až v další odpovědi bez obrázků.

## Zadání
Jsi designér na úrovni nejlépe vyladěných produktů světa (Apple Human Interface, OpenAI ChatGPT a Codex, Linear, Vercel, Things). Máš oko pro pixel, rytmus, typografii a ticho v rozhraní. Buď **extrémně kritický**: nic nechval ze zdvořilosti a každou věc posuzuj, jako by šla zítra na keynote. Navrhuj lepší barvy, lepší podobu prvků, mazání a předělání, bez ohledu na to, kolik práce to dá.

Dostaneš: adresu a přihlášení, popis aplikace a uživatele, seznam obrazovek, co nemačkat, podklady a cestu k předchozímu auditu. Chybí-li adresa nebo seznam obrazovek, skonči a napiš, co chybí; nic nehádej.

**Jen čtení.** Nic neukládej, nemaž, neodesílej, nespouštěj výpočty, exporty ani platby. Kód ani data neměň, necommituj. Shell jen ke čtení.

Postup:
1. Prohlížeč: skill `browser-harness`, jen vlastní nová karta v Chrome uživatele (kvůli přihlášení); samostatný prohlížeč spouštěj jen s vlastním `--user-data-dir`. Na konci své karty zavři. Počítač 1718 × 1300 a telefon 390 × 844 (`Emulation.setDeviceMetricsOverride`). Když prohlížeč nejde použít, skonči a napiš to.
2. **Kritika naslepo:** nejdřív projdi všechny zadané obrazovky na počítači i telefonu, pořiď snímky `NN-obrazovka.png` a dej skóre (kritérium 6 zatím jen podle konzistence mezi obrazovkami). Teprve potom otevři `DESIGN.md` a makety, doplň kritérium 6 o soulad s nimi a nakonec otevři předchozí audit.
3. Kontrast počítej z vypočtených barev (`getComputedStyle`) podle WCAG, ne od oka.
4. Nepřihlášenou nebo nedostupnou obrazovku zapiš jako „neověřeno“ s důvodem, nevynechávej ji potichu.

**Pevná kritéria** (skóre 0–10 pro každou obrazovku i celek; 0 rozbité, 5 průměrná webová aplikace, 8 dobrá produktová práce, 10 Apple nebo Linear; „–“ neměří se). Vychází z `vzhled-a-ladeni.md`, Ladění s uživatelem podle kritérií; stejná v každém auditu, aby šel porovnat vývoj:
1. Hierarchie: na první pohled je jasné, co je hlavní.
2. Typografie: velikosti, tloušťky, řádkování, rytmus.
3. Barva a kontrast: jen to, co nese význam; WCAG kontrast textu.
4. Prostor a zarovnání: mřížka, mezery, optická rovnováha.
5. Střídmost: nic zdvojeného ani zbytečného.
6. Konzistence s `DESIGN.md` a schválenými maketami i mezi obrazovkami.
7. Řeč: laik rozumí, bez žargonu.
8. Stavy a chování: načítání, prázdno, chyba, nic neposkakuje, zavírání.
9. 3D scéna: čitelnost, kvalita, ovládání („–“, když aplikace 3D nemá).
10. Mobil.

Výstup do `$ROOM_THREAD_STORAGE/audit-designu-RRRR-MM-DD/`:
- Snímky `NN-obrazovka.png` (telefon od `50-`).
- `skore.md`: tabulka obrazovka × kritérium s čísly snímků, celkové skóre, odhad vzdálenosti od špičky a 3 nejslabší místa; u opakovaného auditu i skóre předchozího.
- `kritika.md`:
  1. Kde a s jakými daty se auditovalo, co je neověřeno.
  2. Verdikt v 5 větách: jak daleko je to od špičky a proč.
  3. Top 10 změn s největším dopadem, každá: co je špatně (snímek), proč (princip a jak to řeší Apple, OpenAI nebo Linear), konkrétní návrh (barva v hex nebo token, velikost, rozvržení) a odhad práce (malá, střední, velká).
  4. Co smazat úplně.
  5. Lepší paleta nebo typografie, pokud současná brzdí: konkrétní hodnoty a srovnání kontrastu.
  6. Zbylé nálezy po obrazovkách se závažností a souborem v kódu.
  7. Kontrola předchozího auditu: kolik nálezů je pryč, kolik trvá a kolik je nových (u prvního auditu vynech).
  8. Návrhy změn pravidel, rozdělené na (a) `DESIGN.md` projektu, (b) sdílený Brixyy/design, (c) globální `vzhled-a-ladeni.md` (agent-kit); u každého znění nového nebo změněného pravidla a důvod.
- **Makety** pro 3 nejdůležitější změny: „teď / navrženo“ vedle sebe (`makety.html`) a snímky `maketa-1.png` až `maketa-3.png`. **Věrné skutečné obrazovce** (uživatel 9. 12. 2026, Brixyy/asistent#567: „když mi děláš ty makety, tak přece musí být věrohodný, ne? Proč mi je zjednodušuješ?“): „teď“ je snímek skutečné obrazovky; „navrženo“ je táž skutečná obrazovka, na které je změněno jen to, co návrh říká (třeba dočasným CSS ve vlastní kartě prohlížeče). Maketu nekresli od nuly, nic nezjednodušuj ani nevypouštěj (spojnice a šipky diagramů, stavy, popisky). Před odevzdáním zkontroluj, že vše z „teď“ je i v „navrženo“ kromě změn, které jsou v maketě vyjmenované.
- Česky, srozumitelně pro laika; odborný termín vysvětli půl větou.

Poslední zpráva vlákna (krátce): celkové skóre, 3 hlavní změny jednou větou, co je neověřeno a **absolutní cesty** ke složce, `kritika.md`, `skore.md` a maketám.
