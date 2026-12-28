"""NX809J 11.5.9 pump-only SELinux policy transform.

The installed vendor CIL is pinned by the Dec 28 live audit. No generic proc,
LCD, fan, charging, or display allow rule is changed.
"""
import hashlib
import re

STOCK_CIL_SHA = "b16d53fdadbff75b68c993702fa5c1d8b22f95cab28b89d4cb9696bf2166d5c9"
OLD = "proc_ztelcd_set"
NEW = "vendor_proc_nx809j_micropump"
PUMP = {"/driver/micropump/" + n for n in ("enable", "freq", "speed")}
ATTRS = {"fs_type", "proc_type", "mlstrustedobject"}
VENDOR_INIT = "vendor_init_202504"
OLD_DECL = f"(type {OLD})"
OLD_ROLE = f"(roletype object_r {OLD})"
GENFS = re.compile(r'^\(genfscon proc "([^"]+)" \(u object_r '+OLD+r' \(\(s0\) \(s0\)\)\)\)$')
ATTR = re.compile(r"^\(typeattributeset (\w+) \(([\w -]+)\)\)$")
ALLOW = re.compile(r"^\(allow (\w+) "+OLD+r" \((file|dir) \(([\w ]+)\)\)\)$")
STOCK_RULES = {
    ("hal_graphics_composer_default", "file", "ioctl read getattr lock map open watch watch_reads"),
    ("hal_fingerprint_default", "file", "read write open"),
    ("platform_app_202504", "file", "read write getattr open"),
    ("surfaceflinger_202504", "dir", "ioctl read getattr setattr open search"),
    ("surfaceflinger_202504", "file", "ioctl read write getattr setattr open"),
    ("system_app_202504", "file", "read write getattr setattr open"),
    ("system_server_202504", "file", "read write getattr setattr open"),
}
OLD_WORD = re.compile(r"\b"+OLD+r"\b")
NEW_WORD = re.compile(r"\b"+NEW+r"\b")
EXPLICIT = f"(allow {VENDOR_INIT} {NEW} (file (getattr open write)))"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_other_policy(contents):
    """All references must be in the one reviewed vendor CIL, not another component."""
    for name, data in contents.items():
        text = data.decode("utf-8")
        require(not OLD_WORD.search(text) and not NEW_WORD.search(text)
                and "/driver/micropump" not in text,
                "Unreviewed pump/LCD policy in "+name)


def transform(data):
    """Pure transformation; caller MUST verify the exact pinned input hash."""
    raw = data.decode("utf-8")
    require(raw.endswith("\n") and "\r" not in raw and "\x00" not in raw
            and not NEW_WORD.search(raw), "Unexpected CIL format or existing pump type")
    lines = raw.splitlines(keepends=True)
    labels, attrs, allows = set(), set(), set()
    decls = roles = 0
    output, clones = [], []
    for line in lines:
        s = line.rstrip("\n")
        # New labels may never cover a directory or another hardware path.
        if "/driver/micropump" in s:
            m = GENFS.fullmatch(s)
            require(m is not None and m[1] in PUMP and m[1] not in labels,
                    "Unexpected/duplicate pump genfs entry: "+s)
            labels.add(m[1])
            output.append(OLD_WORD.sub(NEW, line))
            continue
        if not OLD_WORD.search(s):
            output.append(line)
            continue
        if GENFS.fullmatch(s):  # all LCD labels stay byte-identical
            output.append(line)
        elif s == OLD_DECL:
            decls += 1
            output.append(line)
        elif s == OLD_ROLE:
            roles += 1
            output.append(line)
        elif (m := ATTR.fullmatch(s)) is not None:
            require(m[1] in ATTRS and m[1] not in attrs and m[2].split().count(OLD) == 1,
                    "Unexpected stock attribute: "+m[1])
            attrs.add(m[1])
            output.append(OLD_WORD.sub(OLD+" "+NEW, line, count=1))
        elif (m := ALLOW.fullmatch(s)) is not None:
            rule = m.groups()
            require(rule in STOCK_RULES and rule not in allows,
                    "Unexpected stock LCD/pump access: "+s)
            allows.add(rule)
            output.append(line)
            clones.append(OLD_WORD.sub(NEW, s))
        else:
            raise ValueError("Unreviewed old type reference: "+s)
    require(labels == PUMP and attrs == ATTRS and allows == STOCK_RULES
            and decls == roles == 1, "Missing reviewed labels/attributes/stock rules")
    added = [f"(type {NEW})", f"(roletype object_r {NEW})", *clones, EXPLICIT]
    result = ("".join(output) + "\n".join(added) + "\n").encode()
    # Reverse delta proves all original non-pump bytes are unchanged.
    reversed_lines = []
    for old, new in zip(lines, output):
        if old == new:
            reversed_lines.append(new)
        elif GENFS.fullmatch(old.rstrip("\n")) and "/driver/micropump" in old:
            reversed_lines.append(NEW_WORD.sub(OLD, new))
        else:
            reversed_lines.append(new.replace(" "+NEW, ""))
    require("".join(reversed_lines).encode() == data, "Unexpected non-pump policy delta")
    return result


def patch(stock, hybrid):
    require(stock == hybrid and sha(stock) == STOCK_CIL_SHA,
            "Stock/live hybrid vendor CIL does not match audited 11.5.9 SHA256")
    return transform(hybrid)
