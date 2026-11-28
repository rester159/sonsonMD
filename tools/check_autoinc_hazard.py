#!/usr/bin/env python3
"""Fail if the linked ROM contains an M68000 move whose source post-increments
or pre-decrements an address register that the destination also uses.

GCC 16.1 (m68k-elf, -O3 -flto) emits e.g. `move.b (a0)+,(0,a0,d0.l)` for
byte-copy loops; the 68000 updates a0 before computing the destination, so
every byte is stored one address too high. Usage: check_autoinc_hazard.py ELF
"""
import re, subprocess, sys
dis = subprocess.run(['m68k-elf-objdump', '-d', sys.argv[1]], capture_output=True, text=True, check=True).stdout
# source (aN)+ or -(aN); destination d(aN) / d(aN,Xn) (base computed after
# the update). Symbols that are embedded data (Z80 drivers) are skipped.
pat = re.compile(r'\tmove[bwl]?\s+(?:%a([0-7])@\+|%a([0-7])@-),(%a[0-7]@\(.*)$')
DATA = ('drv_', 'z80_drv', 'MDDBG__')
# GCC puts PC-relative switch offsets in .text. objdump decodes those data
# words as instructions too. Recognize only the bounded word-table idiom:
# cmpi.w #N; bhi; scale index by 2; move.w (pc,index.l),index;
# jmp (pc,index.w), both using the same table base. Never exempt a function.
lines = dis.splitlines()
data_ranges = []
for i, line in enumerate(lines):
    jump = re.search(r'\bjmp\s+%pc@\(([0-9a-f]+) <[^>]+>,%d([0-7]):w\)', line)
    if not jump or i < 6: continue
    base, reg = int(jump[1], 16), jump[2]
    load = re.search(r'\bmovew\s+%pc@\(([0-9a-f]+) <[^>]+>,%d'+reg+r':l\),%d'+reg+r'$', lines[i-1])
    bounds = re.search(r'\bcmpiw #([0-9]+),%d'+reg+r'$', lines[i-5])
    if not load or int(load[1],16) != base or not bounds: continue
    if not re.search(r'\bbhi[sw]\s',lines[i-4]): continue
    if not re.search(r'\baddl %d'+reg+r',%d'+reg+r'$',lines[i-2]): continue
    if not re.search(r'\bandil #65535,%d'+reg+r'$',lines[i-3]): continue
    if int(bounds[1]) > 255: continue
    data_ranges.append((base, base + 2 * (int(bounds[1]) + 1)))
fn, bad = None, []
for line in lines:
    m = re.match(r'^[0-9a-f]+ <(.+)>:', line)
    if m:
        fn = m.group(1)
        continue
    address = re.match(r"^\s*([0-9a-f]+):", line)
    if address and any(a <= int(address[1],16) < b for a,b in data_ranges): continue
    m = pat.search(line)
    if m and not (fn or '').startswith(DATA):
        reg = m.group(1) or m.group(2)
        if re.search(r'%a' + reg + r'\b', m.group(3)):
            bad.append((fn, line.strip()))
for f, l in bad:
    print('auto-increment hazard in %s: %s' % (f, l))
sys.exit(1 if bad else 0)
