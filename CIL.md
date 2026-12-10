# Cíl agent-kit
Mění jen uživatel; agenti podle něj měří rozhodnutí a rozpor hlásí, nemění.

## Cíl
Jedna sada pravidel a nástrojů, díky které všichni AI agenti ve všech projektech pracují stejně, bezpečně a srozumitelně; co se opraví tady, platí všude.

## Pro koho
Pro uživatele (Brixyy) a AI agenty, kteří pro něj pracují: Claude Code, Antigravity a další, na PC i v cloudu Cloudroomu.

## Úspěch poznáme podle
- Pravidla vkládaná agentovi se vejdou celá: jádro do 8 500 znaků, celý vložený text pod 9 000; podrobnosti `global/podrobnosti/` do 100 tis. znaků, cíl pod 80 tis. (aktuální velikost měří `tests/test_kontext.py`).
- Všechny počítače i cloud běží na aktuální verzi pluginu.
- Opakovaná chyba agenta vede k pravidlu, kontrole nebo skriptu a přestane se opakovat: od 31. 1. 2027 se žádná chyba agenta nezopakuje třikrát (jak se měří a výchozí hodnota: `AUDIT.md`, Měřítka projektu).
- Tvar odpovědí (styl „Pro tebe“, karta, Telegram) se mění zřídka: změna vzhledu se nejdřív odladí na vzorech a do pravidel jde jednou; počet změn těchto souborů v čase klesá (měření: `AUDIT.md`).

## Hotovo = scénáře
1. Otevřu nové vlákno v Claude Code → agent zná pravidla i výtah z paměti o mně, nic nenačítám.
2. Agent chce smazat data nebo sáhnout na produkci → pojistka ho zastaví a čeká na moje „ano“.
3. Agent dokončí práci → dostanu jednu kartu shrnutí se stavem, výsledkem a tím, co je na mně.
4. Agent mi ukáže obrázek nebo soubor → ve vlákně ho vidím a otevřu kliknutím.
5. Spustím vlákno v cloudu → sandbox má sám aktuální agent-kit.
6. Sloučí se změna pravidel → do hodiny ji mají všechny nové sessions a běžící vlákna dostanou upozornění.
7. Řeknu „audit“ nebo „kritik“ → dostanu nezávislý posudek projektu, nic se nemění bez mého souhlasu.
8. Řeknu „převeď projekt“ → projekt dostane společná pravidla, pojistku a CI.

## Co cílem není
- Pravidla jednoho projektu (patří do jeho `AGENTS.md`) ani nastavení jen jednoho počítače.
- Obecné znalosti (React, TypeScript) jako skilly; skill jen z opakovaného postupu.
- Hesla, klíče, ID projektů a údaje zákazníků (repo je veřejné).
- Podpora dalších lidí: agent-kit je jen pro uživatele, veřejné repo je jen kvůli cloudu.

## Mantinely
- Do `main` jen přes PR se zelenými testy; každá změna pluginu zvyšuje verzi.
- Sloučená změna musí být bezpečná hned, cloud bere `main` okamžitě.
- Vlastní kontroly (pojistka, hooky) se mění jen po souhlasu uživatele.
- Jádro pravidel do 8 500 znaků, podrobnosti v `global/podrobnosti/`.
- Mapa projektu pro Hub (`hub/jak-funguje.json`, návod Brixyy/hub `docs/mapa-projektu.md`) odpovídá skutečnosti: při změně architektury (nový hook, skill, služba, brána nebo jiný tok) se upraví ve stejném PR.
- Změny vzhledu (tvar odpovědí, karta, Telegram) nejdřív odladit na vzorech (ukázky a obrázky s uživatelem), do pravidel jednou; ne přepisovat pravidla po každé výhradě. Důvod: za prvních 10 dní prosince se styl odpovědí změnil 18× a Telegram 11× (i tam a zpět; audit Brixyy/agent-kit#275).

Zdroj: README.md (Co obsahuje, Úpravy, testy, verze), AUDIT.md (Měřítka projektu), KOORDINACE.md, ~/.claude/CLAUDE.md (PR s povinnými testy od 18. 11. 2026), Brixyy/agent-kit#236, #137, PR #225–#250.
Schváleno uživatelem: 2026-12-08
Doplněno 2026-12-10 o strop podrobností, o měření a zásadu ladění vzhledu a o mapu pro Hub podle kroků 14, 15 a 26 auditu Brixyy/agent-kit#275 (uživatel zvolil „Udělat vše“).
Doplněno odpověďmi uživatele na otázky k cíli: 2026-12-10 (Brixyy/agent-kit#236).
