# Koordinace agent-kit
Projektová část skillu `koordinator`; pravidla projektu jsou v `README.md` (část „Úpravy, testy, verze“).
- Zásobník: otevřené issues Brixyy/agent-kit, pořadí podle štítků `naléhavé` → `priorita` (`global/podrobnosti/stitky.md`), chyby pojistky první. Strop souběhu: Local 2, Cloud 3.
- Hranice: změny `hooks/pojistka.py` a dalších vlastních kontrol jen po souhlasu uživatele (potvrzení `~/.agents/potvrzeno.txt`); vždy jedno vlákno naráz, protože se dotýkají téhož souboru. Text `global/` a skillů mění zároveň nejvýš jedno PR.
- Ověření a nasazení: nasazením je sloučení do `main` (cloud a Codex berou `main` hned). Po sloučení PR měnícího plugin: `claude plugin marketplace update agent-kit` a `claude plugin update agent-kit@agent-kit`, a při změně `global/`, `skills/`, `hooks/pojistka.py` nebo `scripts/uklid.py` i `python -I scripts/install.py`. Ověřit novou verzi v cache pluginu.
- Pasti: každé PR měnící plugin zvyšuje verzi v `.claude-plugin/plugin.json`; při souběhu PR před sloučením srovnat s `main` a zvýšit znovu. Délku jádra měří `tests/test_kontext.py` ve znacích, ne v bajtech. Pojistka blokuje i koordinátora; neobcházet, chtít potvrzení.
