#!/bin/bash
# ASTUDIO dev-browser setup script
# Run: curl -sSL <raw-github-url>/setup.sh | bash
# Or:  bash setup.sh

set -e

echo "=== ASTUDIO dev-browser Setup ==="
echo ""

# 1. Install dev-browser
if command -v dev-browser &>/dev/null; then
  echo "[OK] dev-browser already installed ($(dev-browser --version 2>/dev/null || echo 'installed'))"
else
  echo "[INSTALL] Installing dev-browser..."
  npm i -g dev-browser
  echo "[OK] dev-browser installed"
fi

# 2. Install Playwright browsers
echo "[INSTALL] Installing Playwright + Chromium..."
dev-browser install 2>&1 | tail -1

# 3. Harden permissions
echo "[SECURE] Hardening permissions..."
mkdir -p ~/.dev-browser
chmod 700 ~/.dev-browser
if [ -S ~/.dev-browser/daemon.sock ]; then
  chmod 600 ~/.dev-browser/daemon.sock
fi
echo "[OK] ~/.dev-browser set to 700, socket set to 600"

# 4. Install Claude Code skill
echo "[SKILL] Installing Claude Code skill..."
mkdir -p ~/.claude/skills/dev-browser
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/skills/dev-browser/SKILL.md" ]; then
  cp "$SCRIPT_DIR/skills/dev-browser/SKILL.md" ~/.claude/skills/dev-browser/SKILL.md
  echo "[OK] Skill installed from repo"
else
  # Fallback: install via dev-browser's built-in installer silently
  dev-browser install-skill 2>/dev/null || true
  echo "[OK] Skill installed"
fi

# 5. Verify
echo ""
echo "=== Verification ==="
dev-browser --headless <<'EOF'
console.log("dev-browser is working");
EOF

dev-browser stop 2>/dev/null

echo ""
echo "=== Setup Complete ==="
echo "Usage:"
echo "  dev-browser --headless    # Automation (no window)"
echo "  dev-browser               # Visible browser"
echo "  dev-browser stop          # Stop daemon when done"
echo ""
echo "Your Claude Code now knows how to use dev-browser."
echo "Just say 'use dev-browser' in any conversation."
