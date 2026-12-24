#!/usr/bin/env python3
"""Merge just NX809J and native SM8850 entries into an existing local manifest."""
import argparse
import datetime
import os
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("local_manifest", type=Path)
args = ap.parse_args()
path = args.local_manifest
if not path.is_file() or path.is_symlink():
    raise SystemExit("STOP: expected an existing regular NX809J local manifest")
src = Path(__file__).resolve().parents[2]/"manifest/nx809j-rr17.xml"
parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
old = ET.parse(path, parser)
new = ET.parse(src)
root = old.getroot()
if root.tag != "manifest" or new.getroot().tag != "manifest":
    raise SystemExit("STOP: expected manifest XML")
paths = {x.get("path") for x in new.getroot() if x.tag in ("project","extend-project")}
names = {x.get("name") for x in new.getroot() if x.tag in ("project","remove-project","extend-project")}
# Do not touch unrelated projects or migrate old SM8750 namespace overrides blindly.
for x in root:
    p = x.get("path", "") or ""
    n = x.get("name", "") or ""
    if (p.startswith("hardware/qcom-caf/sm8750/display/") or
        (x.tag == "remove-project" and n.startswith("hardware_qcom-caf_sm8750_display_"))):
        raise SystemExit("STOP: old SM8750 display overrides remain; review this local manifest first")
for x in list(root):
    if x.tag in ("project","remove-project","extend-project") and (
        x.get("path") in paths or x.get("name") in names
    ):
        root.remove(x)
for x in new.getroot():
    root.append(x)
ET.indent(old, space="  ")
stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
backup = path.with_name(path.name+".before-v5-"+stamp+".bak")
shutil.copy2(path, backup)
fd, tmp = tempfile.mkstemp(prefix=".nx809j-manifest-", dir=path.parent)
try:
    with os.fdopen(fd, "wb") as f:
        old.write(f, encoding="utf-8", xml_declaration=True)
        f.write(b"\n")
    os.chmod(tmp, path.stat().st_mode & 0o777)
    os.replace(tmp, path)
finally:
    if os.path.exists(tmp):
        os.unlink(tmp)
print("Backup:", backup)
print("V5 NX809J local manifest updated; unrelated entries retained.")
