# Místní práce a ladění

## Začátek lokální práce, jeden localhost, vždy aktuální stav
Uživatel 8. 12. 2026 (Brixyy/asistent#520: „Když začínáme… řeknu, jdeme pracovat lokálně, tak aby se to srovnalo. Protože chci předejít těm problémům, kdybychom měli rozejitý větve.“).
- **Na začátku lokální práce** (start dne, „jdeme pracovat lokálně“) nejdřív srovnej: `git fetch`, větev z aktuální `origin/main`; commit posledního produkčního nasazení zjisti z jeho metadat (Vercel: `githubCommitSha`; jinde podle `AGENTS.md` projektu) a ověř, že je to `origin/main`. Rozpracované změny a starší větev nepřepisuj, nahlas je. Rozdíl mezi `origin/main` a produkcí řekni jednou větou. Během práce se to neopakuje.

Uživatel 5. 12. 2026 (Brixyy/asistent#477: „Stačí jeden. Mám jednu záložku a ta stačí.“; „proč vidím pořád ten původní stav?“).
- **Jeden dev server na pevném portu** projektu; před spuštěním zkontroluj, jestli už běží, a další nepouštěj (`uklid.md`, Procesy a kontejnery).
- **Server spouštěj odděleně od svého příkazu** (uživatel 5. 12. 2026, Brixyy/asistent#494: „Znovu mi přestal fungovat localhost… dneska už po několikáté to spadlo“): server spuštěný jako dítě jednorázového příkazu padá s ním (konec příkazu, Ctrl+C). Pusť ho v terminálu Cloudroomu (`room-cli terminal create …`, `uklid.md`, Procesy a kontejnery): běží odděleně od tvých příkazů, uživatel ho vidí a jde zastavit. Bez `room-cli` ho odpoj od příkazu (PowerShell `Start-Process`, nástroj Bash s `run_in_background`) a výstup ukládej do souboru. Po spuštění zkontroluj, že server po skončení příkazu dál odpovídá. Na konci práce ho zastav (`uklid.md`).
- **Před ukázáním ověř, že běží a na aktuálním kódu** (tvůj worktree a větev, po změně konfigurace restart; sdílené balíčky, třeba `design`, aktuální): adresa, kterou pošleš, musí vrátit stránku na `localhost` i na `127.0.0.1` (server jen na IPv6 se v prohlížeči nemusí otevřít). Pád pozná agent, ne uživatel: po pádu nebo restartu PC ho pusť sám znovu.
- **Uživateli říkej vždy jen tu jednu adresu**, žádnou novou.
- **Po každé změně ověř snímkem** (`browser-harness`, obnovení bez mezipaměti), že se změna v prohlížeči opravdu ukazuje; starý stav z mezipaměti nebo jiného serveru není hotovo.

## Místní ladění nad produkčními daty
Uživatel 23. 11. 2026 (Brixyy/asistent#356, Elyon): když ladí místně vzhled nebo UI, chce vidět **přesný otisk produkce**: stejná data jako produkční web, ne seed ani testovací data (ta vypadají jinak).
- Místní aplikace čte produkční data přes vrstvu, která pustí **jen čtení** a každý zápis odmítne: čtecí proxy, která propustí jen `GET` a `HEAD`, nebo databázový účet jen pro čtení. Zápisy se blokují technicky, ne jen dohodou.
- Přístupový údaj načte spouštěč do procesu (např. z `.env.local` nebo ze serveru), nikdy ho nevypisuj ani nezapisuj do repa. Přístup ze sítě jen tunelem, ne veřejně otevřeným portem.
- Testy a scénáře se zápisy dál běží na testovacích datech. Zřízení čtecí vrstvy v projektu je samostatný ticket (riziko vysoké: přístup k produkci).
