---
name: predavka
description: Předávka rozpracované práce jinému vláknu nebo agentovi jako zápis do ticketu nebo PR. Použij při konci nebo přerušení práce, při přepnutí na jiný úkol nebo když uživatel chce předávku.
---

# Předávka

Zachyť jen to, co další agent potřebuje, aby pokračoval bez opakovaného ptaní, hledání a stejných chyb. Cloudroom kontext sám komprimuje, předávka je tedy pro jiné vlákno nebo pro pozdější návrat. (Upraveno podle skillu `handoff` z [davidondrej/skills](https://github.com/davidondrej/skills), licence MIT.)

## Zásady
1. **Popisuj stav, ne příkazy.** „Přihlášení hotové, odhlášení nezačaté“, ne „udělej odhlášení“. Další agent si kroky zvolí sám.
2. **Odkazuj, nekopíruj.** Ticket, PR, commit, soubor (`cesta:řádek`), ADR, specifikace — odkazem.
3. **Zachovej proč.** Rozhodnutí, zavržené cesty a nezdary, které z kódu vyčíst nejdou.
4. **Pravdivě.** U každého tvrzení „ověřeno“ (čím) nebo „neověřeno“. Další agent má tvrzení ověřit, ne jim slepě věřit.
5. **Bez tajemství.** Žádné klíče, hesla, tokeny ani osobní údaje — jen *kde* jsou (např. „Vercel env `RESEND_API_KEY`“).
6. **Jen užitečné.** Nepiš, co je v `AGENTS.md` projektu nebo v globálních pravidlech.

## Postup
1. Přečti `AGENTS.md` projektu, ať předávka neopakuje jeho obsah.
2. Pokud už předávka existuje (ticket, PR), aktualizuj ji místo nové.
3. Rozpracovanou práci předávej jako větev s PR (aspoň konceptem), ne holou větev na GitHubu: větev bez PR úklid po 30 dnech archivuje a smaže (`podrobnosti/uklid.md`, Větve na GitHubu).
4. Předávku zapiš **do ticketu** (komentář) nebo do PR; u práce napříč projekty do ticketu hlavního dotčeného projektu (když žádnému nepatří, issue v Brixyy/asistent). Žádný samostatný soubor se stavem. Novou práci nepředávej promptem ke zkopírování, ale rovnou založ vlákno: `room-cli thread spawn --parent-self --project "$ROOM_PROJECT_ID" --prompt-file <zadání s odkazem na předávku>`.

## Šablona
```
# PŘEDÁVKA: <krátký název>
<datum> · Ticket: <odkaz> · Projekt: <složka>

## Cíl
<1–3 věty>

## Stav
- HOTOVO: … (ověřeno: …)
- ROZPRACOVÁNO: … (kde: větev, PR)
- NEZAČATO: …

## Rozhodnutí a proč
- …

## Slepé uličky a pasti
- …

## Kde co je
- <soubor:řádky / PR / ticket> — co tam je

## Otevřená práce a závislosti
- …
```
