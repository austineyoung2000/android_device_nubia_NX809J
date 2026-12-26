#!/usr/bin/env python3
"""Experimental NX809J: migrate observed legacy source fragment owners to native modules."""
import argparse
import importlib.util
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

# All four legacy Make copy recipes were present in the failed Soong graph,
# but absent from the mounted image. Use the actual current RR source XMLs.
LEGACY = {
    "hardware/interfaces/bluetooth/audio/aidl/default": (
        "bluetooth_audio.xml", "nx809j_rr_bluetooth_audio_vintf",
        "android.hardware.bluetooth.audio", "IBluetoothAudioProviderFactory/default"),
    "vendor/qcom/opensource/power": (
        "power.xml", "nx809j_rr_power_vintf", "android.hardware.power", "IPower/default"),
    "hardware/qcom-caf/sm8850/audio/agm/ipc/aidl/server": (
        "Manifest_IAGM.xml", "nx809j_rr_agm_vintf", "vendor.qti.hardware.agm", "IAGM/default"),
    "hardware/qcom-caf/sm8850/audio/pal/ipc/aidl/server": (
        "Manifest_IPAL.xml", "nx809j_rr_pal_vintf", "vendor.qti.hardware.pal", "IPAL/default"),
}
AUDIO = "manifest_audiocorehal_default.xml"
AUDIO_PATH = "hardware/qcom-caf/sm8850/audio/primary-hal/hal/default"
AUDIO_NAMES = {"IConfig/default", "IModule/default", "IModule/r_submix", "IModule/usb"}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def source_signature(path, hal, names):
    root = ET.parse(path).getroot()
    need(root.tag == "manifest" and root.get("type") == "device",
         "Unexpected source manifest: " + str(path))
    found = set()
    for h in root.findall("hal"):
        if h.findtext("name") == hal and h.get("format") == "aidl":
            found.update(x.text for x in h.findall("fqname"))
            for interface in h.findall("interface"):
                found.update(interface.findtext("name") + "/" + i.text for i in interface.findall("instance"))
    need(names <= found, "Source instances missing: " + str(path) + ": " + str(names-found))


def patch_bp(text, filename, module):
    pattern = r'(?m)^[ \t]*vintf_fragments:[ \t]*\["' + re.escape(filename) + r'"\],[ \t]*\n'
    need(len(re.findall(pattern, text)) == 1 and module not in text,
         "Unexpected legacy fragment layout: " + filename)
    return re.sub(pattern, "", text) + (
        '\n// NX809J experimental: native packaging of existing source declaration.\n'
        'vintf_fragment {\n    name: "' + module + '",\n'
        '    src: "' + filename + '",\n    vendor: true,\n}\n')


def prepare(src, out):
    for directory, (filename, module, hal, name) in LEGACY.items():
        source = src/directory
        source_signature(source/filename, hal, {name})
        bp = source/"Android.bp"
        result = patch_bp(bp.read_text(), filename, module)
        target = out/directory/"Android.bp"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(result)
    source_signature(src/AUDIO_PATH/AUDIO, "android.hardware.audio.core", AUDIO_NAMES)
    text = (src/AUDIO_PATH/"Android.bp").read_text()
    need(re.search(r'name:\s*"' + re.escape(AUDIO) + '"', text),
         "Existing native audio core module not found")


def packages():
    return [item[1] for item in LEGACY.values()] + [AUDIO]


def graph(installs):
    spec = importlib.util.spec_from_file_location("owners", Path(__file__).with_name("audit-install-owners.py"))
    owners = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(owners)
    recipes = owners.install_recipes(installs)
    for directory, (file, module, _, _) in LEGACY.items():
        rules = recipes.get("etc/vintf/manifest/" + file, [])
        need(len(rules) == 1 and "/" + directory + "/" + module + "/" in rules[0]["rule"]
             and rules[0]["kind"] == "explicit-rule",
             "Expected one native source owner, no legacy copy: " + file)
    rules = recipes.get("etc/vintf/manifest/" + AUDIO, [])
    need(len(rules) == 1 and "/" + AUDIO_PATH + "/" + AUDIO + "/" in rules[0]["rule"],
         "Expected existing native audio core owner")


def installed(vendor):
    for _, (filename, _, hal, name) in LEGACY.items():
        source_signature(vendor/"etc/vintf/manifest"/filename, hal, {name})
    source_signature(vendor/"etc/vintf/manifest"/AUDIO, "android.hardware.audio.core", AUDIO_NAMES)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("src", type=Path)
    prep.add_argument("out", type=Path)
    g = sub.add_parser("graph")
    g.add_argument("installs", type=Path)
    sub.add_parser("packages")
    x = sub.add_parser("installed")
    x.add_argument("vendor", type=Path)
    a = p.parse_args()
    if a.command == "prepare":
        prepare(a.src, a.out)
    elif a.command == "graph":
        graph(a.installs)
    elif a.command == "installed":
        installed(a.vendor)
    else:
        print("\n".join(packages()))


if __name__ == "__main__":
    main()
