#!/bin/sh
# Nastaví agent-kit v cloud sandboxu Cloudroomu (Brixyy/agent-kit#137). Spouští ho setup skript
# Cloudroomu (cloudroom/setup.sh) jednou v každém novém sandboxu:
# - Claude Code: plugin agent-kit (pravidla, výtah z paměti, pojistka a další hooky jako na PC),
# - Codex a další: aktuální global/AGENTS.md a global/podrobnosti/ do ~/.agents a ~/.codex, skills do ~/.agents/skills
#   (bez hooku pojistky pro Codex: jeho potvrzení důvěry by v cloudu nikdo neodklikl),
# - výtah z paměti o uživateli do ~/.agents/pro-agenty.md.
# Selhání kroku hlásí řádkem `setup-failed: …`, Cloudroom pak setup zopakuje při dalším probuzení.
KIT=$(cd "$(dirname "$0")/.." && pwd)
PY=python3
command -v "$PY" >/dev/null 2>&1 || PY=python

if command -v claude >/dev/null 2>&1; then
  claude plugin marketplace add Brixyy/agent-kit >/dev/null 2>&1
  claude plugin install agent-kit@agent-kit >/dev/null 2>&1
  claude plugin list --json 2>/dev/null | grep -q '"agent-kit@agent-kit"' || echo "setup-failed: agent-kit plugin"
fi
"$PY" -I "$KIT/scripts/install.py" --bez-pojistky >/dev/null || echo "setup-failed: agent-kit pravidla"
"$PY" -I "$KIT/hooks/uzivatel.py" --soubor "$HOME/.agents/pro-agenty.md" || echo "setup-failed: agent-kit výtah z paměti"
exit 0
