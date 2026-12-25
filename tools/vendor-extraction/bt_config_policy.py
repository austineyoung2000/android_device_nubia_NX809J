"""NX809J source-owned Bluetooth AIDL config policy (experimental only)."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path("hardware/interfaces/bluetooth/audio/utils")
REVISION = "a0221f11248a924532444fc7de85d41998b9fe1e"
SOURCE_HASHES = {
    "Android.bp": "1ed45d9d9f10cbfacc818e094349d09b97b5041920cd8dc3d121dc86f2d1eeec",
    "hfp_codec_capabilities/hfp_codec_capabilities.xml": "529743e516cbc71b86c038f8969feda1a3d028986db2a51f1366a0bb034cf9c7",
    "le_audio_configuration_set/audio_set_configurations.json": "cfb8d8f32eebc90e594aaf536e0bf45f7ee4347691bcd47efeddd8b54c7588c9",
    "le_audio_configuration_set/audio_set_scenarios.json": "25026d8656b51e36efbc27537e9eca7c2cc9f4b92be6549553001687227b121b",
    "le_audio_configuration_set/audio_set_configurations.fbs": "c55a181a5361e09ce6d89517e0330ef76331f15a888a464849c34d8d1b7dade6",
    "le_audio_configuration_set/audio_set_scenarios.fbs": "8d694b11858bed638de6b2c8eac8205e8d079321ec34fded903d897abce5cf57",
}
PROVIDERS = {
    "etc/aidl/hfp/hfp_codec_capabilities.xml": {
        "module": "hfp_codec_capabilities_xml",
        "src": "hfp_codec_capabilities/hfp_codec_capabilities.xml",
        "policy": "stock-identical-source",
    },
}
for kind, gen in (("configurations", "Configs"), ("scenarios", "Scenarios")):
    PROVIDERS[f"etc/aidl/le_audio/aidl_default_audio_set_{kind}.json"] = {
        "module": f"aidl_default_audio_set_{kind}_json",
        "src": f"le_audio_configuration_set/audio_set_{kind}.json",
        "policy": "stock-json-source-input-overlay",
    }
    PROVIDERS[f"etc/aidl/le_audio/aidl_audio_set_{kind}.bfbs"] = {
        "module": f"aidl_audio_set_{kind}_bfbs",
        "src": f":AIDLLeAudioSet{gen}Schema_bfbs",
        "schema": f"le_audio_configuration_set/audio_set_{kind}.fbs",
        "policy": "rr-generated-schema-validate-stock-json",
    }

def sha(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing/nonregular input: " + str(path))
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def receipts(stock_hashes):
    return {name: dict(info, stock_sha256=stock_hashes[name])
            for name, info in sorted(PROVIDERS.items())}

def verify_source(root, recorded, stock_hashes, candidate):
    if recorded != receipts(stock_hashes):
        raise ValueError("Bluetooth receipt differs from reviewed provider policy")
    base = root / BASE
    rev = subprocess.check_output(["git", "-C", str(root / "hardware/interfaces"),
                                   "rev-parse", "HEAD"], text=True).strip()
    if rev != REVISION:
        raise ValueError("Unexpected hardware/interfaces revision: " + rev)
    subprocess.run(["git", "-C", str(root / "hardware/interfaces"), "diff", "--exit-code",
                    "HEAD", "--", "bluetooth/audio/utils"], check=True)
    for rel, expected in SOURCE_HASHES.items():
        if sha(base / rel) != expected:
            raise ValueError("RR Bluetooth source changed: " + rel)
    bp = (base / "Android.bp").read_text()
    blocks = re.findall(r"(?m)^prebuilt_etc\s*\{\n[\s\S]*?^\}", bp)
    for rel, info in recorded.items():
        matches = [block for block in blocks if 'name: "' + info["module"] + '",' in block]
        if len(matches) != 1:
            raise ValueError("Bluetooth source owner missing/duplicated: " + rel)
        expected_fields = ['src: "' + info["src"] + '",', 'vendor: true,',
                           'filename: "' + Path(rel).name + '",',
                           'sub_dir: "' + str(Path(rel).parent.relative_to("etc")) + '",']
        if not all(field in matches[0] for field in expected_fields):
            raise ValueError("Bluetooth source owner changed: " + rel)
        if sha(candidate / "stock-runtime" / rel) != info["stock_sha256"]:
            raise ValueError("Stock Bluetooth config changed: " + rel)
        if info["policy"] == "stock-identical-source" and sha(base / info["src"]) != info["stock_sha256"]:
            raise ValueError("HFP source differs from stock")
    # Both JSON source inputs will be bound read-only inside the isolated build.
    print("Verified pinned RR Bluetooth source providers, stock HFP parity, and both stock LE Audio JSON inputs.")

# The exact 11.5.6 stock default JSON fails strict compilation with its
# original configuration BFBS under RR flatc 25.1.24. This is a reviewed
# baseline diagnostic, never an exception for the candidate/source schemas.
KNOWN_STOCK_CONFIG_BFBS = "3fb8ca6deb8180709d7ba04bc667e6d745a6f12d9b05753066c19b04e7a18a25"
KNOWN_STOCK_CONFIG_JSON = "c0c7d68490199d1c5d79d13136b4347b7343e230ec586f9bfc007d080a25e306"
KNOWN_STOCK_ERROR = "required field is missing: codec_specific_metadata in AudioSetConfigurations"


def known_stock_baseline_issue(kind, label, schema_hash, json_hash, version, proc):
    return (kind == "configurations" and label == "original-stock-binary-schema"
            and schema_hash == KNOWN_STOCK_CONFIG_BFBS and json_hash == KNOWN_STOCK_CONFIG_JSON
            and version == "flatc version 25.1.24" and proc.returncode == 1
            and not proc.stdout.strip()
            and len([line for line in proc.stderr.splitlines()
                     if "error:" in line and line.strip() != "error:"]) == 1
            and any(line.strip().endswith("error: " + KNOWN_STOCK_ERROR)
                    for line in proc.stderr.splitlines()))


def verify_installed(root, product, work, recorded):
    """Verify installed source providers, stock data and usable binary schemas."""
    stage = product / "vendor"
    out = product.parents[2]
    stock = work / "source-root/vendor/nubia/NX809J/stock-runtime"
    generate_dir = Path(tempfile.mkdtemp(prefix="bluetooth-schema-validation-", dir=work))
    host_flatc = out / "host/linux-x86/bin/flatc"
    report = {"status": "static-bluetooth-schema-audit-not-runtime-validation",
              "files": {}, "failures": [], "stock_baseline_diagnostics": [],
              "compiled_output_directory": str(generate_dir)}
    if not os.access(host_flatc, os.X_OK):
        report["failures"].append("missing-built-flatc")
        return report
    report["flatc_version"] = subprocess.check_output([str(host_flatc), "--version"], text=True).strip()
    if set(recorded) != set(PROVIDERS):
        report["failures"].append("unexpected-provider-inventory")
        return report
    for rel, info in recorded.items():
        installed = stage / rel
        result = dict(info, installed_sha256=None, stock_match=False)
        report["files"][rel] = result
        try:
            result["installed_sha256"] = sha(installed)
            result["stock_match"] = result["installed_sha256"] == info["stock_sha256"]
            if sha(stock / rel) != info["stock_sha256"]:
                raise ValueError("stock receipt mismatch")
            if info["policy"] != "rr-generated-schema-validate-stock-json":
                if not result["stock_match"]:
                    raise ValueError("stock configuration byte parity failed")
                continue
            # The binary schema must be exactly the source module's installed
            # intermediary, not an old stock binary selected by accident.
            intermediate = out / "soong/.intermediates" / BASE / info["module"] / "android_vendor_arm64_armv9-a" / Path(rel).name
            result["source_intermediate_sha256"] = sha(intermediate)
            if result["source_intermediate_sha256"] != result["installed_sha256"]:
                raise ValueError("generated schema install differs from source module")
            kind = "configurations" if "configurations" in rel else "scenarios"
            json_rel = f"etc/aidl/le_audio/aidl_default_audio_set_{kind}.json"
            stock_json = stock / json_rel
            json_hash = sha(stock_json)
            if json_hash != recorded[json_rel]["stock_sha256"] or sha(stage / json_rel) != json_hash:
                raise ValueError("Stock and installed JSON receipts differ")
            if sha(root / BASE / info["schema"]) != SOURCE_HASHES[info["schema"]]:
                raise ValueError("Pinned source schema changed")
            for label, schema in (
                ("source-schema", root / BASE / info["schema"]),
                ("installed-binary-schema", installed),
                ("original-stock-binary-schema", stock / rel),
            ):
                dest = generate_dir / kind / label
                dest.mkdir(parents=True, exist_ok=True)
                # Flatc deserializes a .bfbs schema exactly as the RR provider
                # does. Require a successful strict JSON conversion using both
                # the source FBS and the installed binary schema.
                command = [str(host_flatc), "-b", "--strict-json", "-o", str(dest),
                           str(schema), str(stock_json)]
                proc = subprocess.run(command, capture_output=True, text=True)
                result[label] = {"returncode": proc.returncode,
                                 "stdout": proc.stdout, "stderr": proc.stderr}
                if proc.returncode:
                    if known_stock_baseline_issue(kind, label, info["stock_sha256"],
                                                   json_hash, report["flatc_version"], proc):
                        result[label]["classification"] = "reviewed-stock-baseline-incompatibility"
                        report["stock_baseline_diagnostics"].append({
                            "path": rel, "schema_sha256": info["stock_sha256"],
                            "json_sha256": json_hash, "error": KNOWN_STOCK_ERROR,
                            "scope": "original stock BFBS and stock default JSON under RR flatc only",
                        })
                        continue
                    raise ValueError("stock JSON failed " + label)
                binary = dest / (stock_json.stem + ".bin")
                if not binary.is_file() or not binary.stat().st_size:
                    raise ValueError("no compiled JSON from " + label)
                result[label]["compiled_sha256"] = sha(binary)
            if (result["source-schema"]["compiled_sha256"] !=
                    result["installed-binary-schema"]["compiled_sha256"]):
                raise ValueError("RR source and installed schema compiled different bytes")
            result["rr_compiled_byte_parity"] = True
            result["validated"] = True
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            result["error"] = str(exc)
            report["failures"].append(rel)
    return report

