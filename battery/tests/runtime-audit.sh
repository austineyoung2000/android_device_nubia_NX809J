#!/system/bin/sh
# NX809J battery parity runtime audit; read only. Redirect stdout to a report.
# Android root shell or adb shell. "recovery" collects the smaller recovery check.
set -u
[ "$(getprop ro.product.device)" = NX809J ] || { echo "Not NX809J"; exit 1; }
node() {
    if [ -r "$1" ]; then cat "$1" 2>/dev/null || printf 'unavailable\n'; else
        printf 'unavailable\n'
    fi
}
supply() {
    dir="$1"; shift
    printf '===== %s =====\n' "$dir"
    for name in "$@"; do
        printf '%s: ' "$name"
        node "$dir/$name"
    done
}
echo "===== DEVICE ====="
date
getprop ro.lineage.version
getprop ro.boot.slot_suffix
getenforce
if [ "${1:-}" = recovery ]; then
    supply /sys/class/power_supply/battery capacity voltage_now current_now status temp
    service list 2>&1 | grep -iE 'health|battery' || true
    ps -A 2>&1 | grep -iE 'health|recovery' || true
    echo "Record the displayed recovery percentage alongside this output."
    exit 0
fi
service list | grep -iE 'health|battery' || true
dumpsys vendor.lineage.health.IChargingControl/default 2>&1
i=1
while [ "$i" -le 10 ]; do
    printf '\n===== SAMPLE %s =====\n' "$i"
    date
    dumpsys battery 2>&1
    supply /sys/class/power_supply/usb online voltage_now current_now voltage_max current_max input_current_limit usb_type temp
    supply /sys/class/power_supply/battery capacity voltage_now current_now charge_counter charge_full charge_full_design charge_type status temp
    supply /sys/class/qcom-battery charging_enabled battery_charging_enabled oem_charger_type soh
    uv="$(node /sys/class/power_supply/usb/voltage_now)"
    ua="$(node /sys/class/power_supply/usb/current_now)"
    awk -v uv="$uv" -v ua="$ua" 'BEGIN {
        if (uv ~ /^[0-9]+$/ && ua ~ /^[0-9]+$/ && uv >= 3000000 &&
                uv <= 30000000 && ua > 0 && ua <= 10000000)
            printf "Independent USB estimate: %.3f W (not calibrated)\n", uv*ua/1e12;
        else print "Independent USB estimate: unavailable";
    }'
    for prop in sys.rm.battery.limit_hold sys.rm.battery.owned_hold sys.rm.chargesep.active; do
        printf '%s=%s\n' "$prop" "$(getprop "$prop")"
    done
    i=$((i+1))
    [ "$i" -gt 10 ] || sleep 5
done
dumpsys vendor.lineage.health.IChargingControl/default 2>&1
echo "Audit complete; no settings, sysfs, or partitions changed."
