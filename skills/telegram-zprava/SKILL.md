---
name: telegram-zprava
description: Pošli uživateli zprávu do Telegramu ve schváleném tvaru — výrazné barevné záhlaví, barevné nadpisy sekcí, tabulky s mřížkou, grafy, úkoly a barevná tlačítka (rozhodnutí, Probrat, Detail). Použij vždy, když agent, rutina nebo aplikace posílá něco do Telegramu (přehled, výsledek práce, upozornění, chyba, rozhodnutí, newsletter).
user-invocable: false
---

# Zpráva do Telegramu

Tvar schválil uživatel 2026-12-08 na ukázkách v Telegramu (Brixyy/asistent#485): „kombinace těch grafů… to je pecka, barevný tlačítka… tabulky, přesně“; nadpis zprávy výrazný, „abych hned věděl, co přišlo“, sekce uvnitř decentní. Obrázková karta (celá zpráva jako obrázek) se na telefonu špatně čte a už se nepoužívá. Pravidla bez návodu: `global/podrobnosti/telegram.md`.

## Tvar
1. **Záhlaví** (obrázek 1000 × 360): barva podle druhu zprávy, velký nadpis a nejvýš 3 štítky s čísly (čísla patří do štítků, ne do nadpisu). **Zpráva z rutiny se jmenuje přesně jako rutina v Cloudroomu** (pole `"rutina": "Zlepšování – rozbor dne"`), aby uživatel podle nadpisu hned našel, kterou rutinu upravit (uživatel 2026-12-08). Zpráva, která z rutiny není (výsledek po klepnutí, práce agenta), má nadpis „co přišlo“ do ~6 slov; newsletter má titulek vydání. Nadtitul ani datum nepiš (datum ukazuje Telegram).
2. **Shrnutí** jednou až dvěma větami (zvýrazněný citát).
3. **Sekce:** nadpis je obrázek (1000 × 200): barevný tučný text s počtem („Na tobě · 4“) a pod ním čára, která se k okrajům vytrácí. Žádné tečky ani čáry mezi sekcemi (tenkou mezeru kolem obrázku kreslí Telegram, uživatel ji schválil 2026-12-08). Pod nadpisem tabulka s mřížkou, body jako číslovaný seznam (tučný název, s jediným odkazem v bodu modrý a otevře zdroj; pod ním 2–3 krátké věty; ==Pro nás:== v rámečku s barevným proužkem), úkoly se zaškrtnutím (jen pro stav, klepnout na ně nejde; co má uživatel rozhodnout, patří do tlačítek), graf (obrázek 1000 × 560) nebo doporučení. Méně důležité a dlouhé sekce sbalené (rozbalí se klepnutím).
4. **Otázka** k rozhodnutí tučně na konci, pod zprávou **barevná tlačítka**: první volba zelená (doporučená), druhá červená, „Probrat“ modrá, „Detail“ / „Číst celé“.
5. Patička jen když přidá informaci (kdo poslal a proč); název chatu ani datum neopakuj (uživatel 2026-12-08).

**Barvy:** fialová čeká na uživatele · zelená hotovo, v pořádku · žlutá pozor · červená problém · modrá informace · zlatá skutečné peníze. Druh zprávy (barva záhlaví): `prehled`, `rozhodnuti`, `ok`, `info`, `pozor`, `chyba`, `penize`, `newsletter`.

**Obsah:** čte se na telefonu, takže krátké řádky, tabulka nejvýš 3–4 sloupce, čísla místo vět, laická čeština. Žádné odkazy na GitHub (uživatel tam nic neřeší); odkaz jen na původní zdroj nebo stránku Detail. Žádné tokeny ani soukromé údaje.

## Jak poslat (bot asistenta a newsletter)
Skript `nastroje/telegram_zprava.py` v Brixyy/asistent (na PC `C:/Users/Admin/Dev/asistent/nastroje/`; mimo něj ho vezmi z `main`). Zprávu ulož jako JSON a spusť:
```
python -I nastroje/telegram_zprava.py nahled zprava.json slozka   # jen vykreslí PNG a HTML, nic neposílá
python -I nastroje/telegram_zprava.py posli zprava.json           # pošle, vypíše ok
python -I nastroje/telegram_zprava.py posli-obrazek obrazek.png [zprava.json]   # hotový PNG jako fotka (výstup skillu `kritik`)
```
U `posli-obrazek` se z JSON čte jen `bot`, `rozhodnuti`, `detail`, `detail_text`, `diskuze`; Detail na GitHub skript vynechá a fotka jde bez tlačítka.
Výchozí je bot asistenta; newsletter pošli s `"bot": "newsletter"`. Token se načte z prostředí (`TELEGRAM_ASISTENT_TOKEN`, u newsletteru `TELEGRAM_BOT_TOKEN`) a nikdy se nevypisuje. Obrázky kreslí headless Chrome nebo Edge (jinde nastav proměnnou `CHROME`), takže skript běží na PC; v cloudovém vlákně bez Chrome a tokenu zprávu nepošleš. Úplný popis polí je v hlavičce skriptu; nejčastější tvar:
```json
{"druh": "rozhodnuti", "nadpis": "Zapnout noční testy?",
 "cisla": [["3", "testy", "modra"], ["12 min", "navíc", "zluta"]],
 "shrnuti": "Testy by v noci hlídaly výpočet fondu; stojí 12 minut CI denně.",
 "sekce": [{"nadpis": "Co se změní", "barva": "modra", "tabulka": [["Co", "Dnes", "Potom"], ["Kontrola fondu", "ručně", "každou noc"]]},
           {"nadpis": "Doporučení", "barva": "zelena", "doporuceni": "Doporučuji zapnout, chyba ve fondu stojí víc."}],
 "rozhodnuti": {"ticket": "Brixyy/elyon#2433", "otazka": "Zapnout noční testy?", "volby": ["Zapnout", "Nechat"], "probrat": true},
 "paticka": "Agent Elyonu · rozhodnutí k #2433"}
```
Sekce umí: `text`, `tabulka` (první řádek hlavička), `body`, `ukoly` (`[["text", true]]`), `graf` (`{"typ": "sloupce", "nadpis": "Sloučené změny", "hodnota": "301 za týden", "data": [["Elyon", 118]]}` nebo `{"typ": "krivka", "nadpis": "…", "hodnota": "…", "zmena": "+2,5 %", "data": [1, 2, 3]}`), `doporuceni`, `pocet`, `sbalit`. Na úrovni zprávy dál `detail` (adresa tlačítka Detail) a `detail_text` (jeho popisek, třeba „Číst celé“). V textu funguje `**tučně**`, `==zvýraznit==` a `[odkaz](https://…)`, nevnořuj je do sebe.

## Tlačítka a rozhodnutí
- **Rozhodnutí** jen u souhrnů rutin (otázky k rozběhlé práci patří do vlákna, `podrobnosti/telegram.md`) (`rozhodnuti.ticket` = issue, kterého se týká, ve tvaru `Brixyy/<repo>#<číslo>`) umí bot asistenta i newsletteru. Víc návrhů v jedné zprávě: `rozhodnuti` jako seznam, každý prvek s krátkým `nazev` (2–3 slova) = jeden řádek tlačítek „Název: Volba · Nechat · Probrat“. Klepnutí převezme rutina „Telegram – tlačítka ze zpráv“: tlačítka se změní na „Zvoleno“, volba jde komentářem do ticketu a agent projektu ji provede v novém vlákně. Klepnutí není souhlas k akci ze seznamu „Vždy se zeptej před“.
- **Detail:** stránka `https://telegra.ph/…` se otevře jako odkaz, jiná adresa jako aplikace přímo v Telegramu (u aplikace obrazovka, která ke zprávě patří).
- Po dokončení práce z rozhodnutí pošli zprávu výsledku: druh `ok` (nebo `pozor`), nadpis = co se udělalo, Detail = kde výsledek uvidí.

## Aplikace s vlastním botem (Elyon)
Vlastní bot zůstává (boti jsou oddělení), ale zpráva má stejný tvar: stejné barvy, záhlaví, barevné nadpisy sekcí a barevná tlačítka (Bot API `sendRichMessage` s HTML, tlačítka s polem `style`). Rozhodovací tlačítka posílá bot asistenta (rutina tlačítek hlídá jen boty asistenta a newsletteru).
