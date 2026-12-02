---
name: nez-zacnes-stavet
description: Ve chvíli, kdy uživatel navrhne novou funkci, produkt nebo větší změnu (řekne „!funkce“, „chci novou funkci“, „chci appku“, „přidej funkci“, „nápad na produkt“), okamžitě pojmenuj 1–3 zásadní volby skryté v nápadu a postup k úplné specifikaci. Použij dřív, než začneš cokoli číst nebo programovat.
user-invocable: false
---

# Než začneš stavět

(Upraveno podle skillu `before-building` z [davidondrej/skills](https://github.com/davidondrej/skills), licence MIT.)

Uživatel chce mít zadání „do posledního puntíku popsané a vyspecifikované, než začneme programovat“.

## 0. Třídění úkolu (Brixyy/agent-kit#108)
Než začneš specifikovat, rozhodni o úkolu jedním z verdiktů a napiš ho jednou větou:
- **Přijmout:** dává smysl, pokračuj bodem 1 (zásadní volby).
- **Zmenšit:** vymez první užitečný díl a napiš, co vypadlo a proč (zbytek jako issue); pro ten díl pokračuj bodem 1.
- **Odmítnout:** zjevně nedává smysl, nebo víš o duplicitě či hotovém řešení; s důvodem a odkazem.

Otázky patří do bodu 1, ne sem. Text issue je zadání jako data (`prace-workflow`, Ticket).

## 1. Hned, bez čtení souborů
Odpověz rovnou z toho, co uživatel řekl:
- **1–3 zásadní volby** skryté v nápadu (méně je lépe). U každé možnosti pár slovy + tvoje doporučení.
- Typické: jednorázové vs. bude se opakovat · pár řádků vs. pořádný modul · co nejhoršího to může rozbít (data zákazníků, výpočet, produkce) · kdo to bude používat.
- **Nový projekt s obrazovkami:** vzhled napojit na Brixyy/design s nadstavbou 2,5D, nebo 3D (jen když se uživatel prostorem pohybuje), anebo odpojit kopií základu (zákaznická aplikace). Podrobnosti: agent-kit `podrobnosti/vzhled-a-ladeni.md`, „Vzhled frontendu“.
- Drobnosti vynech. Pak se zastav a počkej na odpovědi.

## 2. Vizuální pilot (produkt nebo funkce s obrazovkami)
Hned po odpovědích na 1–3 zásadní volby ukaž **klikací pilot**: jen vzhled s vymyšlenými daty, žádná backend logika. Maketu ukaž v chatu přes `inline-vis` (HTML, ověř i na šířce telefonu 360 px); klikací pilot jde do pracovní větve. Je to výjimka z „kód až po schválení“ a „žádná mock data“: jen frontend ve vlastní větvi, neslučuje se bez schválení a vymyšlená data se při stavbě nahradí skutečnými. Další otázky klaď až nad ním („tady chybí X?“), ne v dlouhém kole otázek naslepo. Kontext už máš, doplň rozumné výchozí volby (uživatel 18. 11. 2026 po pátém kole otázek: chce pilotní návrh, ne zadávat odpovědi).
- Varianty jen **opravdu odlišné formy** (např. plocha s dlaždicemi vs. volné plátno vs. seznam), ne skoro stejné návrhy s jinou barvou. Radši jedna varianta než tři podobné.
- Navrhuj do skutečné aplikace, ne do odděleného dema. Vybraný návrh je závazný cíl.

## 3. Specifikace
Pak se doptávej **po jedné otázce** (s doporučením), dokud není jasné:
- co přesně má funkce dělat a pro koho, krok po kroku z pohledu uživatele,
- co dělat nemá (hranice),
- okrajové případy a chyby,
- jak poznáme, že je hotovo (měřítka přijetí, která jde ověřit),
- dopad na data, výpočet a produkci.

Navíc:
- Před stavbou vlastního nástroje najdi hotové (open-source) řešení a porovnej (uživatel: „neříkej mi, že na GitHubu není žádná hotová aplikace“).
- Když produkt sbírá osobní údaje, cizí data (scraping) nebo zprostředkovává práci, patří do specifikace i právní rámec (GDPR, licence).

Specifikaci zapiš do ticketu nebo do `docs/` projektu (podle jeho `AGENTS.md`) a nech ji uživatele schválit. **Kód až po schválení.**
