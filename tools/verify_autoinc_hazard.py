#!/usr/bin/env python3
"""A real 68000 object containing both switch data and an executable hazard."""
from pathlib import Path
import subprocess,tempfile
root=Path(__file__).resolve().parents[1]
source='''
.text
.globl bounded_switch
bounded_switch:
 cmpi.w #1,%d0
 bhi.w done
 andi.l #65535,%d0
 add.l %d0,%d0
 move.w table(%pc,%d0.l),%d0
 jmp table(%pc,%d0.w)
table:
 .word 0x1198,0x121a
done:
 rts
.globl real_hazard
real_hazard:
 move.b (%a0)+,0(%a0,%d0.l)
 rts
'''
with tempfile.TemporaryDirectory() as directory:
    p=Path(directory);(p/'test.s').write_text(source)
    subprocess.run(['m68k-elf-as','-m68000',str(p/'test.s'),'-o',str(p/'test.o')],check=True)
    r=subprocess.run(['python3',str(root/'tools/check_autoinc_hazard.py'),str(p/'test.o')],capture_output=True,text=True)
    assert r.returncode==1 and r.stdout.count('auto-increment hazard')==1 and 'in real_hazard:' in r.stdout,r
print('PASS: bounded switch data excluded; executable postincrement hazard rejected')
