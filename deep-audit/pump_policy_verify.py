"""Compile the exact split policy that Android init will load, then test AVs."""
import ctypes as C
import os
from pathlib import Path
import re
import subprocess

import pump_policy as p

DOMAINS = ("vendor_init", "hal_graphics_composer_default", "hal_fingerprint_default",
           "platform_app", "surfaceflinger", "system_app", "system_server")
OBJECTS = (p.OLD, "sysfs", "proc")
POLICY_VERSION = "30"


def inputs(system, system_ext, product, vendor, odm):
    # Dirs are the actual packed partition etc/selinux dirs, not arbitrary
    # intermediate policy from the source vendor tree.
    for root in (vendor, odm):
        p.require(not os.path.lexists(root/"precompiled_sepolicy"),
                  "Precompiled SELinux policy present: re-audit before repacking")
    version = (vendor/"plat_sepolicy_vers.txt").read_text().strip()
    genfs = (vendor/"genfs_labels_version.txt").read_text().strip()
    p.require(version == "202504" and re.fullmatch(r"20\d{4}", genfs),
              "Unexpected mapping/genfs version")
    primary = system/"plat_sepolicy.cil"
    vcil = vendor/"vendor_sepolicy.cil"
    required = [primary, system/"mapping"/(version+".cil"),
                system_ext/"system_ext_sepolicy.cil",
                product/"product_sepolicy.cil", vendor/"plat_pub_versioned.cil",
                vcil, odm/"odm_sepolicy.cil"]
    optional = [system/"mapping"/(version+".compat.cil"),
                system_ext/"mapping"/(version+".cil"),
                system_ext/"mapping"/(version+".compat.cil"),
                product/"mapping"/(version+".cil"),
                system/("plat_sepolicy_genfs_"+genfs+".cil")]
    for f in required:
        p.require(f.is_file() and not f.is_symlink(), "Missing split CIL: "+str(f))
    p.require((odm/"odm_sepolicy.cil").read_bytes() == b"\n",
              "ODM policy is not the audited empty V3 policy")
    files = [primary, required[1]]
    files += [f for f in optional[:1] if f.is_file()]
    files += [required[2]] + [f for f in optional[1:3] if f.is_file()]
    files += [required[3]] + [f for f in optional[3:4] if f.is_file()]
    files += required[4:] + [f for f in optional[4:] if f.is_file()]
    p.require(not any(f.is_symlink() for f in files), "Unexpected split CIL symlink")
    p.check_other_policy({str(f): f.read_bytes() for f in files if f != vcil})
    return files, vcil


class Decision(C.Structure):
    _fields_ = [(x, C.c_uint32) for x in
                ("allowed", "decided", "auditallow", "auditdeny", "seqno")]


def android_host_library(secilc):
    # The Android compiler can emit newer Android-specific AVTAB/xperm
    # flavors not understood by the distribution's libsepol. Never silently
    # fall back to the system library.
    compiler = Path(secilc).absolute()
    library = compiler.parent.parent/"lib64/libsepol.so"
    p.require(compiler.is_file() and library.is_file(),
              "Missing Android host libsepol.so: build the host library from this RR checkout")
    return library


