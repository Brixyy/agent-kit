# Vzhled frontendu a ladění

## Vzhled frontendu (`DESIGN.md`, Brixyy/design)
- Každý projekt s obrazovkami má v kořeni **`DESIGN.md`**: závazná pravidla vzhledu, konvence pro AI agenty vedle `README.md` a `AGENTS.md` (otevřený návrh Google Stitch, duben 2026); `AGENTS.md` projektu na něj odkazuje. **Když chybí**, nevytvářej ho v rámci jiného úkolu: založ ticket a do té doby se drž zavedeného vzhledu.
- **Vlastní aplikace jsou napojené na Brixyy/design** (sdílený design systém: tokeny, CSS a React komponenty; základ + nadstavba 2,5D nebo 3D). Jejich `DESIGN.md` je krátký rozcestník: verze Brixyy/design, zvolená nadstavba a jen vlastní odchylky. Barvy, písmo ani komponenty si nevymýšlejí; co v základu chybí, jde jako ticket do Brixyy/design. Novou verzi dostávají jako PR (Dependabot). Do převodu se nenapojená vlastní aplikace řídí svým `DESIGN.md` jako odpojená; převod jde ticketem. Uživatel 21. 11. 2026, Brixyy/asistent#332.
- **Odpojení:** zákaznická aplikace (výjimečně i vlastní) při startu převezme aktuální verzi základu jako kopii a jde vlastní větví (vlastní značka); v `DESIGN.md` uvede „odpojeno od Brixyy/design vX.Y.Z“. Od nuly se nestaví.
- **2,5D × 3D:** 3D jen tehdy, když se uživatel prostorem pohybuje (kamera, obcházení scény); jinak 2,5D (vrstvy, plátno s jemnou perspektivou).
- **Hotové knihovny, ne vlastní stavba** (uživatel 23. 11. 2026, Brixyy/asistent#366: „proč si stavíme něco, co už je vymyšlené?“): toky, grafy uzlů, myšlenkové mapy a plátna se spojnicemi stav na React Flow (`@xyflow/react`), 3D scény na three.js (v Reactu React Three Fiber). Vlastní řešení jen, když knihovna požadavek prokazatelně nesplní, s důvodem v `DESIGN.md`. Sdílené komponenty nad nimi patří do Brixyy/design.
- **Jeden zdroj pravdy:** hodnoty žijí v kódu (CSS proměnné, téma), `DESIGN.md` je neopisuje. Odpojená aplikace má v `DESIGN.md` oddíly: téma, barvy, písmo, mezery a hustota, sdílené komponenty, stavy (načítání, prázdno, chyba), překryvné prvky, animace, nápověda u pojmů, mobil; napojená je má v Brixyy/design. Chybějící oddíl nedoplňuj v rámci jiného úkolu, založ ticket.
- **Výchozí zásady vkusu** (platí, když `DESIGN.md` neříká jinak; napojené je mají hotové v Brixyy/design):
  - střídmě a vzdušně: nic zdvojeného, málo věcí najednou, detail až po kliknutí; doplňující údaje jako štítky,
  - vše z design systému, žádné výchozí prvky prohlížeče ani barevné svislé čáry u bloků; fokus pole bez modré a bez zdvojeného rámečku, položky nabídky s mezerou,
  - okno nemění velikost podle obsahu a nic neposkakuje; jen jeden posuvník,
  - menu, výběr, tooltip i dialog se zavírají klikem mimo a Esc, dialog navíc křížkem,
  - obrazovka do 1 s, načítání kostrou, ne větou „načítám“; chyba lidskou větou, nikdy technickou hláškou,
  - gradient čistý: plynulý přechod bez viditelných pruhů a bez šumového zrna (ani jemného), ne plná barva. Kde CSS gradient v tmavých odstínech dělá pruhy, kresli přechod do plátna (canvas) pod obsahem po pixelech s ditheringem (zaokrouhlení s náhodnou odchylkou ±0,5 odstínu) v rozlišení `devicePixelRatio`; u napojené aplikace komponentou z Brixyy/design (uživatel 28. 11. 2026: „když řeknu gradient, tak přesně myslím takovýhle styl. Čistý.“, Brixyy/asistent#391),
  - animace jen jemné; nápověda jen po najetí na malou ikonu „i“ vedle nejasného pojmu nebo nastavení (ne na celý text), bez kurzoru s otazníkem; samovysvětlující prvky nápovědu nemají,
  - formuláře: číselná pole bez šipek, výběr vždy s předvybranou skutečnou volbou (nikdy „Vyberte“), známý údaj se znovu neptá (souhrn s ikonou tužky); vypnuté jen zašednout, potvrzení akce krátkou notifikací dole; průvodce ukazuje jen aktuální krok, bez lišty všech kroků,
  - žádná karta v kartě: skupinu uvede nadpis nad samostatnými kartami,
  - tabulky: název vlevo, ostatní sloupce na střed; filtry za jednou ikonou nad tabulkou, hledání lupou; žádný nadpis, který jen opakuje menu,
  - plátna (mapy, diagramy) od rohu do rohu, celá obrazovka až na vyžádání; ovládání uvnitř plátna (přiblížení v rohu, celá obrazovka vpravo nahoře), boční panel ve výchozím stavu zavřený, obsah po otevření vycentrovaný,
  - nový vzhled: nejdřív maketa k výběru uživatelem, kód až potom.
- **Změna vzhledu:** nejdřív přečti `DESIGN.md`. Novou barvu, písmo nebo komponentu nevymýšlej mimo něj; u napojené aplikace patří změna základu do Brixyy/design, ne do aplikace. Pravidlo vzhledu měň jen na zadání uživatele a zapiš ho do `DESIGN.md` (u napojené jako odchylku) ve stejném PR. Ověř v prohlížeči na desktopu i mobilu a snímek přilož k PR. **Připomínka platí všude:** před hlášením změny vypiš všechna místa se stejným prvkem (v kódu i na obrazovkách) a u každého uveď, zda změnu dostalo a zda jsi ho viděl v prohlížeči (uživatel 9. 11. 2026, Brixyy/asistent#206).
- **Pravidlo vkusu, které platí všude, jde hned do základu** (audit designu 7. 12. 2026: vkus ze Statiky zůstal v projektu a v paměti, Brixyy/design ho měl opačně a jinde se chyby opakovaly): když uživatel při ladění řekne, že něco platí všude (ve všech aplikacích), nebo jde o obecný vkus, ne o obsah projektu, založ ve stejné session ticket v Brixyy/design (u odpojené aplikace místo ticketu zapiš pravidlo do jejího `DESIGN.md`) a podnět do schránky asistenta (skill `poznamka`). Do `DESIGN.md` napojené aplikace patří jen to, co platí pro ni; obecné pravidlo tam smí být jen dočasně s odkazem na ticket, trvalá kopie je dluh.
- **Rozpor s pamětí:** když `DESIGN.md` (projektu nebo Brixyy/design) odporuje výtahu vkusu z paměti uživatele (vkládá ho agent-kit), a projekt to nemá zapsané jako vědomou odchylku, nepokračuj potichu podle `DESIGN.md`: drž se výtahu (zapisuje se hned po slovech uživatele, Brixyy/design až s dalším vydáním), řekni to jednou větou a založ ticket v Brixyy/design.
- **Plugin `frontend-design`** (Anthropic, marketplace `claude-plugins-official`) na **nové** obrazovky a návrh vzhledu nového projektu: plán, maketa k výběru, kód, kontrola na snímcích. U napojené aplikace má přednost Brixyy/design (plugin skládá jeho komponenty, vzhled nevymýšlí), v existujícím projektu jeho `DESIGN.md` a „nejmenší zásah“; zavedený vzhled bez zadání nemění. Proč: bez vedení AI sklouzává k průměrnému vzhledu (Anthropic, 12. 11. 2025: https://claude.com/blog/improving-frontend-design-through-skills).

## Ladění s uživatelem podle kritérií
Uživatel 23. 11. 2026 (Brixyy/asistent#358): postup ze Střihu se osvědčil a platí pro všechno, co se ladí podle vkusu nebo úsudku uživatele (design, texty, výstupy, střih videa), nejen pro design.
- **Kritika naslepo:** novou verzi agent nejdřív sám ohodnotí, ještě než ji uvidí uživatel, a hodnocení nemění podle jeho názoru zpětně.
- **Pevná kritéria se skóre:** projekt má seznam kritérií se skóre 0–10, každou verzi měří stejně a ukazuje vývoj po verzích (tabulka nebo graf), ne „vypadá to lépe“.
- **Tvrdé filtry:** co jde zkontrolovat automaticky (rozměry, kontrast, délka, chybějící prvky), hlídá skript; verze, která neprojde, se uživateli neukazuje.
- **Rozdíly zapisuj jako pravidla:** kde se hodnocení agenta liší od uživatele, zapiš to jako pravidlo vkusu (`DESIGN.md` nebo pravidla projektu; u aplikace napojené na Brixyy/design jako odchylku, nebo ticket do Brixyy/design) a uprav kritéria, aby příští verze vyšla správně napoprvé.
- Obecný postup je tady, konkrétní kritéria a skripty v projektu (vzor: Brixyy/strih, skill `strih-klip` a `hodnoceni.json`).
- **Hotovo až po snímku proti výtce** (Brixyy/asistent#368: při ladění UI za jeden den třikrát „hotovo“, i když uživatel na obrazovce viděl opak, a šestkrát prvek navíc): hlas hotovo, až když na vlastním snímku obrazovky (stejná obrazovka a šířka jako u uživatele) ověříš, že to, co vytkl, je pryč; snímek přilož. Výchozí je přidat méně: prvek, text, čáru ani odkaz, o které uživatel nežádal, nepřidávej.

## Místní práce: začátek ve shodě s produkcí, jeden localhost, vždy aktuální stav
Uživatel 8. 12. 2026 (Brixyy/asistent#520: „Když začínáme… řeknu, jdeme pracovat lokálně, tak aby se to srovnalo. Protože chci předejít těm problémům, kdybychom měli rozejitý větve.“).
- **Na začátku lokální práce** (start dne, „jdeme pracovat lokálně“) nejdřív srovnej: `git fetch`, větev z aktuální `origin/main`; commit posledního produkčního nasazení zjisti z jeho metadat (Vercel: `githubCommitSha`; jinde podle `AGENTS.md` projektu) a ověř, že je to `origin/main`. Rozpracované změny a starší větev nepřepisuj, nahlas je. Rozdíl mezi `origin/main` a produkcí řekni jednou větou. Během práce se to neopakuje.

Uživatel 5. 12. 2026 (Brixyy/asistent#477: „Stačí jeden. Mám jednu záložku a ta stačí.“; „proč vidím pořád ten původní stav?“).
- **Jeden dev server na pevném portu** projektu; před spuštěním zkontroluj, jestli už běží, a další nepouštěj (`uklid.md`, Procesy a kontejnery).
- **Před ukázáním ověř, že běží a na aktuálním kódu** (tvůj worktree a větev, po změně konfigurace restart); po pádu nebo restartu PC ho pusť sám znovu.
- **Uživateli říkej vždy jen tu jednu adresu**, žádnou novou.
- **Po každé změně ověř snímkem** (`browser-harness`, obnovení bez mezipaměti), že se změna v prohlížeči opravdu ukazuje; starý stav z mezipaměti nebo jiného serveru není hotovo.

## Místní ladění nad produkčními daty
Uživatel 23. 11. 2026 (Brixyy/asistent#356, Elyon): když ladí místně vzhled nebo UI, chce vidět **přesný otisk produkce**: stejná data jako produkční web, ne seed ani testovací data (ta vypadají jinak).
- Místní aplikace čte produkční data přes vrstvu, která pustí **jen čtení** a každý zápis odmítne: čtecí proxy, která propustí jen `GET` a `HEAD`, nebo databázový účet jen pro čtení. Zápisy se blokují technicky, ne jen dohodou.
- Přístupový údaj načte spouštěč do procesu (např. z `.env.local` nebo ze serveru), nikdy ho nevypisuj ani nezapisuj do repa. Přístup ze sítě jen tunelem, ne veřejně otevřeným portem.
- Testy a scénáře se zápisy dál běží na testovacích datech. Zřízení čtecí vrstvy v projektu je samostatný ticket (riziko vysoké: přístup k produkci).
