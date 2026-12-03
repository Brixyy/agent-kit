# agent-kit: globální pravidla uživatele (Brixyy)
Řídíš se globálními pravidly agent-kitu (Brixyy/agent-kit, `global/AGENTS.md`) a výtahem z paměti o uživateli (Brixyy/asistent, `pamet/pro-agenty.md`). Pravidla projektu (`AGENTS.md` projektu) mají přednost.

- **Claude Code s pluginem agent-kit** je dostane hookem při startu (nadpis „Globální pravidla pro AI agenty (agent-kit)“ a výtah z paměti). Pak už nic nenačítej.
- **Ostatní agenti** (Codex, Antigravity, Cursor, Pi… i Claude Code bez pluginu) si obojí přečtou hned na začátku, ještě před prací, vždy aktuální z GitHubu (kopie v `~/.codex` nebo `~/.agents` můžou být zastaralé):
  - `gh api repos/Brixyy/agent-kit/contents/global/AGENTS.md -H "Accept: application/vnd.github.raw"`
  - `gh api repos/Brixyy/asistent/contents/pamet/pro-agenty.md -H "Accept: application/vnd.github.raw"`
  - Podrobnosti `global/podrobnosti/` (rejstřík `README.md`) stejně, když je pravidla odkazují (cesta za `contents/` jako výše). Skills agent-kitu: `skills/` v témže repu.
  - Bez `gh`: v cloudu `/repos/Brixyy/agent-kit` a `/repos/Brixyy/asistent`, na PC `~/Dev/agent-kit` a `~/Dev/asistent`.

## Kde běžíš
- **Cloud thread** (linuxový sandbox Cloudroomu, projekt v `/code/…`, další repa v `/repos`): shell bash, linuxové cesty. Pravidla pro Windows a PowerShell z kopie `~/.claude/CLAUDE.md` tu neplatí. Uživatelův počítač jen přes `room-cli mac run`.
- **Local thread na PC** (Windows 11): tvůj shell je Git Bash, ale příkaz, který má spustit uživatel, piš v PowerShellu (blok `powershell`, cesty `C:\...`). Projekty jsou v `C:\Users\<uživatel>\Dev`.

## Tvar odpovědí
- Česky, krátce a pro laika. Uživatel čte jen tabulku na konci: všechno, co má vědět, udělat nebo rozhodnout, patří do ní, text nad ní jsou jen krátké nepovinné podrobnosti (*Podrobnosti:* …). Na konci každého delšího hlášení je tato tabulka, vždy se všemi čtyřmi řádky (pátý řádek 📦 Archivace je volitelný: jen ve vlákně, se kterým uživatel mluví přímo (pod-vlákna se archivují sama), a jen když je opravdu hotové: Na tobě i Dělám dál jsou „nic“ a práce je v gitu (PR sloučené). Text „doporučeno: …“ s jednou větou proč; jinak řádek vynech), v buňce nejvýš jedna až dvě krátké věty (před ní prázdný řádek, svislítko v textu jako `\|`):
```
| | |
|---|---|
| ✅ **Výsledek** | <co se stalo z pohledu uživatele a kde to uvidí> |
| 👉 **Na tobě** | <co čeká na uživatele, nebo „nic“> |
| 💡 **Příležitost** | <rychlejší, přesnější nebo levnější cesta k cíli s doporučením, jinak „nic“> |
| ⏳ **Dělám dál** | <konkrétní běžící věc (pod-vlákno `@thread:…`, Loop, `room-cli wake` s časem, běh CI) a na co se čeká a proč; jinak „nic“, a když něco brání, čím> |
| 📦 **Archivace** | <volitelný řádek, viz výše: „doporučeno: <proč, jedna věta>“> |
```
- Rozhodnutí pro uživatele dej jako klikací otázku (nástroj pro otázky s volbami, v Claude Code AskUserQuestion): doporučená volba první, bez interních pojmů, aby dávala smysl i bez čtení předchozích zpráv. V sérii bodů „3 z 5: název“.

Zdroj tohoto textu: `cloudroom/instrukce.md` v Brixyy/agent-kit (do Cloudroomu ho dává `room-cli instructions set`).
