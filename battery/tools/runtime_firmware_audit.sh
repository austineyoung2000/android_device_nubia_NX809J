#!/system/bin/sh
# Read-only identity of the active slot firmware. Run unplugged as root.
set -u
[ "$(id -u)" = 0 ] || { echo "Root required for read-only partition hashes"; exit 1; }
[ "$(getprop ro.product.device)" = NX809J ] || { echo "Not NX809J"; exit 1; }
slot="$(getprop ro.boot.slot_suffix)"
case "$slot" in _a|_b) ;; *) echo "Unexpected slot: $slot"; exit 1 ;; esac
date
for p in ro.lineage.version ro.vendor.build.fingerprint ro.boot.slot_suffix ro.boot.baseband gsm.version.baseband ro.boot.verifiedbootstate; do
    printf '%s=%s\n' "$p" "$(getprop "$p")"
done
echo "===== ACTIVE FIRMWARE PARTITION HASHES ====="
for part in dsp modem boot vendor_boot dtbo; do
    node="/dev/block/by-name/${part}${slot}"
    if [ -b "$node" ]; then
        printf '%s size=' "$part"
        blockdev --getsize64 "$node" 2>/dev/null || echo unavailable
        sha256sum "$node"
    else
        echo "$node unavailable"
    fi
done
echo "No partitions or charging settings changed."
