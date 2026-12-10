---
name: revize-testu
description: Revize testů projektu – které testy hlídají, co potřebujeme, které jsou zbytečné nebo pomalé, jestli sadu rozdělit a kolik CI stojí (každý job se platí zaokrouhleně na celou minutu). Použij, když uživatel řekne „revize testů“, „zreviduj testy“, „jsou testy zbytečné“, „zlevni testy“, nebo když audit či audit testování najde repo s nejdražším CI.
user-invocable: false
---

# Revize testů

Pouští se **v projektu** (koordinátor projektu nebo jeho pod-vlákno). Navazuje na týdenní rutinu „Testy – cena a úplnost kontrol“ (skill `audit-testovani` v Brixyy/asistent): ta měří celé portfolio a repu s nejdražším CI založí ticket „Revize: testy“, tento skill ho provede. Cenový model CI (bod 3) je jen tady; `audit-testovani` na něj odkazuje. Pravidla psaní testů a levného CI jsou v `podrobnosti/ci-a-testy.md` agent-kitu (Jak psát testy, Rozsah testů v CI podle rizika, Levné CI); tady se neopakují, jen se podle nich hodnotí. Úspory samotných běhů (zrušené běhy, opakování, koncepty, testování po sloučení) řeší Levné CI; tento skill řeší **testy samotné**.

## 1. Cíl
Nižší cena a kratší doba CI **bez ztráty kontroly chování**.
- Test smí pryč jen s důkazem: jiný test ověřuje totéž chování (jmenovitě), nebo testovaná věc už neexistuje.
- Kritické cesty (peníze, výpočty, data, přihlášení a oprávnění) jen s náhradou, nikdy bez ní.
- Revize sama nic nemaže ani neupravuje: výsledkem je zpráva a tickety (bod 7).

## 2. Nejdřív data
Bez měření žádný návrh. Zjisti:
- **Časy jednotlivých testů:** `pytest --durations=0 --junitxml=casy.xml`, `vitest run --reporter=junit --outputFile=casy.xml`, `jest --json` apod. Ideálně z CI (artefakt), ne z vlastního počítače. Top 20 nejpomalejších a jejich podíl na čase kroku i celého jobu.
- **Minuty a cena jobů** z GitHub API za posledních 30 dní: běhy `gh api "repos/<repo>/actions/runs?created=<od>..<do>&per_page=100" --paginate` po týdnech (s filtrem `created` vrátí API nejvýš 1 000 běhů; porovnej `total_count` s počtem stažených) a joby běhu `gh api "repos/<repo>/actions/runs/<id>/jobs?filter=all&per_page=100" --paginate` (bez `filter=all` jen poslední pokus, opakování by chyběla; `started_at`, `completed_at`, `labels` s `ubicloud-*`, kroky s časy). Pro každý job ceil(minuty), součet po jobech a strojích. Dotazy šetři (Levné CI, bod 5): jeden průchod, výsledek do souboru.
- **Ztráty:** podíl minut na padající, zrušené a opakované běhy (`run_attempt > 1`); padající testy podle názvu (nestabilní test = Levné CI, bod 6).
- **Příprava jobu:** čas kroků mimo testy (start stroje, checkout, instalace, kontejnery). Platí se v každém jobu znovu.

