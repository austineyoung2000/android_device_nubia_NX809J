#!/system/bin/sh
# NX809J battery telemetry v4: read only. Redirect stdout to a report.
# Default: 10 samples ~5s apart; fast: 30 samples ~1s apart; recovery: one snapshot.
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
stamp() { printf '%s uptime=' "$1"; node /proc/uptime; }
echo "===== DEVICE ====="
date
getprop ro.lineage.version
getprop ro.vendor.build.fingerprint
getprop ro.boot.slot_suffix
getenforce
echo "uid=$(id -u)"
if [ "${1:-}" = recovery ]; then
    supply /sys/class/power_supply/battery present capacity voltage_now current_now status temp
    echo "===== RECOVERY BATTERY READINESS ====="
    ls -l /sys/class/power_supply/ 2>&1
    cat /proc/modules 2>/dev/null | grep -iE 'battery|charger|glink|ucsi|bcl' || true
    getprop | grep -iE 'init.svc.*health|ro.product.device|ro.board.platform' || true
    dumpsys android.hardware.health.IHealth/default 2>&1 || true
    for log in /tmp/recovery.log /cache/recovery/last_log; do
        if [ -r "$log" ]; then
            echo "--- $log ---"
            grep -iE 'NX809J recovery battery UI|fake battery|health implementation|battery capacity' "$log" | tail -50 || true
        fi
    done
    service list 2>&1 | grep -iE 'health|battery' || true
    ps -A 2>&1 | grep -iE 'health|recovery' || true
    echo "Record the displayed recovery percentage alongside this output."
    exit 0
fi
case "${1:-}" in
    '') count=10; interval=5 ;;
    fast) count=30; interval=1 ;;
    *) echo "Usage: runtime-audit.sh [fast|recovery]"; exit 2 ;;
esac
echo "===== CHARGE CONTROL (READ ONLY) ====="
service list | grep -iE 'health|battery' || true
dumpsys vendor.lineage.health.IChargingControl/default 2>&1
echo "===== CHARGER POLICY CAPABILITIES (read only) ====="
ls -l /sys/class/power_supply/ 2>&1
if [ -d /sys/class/power_supply/cas ]; then
    supply /sys/class/power_supply/cas online present status
else
    echo "CAS power supply absent or inaccessible; do not emulate it or write another control."
fi
supply /sys/class/power_supply/policy authentic online present
supply /sys/class/qcom-battery charging_enabled battery_charging_enabled oem_charger_type soh
echo "===== DONOR ODM LEGACY PROPERTY HANDLERS ====="
if [ -r /odm/etc/init/redmagic_hw_arm.rc ]; then
    grep -n -E 'chargesep|battery_charging_enabled|charging_enabled|charge_limit' /odm/etc/init/redmagic_hw_arm.rc || true
else
    echo "ODM RC unavailable"
fi
echo "===== HAL SNAPSHOT (INITIAL) ====="
dumpsys android.hardware.health.IHealth/default 2>&1
usb=/sys/class/power_supply/usb
battery=/sys/class/power_supply/battery
i=1
while [ "$i" -le "$count" ]; do
    printf '\n===== SAMPLE %s/%s =====\n' "$i" "$count"
    date '+%Y-%m-%d %H:%M:%S %z'
    stamp raw_start
    # Read each member of the electrical pair exactly once. Not an atomic sample.
    online="$(node "$usb/online")"
    uv="$(node "$usb/voltage_now")"
    ua="$(node "$usb/current_now")"
    bv="$(node "$battery/voltage_now")"
    ba="$(node "$battery/current_now")"
    stamp raw_end
    printf 'usb_online=%s usb_raw_uv=%s usb_raw_ua=%s battery_raw_uv=%s battery_raw_ua=%s\n' "$online" "$uv" "$ua" "$bv" "$ba"
    awk -v online="$online" -v uv="$uv" -v ua="$ua" -v bv="$bv" -v ba="$ba" 'BEGIN {
        if (uv ~ /^[0-9]+$/ && ua ~ /^-?[0-9]+$/)
            printf "USB raw arithmetic: %.6f W (not a calibrated measurement)\n",uv*ua/1e12;
        if (bv ~ /^[0-9]+$/ && ba ~ /^-?[0-9]+$/)
            printf "Battery-side signed raw arithmetic: %.6f W (no pack multiplier)\n",bv*ba/1e12;
        if (online != 1) reason="NOT_ONLINE";
        else if (uv !~ /^[0-9]+$/ || ua !~ /^-?[0-9]+$/) reason="READ_ERROR";
        else if (uv < 3000000 || uv > 30000000) reason="INVALID_VOLTAGE";
        else if (uv >= 16000000 && ua >= 0 && ua <= 3000) reason="HIGH_VOLTAGE_LOW_CURRENT";
        else if (ua <= 0 || ua > 10000000) reason="INVALID_CURRENT";
        else reason="CANDIDATE_ONLY";
        print "Raw pair classification: " reason;
        if (reason=="CANDIDATE_ONLY")
            printf "USB candidate: %.6f W (framework may reject against fresh battery pair)\n",uv*ua/1e12;
        else print "USB candidate: unavailable";
    }'
    supply "$usb" voltage_max current_max input_current_limit usb_type real_type power_now temp
    supply "$battery" capacity power_now charge_counter charge_full charge_full_design charge_type status temp
    full="$(node "$battery/charge_full")"; design="$(node "$battery/charge_full_design")"
    awk -v f="$full" -v d="$design" 'BEGIN {
        if (f ~ /^[0-9]+$/ && d ~ /^[0-9]+$/ && f > 0 && d > 0)
            printf "Capacity retention (not OEM SOH): %.2f%%\n",100*f/d;
        else print "Capacity retention: unavailable";
    }'
    supply /sys/class/qcom-battery charging_enabled battery_charging_enabled oem_charger_type soh
    for prop in sys.rm.battery.limit_hold sys.rm.battery.owned_hold sys.rm.chargesep.active; do
        printf '%s=%s\n' "$prop" "$(getprop "$prop")"
    done
    # Framework dump includes separate broadcast and live readings/ages on V4.
    # In fast mode avoid repeated Binder dumps on every one-second iteration.
    if [ "$interval" = 5 ] || [ "$(( (i-1) % 5 ))" = 0 ] || [ "$i" = "$count" ]; then
        stamp framework_start
        dumpsys battery 2>&1
        printf 'cmd battery get current_now: '
        cmd battery get current_now 2>&1
        stamp framework_end
    fi
    i=$((i+1))
    [ "$i" -gt "$count" ] || sleep "$interval"
done
echo "===== HAL SNAPSHOT (FINAL) ====="
dumpsys android.hardware.health.IHealth/default 2>&1
dumpsys vendor.lineage.health.IChargingControl/default 2>&1
echo "===== CAS POLICY REPORT (recent kernel messages; no writes) ====="
dmesg 2>/dev/null | grep -iE 'charger_policy_(set_prop_by_name|disable_cas|ctrl_charging_enable)' | tail -80 || true
echo "Audit complete; no settings, sysfs, or partitions changed."
