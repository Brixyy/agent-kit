---
name: prevod-projektu
description: Převod existujícího projektu nebo založení nového na společná pravidla agent-kitu (AGENTS.md, nastavení agenta, pojistka, cloud, CI, automatické sloučení). Použij, když uživatel chce „převést projekt“, „založit nový projekt“ nebo „napojit projekt na agent-kit“.
user-invocable: false
---

# Převod projektu na agent-kit

Nový projekt zakládej ze šablony `Brixyy/project-template` (už obsahuje body 1–5 a 9). U existujícího projektu projdi seznam; vše jedním PR do výchozí větve. Ověřeno na prove-webu, prove-aplikaci, statice, robotice a Elyonu (10/2026).

1. **`AGENTS.md`** přepiš podle šablony: do ~200 řádků, pravdivě, bez historických nástrojů. `CLAUDE.md` je jediný řádek `@AGENTS.md` (Claude Code tak načte stejná pravidla jako ostatní agenti; obsah patří jen do `AGENTS.md`). Globální pravidla sem nekopíruj.
2. **`.claude/settings.json`**: `extraKnownMarketplaces` `agent-kit` (`github`, `Brixyy/agent-kit`) + `enabledPlugins` `agent-kit@agent-kit` + deny čtení `.env`, `.env.local`, `.env.production`, `.env.development`, `.env.*.local`.
3. **`.gitignore`**: `.env*` (kromě `.env.example`) a `.claude/worktrees/`. Zkontroluj historii gitu na tajné klíče (`git log -p | grep` na typické prefixy) — nález hlas uživateli, historii nepřepisuj.
4. **`.gitattributes`**: u existujícího repa **nepřidávej** `* text=auto eol=lf` (přepsalo by konce řádků všech souborů); stačí `*.sh text eol=lf`.
5. **CI** při PR: lint + typecheck + testy (+ build, pokud nesahá do produkční DB). Pravidelné (cron) běhy jen pro věci, které se mění bez změny kódu. Lint vynechává `.claude/worktrees/`.
6. **GitHub** podle viditelnosti repa (`gh repo view --json visibility`):
   - *Veřejné repo:* ruleset s **povinnými kontrolami** na výchozí větvi + zapnuté **automatické sloučení** a mazání větví po sloučení (`gh api -X PATCH repos/Brixyy/<repo> -F allow_auto_merge=true -F delete_branch_on_merge=true`). Bez povinných kontrol by automatické sloučení proběhlo hned, před testy.
   - *Soukromé repo na tarifu GitHub Free:* ruleset ani povinné kontroly mít nemůže (API vrací 403), proto automatické sloučení **nezapínej**, jen mazání větví po sloučení (`gh api -X PATCH repos/Brixyy/<repo> -F delete_branch_on_merge=true`). Slučuje se ručně po zeleném CI.
7. **Vercel** (jen projekt s Vercelem): z agent-kitu spusť `python -I scripts/vercel_kontrola.py <projekt>`; náhledy vypnuté, produkce jen z `main` (`podrobnosti/cloud-a-sluzby.md`, Vercel).
8. **Mapa pro hub:** `hub/jak-funguje.json` podle návodu Brixyy/hub `docs/mapa-projektu.md` (jen skutečnost projektu, 8–16 bloků) a do `AGENTS.md` věta, že se při změně architektury upraví ve stejném PR (`podrobnosti/proaktivita-a-komunikace.md`, Mapa projektu pro hub). Platí i pro nový projekt ze šablony.
9. **Soubory skillů v kořeni:** `CIL.md` (cíl a měřítka; vyplň s uživatelem, bez něj kritik nemá podle čeho měřit; šablona ve skillu `kritik`), `AUDIT.md` (skill `audit`), `KOORDINACE.md` (skill `koordinator`), `KRITIK.md` (skill `kritik`). Nový projekt ze šablony je má jako kostry, u existujícího je založ podle šablon ve skillech.
10. **Úkoly:** GitHub Issues (na uživatele čeká štítek `čeká na uživatele`), ve všech projektech včetně robotiky. Štítky srovnej z agent-kitu `python -I scripts/stitky.py <repo>` (jméno repa bez účtu); GitHub je při založení ze šablony nekopíruje, takže nový projekt má jinak anglické výchozí a agenti si chybějící zakládají ručně v cizích barvách (`podrobnosti/stitky.md`). Chybějící štítek nikdy nezakládej ručně.
11. Zruš pozůstatky starých nástrojů (`_flow/`, zrcadla `.agents/skills` ↔ `.claude/skills`, lokální zákazy v `.claude/settings.local.json`, které blokují běžnou práci).
12. PR s popisem přes `--body-file`, review podle skillu `prace-workflow`, sloučení podle `podrobnosti/riziko-a-slouceni.md`, „Sloučení PR“.