def access_vectors(policy, include_pump, library):
    """Read-only Android host libsepol AV calculation; no device mutation."""
    p.require(Path(library).is_absolute() and Path(library).is_file(),
              "An explicit absolute libsepol path is required")
    lib = C.CDLL(os.fspath(library))
    libc = C.CDLL(None)
    libc.fopen.argtypes, libc.fopen.restype = [C.c_char_p, C.c_char_p], C.c_void_p
    libc.fclose.argtypes, libc.fclose.restype = [C.c_void_p], C.c_int
    lib.sepol_set_policydb_from_file.argtypes = [C.c_void_p]
    lib.sepol_context_to_sid.argtypes = [C.c_char_p, C.c_size_t, C.POINTER(C.c_uint32)]
    lib.sepol_string_to_security_class.argtypes = [C.c_char_p, C.POINTER(C.c_uint16)]
    lib.sepol_string_to_av_perm.argtypes = [C.c_uint16, C.c_char_p, C.POINTER(C.c_uint32)]
    lib.sepol_compute_av.argtypes = [C.c_uint32, C.c_uint32, C.c_uint16,
                                    C.c_uint32, C.POINTER(Decision)]
    fp = libc.fopen(os.fsencode(policy), b"rb")
    p.require(fp, "Unable to open compiled policy")
    try:
        p.require(lib.sepol_set_policydb_from_file(fp) == 0, "libsepol could not load policy")
    finally:
        libc.fclose(fp)
    def sid(context):
        buf = context.encode()
        out = C.c_uint32()
        p.require(lib.sepol_context_to_sid(buf, len(buf)+1, C.byref(out)) == 0,
                  "Invalid policy context "+context)
        return out.value
    fileclass = C.c_uint16()
    p.require(lib.sepol_string_to_security_class(b"file", C.byref(fileclass)) == 0,
              "Missing file class")
    mask = {}
    for name in ("getattr", "open", "write"):
        out = C.c_uint32()
        p.require(lib.sepol_string_to_av_perm(fileclass, name.encode(), C.byref(out)) == 0,
                  "Missing file permission "+name)
        mask[name] = out.value
    result = {}
    types = OBJECTS + ((p.NEW,) if include_pump else ())
    targets = {t:sid("u:object_r:"+t+":s0") for t in types}
    for domain in DOMAINS:
        source = sid("u:r:"+domain+":s0")
        for t in types:
            decision = Decision()
            p.require(lib.sepol_compute_av(source,targets[t],fileclass,0xffffffff,
                                          C.byref(decision)) == 0,
                      "Could not compute "+domain+" -> "+t)
            result[domain,t] = decision.allowed
    return result, mask


def verify_access(before, after, bits):
    p.require(not before["vendor_init",p.OLD] & bits["write"],
              "Baseline already allows vendor_init to write; investigate DAC instead")
    for key, av in before.items():
        p.require(after[key] == av, "Existing access changed: "+str(key))
    for domain in DOMAINS:
        old = before[domain,p.OLD]
        new = after[domain,p.NEW]
        target = old | (sum(bits.values()) if domain == "vendor_init" else 0)
        p.require(new == target, "Unexpected pump access vector: "+domain)
    return {"old_lcd_access_unchanged": True, "fan_sysfs_access_unchanged": True,
            "generic_proc_access_unchanged": True, "stock_pump_access_preserved": True,
            "vendor_init_pump_getattr_open_write": True, "domains_checked": list(DOMAINS)}


def compile_and_verify(secilc, files, original, patched, work):
    # Same -N invocation as Android init for the split stock/vendor policy.
    # It does not enable permissive mode. Try complete neverallow checks too
    # if the already-running stock/RR combination can pass them.
    library = android_host_library(secilc)
    library_hash = p.sha(library.read_bytes())
    print("Compiling and checking policy using Android host libsepol:", library, flush=True)
    outputs = []
    for name, replacement in (("baseline", original), ("candidate", patched)):
        out = work/(name+".policy")
        use = [str(replacement if f == original else f) for f in files]
        cmd = [str(secilc), "-m", "-M", "true", "-G", "-c", POLICY_VERSION,
               "-o", str(out), "-f", "/dev/null"]
        subprocess.run(cmd+["-N"]+use, check=True)
        p.require(out.is_file() and out.stat().st_size > 0, "Missing compiled policy")
        outputs.append(out)
    before,bits = access_vectors(outputs[0], False, library)
    after,after_bits = access_vectors(outputs[1], True, library)
    p.require(p.sha(library.read_bytes()) == library_hash,
              "Android host libsepol changed during verification")
    p.require(bits == after_bits, "File permission bit layout changed")
    checks = verify_access(before,after,bits)
    strict_out = work/"strict-baseline.policy"
    opts = [str(secilc),"-m","-M","true","-G","-c",POLICY_VERSION,
            "-o",str(strict_out),"-f","/dev/null"]
    strict = subprocess.run(opts+[str(f) for f in files], capture_output=True)
    if strict.returncode == 0:
        subprocess.run(opts+[str(patched if f == original else f) for f in files],
                       check=True)
        checks["strict_neverallow_check"] = "passed"
    else:
        # Existing vendor+RR baseline may have historical neverallow conflicts.
        checks["strict_neverallow_check"] = "baseline failed; not certified"
        checks["strict_baseline_diagnostics_tail"] = strict.stderr.decode(
            "utf-8", errors="replace")[-4000:]
    checks["runtime_split_compile"] = True
    checks["av_library"] = "android-host-libsepol"
    checks["av_library_sha256"] = library_hash
    return checks
