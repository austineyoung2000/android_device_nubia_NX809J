#!/bin/bash
# Install separately from the eight legacy A17 fixes. No fetch, reset or push.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../../../../system/update_engine" && pwd)
patch="$here/system_update_engine/require-snapshots.patch"
cd "$repo"
[[ $(git rev-parse --show-toplevel) == "$repo" ]] || exit 1
if git apply --reverse --check "$patch" 2>/dev/null; then
    echo "NX809J snapshot guard already present"
    exit 0
fi
for op in rebase-apply rebase-merge MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
    [[ ! -e $(git rev-parse --git-path "$op") ]] || { echo "STOP: Git operation in $repo" >&2; exit 1; }
done
[[ -z $(git status --porcelain --untracked-files=no) ]] || {
    echo "STOP: tracked edits in $repo. Preserve them before installing." >&2
    exit 1
}
git apply --check --index "$patch"
git apply --index "$patch"
git commit --only -m "Gate recovery snapshot requirements on NX809J builds" -- Android.bp aosp/dynamic_partition_control_android.cc
git apply --reverse --check "$patch"
echo "NX809J snapshot guard installed"