## 3. Cenový model CI (Ubicloud)
Ceník ověř aktuálně na https://www.ubicloud.com/docs/about/pricing a ve zprávě uveď datum. Stav 3. 12. 2026: `ubicloud-standard-2` 0,00125 $/min, `standard-4` 0,0025 $/min, `standard-8` 0,005 $/min (x64 i arm64 stejně); ceník píše jen „billed by the minute“.
- **Každý job se účtuje zvlášť, zaokrouhleně nahoru na celou minutu.** Změřeno u nás: součet přesných časů jobů z GitHub API 25 274 min, faktura Ubicloudu 33 190 min (listopad 2026, +31 %; analýza asistenta 3. 12. 2026, Brixyy/agent-kit#195). Navíc se v každém jobu platí příprava.
- **Vzorec:** cena ≈ Σ přes joby ceil(minuty jobu) × cena za minutu stroje.
- **Větší stroj** se vyplatí, jen když zrychlí víc, než kolikrát je dražší. Elyon 22.–23. 11. 2026: `standard-4` dvakrát dražší, rychlejší jen o třetinu → dráž. Ověř vždy měřením na stejném commitu.

## 4. Rozdělit, nebo ne
Rozdělení sady do N paralelních jobů zkrátí čekání, ale **zvýší cenu**: každý job platí vlastní zaokrouhlení (v průměru ~0,5 min) a vlastní přípravu P.
- 1 job: ceil(T + P) minut. N jobů: N × ceil(T/N + P) minut. T = čas testů, P = příprava.
- Příklad (T = 9 min, P = 1,5 min): 1 job = 11 min, čekání 10,5 min; 3 joby = 3 × ceil(4,5) = 15 min (+36 % ceny), čekání 4,5 min.
- **Doporučení:** jeden job a v něm **jen dotčené testy** podle změněných souborů (mapa modul → testy v `AGENTS.md` projektu, nebo nástroj typu `pytest-testmon` či `vitest --changed`), celá sada po sloučení, v noci nebo před nasazením (Rozsah testů v CI podle rizika). Vzor Brixyy/elyon#2159: medián jobu serveru v PR 608 s → 222 s.
- Do více jobů děl jen tehdy, když každá část trvá aspoň ~5 min a na čekání opravdu záleží (blokuje sloučení, uživatel čeká). Ve zprávě ukaž výpočet pro konkrétní repo: cena a čekání pro 1 job, pro výběr dotčených testů a pro N jobů.

## 5. Zbytečné testy
Kandidát není rozsudek. Každý kandidát potřebuje důkaz (bod 1), jinak zůstává.
- **Pokrytí po testech:** `pytest --cov --cov-context=test` (pak `coverage report --contexts` nebo `coverage json --show-contexts`). Testy, jejichž pokryté řádky jsou podmnožinou jiného testu **a** ověřují totéž chování → kandidát na sloučení, ne automatické smazání (stejné řádky můžou hlídat jinou hodnotu).
- Testy, které se 90 dní nezměnily ani nepadly a zdvojují jiné (`git log` souboru, historie selhání z bodu 2).
- Testy implementačních detailů místo chování, testy mocku místo kódu, testy zdvojující typy nebo lint.
- Testy pojmenované podle úkolu (`test_r209.py`) → přejmenovat podle chování, sloučit, nebo smazat.
- Testy mrtvého kódu (kód nikdo nevolá) → smazat spolu s kódem.
- Parametrizace s přebytkem případů: víc případů, které jdou stejnou větví kódu (ověř pokrytím větví `--cov-branch`); nech hranice a jeden typický případ.
- Volitelně **mutační test na vzorku** (`mutmut` pro Python, `Stryker` pro JS/TS) jen na sporné moduly: test, který nezabije žádnou mutaci, nic nehlídá; test, který jako jediný zabíjí mutaci, je potřeba. Běží dlouho: lokálně nebo jednorázově, ne v každém CI.

## 6. Pomalé testy
- Sdílená příprava: drahé fixture na širší rozsah (`scope="module"` nebo `"session"`), když test data nemění; databáze v transakci s návratem místo nového schématu.
- Zbytečný `sleep`, skutečná síť nebo externí služba → řízené hodiny, podvržená odpověď na hranici systému.
- Velká vstupní data → menší reprezentativní vzorek; přesnost výpočtu hlídá jeden test na plných datech v noční sadě.
- Těžké testy označ (`@pytest.mark.slow`, ve Vitestu `describe.skipIf(<podmínka>)`) a pouštěj je v noci nebo před nasazením, ne na každém PR. Kritické cesty zůstávají v sadě PR.

## 7. Výstup
- **Zpráva v projektu** (soubor nebo komentář v ticketu revize) s tabulkou:

  | Test / skupina | Čas | Cena za měsíc | Nález | Návrh | Důkaz | Úspora $/měs. |
  |---|---|---|---|---|---|---|

  Nad ní: celkové minuty a cena za 30 dní, podíl testů na čase jobu, výpočet z bodu 4 a datum ceníku.
- **Tickety** v GitHub Issues projektu: jedna úloha = jedno PR (např. „sloučit duplicitní testy slev“, „fixture databáze na session“).
- **Mazání a slučování testů jen jako PR** s důkazem v popisu (který test chování přebírá, nebo že kód neexistuje) a po review; reviewer to hodnotí podle bodu 5 skillu `reviewer`.
- **Po zavedení** změř minuty a cenu za 7 dní stejným postupem jako v bodě 2 a zapiš do ticketu proti výchozímu stavu.

## 8. Měřítko
Velké firmy netestují každou změnu celou sadou:
- **Google TAP** (Memon a kol., *Taming Google-Scale Continuous Testing*, ICSE-SEIP 2017, https://research.google/pubs/pub45861/): denně přes 13 tisíc projektů, 800 tisíc sestavení a 150 milionů běhů testů, takže nejde pustit každý test na každou změnu; testy dávkuje do „milníků“ (snímek kódu za časový úsek). Zjištění: padající testy jsou vzácné a leží „blízko“ kódu, který testují, tedy výběr testů podle změněného kódu chytí většinu chyb.
- **Meta, Predictive Test Selection** (https://engineering.fb.com/2018/11/21/developer-tools/predictive-test-selection/, listopad 2018): model odhaduje, který test změnu chytí; spouští zhruba třetinu testů závislých na změněném kódu a chytí přes 99,9 % chybných změn, náklady na testování změn klesly na polovinu (https://arxiv.org/abs/1810.05286).

Kde se lišíme: nemáme historii na strojové učení, proto výběr podle mapy modul → testy nebo pokrytí (`pytest-testmon`) a celá sada po sloučení jako pojistka. Zdroje ověřeny 3. 12. 2026.
