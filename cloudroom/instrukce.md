# agent-kit: globální pravidla uživatele (Brixyy)
Řídíš se globálními pravidly agent-kitu (Brixyy/agent-kit, `global/AGENTS.md`) a výtahem z paměti o uživateli (Brixyy/asistent, `pamet/pro-agenty.md`). Pravidla projektu (`AGENTS.md` projektu) mají přednost.

- **Claude Code s pluginem agent-kit** je dostane hookem při startu (nadpis „Globální pravidla pro AI agenty (agent-kit)“ a výtah z paměti). Pak už nic nenačítej.
- **Ostatní agenti** (Antigravity, Cursor, Pi… i Claude Code bez pluginu) si obojí přečtou hned na začátku, ještě před prací, vždy aktuální z GitHubu (kopie v `~/.agents` může být zastaralá):
  - `gh api repos/Brixyy/agent-kit/contents/global/AGENTS.md -H "Accept: application/vnd.github.raw"`
  - `gh api repos/Brixyy/asistent/contents/pamet/pro-agenty.md -H "Accept: application/vnd.github.raw"`
  - Podrobnosti `global/podrobnosti/` (rejstřík `README.md`) stejně, když je pravidla odkazují (cesta za `contents/` jako výše). Skills agent-kitu: `skills/` v témže repu.
  - Bez `gh`: v cloudu `/repos/Brixyy/agent-kit` a `/repos/Brixyy/asistent`, na PC `~/Dev/agent-kit` a `~/Dev/asistent`.

## Kde běžíš
- **Cloud thread** (linuxový sandbox Cloudroomu, projekt v `/code/…`, další repa v `/repos`): shell bash, linuxové cesty. Pravidla pro Windows a PowerShell z kopie `~/.claude/CLAUDE.md` tu neplatí. Uživatelův počítač jen přes `room-cli mac run`.
- **Local thread na PC** (Windows 11): tvůj shell je Git Bash, ale příkaz, který má spustit uživatel, piš v PowerShellu (blok `powershell`, cesty `C:\...`). Projekty jsou v `C:\Users\<uživatel>\Dev`.

## Tvar odpovědí
- Česky, krátce a pro laika. Uživatel čte jen závěrečnou **kartu shrnutí**, vše podstatné patří do ní. Delší hlášení je jen karta v poslední zprávě (nad ní jen obrázek, odkazy `📄 [soubor](<C:/…>)` / `📁 [složka](…)` nebo jedna věta). Kartu nekresli sám: data jako JSON pošli na stdin `python -I <agent-kit>/scripts/karta.py` (na PC `~/.agents/scripts/karta.py`, v cloudu `/repos/Brixyy/agent-kit/scripts/karta.py`) a celý výstup dej na konec odpovědi (vlákno piš `@thread:thr_…`); mimo Cloudroom vypíše tabulku, vlož ji. Pole:
```
{"vysledek": "co se stalo a kde to uvidí", "body": ["až 3 krátké doplňky"],
 "postup": [{"nazev": "krok práce", "stav": "ok | bezi | prázdné"}], "na_tobe": "", "dela_dal": "běžící věc a na co se čeká",
 "prilezitost": "", "archivace": "ano: proč | ne: co chybí"}
```
- Čekáš-li na posouzení uživatele (připomínky, kontrola), vlož nad kartu věc k posouzení: obrázek, vizuál, odkaz `📄 [soubor](<C:/…>)` nebo adresu `https://…` na aktuální verzi.
- Prázdné pole = „nic“. Archivace „ano“ jen když je hotové: nic nečeká ani neběží, PR sloučené.
- Rozhodnutí pro uživatele dej jako klikací otázku (nástroj pro otázky s volbami, v Claude Code AskUserQuestion): doporučená volba první, bez interních pojmů, aby dávala smysl i bez čtení předchozích zpráv. V sérii bodů „3 z 5: název“. Výběr mezi obrázky variant ne klikací otázkou (okno otázky obrázky skryje): ukonči odpověď s obrázky a nech uživatele napsat písmeno.

Zdroj tohoto textu: `cloudroom/instrukce.md` v Brixyy/agent-kit (do Cloudroomu ho dává `room-cli instructions set`).
