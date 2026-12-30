#!/system/bin/sh
# Root, read only. Toggle options in the app while this is running.
set -u
[ "$(id -u)" = 0 ] || { echo "Run with KernelSU su"; exit 1; }
device="$(getprop ro.product.device)"
case "$device" in NX809J|nx809j|canoe) ;; *) echo "Wrong device: $device"; exit 1;; esac
report="/sdcard/Download/NX809J-RMC-Parity-$(date +%Y%m%d-%H%M%S).txt"
[ ! -e "$report" ] || exit 1
{
    date
    getprop ro.rr.display.version
    getenforce
    ls -lZ /vendor/bin/gameperfd /vendor/etc/init/gameperfd.rc
    sha256sum /vendor/bin/gameperfd /vendor/etc/init/gameperfd.rc /odm/etc/init/redmagic_hw_arm.rc
    echo "==== Toggle one feature in the app, then restore it during the 60s sample ===="
    i=0
    while [ "$i" -lt 12 ]; do
        date
        for key in init.svc.vendor.gameperfd init.svc.hwcontrol sys.rm.game_front sys.rm.game_perf \
            sys.rm.hw.fan sys.rm.hw.pump sys.rm.hw.touch persist.sys.fan.level persist.sys.cooling.level \
            persist.sys.rm.fan_auto persist.sys.rm.chargecool.active persist.sys.rm.gamecool \
            persist.sys.rm.gamecool.fan persist.sys.rm.gamegpu.mhz persist.sys.rm.trigger_left \
            persist.sys.rm.trigger_right persist.sys.rm.edge_reject sys.dt2w.arm sys.fp.arm \
            persist.sys.dt2w.enabled persist.sys.fp_wake.enabled; do
            echo "$key=$(getprop "$key")"
        done
        for node in /sys/kernel/fan/fan_enable /sys/kernel/fan/fan_speed_level /sys/kernel/fan/fan_speed \
            /proc/driver/micropump/enable /proc/driver/micropump/freq /proc/driver/micropump/speed \
            /sys/class/leds/sar0/mode_operation /sys/class/leds/sar1/mode_operation \
            /proc/touchscreen/wake_gesture /proc/touchscreen/single_tap /proc/touchscreen/tp_report_rate \
            /proc/touchscreen/play_game /sys/class/kgsl/kgsl-3d0/gmu/dcvs_tunables/min_freq_mhz \
            /sys/devices/system/cpu/cpufreq/policy0/scaling_min_freq \
            /sys/devices/system/cpu/cpufreq/policy6/scaling_min_freq; do
            printf '%s: ' "$node"
            cat "$node" 2>/dev/null || echo unavailable
        done
        pidof gameperfd hwcontrol || :
        i=$((i+1))
        sleep 5
    done
    echo "==== Filtered relevant runtime diagnostics ===="
    logcat -d -b main -b system -b crash -t 10000 | grep -E 'gameperfd|hwcontrol|GameStateDispatcher|avc: denied.*(gameperfd|nx809j_|dt2w_prop|fp_wake_prop)' | tail -n 250
} >"$report" 2>&1
echo "Saved $report"
