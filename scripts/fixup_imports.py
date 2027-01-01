# -*- coding: utf-8 -*-
"""fixup_imports.py - rebuild the PSP import tables of a linked ELF.

psp-fixup-imports (this pspsdk build) assumes that every library's import
stubs are contiguous in .sceStub.text.  With -lpspuser the linker pulls the
stub objects of libpspuser.a in two batches (first the ones our own objects
reference, then the ones libcglue references), so e.g. IoFileMgrForUser ends
up in two runs.  The tool then prints "could not fixup imports, stubs out of
order" and still writes len/stubptr/nidptr as if the stubs were contiguous -
the resulting EBOOT resolves the wrong NIDs (fseek, malloc, ... all break).

This script does the job properly:
  1. read the raw {module-marker, nid} stub slots the linker emitted,
  2. group the slots by library and lay them out contiguously,
  3. retarget every j/jal (and any pointer word) that referenced a moved slot,
  4. turn the slots into the canonical "jr ra; nop" stubs,
  5. rewrite .rodata.sceNid and .lib.stub to describe the new layout.

Usage: python fixup_imports.py <linked.elf>     (in place)
Build the ELF with NO_FIXUP_IMPORTS=1 so the official tool does not touch it.
"""
import struct
import sys

STUB_SECTION = '.sceStub.text'
NID_SECTION = '.rodata.sceNid'
LIBSTUB_SECTION = '.lib.stub'
JR_RA_NOP = (0x03E00008, 0x00000000)


class Elf(object):
    def __init__(self, path):
        self.path = path
        self.data = bytearray(open(path, 'rb').read())
        if self.data[:4] != b'\x7fELF':
            raise SystemExit('%s: not an ELF file' % path)
        self.e_shoff = struct.unpack_from('<I', self.data, 0x20)[0]
        es, en, si = struct.unpack_from('<HHH', self.data, 0x2e)
        self.sections = []
        for i in range(en):
            w = struct.unpack_from('<6I', self.data, self.e_shoff + i * es)
            self.sections.append({'nameoff': w[0], 'type': w[1], 'flags': w[2],
                                  'addr': w[3], 'off': w[4], 'size': w[5]})
        strsec = self.sections[si]
        strs = bytes(self.data[strsec['off']:strsec['off'] + strsec['size']])
        self.by_name = {}
        for s in self.sections:
            s['name'] = strs[s['nameoff']:].split(b'\0')[0].decode('latin1')
            self.by_name[s['name']] = s

    def sec(self, name):
        if name not in self.by_name:
            raise SystemExit('%s: missing section %s' % (self.path, name))
        return self.by_name[name]

    def u32(self, off):
        return struct.unpack_from('<I', self.data, off)[0]

    def w32(self, off, val):
        struct.pack_into('<I', self.data, off, val & 0xFFFFFFFF)

    def cstr(self, off):
        return bytes(self.data[off:]).split(b'\0')[0].decode('latin1')

    def va2off(self, va):
        for s in self.sections:
            if s['addr'] and s['size'] and s['addr'] <= va < s['addr'] + s['size']:
                return s['off'] + va - s['addr']
        return None

    def cstr_va(self, va):
        off = self.va2off(va)
        if off is None:
            raise SystemExit('%s: bad string address %08x' % (self.path, va))
        return self.cstr(off)

    def save(self):
        open(self.path, 'wb').write(bytes(self.data))


