#!/usr/bin/env python3
"""Strict, read-only policy probes. Output CIL is diagnostic, never installed."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

STOCK_SHA = '1289df4fdd5bfcdc9cca5c8886ac5e98014cede6ab83572b6e0f743b3a18ab47'
SOURCE_SHA = '1f91d1fb013d480024c435493f10db269e42f9616de3f5bac48f38a9330e2371'
GROUPS = {
    'bluetooth-intermediate': (
        'btaudio_intermediate_default btaudio_intermediate_default_exec btaudio_intermediate '
        'btaudio_intermediate_client btaudio_intermediate_server btaudio_intermediate_service '
        'btaudio_hal_inter_service', ''),
    'nook-modem': (
        'nook_modem_daemon nook_modem_daemon_exec init_nook_modem_daemon init_nook_modem_daemon_exec '
        'hal_nook_modem hal_nook_modem_client hal_nook_modem_server hal_nook_modem_service',
        'vendor_nook_modem_prop subsys_carrier_prop'),
    'ldd': (
        'hal_ldd_cmd_default hal_ldd_cmd_default_exec hal_ldd_cmd hal_ldd_cmd_client '
        'hal_ldd_cmd_server hal_ldd_cmd_service',
        'battery_record_data_file vendor_charger_data_file oem_blk_device sysfs_healthd'),
    'battery-record': ('battery_record_daemon battery_record_daemon_exec', 'battery_record_data_file sysfs_healthd'),
}
TOKEN = re.compile(r'[\w.-]+')
DECL = re.compile(r'^\((type|typeattribute) ([^\s)]+)\)$')
SET = re.compile(r'^\(typeattributeset (\S+) (.+)\)$')
BASE = re.compile(r'base_typeattr_\d+_202504')
RULES = ('(allow ', '(allowx ', '(dontaudit ', '(dontauditx ', '(neverallow ', '(neverallowx ', '(typetransition ')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def extract(archive, dest):
    dest.mkdir()
    with tarfile.open(archive) as t:
        t.extractall(dest, filter='data')

def inputs(platform, vendor):
    v = vendor/'vendor/etc/selinux'
    s = platform/'system/etc/selinux'
    x = platform/'system_ext/etc/selinux'
    p = platform/'product/etc/selinux'
    version = (v/'plat_sepolicy_vers.txt').read_text().strip()
    genfs = (v/'genfs_labels_version.txt').read_text().strip()
    paths = [s/'plat_sepolicy.cil', s/'mapping'/f'{version}.cil',
             s/'mapping'/f'{version}.compat.cil', x/'system_ext_sepolicy.cil',
             x/'mapping'/f'{version}.cil', x/'mapping'/f'{version}.compat.cil',
             p/'product_sepolicy.cil', p/'mapping'/f'{version}.cil',
             v/'plat_pub_versioned.cil', v/'vendor_sepolicy.cil',
             platform/'odm/etc/selinux/odm_sepolicy.cil',
             s/f'plat_sepolicy_genfs_{genfs}.cil']
    for f in paths:
        if not f.name.endswith(".compat.cil") and not f.is_file():
            raise FileNotFoundError(f)
    return [f for f in paths if f.is_file()]

def symbols(lines):
    return {m[2]:m[1] for l in lines if (m:=DECL.fullmatch(l))}

def mappings(files):
    result = {}
    for f in files:
        if f.parent.name != 'mapping':
            continue
        for l in f.read_text().splitlines():
            m = SET.fullmatch(l)
            if m:
                result.setdefault(m[1], []).append(m[2])
    return result

def project(stock, source, old_map, new_map, names):
    core = set()
    resources = set()
    for name in names:
        a,b = GROUPS[name]
        core.update(a.split())
        resources.update(b.split())
    selected = core | resources
    stock_decls = symbols(stock)
    source_decls = symbols(source)
    new = selected - source_decls.keys()
    missing = new - stock_decls.keys()
    if missing:
        raise ValueError('No donor declaration: '+str(sorted(missing)))
    # Select direct OEM-domain rules and exact stock service constraints.
    chosen = [l for l in stock if l.startswith(RULES) and (set(TOKEN.findall(l)) & core)]
    base_attrs = set(BASE.findall('\n'.join(chosen)))
    for l in stock:
        m = DECL.fullmatch(l)
        if m and m[2] in new | base_attrs:
            chosen.append(l)
        if l.startswith(('(roletype ', '(expandtypeattribute ')) and (set(TOKEN.findall(l)) & new):
            chosen.append(l)
        m = SET.fullmatch(l)
        if not m:
            continue
        attr, value = m.groups()
        if attr in new | base_attrs:
            chosen.append(l)
        elif re.fullmatch(r'\([\w. -]+\)',value):
            members = set(TOKEN.findall(value)) & new
            if members:
                chosen.append('(typeattributeset '+attr+' ('+' '.join(sorted(members))+'))')
    chosen = list(dict.fromkeys(chosen))
    # Check versioned mappings; preserve exact old concrete type set when it
    # differs, in an isolated diagnostic attribute. Never change an existing
    # platform mapping or suppress a neverallow.
    replacements = {}
    mapping_changes = {}
    extra = []
    refs = set(re.findall(r'\b\w+_202504\b','\n'.join(chosen)))
    for old in sorted(refs):
        if old in base_attrs:
            replacements[old] = 'nx809j_projection_'+old
            continue
        current = old[:-6]+'202604'
        if old not in old_map or current not in new_map:
            raise ValueError('Unresolved mapping: '+old+' -> '+current)
        if old_map[old] == new_map[current]:
            replacements[old] = current
        else:
            values = old_map[old]
            if len(values)!=1 or not re.fullmatch(r'\([\w. -]+\)', values[0]):
                raise ValueError('Non-flat historical mapping: '+old)
            if not set(TOKEN.findall(values[0])) <= source_decls.keys():
                raise ValueError('Historical mapping references missing source type: '+old)
            name = 'nx809j_projection_'+old
            replacements[old] = name
            mapping_changes[old] = {'historical':values,'current':new_map[current]}
            extra.extend(['(typeattribute '+name+')','(typeattributeset '+name+' '+values[0]+')'])
    projected = [TOKEN.sub(lambda m:replacements.get(m[0],m[0]), l) for l in chosen]
    declared = source_decls.keys() | symbols(extra+projected).keys()
    for l in projected:
        m = re.match(r'^\((?:allow|dontaudit|neverallow|allowx|neverallowx|dontauditx|typetransition) (\S+) (\S+) ', l)
        if m and set(m.groups()) - declared - {'self'}:
            raise ValueError('Unresolved direct rule symbols: '+l)
    return '\n'.join(extra+projected)+'\n', {'new_symbols':sorted(new),'rule_count':sum(l.startswith(RULES) for l in chosen),'mapping_changes':mapping_changes}

def te_statements(cil):
    """Translate only the known, strict-tested OEM subset to equivalent TE."""
    out, pred = set(), {}
    def unv(x):
        return re.sub(r'_202604\b','',x).replace('nx809j_projection_sysfs_202504','nx809j_stock_health_sysfs')
    for l in cil.splitlines():
        if (m:=re.fullmatch(r'\(type (\w+)\)',l)):
            out.add('type '+m[1]+';')
        elif (m:=re.fullmatch(r'\(typeattribute (\w+)\)',l)):
            if not m[1].startswith('nx809j_projection_base_typeattr_'):
                out.add('attribute '+unv(m[1])+';')
        elif (m:=re.fullmatch(r'\(typeattributeset (\w+) \(and \(domain\) \(not \(([^()]+)\)\)\)\)',l)):
            pred[m[1]]='{ domain '+' '.join('-'+unv(x) for x in m[2].split())+' }'
        elif (m:=re.fullmatch(r'\(typeattributeset (\w+) \(([^()]+)\)\)',l)):
            out.update('typeattribute '+unv(x)+' '+unv(m[1])+';' for x in m[2].split())
        elif l.startswith('(roletype object_r '):
            pass  # checkpolicy assigns object_r to declared types
        elif (m:=re.fullmatch(r'\((allow|neverallow|dontaudit) (\w+) (\w+) \((\w+) \(([^()]+)\)\)\)',l)):
            op,src,tgt,cl,perms=m.groups()
            out.add(f'{op} {unv(src)} {unv(tgt)}:{cl} {{ {perms} }};')
        elif (m:=re.fullmatch(r'\(typetransition (\w+) (\w+) (\w+) (\w+)\)',l)):
            src,tgt,cl,result=map(unv,m.groups())
            out.add(f'type_transition {src} {tgt}:{cl} {result};')
        elif (m:=re.fullmatch(r'\(allowx (\w+) (\w+) \(ioctl (\w+) \(\(range (0x[0-9a-f]+) (0x[0-9a-f]+)\)\)\)\)',l)):
            src,tgt,cl,start,end=m.groups()
            out.add(f'allowxperm {unv(src)} {unv(tgt)}:{cl} ioctl {{ {start}-{end} }};')
        else:
            raise ValueError('Unsupported validated TE translation: '+l)
    return {re.sub(r'nx809j_projection_base_typeattr_\d+_202504',lambda m:pred[m[0]],l) for l in out}

def verify_te(path, cil):
    expected=te_statements(cil)
    actual={l.split('#',1)[0].strip() for l in path.read_text().splitlines() if l.split('#',1)[0].strip()}
    return {'match':actual==expected,'missing':sorted(expected-actual),'unexpected':sorted(actual-expected),
            'statement_count':len(expected)}

def strict_link(secilc, files, output):
    cmd=[str(secilc),str(files[0]),'-m','-M','true','-G','-c','30','-o',str(output),'-f','/dev/null']+[str(x) for x in files[1:]]
    result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',timeout=180)
    return {'exit':result.returncode,'log':result.stdout,'sha256':sha(output) if result.returncode==0 and output.is_file() else None}

def audit(root, secilc, device_policy=None):
    working, experimental, platform = (root/x for x in ('working','experimental','platform'))
    w=working/'vendor/etc/selinux/vendor_sepolicy.cil'
    e=experimental/'vendor/etc/selinux/vendor_sepolicy.cil'
    if sha(w)!=STOCK_SHA or sha(e)!=SOURCE_SHA:
        raise ValueError('Unexpected policy input digest')
    actual=inputs(working,experimental)
    staged=inputs(platform,experimental)
    stock_files=inputs(working,working)
    stock_lines=[l for f in (w,w.with_name('plat_pub_versioned.cil')) for l in f.read_text().splitlines()]
    source_lines=[l for f in actual for l in f.read_text().splitlines()]
    old_map,new_map=mappings(stock_files),mappings(actual)
    report={'baseline':{},'probes':{},'source_statement_parity':{},'limitations':['Diagnostic projections only: not source policy, not installable, no runtime grant made.', 'Only direct selected-domain rules and required symbol declarations; indirect OEM dependencies need review.', 'No strict check is disabled. Passing a projection is not boot proof.']}
    for n,files in [('actual-live-platform',actual),('staged-platform',staged)]:
        print('Strict baseline: '+n,flush=True)
        report['baseline'][n]=strict_link(secilc,files,root/(n+'.policy'))
        report['baseline'][n]['inputs']={str(f.relative_to(root)):sha(f) for f in files}
    for names in [*((g,) for g in GROUPS), ('bluetooth-intermediate','nook-modem'), ('ldd','battery-record'), tuple(GROUPS)]:
        name='+'.join(names)
        print('Strict diagnostic projection: '+name,flush=True)
        try:
            cil,info=project(stock_lines,source_lines,old_map,new_map,names)
            source_names={'bluetooth-intermediate':'btaudio_intermediate.te','nook-modem':'nook_modem.te',
                          'ldd+battery-record':'battery_record.te'}
            if device_policy is not None and name in source_names:
                report['source_statement_parity'][name]=verify_te(device_policy/source_names[name],cil)
            path=root/(name+'.cil');path.write_text(cil)
            info['strict']=strict_link(secilc,[*actual,path],root/(name+'.policy'))
            lines=cil.splitlines()
            hits=re.findall(re.escape(str(path))+r':(\d+)', info['strict']['log'])
            info['compiler_lines']={n:lines[int(n)-1] for n in hits if 1<=int(n)<=len(lines)}
            report['probes'][name]=info
        except ValueError as exc:
            report['probes'][name]={'blocked':str(exc)}
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--secilc',type=Path,required=True)
    p.add_argument('--device-policy',type=Path,help='Check exact TE statement parity of the already strict-tested groups')
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='nx809j-oem-policy-') as tmp:
        root=Path(tmp)
        extract(a.bundle,root/'archives')
        for name in ('working','experimental','platform'):
            extract(root/'archives'/(name+'.tar'),root/name)
        print(json.dumps(audit(root,a.secilc,a.device_policy),indent=2,sort_keys=True))
if __name__=='__main__':
    main()
