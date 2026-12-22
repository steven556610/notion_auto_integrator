#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="com.notion_auto_integrate.daily"
SRC_PLIST="$PROJECT_DIR/script/${LABEL}.plist"
DST_DIR="$HOME/Library/LaunchAgents"
DST_PLIST="$DST_DIR/${LABEL}.plist"
GUI_DOMAIN="gui/$(id -u)"

usage() {
  echo "Usage: $0 {install|uninstall|status|run-now}"
  exit 1
}

ACTION="${1:-}"
case "$ACTION" in
  install)
    mkdir -p "$DST_DIR" "$PROJECT_DIR/logs"
    cp "$SRC_PLIST" "$DST_PLIST"
    launchctl bootout "$GUI_DOMAIN/$LABEL" 2>/dev/null || true
    launchctl bootstrap "$GUI_DOMAIN" "$DST_PLIST"
    echo "[*] Installed and loaded $LABEL (runs daily at 05:00)."
    launchctl print "$GUI_DOMAIN/$LABEL" | grep -E "state =|path =|Hour|Minute" || true
    ;;
  uninstall)
    launchctl bootout "$GUI_DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$DST_PLIST"
    echo "[*] Uninstalled $LABEL."
    ;;
  status)
    if launchctl print "$GUI_DOMAIN/$LABEL" >/dev/null 2>&1; then
      echo "[*] $LABEL is loaded ($GUI_DOMAIN):"
      launchctl print "$GUI_DOMAIN/$LABEL" | grep -E "path =|state =|last exit code|Hour|Minute" || true
    else
      echo "[!] $LABEL is not loaded."
    fi
    ;;
  run-now)
    launchctl kickstart -k "$GUI_DOMAIN/$LABEL"
    echo "[*] Triggered $LABEL immediately. Check logs/launchd_stdout.log and logs/launchd_stderr.log."
    ;;
  *)
    usage
    ;;
esac
