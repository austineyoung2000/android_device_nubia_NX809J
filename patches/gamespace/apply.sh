#!/usr/bin/env bash
# Apply only from the NX809J experimental device checkout, after repo sync.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOP="$(cd "$HERE/../../../../.." && pwd)"
DEVICE="$TOP/device/nubia/NX809J"
GS="$TOP/packages/apps/GameSpace"
BASE=b82e5a8df2062c6d02a4d5d27ef7731bf23e32c6
PATCH="$HERE/0001-nx809j-native-trigger-editor.patch"
case "${1:-apply}" in apply|check|reverse) ;; *) echo "Usage: $0 [apply|check|reverse]" >&2; exit 2;; esac
[[ -f "$DEVICE/RedMagicControl/src/com/nubia/rmcontrol/NativeTriggerProfilesProvider.java" ]] ||
    { echo "STOP: experimental NX809J RedMagic Control checkout required" >&2; exit 1; }
[[ "$(git -C "$GS" rev-parse HEAD)" == "$BASE" ]] ||
    { echo "STOP: GameSpace must be at reviewed RR base $BASE; no changes made." >&2; exit 1; }
if git -C "$GS" apply --reverse --check "$PATCH" >/dev/null 2>&1; then
    if [[ "${1:-apply}" == reverse ]]; then
        git -C "$GS" apply --reverse "$PATCH"
        echo "NX809J Game Space patch reversed."
    else
        echo "NX809J Game Space patch already applied and verified."
    fi
    exit 0
fi
[[ "${1:-apply}" != reverse ]] || { echo "STOP: exact patch not present." >&2; exit 1; }
[[ -z "$(git -C "$GS" status --porcelain)" ]] ||
    { echo "STOP: GameSpace has local edits; preserve or review them separately." >&2; exit 1; }
git -C "$GS" apply --check "$PATCH"
if [[ "${1:-apply}" == apply ]]; then
    git -C "$GS" apply "$PATCH"
    git -C "$GS" diff --check
    echo "NX809J native trigger editor applied; build GameSpace and RedMagicControl together."
else
    echo "NX809J Game Space patch is applicable."
fi
