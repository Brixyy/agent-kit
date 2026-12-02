# agent-kit

Společná pravidla a nástroje pro AI agenty ve všech projektech Brixyy — nezávislé na konkrétním nástroji (Claude Code, Codex, …). Jeden zdroj pravdy: co se opraví tady, platí všude. Repozitář je **veřejný**: nepatří sem hesla, klíče, ID projektů ani údaje o zákaznících.

## Co obsahuje
| Složka | Co | Formát |
|---|---|---|
| `global/AGENTS.md` | Globální pravidla: kdo je uživatel, komunikace, pravdivost, autonomie, způsob práce, orchestrace | prostý Markdown (čte každý agent) |
| `global/podrobnosti/` | Podrobnosti k pravidlům po tématech (pojistka, `.env`, rutiny, orchestrace, úklid, cloud…), rejstřík `README.md` ve složce. Nevkládá se, hook předá cestu k rejstříku | prostý Markdown |
| `skills/` | Vlastní pracovní postupy: `prace-workflow`, `nez-zacnes-stavet`, `prevod-projektu`, `poznamka` (zápis do osobního asistenta Brixyy/asistent), `koordinator` (koordinační session projektu; projektová část v `KOORDINACE.md` projektu), `audit` (kompletní audit projektu 1. a 15. v měsíci; projektová část v `AUDIT.md` projektu) | otevřený standard Agent Skills (`SKILL.md`) |
| `skills/reviewer` | Nezávislé review PR před sloučením jako pod-vlákno (`room-cli thread spawn`), jen čte | skill |
| `skills/overovatel-ui` | Ověření obrazovek v prohlížeči na desktopu i mobilu jako pod-vlákno, jen čte | skill |
| `output-styles/pro-tebe.md` + `hooks/pro_tebe.py` | Styl odpovědí „Pro tebe“: krátce podle výchozího stylu Cloudroomu, mezi kroky ticho, na konci delšího hlášení tabulka (✅ Výsledek, 👉 Na tobě, 💡 Příležitost, ⏳ Dělám dál; vše podstatné v ní) a rozhodnutí jako klikací otázka. Stejnou šablonu a pravidlo otázek mají i `cloudroom/instrukce.md` pro Codex a Antigravity. Stop hook při zapnutém stylu vrátí delší zprávu bez této tabulky na konci jednou k doplnění. Zapnutí: `"outputStyle": "agent-kit:Pro tebe"` v nastavení Claude Code (`CLAUDE_CONFIG_DIR`, jinak `~/.claude/settings.json`); bez něj hook nic nevynucuje | Claude Code (output style, Stop) |
| `hooks/uzivatel.py` | Vloží do session výtah z paměti osobního asistenta o uživateli (`pamet/pro-agenty.md` v soukromém Brixyy/asistent: vkus v UI, jak rozhoduje). Bere ho přes `gh api`, záložně z místní kopie `~/Dev/asistent` (může být zastaralá, když se checkout nestahuje); bez nich nevloží nic. Data v agent-kitu nejsou. V cloudu ho `cloudroom/sandbox.sh` uloží do `~/.agents/pro-agenty.md` a předá jen odkaz | Claude Code (SessionStart) |
| `hooks/pojistka.py` | Zastaví nevratné a produkční akce i vypnutí vlastních kontrol (včetně hooků v nastavení Claude Code a Cloudroomu; stejně nástrojem Edit/Write i z terminálu: přesměrování, `sed -i`, `cp`, `Set-Content`, `python -c`, heredoc pro python/node/perl), zakáže otevírání a vypisování `.env` (načíst do procesu se smí). Z `room-cli` chtějí souhlas Loops (`loop create/delete`; `loop update` a smazání proběhlého jednorázového Loopu projdou), `instructions set/clear/set-rule/clear-rule`, `cloud setup set`, `plugin config … set/unset` a `thread archive` cizího vlákna (vlastní děti a `--self` projdou; `secret request` také) | Claude Code (JSON) i Codex (`--exit-code`) |
| `hooks/verze.py` | Upozorní dlouho běžící session na novou verzi agent-kitu: při startu si zapamatuje verzi, při každé zprávě uživatele porovná s nejnovější verzí v cache pluginu a jednou na každou novou verzi vloží výzvu přečíst nové jádro a podrobnosti a ohlásit to uživateli (Brixyy/asistent#344) | Claude Code (SessionStart, UserPromptSubmit) |
| `hooks/hlavni_vetev.py` | Upozorní na červenou hlavní větev projektu ve `cwd`: při startu session a při zprávě uživatele zjistí poslední dokončený běh každého workflow na výchozí větvi (`gh run list`, mezipaměť `~/.agents/stav/hlavni_vetev.json` na 10 minut, strop ~3 s). Červená → výzva s odkazem na běh: oprava jako první úkol, do opravy jen opravná PR; při zprávě jednou na každý nový červený stav. Mimo git repo, mimo GitHub, bez `gh` nebo při chybě API tiše nic (Brixyy/agent-kit#132) | Claude Code (SessionStart, UserPromptSubmit) |
| `hooks/uklid_hook.py` + `scripts/uklid.py` | Úklid po sessions (Windows): na konci session ukončí její dev servery a zastaví kontejnery se štítkem `agent-kit.slozka`, na startu session ukončí osiřelé dev servery v `~/Dev` a ve worktree Cloudroomu (`~/.gui-cloudroom/plugins/environment-git-worktree/host-data/worktrees/thr_*/<repozitář>`). Ručně: `python -I scripts/uklid.py --sirotci [--provest]` | Claude Code (SessionEnd, SessionStart) |
| `cloudroom/` | Napojení na Cloudroom (Brixyy/agent-kit#137): `instrukce.md` (rozcestník, který Cloudroom vkládá do všech agentů lokálně i v cloudu: kde vzít aktuální pravidla a výtah z paměti, rozdíl Windows PC a cloudový Linux, šablona 3 řádků na konci hlášení a pravidlo klikacích otázek), `setup.sh` (setup skript cloud sandboxů: stáhne agent-kit a spustí `sandbox.sh`), `sandbox.sh` (v sandboxu nainstaluje plugin Claude Code, pravidla a skills pro Codex a další, výtah do `~/.agents/pro-agenty.md`) | Cloudroom |
| `scripts/` | `install.py` (počítač, Codex), `vercel_kontrola.py` (projekty s Vercelem a celý účet Vercelu: vypnuté náhledy; `--dnes` spočítá nasazení na účtu za 24 h, varování od 60, chyba od 85), `env_nastav.py` (bezpečně nastaví jednu proměnnou v `.env`: hodnota ze stdin, záloha mimo repo, nic se nevypisuje), `uklid_vetvi.py` (úklid větví na GitHubu podle PR a stáří, bez `--provest` jen výpis), `uklid_lokalni.py` (úklid lokálních větví a starých pracovních kopií v `~/Dev`, archiv jako značky `archiv/*`, bez `--provest` jen výpis), `stitky.py` (jednotné štítky issues ve všech repozitářích: zakládá a upravuje základ, anglické `bug`/`enhancement`/`documentation` přejmenuje na české, ostatní výchozí anglické smaže; `--nanecisto` jen plán, `--kontrola` issues bez právě jednoho stavu) | |

Kam patří které pravidlo: **celé portfolio** → tento repozitář · **jeden projekt** → `AGENTS.md` projektu · **jen tento počítač** → lokální soubory agenta.

## Instalace
**Claude Code** (plugin, kořen repozitáře je plugin):
```
/plugin install agent-kit --marketplace Brixyy/agent-kit
```
nebo v terminálu `claude plugin marketplace add Brixyy/agent-kit` a `claude plugin install agent-kit@agent-kit`. Plugin vloží globální pravidla do každé session, přidá skills, skills `reviewer` a `overovatel-ui` a pojistku.

**Codex a další agenti** na tomto počítači: `python -I scripts/install.py` — zkopíruje pravidla do `~/.agents/AGENTS.md` a `~/.codex/AGENTS.md`, skills do `~/.agents/skills/` a napojí pojistku do `~/.codex/hooks.json`.

**Kdy pustit `install.py`:** po sloučení PR, které mění `global/`, `skills/`, `hooks/pojistka.py`, `scripts/uklid.py` nebo `scripts/uklid_lokalni.py` (kopie pro Codex v `~/.agents` a `~/.codex` by jinak zastarala: nic je samo neobnovuje). Pouští ho agent, který PR sloučil, na tomto počítači; v cloudu to dělá `cloudroom/sandbox.sh` při každém novém sandboxu. Opakované spuštění je bezpečné, starší soubor zazálohuje jako `*.bak`.

## Cloudroom (Local i Cloud thready)
Cloudroom vkládá do všech agentů text `cloudroom/instrukce.md` a v každém novém cloud sandboxu spustí `cloudroom/setup.sh`. Instrukce odkazují na soubory v repu (`gh api`) a nesou jen krátkou šablonu tvaru odpovědí, skript stahuje `main`, takže obsah pravidel se aktualizuje sám. Po změně samotných souborů v `cloudroom/` je nastav znovu na PC (Git Bash) a ověř `room-cli instructions get`:
```
room-cli instructions set "$(cat cloudroom/instrukce.md)"
room-cli cloud setup set < cloudroom/setup.sh
```
Setup skript nahrazuje celý uložený skript; když v něm má být i něco jiného, přidej to do `cloudroom/setup.sh`.

## Úpravy, testy, verze
- **Každé PR, které mění plugin, zvyšuje `version` v `.claude-plugin/plugin.json`** (a verzi v názvu PR); bez toho Claude Code nový obsah nestáhne ([dokumentace](https://code.claude.com/docs/en/plugins/host-marketplace.md), „Release a new version“). Plugin je `global/`, `hooks/`, `skills/`, `output-styles/`, `.claude-plugin/` a `scripts/uklid.py`; hlídá to krok „Verze pluginu“ v CI (`scripts/kontrola_verze.py`, Brixyy/agent-kit#141). Když se `plugin.json` na `main` mezitím změnil, před sloučením srovnej větev (`gh pr update-branch`) a verzi zvyš znovu: stejné zvýšení ve dvou PR se sloučí bez konfliktu a druhé PR by prošlo bez nové verze. Proti tomu CI na konci běhu PR porovná verzi i s čerstvě staženou `main` (krok „Verze proti čerstvé main“) a běh na `push` do `main` hlídá, že verze je vyšší než u předchozího commitu; co přesto projde, zčervená `main` a oprava (bump verze v novém PR) je první úkol.
- **Cloud a Codex vydání nečekají.** `cloudroom/setup.sh` a `install.py` berou `main` přímo, takže každé sloučené PR musí být bezpečné hned.
- Před sloučením ověř `claude plugin validate .` a testy v `tests/` (CI `testy` je spouští u hotového PR, ne u konceptu, a po sloučení přeskočí strom, který už prošel v PR; vzor Levné CI v `global/podrobnosti/ci-a-testy.md`).
- **`global/AGENTS.md` je jádro do 8 500 znaků.** Claude Code vloží z hooku nejvýš 10 000 znaků, delší text nahradí náhledem 2 000 znaků a zbytek agent neuvidí. Nové podrobné pravidlo patří do souboru k tématu v `global/podrobnosti/` (a do rejstříku `README.md` tam), do jádra jen jeho krátká verze; hlídá to `tests/test_kontext.py`.
- Nový skill jen z opakovaného postupu, který agent sám neumí (ne obecné znalosti typu React nebo TypeScript). Skill `nez-zacnes-stavet` je upravený podle [davidondrej/skills](https://github.com/davidondrej/skills) (MIT).
- Každý skill agent-kitu i projektů má ve frontmatteru `user-invocable: false`: z nabídky „/“ zmizí a agent ho spustí sám podle `description` (klíč ověřen v [dokumentaci](https://code.claude.com/docs/en/skills), 2. 12. 2026). Popis proto uvádí běžná česká slova, na která se má skill spustit. Ruční zkratky pro uživatele jsou snippety Cloudroomu, ne skilly.
- Verze `HLAVNÍ.VEDLEJŠÍ.OPRAVA` podle největší změny v PR: oprava → poslední číslo, nové pravidlo/skill → prostřední, změna vyžadující úpravu všech projektů → první. Nikdy se nesnižuje.
