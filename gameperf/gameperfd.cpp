/*
 * gameperfd — NX809J game performance boost daemon.
 *
 * The platform GameManagerService/GameSpace stack already detects foreground games
 * (Settings.System "gamespace_game_list") and flips sys.rm.game_perf=1 for
 * games the user set to "performance" mode. On stock RedMagic firmware a product-layer
 * component consumed that signal; the de-Googled build stripped it, so nothing boosts the
 * SoC. This daemon restores the last mile: when power_mode_perf==1 it holds a QTI perf
 * lock (CPU/GPU minimum-frequency floor) via libqti-perfd-client, which the QTI perf HAL
 * owns and applies (plain sysfs writes get reverted by the perf/thermal stack). Releases
 * the lock when the signal clears.
 *
 * Usage: gameperfd            -> daemon mode (watches the property)
 *        gameperfd test       -> acquire the boost for 28s and exit (opcode validation)
 */

#include <dirent.h>
#include <dlfcn.h>
#include <unistd.h>

#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

#include <android-base/logging.h>
#include <android-base/properties.h>

namespace {

// QTI perf-lock resource opcodes (validated live on NX809J against scaling_min_freq).
//   0x40800000 = policy0/scaling_min_freq (gold cluster, cores 0-5). Value in MHz; the perf HAL
//                rounds to the nearest OPP. VALIDATED: 2400 -> policy0 min 787->2496 MHz, reverts
//                cleanly on release (plain sysfs writes to this node get reverted; perf-lock sticks).
//   0x63C5C000 = msm_performance multi-core cpu_min_freq. Format: opcode, count, then (cpu,freqKHz)
//                pairs for cpus 1..8 (= cores 0..7). Mirrors the vendor's own launch boost and
//                floors the prime pair (cores 6-7) that policy-level scaling_min_freq does not expose.
// Floor chosen to remove governor ramp-lag during load spikes without pinning to max; the device
// has active fan + liquid cooling, and this engages only while a game is in the foreground.
//   0x42804000 = GPU min power level (kgsl). Value = the power-level index the GPU floor is pinned
//                to; LOWER = higher freq (the vendor's own game boost uses 5 @120fps, 12 @90fps).
//                0 = the top level → GPU held at max. This is the vendor-proven GPU-boost opcode;
//                the kgsl freq nodes are SELinux-read-blocked from shell so it can't be read back
//                live, but the perf HAL (which owns kgsl) applies it.
// ---- BUGFIX (XDA #236: "v2 only maxes GPU, CPU behaves same as v1.1/1.2") -------------------
// perf_lock_acq() takes a FLAT ARRAY OF (opcode, value) PAIRS. The old table tried to encode the
// msm_performance multi-core request as `0x63C5C000, <count>, <cpu>, <freq>, <cpu>, <freq>, ...`,
// which breaks that contract: the HAL read (0x63C5C000,16) and then parsed (1,2400000),
// (2,2400000) ... as opcode/value pairs. Opcodes 1..8 are not real resources, so everything after
// the first two pairs was garbage — which is exactly why only the GPU pair (0x42804000) took
// effect. Removed.
//
// The remaining reason the CPU still felt unboosted: 0x40800000 is cluster 0 only. On SM8850
// (8 Elite Gen 5) policy0 = cores 0-5 and policy6 = the PRIME pair (cores 6-7) — and the prime
// pair is what actually carries game frame work. Cluster index lives in the low nibble of byte 2
// of the opcode (cluster N = 0x408000N0), so cluster 1 = 0x40800010.
//
// Values are property-tunable so they can be validated/tuned on-device without a rebuild:
//   persist.sys.rm.gameperf.c0_mhz   (default 2496) - cluster 0 min freq, MHz
//   persist.sys.rm.gameperf.c1_mhz   (default 3000) - cluster 1 / prime min freq, MHz
//   persist.sys.rm.gameperf.debug_gpu_lvl (default -1) - kgsl min power level; -1 = NOT requested
// The perf HAL rounds each freq to the nearest supported OPP. Unknown opcodes are ignored by the
// HAL, so an inapplicable cluster opcode is harmless.
//
// GPU OWNERSHIP (2026-09-02, XDA Bobo9996: "performance never drops below 1200"). This lock used
// to carry 0x42804000 = min_pwrlevel 0 unconditionally, which pins the GPU at its 1200 MHz top
// level for as long as a Performance-mode game is open -- menus and loading screens included --
// and silently overrides the "GPU profile while gaming" choice in RedMagic Control: min_pwrlevel
// is a HARDER floor than the GMU min_freq_mhz tunable that profile writes, so Balanced / 902 /
// 1050 were all dead UI and every user was on "Ultimate" without asking for it (which also
// fights thermal-engine's 826 MHz skin cap instead of adding speed). The GPU floor now has one
// owner: redmagic_hw_arm.rc writing min_freq_mhz from persist.sys.rm.gamegpu.mhz. The opcode is
// kept only as an opt-in tuning knob (gpu_lvl >= 0) so it can still be tested live.
// RENAMED 2026-10-01 (XDA #247, Bobo9996 "GPU stuck at 967 MHz even in a browser"): the 08-15
// release post told people to `setprop persist.sys.rm.gameperf.gpu_lvl 0` to tune the lock; a
// value set back then persists in /data through every ROM update and kept pinning min_pwrlevel
// (2 = 967 MHz on his unit) long after the default moved to -1, overriding the Balanced profile.
// The old property is deliberately no longer read.
std::vector<int> BuildBoostArgs() {
  std::vector<int> a;
  a.push_back(0x40800000); a.push_back(2496);
  a.push_back(0x40800010); a.push_back(3000);
  return a;
}

using perf_lock_acq_t = int (*)(int handle, int duration, int list[], int numArgs);
using perf_lock_rel_t = int (*)(int handle);

perf_lock_acq_t g_acq = nullptr;
perf_lock_rel_t g_rel = nullptr;

bool LoadPerfClient() {
  void* h = dlopen("libqti-perfd-client.so", RTLD_NOW);
  if (h == nullptr) {
    // Fall back to the absolute vendor path when the caller's linker namespace does not
    // search /vendor/lib64 by soname.
    h = dlopen("/vendor/lib64/libqti-perfd-client.so", RTLD_NOW);
  }
  if (h == nullptr) {
    LOG(ERROR) << "gameperfd: dlopen libqti-perfd-client.so failed: " << dlerror();
    return false;
  }
  g_acq = reinterpret_cast<perf_lock_acq_t>(dlsym(h, "perf_lock_acq"));
  g_rel = reinterpret_cast<perf_lock_rel_t>(dlsym(h, "perf_lock_rel"));
  if (g_acq == nullptr || g_rel == nullptr) {
    LOG(ERROR) << "gameperfd: dlsym perf_lock_acq/rel failed";
    return false;
  }
  return true;
}

}  // namespace