def stub_module_map(elf):
    """__stub_module_<lib> symbol address -> library name."""
    sym = elf.sec('.symtab')
    strtab = elf.sec('.strtab')
    out = {}
    for i in range(sym['size'] // 16):
        nm, val, _sz, _info, _oth, _shn = struct.unpack_from('<IIIBBH', elf.data, sym['off'] + i * 16)
        name = elf.cstr(strtab['off'] + nm)
        if name.startswith('__stub_module_') and not name.startswith('__stub_modulestr_'):
            out.setdefault(val, name[len('__stub_module_'):])
    return out


def fixup(path):
    elf = Elf(path)
    stub = elf.sec(STUB_SECTION)
    nids = elf.sec(NID_SECTION)
    libstub = elf.sec(LIBSTUB_SECTION)

    nslots = stub['size'] // 8
    slots = []
    for i in range(nslots):
        marker, nid = struct.unpack_from('<II', elf.data, stub['off'] + i * 8)
        slots.append((marker, nid))

    marker_to_lib = stub_module_map(elf)
    missing = sorted(set(m for m, _ in slots if m not in marker_to_lib))
    if missing:
        raise SystemExit('unresolved stub module markers: %s' % ', '.join('%08x' % m for m in missing))

    # ---- new layout: group by library, keep the original order inside a group
    order = []
    groups = {}
    for old_i, (marker, nid) in enumerate(slots):
        lib = marker_to_lib[marker]
        if lib not in groups:
            groups[lib] = []
            order.append(lib)
        groups[lib].append((old_i, marker, nid))

    layout = []
    addr_map = {}
    new_index = 0
    for lib in order:
        layout.append((lib, new_index, len(groups[lib])))
        for old_i, _marker, _nid in groups[lib]:
            addr_map[stub['addr'] + 8 * old_i] = stub['addr'] + 8 * new_index
            new_index += 1
    assert new_index == nslots
    moved = sum(1 for a, b in addr_map.items() if a != b)

    # ---- patch code references (j / jal) and any relocated pointer words
    patched_code = 0
    patched_data = 0
    for s in elf.sections:
        if not (s['flags'] & 0x2) or s['type'] != 1:      # ALLOC + PROGBITS only
            continue
        if s['name'] in (STUB_SECTION, NID_SECTION, LIBSTUB_SECTION):
            continue
        if s['flags'] & 0x4:                               # executable: j / jal
            for o in range(s['off'], s['off'] + s['size'] - 3, 4):
                w = elf.u32(o)
                op = w >> 26
                if op in (2, 3):
                    addr = s['addr'] + (o - s['off'])
                    tgt = ((w & 0x03FFFFFF) << 2) | ((addr + 4) & 0xF0000000)
                    if tgt in addr_map and addr_map[tgt] != tgt:
                        elf.w32(o, (w & 0xFC000000) | ((addr_map[tgt] >> 2) & 0x03FFFFFF))
                        patched_code += 1
        else:                                              # data: function pointers
            for o in range(s['off'], s['off'] + s['size'] - 3, 4):
                w = elf.u32(o)
                if w in addr_map and addr_map[w] != w:
                    elf.w32(o, addr_map[w])
                    patched_data += 1

    # ---- stub code
    for i in range(nslots):
        o = stub['off'] + 8 * i
        elf.w32(o, JR_RA_NOP[0])
        elf.w32(o + 4, JR_RA_NOP[1])

    # ---- NID table (same order as the new stub layout)
    flat = []
    for lib in order:
        flat.extend(nid for _i, _m, nid in groups[lib])
    assert len(flat) * 4 == nids['size'], 'sceNid section size mismatch'
    for i, nid in enumerate(flat):
        elf.w32(nids['off'] + 4 * i, nid)

    # ---- .lib.stub entries
    entries = []
    for i in range(libstub['size'] // 20):
        o = libstub['off'] + i * 20
        nameptr, verflags, flags, nidptr, stubptr = struct.unpack_from('<5I', elf.data, o)
        entries.append({'off': o, 'name': elf.cstr_va(nameptr), 'verflags': verflags,
                        'flags': flags, 'nameptr': nameptr})
    by_lib = {}
    for e in entries:
        by_lib[e['name']] = e
    unknown = [lib for lib in order if lib not in by_lib]
    if unknown:
        raise SystemExit('libraries with stubs but no .lib.stub entry: %s' % ', '.join(unknown))
    unused = [e['name'] for e in entries if e['name'] not in groups]
    if unused:
        raise SystemExit('.lib.stub entries without stubs: %s' % ', '.join(unused))

    nid_base = nids['addr']
    out_entries = []
    for lib, first, count in layout:
        e = by_lib[lib]
        e['flags'] = ((count << 16) | (e['flags'] & 0xFFFF)) & 0xFFFFFFFF
        e['nidptr'] = nid_base + 4 * first
        e['stubptr'] = stub['addr'] + 8 * first
        out_entries.append(e)
    for i, e in enumerate(out_entries):
        struct.pack_into('<5I', elf.data, libstub['off'] + i * 20,
                         e['nameptr'], e['verflags'], e['flags'], e['nidptr'], e['stubptr'])

    # ---- verify what we wrote
    for i, (lib, first, count) in enumerate(layout):
        o = libstub['off'] + i * 20
        nameptr, vf, fl, nidptr, stubptr = struct.unpack_from('<5I', elf.data, o)
        assert (fl >> 16) == count
        assert stubptr == stub['addr'] + 8 * first
        assert nidptr == nid_base + 4 * first

    elf.save()
    print('[fixup] %s: %d stubs / %d libs, %d slots moved, %d code refs, %d data refs patched'
          % (path, nslots, len(order), moved, patched_code, patched_data))
    for lib, first, count in layout:
        print('          %-22s len=%-3d stub=%08x nid=%08x' % (lib, count, stub['addr'] + 8 * first, nid_base + 4 * first))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    fixup(sys.argv[1])
