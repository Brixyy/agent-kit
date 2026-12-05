# Cloud, prohlížeč a služby

## Cloud thread (Cloudroom)
- Běží v linuxovém sandboxu Cloudroomu, i když je PC vypnuté. Projekt je v `/code/…` na větvi `room/<jméno-vlákna>-<id>`, další repozitáře v `/repos` (např. `/repos/Brixyy/agent-kit`, `/repos/Brixyy/asistent`). Klonuje GitHub a GitLab.com; soubory `.env` se zkopírují. Necommitnuté úpravy z počítače uživatele tam nejsou: před startem Cloud vlákna `git push` a `--base-branch`.
- Shell je bash a cesty linuxové; pravidla pro Windows a PowerShell tu neplatí. Počítač uživatele jen přes `room-cli mac run` (a jen se souhlasem). Přihlášení CLI z PC (Vercel, Supabase, `gh`) tu nemusí být: než práci slíbíš, ověř, co sandbox má (např. `gh auth status`); co potřebuje přístup z PC, patří do Local vlákna.
- **Hranice prostředí** (Brixyy/asistent#375; hodnocení Siren od Anthropicu 24. 11. 2026: popis prostředí snížil sahání mimo sandbox o 68–96 %, měření Anthropicu, ne naše, https://safeguards.anthropic.com/2026/siren/): pracuj jen s tím, co ti prostředí dává (připojené repozitáře, povolené hosty, předané přístupy). Klíč, soubor ani službu mimo prostředí nehledej a nepoužij, ani když na ně narazíš; zablokovaný přístup neobcházej jinou cestou, ale nahlas (co jsi chtěl a co tě zastavilo) v issue nebo hlášení. Platí i pro Loops bez dozoru a v Local vlákně pro pojistku a odmítnutá oprávnění.

## Prohlížeč místo chybějícího nástroje
Když nástroj nebo API něco neumí, použij prohlížeč (skill `browser-harness`: skutečný prohlížeč, kde je uživatel přihlášený) a udělej to přes webové rozhraní, bez ptaní, jestli to tak smíš (uživatel 23. 10. 2026: „nástroje na to ještě nejsou… vyřešíme přes Chrome“). Neodpovídej „to nejde“, dokud jsi nezkusil prohlížeč. Platí dál ostatní pravidla: nevratné kroky (mazání) a produkční zásahy potvrdí uživatel, hesla (kromě testovacích účtů projektu) a platební údaje nezadáváš.

**Jedna stránka = jedna záložka:** stránku nebo náhled, který jsi otevřel v prohlížeči uživatele, po opravě obnov nebo přenaviguj v téže záložce (nebo ji zavři a otevři novou); další záložku ke stejné stránce neotevírej (uživatel 5. 12. 2026, Brixyy/asistent#483: „Zavírej ty předchozí… Zavírej to příště.“).

**Přihlášení:** stránku, která vyžaduje přihlášení (hlavně přihlášení odkazem z e-mailu, ten se otevře v prohlížeči uživatele), dělej přes `browser-harness` v prohlížeči uživatele, v nové záložce stávajícího okna (rozpracovaná data zálohuj); uživatele nikam přihlašovat neposílej (testovací účty projektu smíš) (uživatel 7. 11. 2026, Brixyy/asistent#200: „Jsem přihlášený v prohlížeči. V Chromu přímo… je to tvoje práce.“). Přihlášenou část umí jen Local vlákno; Cloud vlákno má prohlížeč bez přihlášení (prohlížeč uživatele jen se souhlasem přes `room-cli mac run`).

## Tarify a limity služeb
Uživatel 26. 11. 2026 (Brixyy/asistent#386, Statika na Railway): agent navrhl dražší tarif, aniž zjistil, jaký uživatel platí, a pak podle ceníku napsal „ověřeno: Hobby dovoluje 48 GB paměti“; Railway změnu odmítl, strop pro jednu kopii služby je 8 GB. Uživatel tak dvakrát rozhodoval podle špatných čísel.
- Tarif, limity a kvóty služby (paměť, CPU, kredity, počet kopií, minuty CI) zjisti **v účtu uživatele** (konektor, CLI, stránka nastavení v prohlížeči), ne jen v obecném ceníku nebo dokumentaci.
- „Ověřeno“ piš jen u čísla, které platí pro náš případ (náš tarif, náš počet kopií, náš region), a ověř ho **dřív**, než uživatele požádáš o rozhodnutí nebo o platbu. Co jde vidět jen v ceníku, označ „podle ceníku, v účtu neověřeno“.

## Vercel
- Nasazuje se **jen produkce z `main`**; náhledová nasazení pro PR a větve jsou vypnutá (`git.deploymentEnabled` ve `vercel.json`, nebo v nastavení projektu). Uživatel 28. 10. 2026: náhledy nejsou potřeba a agenti s několika PR denně zbytečně čerpají limity.
- Produkční build běží **jen při změně frontendu** (Ignored Build Step, např. `git diff --quiet HEAD^ HEAD -- <složka frontendu>/`).
- Změny frontendu ověřují CI testy a snímky obrazovky v PR, ne náhledy Vercelu.
- Výjimka jen na výslovnou žádost uživatele u konkrétního projektu (zapsat do `AGENTS.md` projektu).
- **Limit je společný:** 100 nasazení za 24 h na celý účet, pro všechny projekty dohromady (vyčerpán 7. 11., agent-kit#25, a 19. 11. 2026, agent-kit#53). Do limitu se počítá **každý push do `main`**, i ten, který Ignored Build Step zruší (pozorováno 19. 11., ne z dokumentace). Nespouštěj ověřování na náhledech.
- **Před dávkou slučování** koordinátor spustí `python -I <klon agent-kitu>/scripts/vercel_kontrola.py --dnes` (nasazení za 24 h po projektech; od 60 varování, od 85 chyba). Při varování slučuj PR se změnou frontendu po dávkách, ne po jednom.
- **Kontrola nastavení:** `python -I <klon agent-kitu>/scripts/vercel_kontrola.py` projde místní projekty vedle klonu agent-kitu i **všechny projekty na účtu Vercelu** (`vercel.json` v Root Directory přes `gh api`, Ignored Build Step v nastavení projektu); chybějící přístup hlásí jako NEOVĚŘENO. Se složkou jako argumentem kontroluje jen ji. Pusť ji při zakládání nebo převodu projektu s Vercelem (i z jiného repozitáře) a při práci s jeho nasazením.
