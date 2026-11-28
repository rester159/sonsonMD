/* Independent SS2 SRAM journal. SonSon I owns logical $000-$3FF;
 * legacy SS2 language stays at $400; two new 32-byte slots use $420/$440.
 * Explicit bytes, CRC32 and last-written commit marker tolerate torn writes. */
#include <genesis.h>
#include "ss2_logic.h"
#include "ss2_ram.h"
#include "save_codec.h"
#define SLOT 32
#define BASE 0x420
u8 ss2_language;
static u8 best[8], dirty, locked;
static s8 active;
static u32 generation;
static u32 get32(const u8 *p) { return ((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3]; }
static void put32(u8 *p,u32 v) { p[0]=v>>24;p[1]=v>>16;p[2]=v>>8;p[3]=v; }
static u8 valid(const u8 *b)
{
    u8 i;
    if(b[0]!='S'||b[1]!='2'||b[2]!='S'||b[3]!='V'||b[31]!=0xA5) return 0;
    if(get32(b+27)!=save_crc32(b,27)) return 0;
    if(b[4]!=2) {locked=1;return 0;}
    if(b[5]!=9||b[10]>SS2_LANG_JAPANESE) return 0;
    for(i=11;i<19;i++) if(b[i]>9) return 0;
    return 1;
}
/* the HuCard's text banks (1-2, pages 2-3) for a language */
void ss2_set_language(u8 lang)
{
    ss2_language = lang;
    ss2_banks[1] = lang == SS2_LANG_JAPANESE ? ss2_bank1_jp : ss2_bank1;
    ss2_banks[2] = lang == SS2_LANG_JAPANESE ? ss2_bank2_jp : ss2_bank2;
    ss2_page[2] = ss2_banks[1];
    ss2_page[3] = ss2_banks[2];
}


void ss2_options_load(void)
{
    u8 b[SLOT],i,k,lang=SS2_LANG_ENGLISH;
    for(i=0;i<8;i++) best[i]=0;
    best[3]=2; /* original 20,000-point title default ($2FFB) */
    active=-1;generation=0;dirty=locked=0;
    for(k=0;k<2;k++) {
        SRAM_enableRO();
        for(i=0;i<SLOT;i++) b[i]=SRAM_readByte(BASE+k*SLOT+i);
        SRAM_disable();
        if(valid(b) && (active<0 || save_newer(get32(b+6),generation))) {
            active=k;generation=get32(b+6);lang=b[10];
            for(i=0;i<8;i++) best[i]=b[11+i];
        }
    }
    if(active<0) {
        u8 sum=0;
        SRAM_enableRO();for(i=0;i<5;i++)b[i]=SRAM_readByte(0x400+i);SRAM_disable();
        for(i=0;i<4;i++)sum+=b[i];
        if(b[0]=='S'&&b[1]=='2'&&b[2]==1&&b[3]<=SS2_LANG_JAPANESE&&b[4]==(u8)~sum)lang=b[3];
    }
    ss2_set_language(lang);
}
void ss2_save_restore_score(void)
{
    u8 i;for(i=0;i<8;i++) R(0x2FF8+i)=best[i];
}
void ss2_save_capture_score(void)
{
    u8 i;
    /* Attract play must never replace the player's record. */
    if(!ZP(0x6C)) return;
    for(i=0;i<8;i++) if(R(0x2FF8+i)>9)return;
    for(i=0;i<8;i++) {
        if(R(0x2FF8+i)<best[i])return;
        if(R(0x2FF8+i)>best[i])break;
    }
    if(i==8)return;
    for(i=0;i<8;i++)best[i]=R(0x2FF8+i);
    dirty=1;
}
void ss2_save_commit(void)
{
    u8 b[SLOT]={0},check[SLOT],i,k;u32 base;
    if(!dirty||locked)return;
    k=active==0?1:0;base=BASE+k*SLOT;
    b[0]='S';b[1]='2';b[2]='S';b[3]='V';b[4]=2;b[5]=9;
    put32(b+6,generation+1);b[10]=ss2_language;
    for(i=0;i<8;i++)b[11+i]=best[i];
    put32(b+27,save_crc32(b,27));b[31]=0xA5;
    SRAM_enable();SRAM_writeByte(base+31,0);
    if(SRAM_readByte(base+31)!=0){SRAM_disable();return;}
    for(i=0;i<31;i++)SRAM_writeByte(base+i,b[i]);
    for(i=0;i<31;i++)check[i]=SRAM_readByte(base+i);
    SRAM_disable();
    for(i=0;i<31;i++)if(check[i]!=b[i])return;
    SRAM_enable();SRAM_writeByte(base+31,0xA5);i=SRAM_readByte(base+31);SRAM_disable();
    if(i!=0xA5)return;
    generation++;active=k;dirty=0;
}
void ss2_options_save(void) { dirty=1;ss2_save_commit(); }
