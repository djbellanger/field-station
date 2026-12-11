#!/usr/bin/env bash
# One-time switch: whatever used to start the old Field Station app now starts ~/field-station/pi/run.py.
# The old file is kept as a .bak next to it. Safe to run twice.
set -e
NEW="$HOME/field-station/pi/run.py"
OLD=$(grep -rl --include='*.py' fieldstation_voice "$HOME" 2>/dev/null | grep -v "^$HOME/field-station/" | head -1 || true)
if [ -z "$OLD" ]; then
  echo "Already switched (no old app found). Nothing to do."
  exit 0
fi
cp "$OLD" "$OLD.bak"
cat > "$OLD" <<PY
#!/usr/bin/env python3
# Moved to GitHub. This stub starts the repo version. Original kept as $(basename "$OLD").bak
import os, sys
os.execv(sys.executable, [sys.executable, "$NEW"] + sys.argv[1:])
PY
chmod +x "$OLD"
git -C "$HOME/field-station" config core.fileMode false
echo "Switched: $OLD now starts $NEW"
echo "Backup: $OLD.bak"
