# Priorita, čas a název rutiny (uživatel 7. 12. 2026, Brixyy/asistent#507)
Platí pro každý Loop, který agent zakládá nebo upravuje (kromě budíků „Wake: …“, které pojmenovává Cloudroom). Uživatel chce, aby se v seznamu Loops vyznal a nemusel to už nikdy řešit („abych už to nemusel nikdy řešit, aby to bylo zapsaný a definovaný“).

**Priorita** (`--priority 1-4` u `create` i `update`) podle toho, co se stane, když rutina neproběhne:
- **P1 kritická:** vznikne škoda (data, peníze, výpadek), které si nikdo nevšimne. Zálohy, hlídání webů a serverů, hlídání rutin.
- **P2 provozní:** denní tok, který uživatel používá nebo na kterém stojí jiná rutina. Newsletter a jeho podklady, tlačítka z Telegramu, převod a denní rozbor rozhovorů, denní přehledy projektů, exporty pro jiné nástroje.
- **P3 kontrolní:** týdenní a měsíční kontroly, audity, revize a týdenní přehled; když jedna vypadne, nic se nerozbije.
- **P4 doplňková:** jednorázové kontroly a připomínky.
Výchozí P3 Cloudroomu se nenechává: priorita se nastaví vždy výslovně.

**Čas** podle toho, kdy uživatel výsledek potřebuje a co musí doběhnout dřív (cron v `Europe/Prague`):
- **Do 7:00 příprava dat** pro ranní výstupy (záložky z X před newsletterem).
- **7:00–9:00 denní přehledy a zprávy** (newsletter, denní přehled projektu).
- **Týdenní kontroly v noci z neděle na pondělí** (od 0:00), aby byly ráno hotové; každá má svou hodinu, nejvýš jedna kontrola s AI naráz. Kontroly jednou za 14 dní a měsíčně běží ve stejném nočním okně (po týdenních). **Týdenní přehled** běží v pondělí ráno až po nich a jejich výsledky shrne.
- **Večer** jen rozbor dne (potřebuje celý den) a **zálohy** (22:00–24:00).
- **Skripty bez AI** (hlídání, převody, exporty) běží v intervalu, jak je potřeba.
- **Jednorázová kontrola** v den, kdy je co ověřit, výchozí čas 9:00.
- Časy jen na čtvrthodiny (:00, :15, :30, :45) a dvě rutiny s AI nikdy ve stejnou chvíli.

**Název** „Téma – co dělá“ (pomlčka s mezerami), bez názvu projektu: Cloudroom rutiny filtruje podle projektu. Téma je jedno nebo dvě slova o druhu práce (Newsletter, Hlídání, Přehled, Kontrola, Audit, Revize, Záloha, Archiv, Design, Testy, Telegram, Zlepšování), za pomlčkou krátce účel („Design – jednotný styl aplikací“, „Záloha – databáze Prove“). Bez dne a času spuštění, čísel ticketů, technických zkratek a názvů souborů (ty patří do zadání). Jednorázová rutina končí „(jednorázově 9. 12.)“. Výjimka: týdenní kritik se jmenuje „Kritik projektu“ (uživatel 9. 12. 2026). Prioritu kontroluje a nesoulad opravuje pravidelná kontrola rutin v `Brixyy/asistent` (skill `kontrola-rutin`), přehled je v rejstříku `portfolio/RUTINY.md`.
