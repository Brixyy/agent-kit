# Zprávy do Telegramu

Platí pro všechny zprávy, které agent, rutina nebo aplikace posílá uživateli do Telegramu (bot asistenta, Elyon, newsletter i projekty). Tvar schválil uživatel 2026-12-08 na ukázkách v Telegramu (Brixyy/asistent#485): obrázková karta se na telefonu špatně čte, nativní zpráva s barevným záhlavím, tabulkami, grafy a barevnými tlačítky „je pecka“. Návod a příklady: skill `telegram-zprava`.

## Tvar
- **Výrazné záhlaví, barevné nadpisy sekcí:** nahoře barevný obrázek záhlaví (co přišlo, na první pohled; zpráva z rutiny nese v nadpisu přesný název rutiny v Cloudroomu, čísla jsou ve štítcích), pod ním text zprávy Telegramu: shrnutí, sekce s barevným nadpisem a vytrácející se čarou (obrázek; žádné tečky ani čáry mezi sekcemi), tabulky s mřížkou, body jako číslovaný seznam s modrým názvem a „Pro nás“ v rámečku, grafy, úkoly, doporučení. Text se na telefonu přizpůsobí šířce.
- **Barva = stav:** zelená v pořádku, modrá informace, žlutá pozor, červená problém, fialová čeká na uživatele, zlatá skutečné peníze.
- Posílá se skriptem `nastroje/telegram_zprava.py` v Brixyy/asistent (`nahled` jen vykreslí, `posli` pošle, `posli-obrazek` pošle hotový PNG jako fotku; Detail jen mimo GitHub, jinak bez tlačítka). Aplikace s vlastním botem (Elyon) posílá stejný tvar po svém.

## Tlačítka
- **Detail** otevře stránku nebo aplikaci přímo v Telegramu (u aplikace obrazovku, která ke zprávě patří).
- **Rozhodnutí z rutin** (kritik, audit, přehledy) jsou barevná tlačítka s volbami (doporučená první, zelená) a „Probrat“; žádné odkazy na GitHub, uživatel tam nic neřeší. U botů asistenta a newsletteru klepnutí převezme rutina „Telegram – tlačítka ze zpráv“: volba jde komentářem do ticketu (`rozhodnuti.ticket`) a převezme ji koordinátor projektu (připnuté vlákno), jehož otázku k témuž rutina zavře, aby se uživatel nerozhodoval dvakrát; bez koordinátora ji provede agent v novém vlákně (Brixyy/asistent#590). Klepnutí na volbu není souhlas k akci ze seznamu „Vždy se zeptej před“; o ten se agent zeptá jako dosud. **Otázky a rozhodnutí k rozběhlé práci patří do vlákna, ne do Telegramu** (paměť o uživateli, prace-113; uživatel 2026-12-08; upřesněno v Brixyy/agent-kit#275, krok 10): Telegram je jen pro souhrny rutin a výsledků s tlačítky.
- Po dokončení práce z rozhodnutí pošle agent zprávu výsledku (druh ok, Detail = kde výsledek uvidí).

## Boti
Boti zůstávají oddělení (asistent, Elyon, newsletter; uživatel 2026-12-05: „chci to zatím takhle oddělený“). Chat každého bota je jeden souvislý, bez témat (uživatel 2026-12-08, Brixyy/asistent#485).
