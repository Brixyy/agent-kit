# agent-kit v cloud sandboxu (Brixyy/agent-kit#137). Uloženo v Cloudroomu přes `room-cli cloud setup set`;
# logika je v repu (cloudroom/sandbox.sh), takže se s každým sloučeným PR aktualizuje sama.
K="$HOME/.agents/agent-kit"
if [ -d "$K/.git" ]; then git -C "$K" pull -q --ff-only || echo "setup-failed: agent-kit pull"; else mkdir -p "$HOME/.agents" && git clone -q --depth 1 https://github.com/Brixyy/agent-kit.git "$K"; fi
if [ -f "$K/cloudroom/sandbox.sh" ]; then sh "$K/cloudroom/sandbox.sh"; else echo "setup-failed: agent-kit"; fi
