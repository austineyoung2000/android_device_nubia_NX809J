#!/bin/bash
# Resurrected Remix 17 (Android 17): restore NX809J fixes in shared RR repos.
# Native SM8850 display changes are already pinned by manifest/nx809j-rr17.xml.
# Run after repo sync; review errors. Already-applied patches are skipped.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
TOP="$(cd "$HERE/../../../../.." && pwd)"   # source root

apply() {  # $1 = repo path (rel to TOP)   $2 = patch subdir
  local repo="$TOP/$1" pd="$HERE/$2"
  echo "== $1 =="
  [ -d "$repo/.git" ] || { echo "  !! $1 not found"; return; }
  for p in "$pd"/*.patch; do
    [ -e "$p" ] || continue
    local subj; subj="$(sed -n 's/^Subject: \[PATCH[^]]*\] //p' "$p" | head -1)"
    if git -C "$repo" log --oneline -50 --format='%s' | grep -qxF "$subj"; then
      echo "  ok  (already applied) $(basename "$p")"
    elif git -C "$repo" am --keep-cr --3way "$p" >/dev/null 2>&1; then
      echo "  +   applied $(basename "$p")"
    else
      git -C "$repo" am --abort >/dev/null 2>&1
      echo "  !!  FAILED $(basename "$p") — apply by hand"
    fi
  done
}

# build/make signing fix: upstream in EvolutionX 12.3 (2fa923193d), no longer patched here.
apply device/qcom/sepolicy              device_qcom_sepolicy              # gppservice -> gmscore_app/system_app
# RR already maps canoe to UM_6_12_FAMILY / SM8850 and provides its genfs context.
# Do not reapply EvoX's SM8750 alias and old platform-family patches.
apply packages/apps/Glimpse             packages_apps_Glimpse             # shared-URI metadata crash
apply packages/apps/FaceUnlock          packages_apps_FaceUnlock          # camera2 capture (under-display camera)
apply packages/apps/SecureElement       packages_apps_SecureElement       # absent eSE terminal never blocks main thread
apply packages/modules/Nfc              packages_modules_Nfc              # Type-F on the eSE F route (FeliCa)
bash "$HERE/apply-ota-guard.sh" || exit 1
bash "$HERE/apply-recovery-touch.sh" || exit 1
bash "$HERE/apply-recovery-battery.sh" || exit 1
echo "done."
