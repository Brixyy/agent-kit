# Podrobnosti globálních pravidel (agent-kit)

Doplněk k `global/AGENTS.md`. Jádro se vkládá do každé session, tyto soubory ne (limit Claude Code je 10 000 znaků na vložený text). Přečti jen soubor k tématu, které právě řešíš; platí stejně závazně jako jádro. Co říká sám Cloudroom (systémový prompt a vestavěné skilly), tu není: jen naše rozdíly a pravidla. Soubory leží vedle tohoto rejstříku.

| Když řešíš | Čti |
|---|---|
| tvar hlášení, jazyk, vysvětlení jako HTML stránka s mapou (šablona `global/sablony/`), mapa projektu pro hub (`hub/jak-funguje.json`), uživatel na telefonu, proaktivita, co je produktové rozhodnutí, otázky uživateli, Done po sloučení | `proaktivita-a-komunikace.md` |
| pojistka, potvrzení nevratných akcí, servery, databáze, produkce, příkazy `room-cli`, soubory `.env`, tajemství od uživatele | `pojistka-a-tajemstvi.md` |
| riziko úkolu a štítky rizika, kontroly podle rizika, postup sloučení PR | `riziko-a-slouceni.md` |
| jak psát testy, revize testů, rozsah testů v CI, samostatný hodnotitel, levné CI, GitHub API, nestabilní testy | `ci-a-testy.md` |
| Dependabot a aktualizace závislostí | `zavislosti.md` |
| rutiny (Loops), kontroly „později“, noční a dlouhé běhy | `rutiny.md` |
| priorita, čas spuštění a název rutiny (Loopu) | `rutiny-priorita-cas-nazev.md` |
| pod-vlákna, skilly (psaní, skrytí z „/“), review a ověření UI, práce v jiném projektu, koordinátor, kritik projektu, hlídání PR, volba modelů | `orchestrace.md` |
| čekání a budíky, těžké testy při souběžných sessions, zelená hlavní větev, rychlejší cesta ke sloučení | `cekani-a-rychlost.md` |
| štítky issues, otázka na uživatele v ticketu | `stitky.md` |
| úklid větví, worktree, procesů, kontejnerů a vláken | `uklid.md` |
| Cloud thread, prohlížeč místo chybějícího nástroje, tarify a limity služeb, Vercel | `cloud-a-sluzby.md` |
| zprávy do Telegramu (tvar, tlačítka, rozhodnutí z Telegramu; návod skill `telegram-zprava`) | `telegram.md` |
| vzhled frontendu (`DESIGN.md`, Brixyy/design), ladění podle kritérií | `vzhled-a-ladeni.md` |
| **začátek lokální práce** (start dne, „jdeme pracovat lokálně“) = srovnat s produkcí; místní server (jeden localhost, aktuální stav), produkční data při ladění | `mistni-prace.md` |

**Kam patří které pravidlo** (při návrhu nebo zápisu pravidla vždy upřesni úroveň): **celé portfolio** → agent-kit (`global/`), **jeden projekt** → `AGENTS.md` projektu, **jen tento počítač** → lokální soubory agenta (`~/.claude/CLAUDE.md`, paměť; jen věci vázané na stroj).
