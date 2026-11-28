#!/usr/bin/env python3
"""Run the production SS2 save code twice in independent Genesis Plus GX processes."""
from pathlib import Path
import os,re,shutil,subprocess,json
root=Path(__file__).resolve().parents[2];out=root/'out/ss2/save-check'
for d in ['src/boot','tools','out']:(out/d).mkdir(parents=True,exist_ok=True)
shutil.copytree(root/'inc',out/'inc',dirs_exist_ok=True)
shutil.copytree(root/'src/boot',out/'src/boot',dirs_exist_ok=True)
for f in ['build_native.py','check_autoinc_hazard.py']:shutil.copy2(root/'tools'/f,out/'tools'/f)
for f in ['ss2_options.c','save_codec.c','arcade_ranking.c']:shutil.copy2(root/'src'/f,out/'src'/f)
(out/'src/ss2_rom.c').write_text('/* SRAM oracle: no source ROM. */\n')
(out/'src/main.c').write_text('''#include <genesis.h>
#include "ss2_logic.h"
#include "ss2_ram.h"
u8 ss2_ram[8192];
const u8 ss2_bank1[8192]={0},ss2_bank2[8192]={0},ss2_bank1_jp[8192]={0},ss2_bank2_jp[8192]={0};
const u8 *ss2_banks[32],*ss2_page[8];
volatile u16 save_result;
int main(bool reset) {
 u16 i;(void)reset;ss2_options_load();ss2_save_restore_score();
 if(R(0x2FF8)==1 && R(0x2FFF)==8 && ss2_language==1)save_result=0x600e;
 else {
  ZP(0x6C)=0x88;for(i=0;i<8;i++)R(0x2FF8+i)=i+1;
  ss2_save_capture_score();ss2_set_language(1);ss2_options_save();
  ss2_options_load();ss2_save_restore_score();
  save_result=(R(0x2FF8)==1 && R(0x2FFF)==8 && ss2_language==1)?0x600d:0xbad;
 }
 while(TRUE)SYS_doVBlankProcess();
}
''')
subprocess.run(['python3',str(out/'tools/build_native.py'),'--out','out'],check=True)
sram=out/'save.srm';sram.write_bytes(bytes([255])*65536)
sym={n:int(a,16)&65535 for a,n in re.findall(r'^([0-9a-f]+)\s+\w\s+(\S+)$',(out/'out/symbol.txt').read_text(),re.M)}
for run,want in enumerate([0x600d,0x600e]):
 env=dict(os.environ,SS2_SRAM=str(sram),SS2_RAMDUMP=str(out/'ram.bin'))
 with (out/f'run-{run}.log').open('w') as log:
  subprocess.run([str(root/'out/ss2/gpgx_shot'),str(Path.home()/'Library/Application Support/RetroArch/cores/genesis_plus_gx_libretro.dylib'),str(out/'out/rom.bin'),'120',str(out),'',''],env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=30)
 ram=(out/'ram.bin').read_bytes();a=sym['save_result'];v=(ram[a^1]<<8)|ram[(a+1)^1];assert v==want,(run,hex(v))
print('Target SRAM: saved/read back on 68000; language and eight score digits restored in a fresh emulator process')
