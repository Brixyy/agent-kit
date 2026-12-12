# Kritik agent-kit
Projektová část skillu `kritik` (`skills/kritik/SKILL.md`). Cíl projektu je v `CIL.md`, pravidla v `README.md` (část „Úpravy, testy, verze“), koordinace v `KOORDINACE.md`. Repo je veřejné: do deníku, issues ani zpráv nepatří hesla, klíče, ID projektů ani údaje o zákaznících.

## Rytmus
- Denní dohled: ne (zapnout smí jen uživatel; agent-kit nemá produkci ani zákazníky, týdenní pohled stačí).
- Týdenní pohled: v noci na pondělí (přesný čas v exportu rutin `portfolio/loops.json`, větev `loops-export` v Brixyy/asistent).

## Kam
- Deník: issue „Deník kritika“ se štítkem `stálé` v Brixyy/agent-kit (repo nemá Diskuze). Když ještě neexistuje, založí ho první běh.
- Telegram: bot asistenta (jen ten umí rozhodovací tlačítka), `python -I ~/Dev/asistent/nastroje/telegram_zprava.py posli-obrazek <obrázek> [karta.json]`; tlačítko Detail ne („—“), fotka jde bez tlačítka.
- Návrhy zařazovat: jen štítky kritika (`kritik` + `čeká na uživatele`); agent-kit nemá GitHub Project ani štítky `oblast:`.
- Strop otevřených issues: 15; nad ním technické tickety jen při chybě ohrožující pojistku, kontext pravidel nebo distribuci pluginu.
- Doplnění znalostí navrhovat do: `global/podrobnosti/` (rejstřík `README.md` tam); jádro `global/AGENTS.md` je pod rozpočtem, nová věc tam jen s vyřazením jiné.

## Oblasti semaforu
- Směr (soulad s `CIL.md`)
- Pravidla a kontext (rozpočet jádra, duplicity, srozumitelnost)
- Pojistka a kontroly (díry, oslabení, souhlas uživatele)
- Distribuce (verze pluginu, cloud, instrukce Cloudroomu)
- Proces (PR, CI, review)

## Měřítka do týdenní tabulky
- Délka jádra `global/AGENTS.md` ve znacích (limit 8 500) a celého vloženého kontextu (pod 9 000) – `python -I tests/test_kontext.py`; délku jádra spočítat v Pythonu (`len(open("global/AGENTS.md", encoding="utf-8").read())`), ne `wc -m` (na Windows počítá bajty).
- Velikost pravidel celkem: počet řádků `global/podrobnosti/` a `skills/` proti minulému týdnu (cíl: neroste bez vyřazení jiného).
- Velikost `hooks/pojistka.py` v řádcích proti minulému týdnu (audit 10. 12. 2026: 1 555 řádků, +116 % za 9 dní) – `wc -l`.
- Shoda verze pluginu na tomto PC: nejnovější složka v `~/.claude/plugins/cache/agent-kit/agent-kit/` proti `version` v `.claude-plugin/plugin.json` na `main`; `python -I tests/overit_plugin.py <složka pluginu>` jen ověří, že nainstalovaná kopie funguje (verze neporovnává).
- Zvýšilo každé sloučené PR měnící plugin verzi; je poslední běh CI na `main` zelený – `gh run list -R Brixyy/agent-kit --branch main --limit 10` (krok „Verze pluginu“ a „Verze proti čerstvé main“ v CI) a `gh pr list -R Brixyy/agent-kit --state merged --search "merged:>=<datum minulého běhu>" --limit 200`.
- Shoda `room-cli instructions get` s `cloudroom/instrukce.md` (rozdíl = po sloučení nikdo nespustil `room-cli instructions set`).
- Opakované chyby agentů: kolik podnětů ve schránce asistenta (`gh issue list -R Brixyy/asistent --label stížnost --state all --limit 500`, jen názvy a data) vedlo ke změně pravidla, kontroly nebo skriptu a zda se chyba přestala opakovat. Postup měření s uživatelem dosud nedomluven, do té doby „—“.
- Spotřeba předplatného AI: projekt ji nesleduje, „—“.

## Denní otázky projektu
Jen kdyby uživatel denní dohled zapnul:
- Rozšířil se hook nebo pojistka bez zapsaného souhlasu uživatele?
- Prošlo PR měnící plugin bez zvýšení verze, nebo se `main` zbarvila červeně?
- Přibylo pravidlo v jádru bez vyřazení jiného?

## S kým se srovnávat
- Otevřený standard `AGENTS.md` (agents.md) a pravidla projektů v Codexu, Cursoru a Antigravity: jak řeší sdílená pravidla a jejich velikost.
- Dokumentace Claude Code (pluginy, hooks, skills, oprávnění na code.claude.com): co umí nativně a my to zbytečně děláme sami.
- Anthropic o stavbě agentních obalů („Unhobbling agent harnesses“, odkaz v Brixyy/asistent#554): co nové modely zvládnou bez našich vrstev.
- Cloudroom (instrukce, Loops, `room-cli`): co přibylo v aplikaci a nahrazuje náš skript nebo pravidlo.

## Témata týdenního pohledu (v pořadí, 1–2 týdně)
- Pojistka: přístup „čtení projde, ostatní se ptá“ proti seznamu zakázaného; jak to dělají nástroje pro oprávnění agentů.
- Rozpočet kontextu: kolik pravidel agent opravdu dodrží a kdy další pravidlo škodí.
- Distribuce pluginů a verzí: aktuálnost na všech počítačích a v cloudu.
- Review a ověřování práce agentů: nezávislý model, kontrola CI těsně před sloučením.
- Srozumitelnost pro laika: karta shrnutí, klikací otázky, co uživatel vidí.

## Kritéria hodnocení výstupů
Skóre 0–10 podle `global/podrobnosti/vzhled-a-ladeni.md` (Ladění s uživatelem podle kritérií). U nového nebo změněného pravidla, skillu nebo hooku:
- Vznikl z opakované chyby nebo rozhodnutí uživatele s odkazem, ne „pro jistotu“.
- Vejde se do rozpočtu jádra a něco jiného vyřadil, nebo patří do `podrobnosti/`.
- Hlídá ho test nebo kontrola, nebo je jasné, proč ne.
- Je jen na jednom místě (žádná duplicita, žádné „dřív X“).
- Laik ho pochopí z jedné věty; text je česky, s diakritikou, bez interních pojmů.
U karty shrnutí navíc: odpovídá `output-styles/` a vzoru ze `scripts/karta.py`, nad kartou není víc než ~200 znaků textu a uživatel z ní pozná, co je na něm.

## Přístupy (jen čtení)
- Kód a issues: Brixyy/agent-kit, hlavní větev `main`; rozhodnutí projektu: issues (štítek `čeká na uživatele`), komentáře u PR, `CIL.md`; audit: souhrnné issue se štítkem `audit-projektu`.
- Produkce: žádná (nástroj bez nasazení; nasazením je sloučení do `main`).
- Nečíst: `.env*`, `~/.agents/.env.sluzby`, `~/.agents/potvrzeno.txt`, konverzace vláken.
