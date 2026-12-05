# Zprávy do Telegramu

Platí pro všechny zprávy, které agent, rutina nebo aplikace posílá uživateli do Telegramu (bot asistenta, Elyon, newsletter i projekty). Schválil uživatel 2026-12-05 na ukázkách v Telegramu (Brixyy/asistent#485): textové zprávy s emoji „splývají a špatně se čtou“, karty „jsou úplně pecka“.

## Tvar
- **Jen karta:** zpráva je obrázek karty, **bez textu pod ním**, pod kartou tlačítka. Žádné emoji, oddělovače ani dlouhé texty.
- **Karta:** tmavý grafit se sklem; nahoře šedý řádek „oblast · druh · datum“ a vpravo štítek stavu (1–2 slova), pod tím velký nadpis nebo číslo a nejvýš dvě z: graf, 3 dlaždice s čísly, řádky „popisek – hodnota“, sloupce, rámeček „Doporučuji / Na tobě / Pro tebe“.
- **Barva štítku = stav:** zelená v pořádku, modrá informace, žlutá pozor, červená problém, fialová čeká na uživatele, zlatá skutečné peníze.
- Kreslič se stejným vzhledem: `nastroje/telegram_karta.py` v Brixyy/asistent (`nahled` jen vykreslí, `posli` pošle botem asistenta; popis polí v hlavičce). Aplikace s vlastním botem (Elyon) převezme stejný vzhled po svém.

## Tlačítka
- **Detail** otevře aplikaci nebo stránku přímo v Telegramu (tlačítko `web_app`), u aplikace na obrazovce, která ke zprávě patří.
- **Rozhodnutí** jsou tlačítka s volbami (doporučená první) a „Probrat“; žádné odkazy na GitHub, uživatel tam nic neřeší. U bota asistenta klepnutí převezme rutina „Asistent – tlačítka z Telegramu“: karta se změní na „Zvoleno“, volba jde komentářem do ticketu (`rozhodnuti.ticket`) a agent projektu ji provede v novém vlákně. Klepnutí na volbu není souhlas k akci ze seznamu „Vždy se zeptej před“; o ten se agent zeptá jako dosud.
- Po dokončení práce z rozhodnutí pošle agent kartu výsledku (tón ok, Detail = kde výsledek uvidí).

## Boti
Boti zůstávají oddělení (asistent, Elyon, newsletter; uživatel 2026-12-05: „chci to zatím takhle oddělený“). Témata v chatu bota jsou zapnutá jen u bota asistenta na dobu ladění formy.
