#!/system/bin/sh
# Read-only candidate regression: QAPE service should retain its PID,
# avoid an init restart cycle and emit no lseek/seccomp failure.
set -u
service=vendor.qsap.qapeservice
policy=/vendor/etc/seccomp_policy/qsap_qapeservice.policy
report="/sdcard/Download/NX809J-QAPE-Check-$(date +%Y%m%d-%H%M%S).txt"
[ "$(id -u)" = 0 ] || { echo "Run through KernelSU su"; exit 1; }
[ ! -e "$report" ] || exit 1
printf 'Collecting QAPE-only regression for 60 seconds...\n'
{
    date
    getprop ro.lineage.version
    getprop ro.vendor.build.fingerprint
    getenforce
    echo "===== QAPE POLICY ====="
    sha256sum "$policy"
    grep -nE '^[[:space:]]*lseek[[:space:]]*:' "$policy" || echo "No lseek rule"
    echo "===== QAPE PROCESS SAMPLES ====="
    i=0
    while [ "$i" -lt 12 ]; do
        date
        getprop "init.svc.$service"
        getprop "init.svc_debug_pid.$service"
        pidof qsap_qapeservice || :
        i=$((i+1))
        sleep 5
    done
    echo "===== POST-SAMPLE QAPE LOGCAT ====="
    logcat -d -b main -b system -b crash -v threadtime -t 12000 |
        grep -E 'qsap_qapeservice.*(libminijail|blocked syscall)|vendor.qsap.qapeservice|QESDK_SESSION_MANAGER.*crash' || :
    echo "===== RECENT KERNEL QAPE EVENTS ====="
    dmesg | grep -E 'qsap.qapeservice|qsap_qapeservice' | tail -n 300
    echo "===== DONE ====="
    date
} > "$report" 2>&1
printf 'Saved %s\n' "$report"
