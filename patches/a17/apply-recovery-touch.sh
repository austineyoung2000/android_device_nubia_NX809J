#!/bin/bash
# Apply only the NX809J recovery touch calibration; never fetch, reset or push.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../../../../bootable/recovery" && pwd)
patch="$here/bootable_recovery/nx809j-touch-calibration.patch"
file=recovery_ui/ui.cpp

cd "$repo"
[[ $(git rev-parse --show-toplevel) == "$repo" ]] || exit 1

if git apply --reverse --check "$patch" 2>/dev/null; then
    echo "NX809J recovery touch calibration already present"
    exit 0
fi

for op in rebase-apply rebase-merge MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
    [[ ! -e $(git rev-parse --git-path "$op") ]] || {
        echo "STOP: Git operation in $repo" >&2
        exit 1
    }
done
[[ -z $(git status --porcelain --untracked-files=no -- "$file") ]] || {
    echo "STOP: preserve tracked edits to $file before installing" >&2
    exit 1
}

git apply --check --index "$patch"
git apply --index "$patch"
git commit --only -m "NX809J: correct recovery Synaptics touch range" -- "$file"
git apply --reverse --check "$patch"
echo "NX809J recovery touch calibration installed"
