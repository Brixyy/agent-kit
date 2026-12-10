# Riziko a sloučení PR

## Riziko úkolu
Uživatel 19. 11. 2026 (Brixyy/hub#24, ADR 0010 hubu): každé issue a jeho PR má štítek `riziko: nízké / střední / vysoké` a ten určuje, co se sloučí samo.
- 🟢 **Nízké:** texty, dokumentace, vzhled, testy, drobné opravy, interní nástroje. Review a zelené testy, pak samo sloučit a nasadit (nasazení jen ze zelené hlavní větve, `ci-a-testy.md`, Kontroly a testy).
- 🟡 **Střední:** nové funkce, změny logiky, závislosti (kromě skupiny drobných aktualizací od Dependabota, viz `zavislosti.md`), nastavení CI. Navíc důkladné review (samostatný hodnotitel, viz `ci-a-testy.md`, Kontroly a testy) a u změn s obrazovkami ověření v prohlížeči (Local pod-vlákno s `browser-harness`, `orchestrace.md`, Review a ověření UI); pak samo sloučit, uživatel dostane jen shrnutí v hlášení.
- 🔴 **Vysoké:** produkční databáze a migrace, mazání dat, peníze a platby, fond Elyonu, bezpečnost a přístupy, zákaznická data, produktová rozhodnutí, cizí repozitáře a vše ze seznamu „Vždy se zeptej před“ (mimo jiné placená služba, rutina, ruční produkční deploy, vypnutí nebo úprava vlastních kontrol). Bez „ano“ uživatele se nic neslučuje ani nenasazuje: PR připrav a ověř, issue dostane štítek `čeká na uživatele` s jednou otázkou v komentáři; po souhlasu ho vyměň za `rozpracováno` a dokonči.
- **Kontroly podle rizika** (Brixyy/agent-kit#108). Jediné místo s touto tabulkou; `prace-workflow` a koordinátor na ni odkazují:

  | Riziko | Review | Sloučení |
  |---|---|---|
  | 🟢 nízké | běžné review (pod-vlákno, `orchestrace.md`) | samo po zeleném CI |
  | 🟡 střední | samostatný hodnotitel (`ci-a-testy.md`, Kontroly a testy) | samo po zeleném CI, uživateli shrnutí |
  | 🔴 vysoké | samostatný hodnotitel | až po „ano“ uživatele |

  Ve všech úrovních: nejdřív brána se skriptem (testy, lint, typy, build; `prace-workflow`), review až po ní. Změna obrazovek dostane navíc ověření v prohlížeči (pod-vlákno s `browser-harness`) v každé úrovni. Změna, která se dotýká bezpečnosti (přístupy, tajemství, oprávnění), má riziko vysoké. Když velikost změny chce samostatného hodnotitele (nová funkce, výpočet, víc souborů) a riziko je nízké, platí přísnější z obou. Review dělá pod-vlákno s modelem podle `orchestrace.md`, Volba modelů; jiný, levnější model u nízkého rizika by oslabil vlastní kontrolu, proto ho nejdřív změř na dvou skutečných bězích a nech schválit uživatelem.
- **Sloučení:** postup a příkazy v oddílu Sloučení PR níže.
- Riziko určuje koordinátor projektu (bez koordinátora session, která issue zakládá) při založení issue. Review ho smí zvýšit, nikdy snížit; vlastník PR nebo koordinátor zvýšené riziko z výstupu kontroly hned přepíše na štítek issue i PR, ještě před sloučením. Při pochybnosti platí vyšší. PR bez štítku rizika dostane štítek před sloučením.

## Sloučení PR
Jediné místo s postupem sloučení (audit Brixyy/agent-kit#125: postup byl na pěti místech a nesouhlasil); skilly, šablona i `AGENTS.md` projektů na něj jen odkazují. Sloučení je trvale povolené (jádro, Autonomie), výjimky: PR „nesloučit“, `riziko: vysoké` (až po „ano“ uživatele) a PR čekající na podmínku.
1. **Hotové PR:** koncept označ `gh pr ready <č>` až po místní bráně (`prace-workflow`, Kontrola a sloučení); bez toho sloučení selže a CI neběží.
2. **Sleduj až běh po `gh pr ready`:** běh z konceptu má stejný commit i událost a je přeskočený, takže `gh pr checks --watch` hned po `ready` může skončit „zeleně“ podle něj. Najdi běh vytvořený po označení (`gh run list --commit <sha> --event pull_request --json databaseId,createdAt,status`, `createdAt` pozdější než `gh pr ready`) a sleduj ten: `gh run watch <id> --exit-status -i 60` se stropem času (`timeout`), nebo nastav `room-cli wake` na odhad doběhnutí (`cekani-a-rychlost.md`, Žádné „čekám“ bez budíku). Interval `-i 60` vždy (`ci-a-testy.md`, Levné CI, bod 5).
3. **Review** (pod-vlákno, `orchestrace.md`, Review a ověření UI; rozsah podle tabulky Kontroly podle rizika) smí běžet souběžně s CI; slučuje se až po obojím a až když je v PR štítek rizika a doklad review (skill `reviewer`, krok 5). Navíc podle situace: srovnání s výchozí větví u PR, které mění testy, CI nebo sdílený kód (`prace-workflow`, Srovnání s výchozí větví), zelený běh ručního těžkého workflow (`cekani-a-rychlost.md`, Těžké testy), zelená hlavní větev (když je červená, slučují se jen PR, která ji opravují: na červeném základu zelené PR nic nedokazuje; `cekani-a-rychlost.md`, Zelená hlavní větev jako první) a u Dependabota nikdy `--auto` (`zavislosti.md`).
4. **Sloučení squashem;** `--auto` jen tam, kde GitHub kontroly vynucuje, jinde ručně po zeleném běhu z bodu 2:
   - *Veřejné repo s povinnými kontrolami* (ruleset, např. agent-kit): `gh pr merge <č> --auto --squash`, GitHub sloučí sám po zelených kontrolách. Hotovo není zapnutím: ověř, že PR opravdu sloučil (selhání, timeout nebo BEHIND řeš, nebo hlídání předej dál).
   - *Soukromé repo na tarifu GitHub Free* (a každé repo bez povinných kontrol) kontroly nevynucuje, takže `--auto` by sloučil hned bez CI: po zeleném běhu z bodu 2 (žádný job neselhal) sluč ručně `gh pr merge <č> --squash`.
   - *Repo bez CI:* ručně až po místním ověření.
5. **Po sloučení:** Done podle oddílu Done bez čekání na uživatele v `proaktivita-a-komunikace.md` (komentář do issue, ověření nasazení), projdi ostatní otevřená PR kvůli konfliktům (`orchestrace.md`, PR hlídá jeho vlastník) a ukliď (`uklid.md`).
