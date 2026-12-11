---
name: reserse
description: Rešerše na úrovni analytika – primární zdroje, celé studie, novější práce a protidůkazy, čísla s datem, jistota verdiktu a povinné nezávislé ověření jiným a nejméně stejně silným modelem. Použij, když máš něco zjistit nebo prověřit jako podklad k rozhodnutí (uživatel řekne „rešerše“, „prověř“, „zjisti, jestli to funguje“, „jak to řeší ostatní“, „najdi studie“). Rychlé ověření jednoho údaje (cena, verze, jedno pravidlo) rešerše není.
user-invocable: false
---

# Rešerše (laťka analytika)

Rešerše je podklad k rozhodnutí, ne přehled odkazů. Výsledek musí obstát před analytikem, který si nosná tvrzení ověří sám (Brixyy/agent-kit#335: deset rychlých rešerší bez těchto kroků mělo 7 věcných chyb, 2 z nich obracely verdikt). Pravidla projektu (`AGENTS.md`) mají přednost.

## Laťka
1. **Otázka a rozhodnutí předem.** Napiš, jakou otázku rešerše řeší, co se jejím výsledkem rozhodne a co by verdikt změnilo. Bez toho nezačínej.
2. **Nejdřív projekt, pak web.** Zjisti, co už projekt zkoušel a jaká má data (rozhodnutí, registr pokusů, znalostní mapa, issues, kód). Nedoporučuj, co projekt už má nebo vyzkoušel; předpoklad o datech a o stavu projektu ověř v něm, ne odhadem.
3. **Primární zdroje.** Nosné tvrzení stojí na primárním zdroji (studie, oficiální pravidla, dokumentace, zdrojový kód); agregátory, blogy a souhrny jsou jen vodítko, jak primární zdroj najít. **Studii čti celou:** metody, přílohy, robustnost, omezení (přehlédnutá příloha může obrátit závěr). Zapiš vzorek, období, náklady a co leží mimo vzorek. Číst jen abstrakt nebo třetinu textu je nedostatečné; když plný text není dostupný, napiš to a závěr označ jako neověřený.
4. **Novější práce a protidůkazy.** Povinně hledej práce od 2024 po dnešek a výslovně hledej, proč to nefunguje (kritiky, replikace, negativní výsledky). Verdikt bez hledání protidůkazů není hotový.
5. **Čísla.** U každého čísla: odkaz, datum, období, jednotky a směr (např. bp na stranu, nebo tam a zpět). Aktuální pravidla a ceny ověř k dnešku na oficiálním webu poskytovatele, ne z agregátoru ani z paměti.
6. **Jistota a hloubka.** U každého verdiktu uveď jistotu (vysoká / střední / nízká) a co chybí k vyšší. „Neověřeno“ piš viditelně, ne do poznámky pod čarou.
7. **Nezávislé ověření je součást rešerše** (viz níže). Bez něj rešerše není hotová a verdikt se nepředává.
8. **Nástroje.** Plné texty a hlubší čtení: DeepAPI v Cloudroomu (`deepapi research` pro citovaný průzkum, `deepapi scrape` pro stránku, `deepapi pdf` pro plný text studie; skill `deepapi`), pokud `deepapi` funguje. Jinak vestavěné vyhledávání a čtení stránek. Hledej víc různých dotazů, ne jeden.
9. **Šablona výstupu** (níže).
10. **Čas.** Rozhodovací rešerše nemá pevný strop pod hodinu; minuty stačí jen na rychlé síto. Síto výslovně označ jako **„síto“**, ne jako rešerši, a nepředávej z něj verdikt.

## Nezávislé ověření (povinné)
Před předáním verdiktu spusť pod-vlákno „ďábelský advokát“ jen pro čtení. Spouští ho vlastník rešerše; je-li rešerše sama pod-vláknem, pod-vlákna další vlákna nezakládají, takže ji dokončí tím, že ověření vyžádá koordinátor, a verdikt předá až po něm. Postup spuštění jako u `reviewer`: `room-cli thread spawn --parent-self --project "$ROOM_PROJECT_ID" … --title "Ověření rešerše" --prompt-file <soubor>`, model podle `orchestrace.md`, Volba modelů, řádek Ověření rešerše; výsledek `room-cli thread output <id>`, pak vlákno archivuj.
- **Model:** jiný než ten, který rešerši dělal, a nejméně stejně silný; konkrétní volbu (provider, model, úsilí) drží jediné místo, `orchestrace.md`, Volba modelů, řádek Ověření rešerše.
- **Zadání:** dostane otázku, verdikt a nosná tvrzení s odkazy (ne závěr jako fakt). Pro každé nosné tvrzení si sám otevře primární zdroj, ověří čísla a datum, hledá protidůkazy a novější práce a zkontroluje předpoklady o projektu. Vrací po tvrzeních: potvrzeno / chyba / neověřeno, s důkazem.
- **Po ověření:** každou chybu oprav v rešerši, verdikt přepiš, když se změnil, a ve výstupu uveď, co ověření opravilo. Nenalezené chyby nejsou důkaz správnosti; jistotu to jen zvyšuje.
- Když žádný vhodný jiný model nejde (chybí přihlášení, limit) nebo by to byl ten samý, který rešerši dělal, rešerši předej jako **nezávisle neověřenou** s tímto označením nahoře a napiš, proč.

## Šablona výstupu
1. **Shrnutí na 1 minutu:** otázka, verdikt, co dál (3–5 vět).
2. **Verdikt a jistota:** vysoká / střední / nízká a co chybí.
3. **Nosná tvrzení se zdroji:** tvrzení, primární zdroj (odkaz, datum), čísla s obdobím a jednotkami, vzorek.
4. **Protidůkazy a novější práce:** co mluví proti, co vyšlo od 2024.
5. **Co projekt už má:** vlastní pokusy, data, rozhodnutí související s otázkou.
6. **Kandidát a data:** co a jak vyzkoušet, na jakých datech, jak poznat úspěch (jen když z rešerše plyne akce).
7. **Neověřeno:** co se nepodařilo ověřit a proč.
8. **Nezávislé ověření:** kdo (model), co opravilo, co zůstává.
