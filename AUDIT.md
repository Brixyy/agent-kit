# Audit agent-kit
Projektová část skillu `audit` (`skills/audit/SKILL.md`). Repo je veřejné: do zprávy ani issues nepatří hesla, klíče, ID projektů ani údaje o zákaznících. Audit jen čte: nic neopravuje ani nevydává.

## Kdy a kam
- **Kdy:** rutina „Audit – celý projekt“ (Local loop, jen když od posledního auditu přibyly commity); termín (každých 14 dní, 10. a 24. v měsíci ve 2:30) je v exportu rutin `portfolio/loops.json` (větev `loops-export` v Brixyy/asistent), rejstřík `portfolio/RUTINY.md` ho jen popisuje. Mimořádně na požádání uživatele a po vydání nového modelu Claude (jen oddíl „Odlehčení pravidel“).
- **Rozsah:** lehký (nástroj bez produkce): oblasti 1, 3, 5, 9 a 10 skillu. Oblast 4 (testy a CI) hlídá rutina „Testy – cena a úplnost kontrol“, audit testy nepouští.
- **Zpráva:** `_local/audit-<RRRR-MM-DD>/` v hlavní pracovní kopii (`/_local/` je v `.gitignore`), souhrn `ZPRAVA.md`.
- **Souhrnné issue** „Audit projektu <RRRR-MM-DD>“ se štítkem **`audit-projektu`** v `Brixyy/agent-kit`; text issue je veřejný. Issues nálezů jen pro kritické a vysoké.
- **Předchozí audit:** `gh issue list --repo Brixyy/agent-kit --label audit-projektu --state all --limit 1`. První audit podle tohoto souboru předchozí nemá.
- **Upozornění uživateli:** krátkou zprávu o tomto auditu posílá do Telegramu (bot asistenta) samo vlákno auditu.

## Přístupy (jen čtení)
- **Kód a kontroly:** pod-vlákno s `--new-environment worktree --base-branch <commit z pevného bodu>`; po auditu ho archivuj.
- **Nainstalovaná kopie pluginu:** verze v cache Claude Code proti `version` v `.claude-plugin/plugin.json` (`python -I tests/overit_plugin.py <složka pluginu>`).
- **Tajemství:** `.env*` neotvírat ani negrepovat. Úniky hledat přes upozornění GitHubu: `gh api repos/Brixyy/agent-kit/secret-scanning/alerts`.