int main(int argc, char** argv) {
  if (!LoadPerfClient()) {
    return 1;
  }

  if (argc > 1 && std::string(argv[1]) == "test") {
    std::vector<int> args = BuildBoostArgs();
    int handle = g_acq(0, 30000, args.data(), static_cast<int>(args.size()));
    LOG(ERROR) << "gameperfd: TEST acquired perf lock handle=" << handle;
    sleep(28);
    if (handle > 0) g_rel(handle);
    LOG(ERROR) << "gameperfd: TEST released";
    return 0;
  }

  // testraw <opcodeHex> <value> [<opcodeHex> <value> ...] : acquire a raw perf lock for 25s.
  if (argc > 3 && std::string(argv[1]) == "testraw") {
    int args[32];
    int n = 0;
    for (int i = 2; i + 1 < argc && n < 32; i += 2) {
      args[n++] = (int)strtol(argv[i], nullptr, 0);
      args[n++] = (int)strtol(argv[i + 1], nullptr, 0);
    }
    int handle = g_acq(0, 25000, args, n);
    LOG(ERROR) << "gameperfd: TESTRAW handle=" << handle << " nargs=" << n;
    sleep(23);
    if (handle > 0) g_rel(handle);
    return 0;
  }

  // Finite lease: an unexpected process death cannot hold a CPU floor indefinitely.
  int handle = 0;
  while (true) {
    const bool active = android::base::GetBoolProperty("sys.rm.game_perf", false);
    if (active) {
      auto args = BuildBoostArgs();
      const int renewed = g_acq(handle > 0 ? handle : 0, 8000, args.data(),
                                static_cast<int>(args.size()));
      if (renewed > 0) handle = renewed;
      else {
        if (handle > 0) g_rel(handle);
        handle = 0;
        LOG(WARNING) << "gameperfd: perf lease unavailable";
      }
    } else if (handle > 0) {
      g_rel(handle);
      handle = 0;
    }
    sleep(2);
  }
}
