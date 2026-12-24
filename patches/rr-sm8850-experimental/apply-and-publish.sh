#!/usr/bin/env bash
# Historical initial RR SM8850 port publication helper; not the V5 integration.
# Do not rerun for V5. Current core/HAL revisions are already pinned in the RR manifest.
# Prepare the standalone display forks without touching an Android source checkout.
# Default: apply and inspect only. --publish: fast-forward experimental branches.
set -euo pipefail
case "${1:-}" in
  "") publish=0 ;;
  --publish) publish=1 ;;
  *) echo "Usage: bash $0 [--publish]" >&2; exit 2 ;;
esac
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
owner=austineyoung2000
ref=rr-17.0-nx809j-display-exp
work="$(mktemp -d "${TMPDIR:-/tmp}/nx809j-display-exp.XXXXXX")"
echo "Working directory: $work"
echo "No ROM source, stock vendor image, or stable branch will be modified."
check_file() {
  local repo="$1" path="$2" expected="$3" actual
  actual="$(git -C "$repo" rev-parse "HEAD:$path")"
  [[ "$actual" == "$expected" ]] || { echo "Unexpected blob $path: $actual (expected $expected)" >&2; return 1; }
}
prepare() {
  local kind="$1" base="$2" remote="https://github.com/$owner/hardware_qcom-caf_sm8850_display_$1.git"
  local dst="$work/$kind" path
  git clone --single-branch --branch "$ref" "$remote" "$dst"
  if [[ "$(git -C "$dst" rev-parse HEAD)" == "$base" ]]; then
    git -C "$dst" am --keep-cr "$here/$kind/"*.patch || {
      git -C "$dst" am --abort || true
      echo "Patch failed; no push occurred. Inspect $dst." >&2
      return 1
    }
  else
    # Refuse unreviewed divergent changes. Already-applied exact two-commit series is OK.
    git -C "$dst" merge-base --is-ancestor "$base" HEAD
    [[ "$(git -C "$dst" rev-list --count "$base..HEAD")" == 2 ]]
  fi
  if [[ "$kind" == core ]]; then
    check_file "$dst" sdm/libs/dal/hw_device_drm.cpp 4129634547e73729e041892698f45c6ecc874286
  else
    check_file "$dst" Android.bp 47ef8e924f46e72c4b1e5e921b5d1049fa251b62
    check_file "$dst" composer/AidlComposerClient.cpp 82f34afb380d2e4b66f44c076a20791f009b9bdc
  fi
  git -C "$dst" diff --check "$base" HEAD
  git -C "$dst" log -2 --format='%h %an <%ae> %s'
  [[ "$(git -C "$dst" log -1 --format=%an)" == 'EvoX12 Spike' ]]
  [[ "$(git -C "$dst" log -1 HEAD~1 --format=%an)" == 'IronShing' ]]
}
prepare core 6722f487e0556a646f8609a1c528fd7605bc8144
prepare hal eefc5bc45bd1c1c7719451db359f99e611b1ea54
if (( publish )); then
  for kind in core hal; do
    git -C "$work/$kind" push origin "HEAD:refs/heads/$ref"
    actual="$(git -C "$work/$kind" ls-remote origin "refs/heads/$ref" | cut -f1)"
    [[ "$actual" == "$(git -C "$work/$kind" rev-parse HEAD)" ]]
  done
  echo "Experimental branches published and verified."
else
  echo "Local source-only preparation successful. No pushes performed."
  echo "Run with --publish when ready, using authenticated GitHub git access."
fi
echo "Prepared sources remain in $work."
