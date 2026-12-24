#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=${RR_ROOT:-"$HOME/android/ressurected"}
cd "$root"
[[ -f device/nubia/NX809J/lineage_NX809J.mk ]] || { echo "Wrong RR tree"; exit 1; }
grep -q 'nx809j_ota,require_snapshots,true' device/nubia/NX809J/lineage_NX809J.mk
grep -q NX809J_REQUIRE_SNAPSHOTS system/update_engine/aosp/dynamic_partition_control_android.cc || {
    echo "Existing snapshot guard is required"; exit 1; }
repos=(bootable/recovery system/update_engine)
patches=(recovery.patch sideload.patch)
pending=()
for i in 0 1; do
    dir=${repos[i]}
    patch="$here/${patches[i]}"
    [[ $(git -C "$dir" rev-parse --show-toplevel) == "$(realpath "$dir")" ]]
    if git -C "$dir" apply -R --check "$patch" 2>/dev/null; then
        echo "Already installed in $dir"; continue
    fi
    git -C "$dir" apply --check "$patch"
    pending+=("$i")
done
if [[ ${1:-} == --check ]]; then echo 'Source checks passed. No changes.'; exit; fi
[[ $# == 0 ]] || exit 2
for i in "${pending[@]}"; do
    git -C "${repos[i]}" apply "$here/${patches[i]}"
    echo "Applied ${patches[i]}"
done
echo "Source patches ready. No commit, build or USB operation."
