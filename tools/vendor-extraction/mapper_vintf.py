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


MAPPER = "etc/vintf/manifest/mapper.qti.xml"
MAPPER_BLOB = "proprietary/vendor/lib64/hw/mapper.qti.so"
MAPPER_SOURCE_FRAGMENT = '    vintf_fragments: ["mapper.qti.xml"],'
MAPPER_STOCK_FRAGMENT = '    vintf_fragments: ["stock-runtime/' + MAPPER + '"],'


def _mapper_block(text, kind):
    pattern = r"(?m)^" + re.escape(kind) + r"\s*\{\n[\s\S]*?^\}"
    matches = [m for m in re.finditer(pattern, text)
               if re.search(r'(?m)^    name: "mapper\.qti",[ \t]*$', m.group())]
    if len(matches) != 1:
        raise ValueError("Expected exactly one " + kind + " mapper.qti")
    return matches[0]


def _check_prebuilt(block):
    required = ('"' + MAPPER_BLOB + '"', '    prefer: true,',
                '    soc_specific: true,', '    relative_install_path: "hw",')
    if not all(s in block for s in required):
        raise ValueError("Unexpected preferred stock mapper provider")


def attach_stock_fragment(text):
    match = _mapper_block(text, "cc_prebuilt_library_shared")
    block = match.group()
    _check_prebuilt(block)
    if re.search(r"(?m)^    vintf_fragments\s*:", block):
        raise ValueError("Mapper prebuilt already has a fragment: review ownership")
    replacement = block[:-1] + MAPPER_STOCK_FRAGMENT + "\n}"
    return text[:match.start()] + replacement + text[match.end():]


def verify_prebuilt_fragment(text):
    block = _mapper_block(text, "cc_prebuilt_library_shared").group()
    _check_prebuilt(block)
    if block.count(MAPPER_STOCK_FRAGMENT) != 1:
        raise ValueError("Preferred stock mapper fragment is not attached")


def remove_source_fragment(text):
    match = _mapper_block(text, "cc_library_shared")
    block = match.group()
    if '    vendor: true,' not in block or block.count(MAPPER_SOURCE_FRAGMENT) != 1:
        raise ValueError("RR native mapper source fragment changed")
    # The actual vendor mapper remains the unmodified preferred stock prebuilt.
    # Suppress only the inactive source module's competing fragment recipe
    # inside the private build namespace, never change its code/selection.
    replacement = block.replace(MAPPER_SOURCE_FRAGMENT + "\n", "", 1)
    if re.search(r"(?m)^    vintf_fragments\s*:", replacement):
        raise ValueError("Additional mapper source fragment: review")
    return text[:match.start()] + replacement + text[match.end():]
