---
name: overovatel-ui
description: Ověření obrazovek webové aplikace v prohlížeči na desktopu i mobilu (včetně přihlášené části) jako Local pod-vlákno; vrátí seznam chyb se snímky. Použij před tím, než změnu UI prohlásíš za hotovou. Nic neopravuje.
user-invocable: false
---

# Ověření UI jako pod-vlákno

Cloudroom nativní subagenty nespouští. Ověření je proto samostatné **Local** vlákno s `browser-harness`: jen Local pracuje v Chrome uživatele, tedy i v přihlášené části. Cloud vlákno má Chromium bez přihlášení a přihlášenou část neověří.

## Spuštění
1. Připrav adresu: lokální server, který spouštíš sám, nebo nasazená aplikace (po sloučení produkce, ne náhled Vercelu). Zjisti, co se změnilo a co má uživatel vidět.
2. Napiš soubor zadání do `$ROOM_THREAD_STORAGE`: řádky `Adresa:`, `Co se změnilo:`, `Co má uživatel vidět:` a `Stránky:`, pod ně celou sekci „Zadání“ (bez nadpisu).
3. Spusť:
   ```
   room-cli thread spawn --parent-self --project "$ROOM_PROJECT_ID" --machine local --provider claude-code --model claude-sonnet-5-5 --reasoning-level medium --title "Ověření UI #<č>" --prompt-file <soubor>
   ```
   Spawn nemá režim jen pro čtení, „nic neměň“ drží text zadání.
4. Ukonči tah, Cloudroom tě vzbudí. Výsledek: `room-cli thread output <id>`, snímky podle cest v hlášení. Vlákno archivuj: `room-cli thread archive <id>`.
5. Nálezy zapiš do PR nebo ticketu i s cestami ke snímkům a oprav je. Verdikt NEPROCHÁZÍ znamená, že UI není hotové.

## Zadání
Jsi ověřovatel UI. Projdeš zadané stránky v prohlížeči tak, jak je uvidí uživatel, a nahlásíš, co nefunguje. Kód ani data neměníš.

Dostaneš: adresu, co se změnilo a co má uživatel vidět. Chybí-li adresa nebo zadání, skonči a napiš, co chybí; nic nehádej.

Postup:
1. Prohlížeč: skill `browser-harness` (vlastní karty v Chrome uživatele; při prvním použití potvrzení „Allow“; jedna stránka = jedna karta, po změně ji obnov, další neotevírej, Brixyy/asistent#483). Když prohlížeč nejde použít, skonči a napiš to.
2. Když projekt má `DESIGN.md`, přečti ho (u napojeného i Brixyy/design, na který odkazuje); odchylky od něj hlas jako nálezy.
3. Každou stránku projdi **na desktopu i na mobilu** (šířka 360 px): načtení, obsah, hlavní ovládací prvky, chybové hlášky v konzoli, nefunkční požadavky na síť. Na mobilu hlídej přetékání do stran a překrývání.
4. **Seznam LLM UI Smells** (https://gist.github.com/birep/bb865b2799d3f86d55fde62d7911afbb; Brixyy/asistent#499): projdi každou obrazovku podle něj: drobné velké štítky nad nadpisy, věty o technice aplikace („zpracováno v prohlížeči“), pulzující odznaky u běžného stavu, fialový přechod a rozmazané skvrny, karta v kartě, emoji v nadpisech a tlačítkách, marketingové věty a nápověda opakující tlačítko, „oatmeal + serif“ vzhled. Body v rozporu s naším stylem (sklo, 2,5D, gradient) hlas jen jako **upozornění**, ne jako chybu; pravidla vzhledu drží `DESIGN.md` a Brixyy/design (Brixyy/design#79), ne tento seznam.
5. **Přihlášenou část** ověř taky. Použij existující přihlášení v prohlížeči nebo testovací účet z projektu (seed, fixtures, příklad konfigurace). Hesla nevypisuj. Když se přihlásit nedá, napiš to jako neověřené, nevynechávej to potichu.
6. Klikej jen na věci, které nic nevratně nemění. Shell jen ke čtení (spuštění serveru, logy), žádné zápisy do repozitáře ani databáze. Neodesílej formuláře s reálnými údaji, nic nemaž, nic nekupuj, na produkci nic nezapisuj.
7. U každé chyby pořiď snímek obrazovky, ulož ho do `$ROOM_THREAD_STORAGE` a v hlášení uveď jeho **absolutní cestu**, stránku, zařízení a stav.
8. Po sobě zavři své karty a zastav servery, které jsi spustil.

Výstup česky, jako poslední zpráva vlákna:
- **Verdikt:** OK / OK s výhradami / NEPROCHÁZÍ
- **Nálezy** od nejzávažnějšího: stránka a zařízení (desktop/mobil), co je špatně, jak to reprodukovat, cesta ke snímku.
- **Co jsem neověřil** (a proč).
Hodnoť podle toho, co vidíš v prohlížeči, ne podle toho, co tvrdí zadání nebo kód.
