#!/usr/bin/env python3
"""Exercise the production SS2 SRAM module with interrupted/absent storage."""
from pathlib import Path
import subprocess,tempfile
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as d:
 p=Path(d)
 (p/'ss2_logic.h').write_text('''#include <genesis.h>
#define SS2_LANG_ENGLISH 0
#define SS2_LANG_JAPANESE 1
extern u8 ss2_language;
extern const u8 ss2_bank1[1],ss2_bank2[1],ss2_bank1_jp[1],ss2_bank2_jp[1];
extern const u8 *ss2_banks[32],*ss2_page[8];
void ss2_options_load(void);void ss2_options_save(void);void ss2_set_language(u8);
void ss2_save_restore_score(void);void ss2_save_capture_score(void);void ss2_save_commit(void);
''')
 (p/'ss2_ram.h').write_text('''extern u8 ss2_ram[8192];
#define R(a) ss2_ram[(a)-0x2000]
#define ZP(a) ss2_ram[a]
''')
 (p/'test.c').write_text(r'''
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "ss2_logic.h"
#include "ss2_ram.h"
#include "save_codec.h"
u8 ss2_ram[8192];
const u8 ss2_bank1[1]={0},ss2_bank2[1]={0},ss2_bank1_jp[1]={0},ss2_bank2_jp[1]={0};
const u8 *ss2_banks[32],*ss2_page[8];
static u8 sram[2048],before[2048];static int gate,budget=-1,absent;static unsigned writes;
void SRAM_enable(void){gate=1;}void SRAM_enableRO(void){gate=2;}void SRAM_disable(void){gate=0;}
u8 SRAM_readByte(u32 a){assert(gate&&a<2048);return absent?255:sram[a];}
void SRAM_writeByte(u32 a,u8 v){assert(gate==1&&a>=0x420&&a<0x460);writes++;if(!absent&&budget!=0){sram[a]=v;if(budget>0)budget--;}}
static void load(void){memset(ss2_ram,0,sizeof ss2_ram);ss2_options_load();ss2_save_restore_score();assert(!gate);}
static void score(u8 d){ZP(0x6C)=0x88;R(0x2FF8)=d;ss2_save_capture_score();}
int main(void){
 unsigned n,phase,i;memset(sram,255,sizeof sram);load();assert(ss2_language==0&&R(0x2FFB)==2);
 /* Migrate old Japanese preference without changing its block or SS1. */
 sram[0x400]='S';sram[0x401]='2';sram[0x402]=1;sram[0x403]=1;sram[0x404]=(u8)~('S'+'2'+2);
 load();assert(ss2_language==1);score(1);ss2_save_commit();load();assert(R(0x2FF8)==1&&ss2_language==1);
 for(phase=0;phase<2;phase++){
  memcpy(before,sram,sizeof sram);
  for(n=0;n<=33;n++){
   memcpy(sram,before,sizeof sram);budget=-1;load();score(2);ss2_set_language(0);budget=n;ss2_options_save();
   budget=-1;load();assert(R(0x2FF8)==(n==33?2:1));assert(ss2_language==(n==33?0:1));
   assert(!memcmp(sram,before,0x420));
  }
  memcpy(sram,before,sizeof sram);load();ss2_options_save();
 }
 /* Attract and lower scores are ineligible; unchanged saves do no writes. */
 load();unsigned old=writes;R(0x2FF8)=9;ss2_save_capture_score();ss2_save_commit();assert(writes==old);
 load();ZP(0x6C)=1;R(0x2FF8)=0;ss2_save_capture_score();ss2_save_commit();assert(writes==old);
 /* Every single-byte corruption of the newest slot falls back intact. */
 memset(sram+0x420,255,64);load();score(1);ss2_save_commit();score(2);ss2_save_commit();memcpy(before,sram,sizeof sram);
 for(i=0;i<32;i++){memcpy(sram,before,sizeof sram);sram[0x440+i]^=1;load();assert(R(0x2FF8)==1);}
 absent=1;load();score(3);ss2_save_commit();assert(!gate);absent=0;
 /* Options commits preserve scores, including subsequent lower runs. */
 memcpy(sram,before,sizeof sram);load();ss2_set_language(1);ss2_options_save();load();assert(ss2_language==1&&R(0x2FF8)==2);
 puts("SS2 saves: 68 interrupted writes, 32 corruptions, migration, score eligibility, options/score independence and absent SRAM passed");
}
''')
 subprocess.run(['cc','-O2','-I'+str(p),'-I'+str(root/'tools/save_test_shim'),'-I'+str(root/'inc'),str(p/'test.c'),str(root/'src/ss2_options.c'),str(root/'src/save_codec.c'),str(root/'src/arcade_ranking.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True,timeout=30)
