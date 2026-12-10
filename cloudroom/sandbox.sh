#!/bin/sh
# Nastaví agent-kit v cloud sandboxu Cloudroomu (Brixyy/agent-kit#137). Spouští ho setup skript
# Cloudroomu (cloudroom/setup.sh) jednou v každém novém sandboxu:
# - Claude Code: plugin agent-kit (pravidla, výtah z paměti, pojistka a další hooky jako na PC),
# - ostatní agenti: aktuální global/AGENTS.md a global/podrobnosti/ do ~/.agents, skills do ~/.agents/skills (bez kopie pojistky),
# - výtah z paměti o uživateli do ~/.agents/pro-agenty.md.
# Selhání kroku hlásí řádkem `setup-failed: …`, Cloudroom pak setup zopakuje při dalším probuzení.
# Neověřeno (audit Brixyy/agent-kit#275, krok 19, 10. 12. 2026): že vlákno bez nainstalovaného pluginu nepoběží.
# Instrukce Cloudroomu pro cloud vlákna říkají jen: stav setupu `failed` v /var/lib/cloudroom-setup/status → agent
# přečte setup.log a řekne to uživateli. Vlákno tedy nejspíš poběží dál bez pojistky; ověřit jde jen v cloud vlákně.
KIT=$(cd "$(dirname "$0")/.." && pwd)
PY=python3
command -v "$PY" >/dev/null 2>&1 || PY=python

if command -v claude >/dev/null 2>&1; then
  claude plugin marketplace add Brixyy/agent-kit >/dev/null 2>&1
  claude plugin install agent-kit@agent-kit >/dev/null 2>&1
  claude plugin list --json 2>/dev/null | grep -q '"agent-kit@agent-kit"' || echo "setup-failed: agent-kit plugin"
fi
"$PY" -I "$KIT/scripts/install.py" --cloud >/dev/null || echo "setup-failed: agent-kit pravidla"
"$PY" -I "$KIT/hooks/uzivatel.py" --soubor "$HOME/.agents/pro-agenty.md" || echo "setup-failed: agent-kit výtah z paměti"
exit 0