## Měřítka projektu
- Kontext vkládaný hookem pod 9 000 znaků (hlídá `tests/test_kontext.py`, jádro je `global/AGENTS.md`); kolik místa zbývá.
- Opakované chyby agentů: kolik jich za období vzniklo a zda se po opravě (pravidlo, kontrola, skript) chyba přestala opakovat. Zdroje dat (všechna jsou čitelná příkazem, nic se nepíše ručně):
  - Ticket nebo komentář s větou „opakovaná chyba“ (agent ji napíše, když uživatel nebo kontrola upozorní podruhé na totéž): `gh search issues "opakovaná chyba" --owner Brixyy --created ">=RRRR-MM-DD" --json repository,number,title`.
  - Schránka asistenta: `gh issue list -R Brixyy/asistent --label stížnost --state all --limit 500 --search "created:>=RRRR-MM-DD" --json number,title` (a štítek `podnět`); podezřelé jsou nové stížnosti na téma, které už jednou vedlo ke změně.
  - Pravidla s datovanou citací uživatele („uživatel D. M. RRRR“ v `global/`, `skills/`, `output-styles/`): kolik jich přibylo za období, `git log -p --since=<datum> -- global skills output-styles | grep -cE "^\+.*uživatel [0-9]+\. [0-9]+\. 20|^\+.*uživatel 20[0-9]{2}-[0-9]{2}-[0-9]{2}"`.
  - Vyhodnocení: chyba je „přestala se opakovat“, když od opravy neexistuje nový ticket ani stížnost na totéž téma; do zprávy auditu počty za období a seznam, které opravy nezabraly.
  - Výchozí hodnota (10. 12. 2026): ticketů s větou „opakovaná chyba“ od 1. 12. 0 (jen starší Brixyy/asistent#400), stížností 5 a podnětů 39 od 1. 12., přidaných řádků s datovanou citací od 1. 12. 156 (hrubý údaj, počítá i přepsané řádky); data jsou řídká, protože se věta dosud systematicky nepoužívala (zavést ji do pravidel je případný další krok po odladění, ne součást tohoto měření).
- Změny tvaru odpovědí: počet commitů, které mění `output-styles/pro-tebe.md` a `global/podrobnosti/telegram.md`, za období (`git log --since=<datum> --format=%h -- output-styles/pro-tebe.md`, totéž pro `telegram.md`). Výchozí hodnota 1.–10. 12. 2026: styl 18, Telegram 11. Cíl: po odladění na vzorech počet klesá; nárůst nebo změna tam a zpět je nález (audit #275).
- Používají všechny počítače a cloud aktuální verzi pluginu?
- Verze pluginu (README, „Úpravy, testy, verze“): zvýšilo každé sloučené PR měnící plugin verzi (krok „Verze pluginu“ v CI na `main` zelený)?
- Shoda s Cloudroomem: je text z `room-cli instructions get` shodný s `cloudroom/instrukce.md`? Rozdíl znamená, že po sloučení nikdo nespustil `room-cli instructions set` (README, „Cloudroom“). Uložený setup skript Cloudroomu `room-cli` jen nastavuje (`cloud setup set`), přečíst ho nejde; po změně `cloudroom/setup.sh` ho proto nastav znovu.

## Otázky projektu
- Neobsahuje repo ani historie nic citlivého (repo je veřejné)?
- Neodporují si `global/AGENTS.md`, `global/podrobnosti/`, skills a styl odpovědí? Nejsou pravidla duplicitní na více místech?
- Vznikl každý skill z opakovaného postupu, nebo jsou mezi nimi nepoužívané?
- Pokrývají testy pojistku (`hooks/`) tak, aby nevratná akce nemohla projít bez potvrzení?

## Odlehčení pravidel
Pravidla, skills a styl odpovědí psané pro starší modely nové modely často přehánějí (víc delegují, ověřují a mlčí, než je třeba). Proto při každém auditu, bez ohledu na rozsah (uživatel 2026-12-09, Brixyy/asistent#554):
- Postupem `prompt-audit` a `harness-audit` ze skillu `claude-api` projdi `global/AGENTS.md`, `global/podrobnosti/`, `skills/`, `output-styles/` a háčky proti modelům, které agenti používají (`global/podrobnosti/orchestrace.md`, oddíl o volbě modelů). Když skill `claude-api` není k dispozici, postupuj podle článku „Unhobbling agent harnesses“ (odkaz v Brixyy/asistent#554).
- Hledej hlavně: zbytečné povinné delegování, vrstvy kontrol nad sebou, zákazy průběžných zpráv, příkazy psané jako „vždy“ tam, kde stačí „když se to vyplatí“, a příběhy incidentů místo samotného pravidla.
- Nic neměň. Návrhy dej do jednoho issue „Odlehčení pravidel <RRRR-MM-DD>“ se štítkem `čeká na uživatele` (jen když nějaký návrh je); každý návrh s místem, citací, jistotou a navrženým textem. Nálezy, o kterých už uživatel rozhodl, neopakuj (předchozí issues „Odlehčení pravidel …“ a Brixyy/asistent#554).
- Po vydání nového modelu Claude se tento oddíl spouští samostatně, i bez nových commitů: newsletter asistenta založí issue „Nový model Claude: audit pravidel agent-kitu“ a asistent při zpracování schránky založí v projektu agent-kit vlákno jen s tímto oddílem.

## Kontroly kódu (v pod-vlákně s worktree)
- Testy v auditu nepouštěj (jako zadání auditu v asistentovi; hlídá je jiná rutina), jen `claude plugin validate .`.
- Lint ani typy projekt nemá; pro přehled `uvx ruff check .`. Závislosti projekt nemá. Mrtvý kód: `uvx vulture hooks scripts tests --min-confidence 80` (jen přehled, nálezy ověř ručně; bez nastavení projde, ověřeno 1. 12. 2026).
