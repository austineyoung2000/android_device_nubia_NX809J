#!/usr/bin/env python3
"""Strict semantic comparison of the NX809J native mapper VINTF declaration."""
import re
import xml.etree.ElementTree as ET


def native_mapper_signature(path):
    root = ET.parse(path).getroot()
    if (root.tag != "manifest" or root.get("type") != "device"
            or not re.fullmatch(r"[0-9]+\.[0-9]+", root.get("version", ""))
            or set(root.attrib) != {"version", "type"} or len(root) != 1):
        raise ValueError("Unexpected mapper manifest root: " + str(path))
    hal = root[0]
    if hal.tag != "hal" or hal.attrib != {"format": "native"}:
        raise ValueError("Unexpected mapper HAL format: " + str(path))

    def scalar(node):
        if node.attrib or len(node):
            raise ValueError("Unexpected nested mapper declaration: " + str(path))
        return (node.text or "").strip()

    names, versions, fqnames, instances = [], [], [], []
    for child in hal:
        if child.tag == "name":
            names.append(scalar(child))
        elif child.tag == "version":
            versions.append(scalar(child))
        elif child.tag == "fqname":
            fqnames.append(scalar(child))
        elif child.tag == "interface":
            if child.attrib or len(child) != 1 or child[0].tag != "instance":
                raise ValueError("Unexpected mapper interface: " + str(path))
            if (child.text or "").strip():
                raise ValueError("Unexpected mapper interface text: " + str(path))
            instances.append(scalar(child[0]))
        else:
            raise ValueError("Unexpected mapper element: " + child.tag)
    if names != ["mapper"] or versions not in ([], ["5.0"]):
        raise ValueError("Unexpected mapper name or version: " + str(path))
    # Source XML uses version + interface/instance; assembled stock XML uses
    # a native fqname, optionally with the redundant version declaration.
    if fqnames == ["@5.0/qti"] and not instances:
        pass
    elif not fqnames and versions == ["5.0"] and instances == ["qti"]:
        pass
    else:
        raise ValueError("Unexpected mapper fqname/instance: " + str(path))
    return ("device", "native", "mapper", "@5.0/qti")
