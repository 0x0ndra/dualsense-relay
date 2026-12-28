#include "pro2.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>

static const uint8_t layout[DS_INPUTS] = {
    28,1,2,3,4,5,6,7,8,9,10,11,12,13,19,15,16,17,18,29,30,20,21,22,23,24,25,26,27
};

static void tuning(void) {
    Pro2 s;
    uint8_t n[63], c[63], reference[63];
    uint8_t t[] = {128,128,128,128,128,128,128,0,0,0,0};
    DsInput in = {.extended=true, .sticks={144,121,160,119}, .buttons={8}};
    assert(pro2_configure(&s, layout, DS_INPUTS, 8, 0));
    pro2_input(&s, in, 0, reference, c);
    assert(pro2_configure(&s, layout, DS_INPUTS, 8, 0));
    assert(pro2_tune(&s, t, sizeof t));
    pro2_input(&s, in, 0, n, c);
    assert(!memcmp(reference, n, sizeof n));
    for (unsigned i=0; i<sizeof t; ++i) {
        uint8_t saved = t[i];
        t[i] = 255;
        assert(!pro2_tune(&s, t, sizeof t));
        t[i] = saved;
        assert(!memcmp(&s.controls.tuning, t, sizeof t));
    }
    assert(!pro2_tune(&s, t, sizeof t-1));
    memcpy(t, in.sticks, 4);
    t[4]=120; t[5]=136; t[6]=130;
    in.motion[3]=-8; in.motion[4]=8; in.motion[5]=2;
    assert(pro2_tune(&s,t,sizeof t));
    s.bias[0]=5;
    pro2_input(&s,in,1000,n,c);
    uint8_t center[] = {0,8,128,0,8,128};
    assert(!memcmp(n+5,center,6) && s.bias[0]==0);
    for (unsigned i=54; i<60; ++i) assert(!c[i]);
    assert(pro2_example(&s, 9, n, sizeof n) && !memcmp(n+5,center,6));
    for (int curve=0; curve<3; ++curve) {
        t[7]=12; t[8]=48; t[9]=curve;
        assert(pro2_tune(&s,t,sizeof t));
        unsigned previous=0;
        for (int x=0; x<=255; ++x) {
            in.sticks[0]=(uint8_t)x;
            pro2_input(&s,in,2000,n,c);
            unsigned value=n[5] | (n[6]&15u)<<8;
            assert(value>=previous);
            if (!x) assert(value==0);
            if (x==255) assert(value==4095);
            if (x>=135 && x<=153) assert(value==2048);
            if (x==205) {
                if (curve==0) assert(value>2850 && value<3150);
                if (curve==1) assert(value<2650);
                if (curve==2) assert(value>3350);
            }
            assert(!memcmp(n+8,center,3));
            previous=value;
        }
    }
}

int main(void) {
    tuning();
    Pro2 s;
    uint8_t n[63], c[63], map[DS_INPUTS];
    assert(pro2_size() == sizeof(s));
    assert(pro2_configure(&s, layout, sizeof(layout), 8, 75));
    memcpy(map,layout,sizeof(map));
    map[0] = 31;
    assert(!pro2_configure(&s, map, sizeof(map), 8, 75));
    assert(!pro2_configure(&s, layout, sizeof(layout)-1, 8, 75));
    assert(!pro2_configure(&s, layout, sizeof(layout), 8, 101));
    assert(!pro2_example(&s, DS_INPUTS, n, 63));
    assert(!pro2_example(&s, 0, n, 62));
    /* Independent little-endian expectations for all 21 digital sources. */
    const uint32_t buttons[] = {0x100000,0x8000,0x80,0x4000,0x40,0x1000,0x10,
        0x2000,0x20,2,1,8,4,0x10000,0,0x800,0x200,0x100,0x400,0x80000,0x40000};
    for (unsigned i=0; i<DS_INPUTS; i++) {
        assert(pro2_example(&s,i,n,sizeof(n)));
        uint32_t b = n[2] | n[3]<<8 | n[4]<<16;
        assert(b == (i<21 ? buttons[i] : 0));
        for (unsigned j=0; j<4; j++) {
            const uint8_t *p = n + 5 + 3*(j/2);
            int v = j%2 ? (p[1]>>4) + (p[2]<<4) : p[0] + ((p[1]&15)<<8);
            int expected = 2048;
            if (i>=21 && (i-21)/4 == j/2 && (i-21)%2 != j%2)
                expected = (i-21)%4 < 2 ? 4095 : 0;
            assert(v==expected);
        }
    }
    assert(s.count==0);
    DsInput in = {.extended=true,.sticks={128,128,135,121},.buttons={0xf7,255,3},
                  .travel={255,255},.zone=-1,.battery=0x90,.motion={1,2,-3,32767,-32768,0}};
    s.count=255;
    pro2_input(&s,in,0x12345678,n,c);
    assert(n[0]==255 && n[1]==39 && n[2]==255 && n[3]==0xfc && n[4]==9);
    assert(n[11]==0x30 && !n[12] && !n[13] && n[14]==30);
    assert(c[4]==0xcf && c[5]==0x1f && c[6]==0xca && c[7]==2);
    assert(!memcmp(c+10,n+5,6));
    assert(c[42]==0x78 && c[45]==0x12 && c[52]==0xfd && c[53]==0xff);
    assert(c[54]==255 && c[55]==127 && c[56]==0 && c[57]==128);
    in.zone=1;
    pro2_input(&s,in,0,n,c);
    assert(n[0]==0 && c[1]==1 && n[4]==9);
    in.buttons[2]=0;
    pro2_input(&s,in,0,n,c);
    in.buttons[2]=2;
    pro2_input(&s,in,0,n,c);
    assert(n[4]==4 && c[7]==1);
    uint8_t packet[11]={0xa1,1,128,128,128,128,0x48};
    assert(pro2_preview(&s,packet,sizeof(packet),n,sizeof(n)) && n[2]==2);
    assert(!pro2_preview(&s,packet,4,n,sizeof(n)));
    assert(!pro2_preview(&s,packet,sizeof(packet),n,2));
    assert(!pro2_configure(&s, layout, sizeof(layout), 65, 0));
    assert(pro2_configure(&s,layout,sizeof(layout),0,0));
    in.motion[3]=13371;
    in.motion[4]=-13371;
    in.motion[5]=0;
    in.motion[0]=-4096;
    uint32_t start = UINT32_MAX-4000;
    pro2_input(&s,in,start,n,c);
    assert(n[14]==30 && n[15]==1 && n[16]==16 && n[18]==0x0c && n[44]==2);
    assert(n[20]==0 && n[22]==0 && n[23]==2 && n[26]==0 && n[27]==1 && n[30]==0x80 && n[19]==0);
    int32_t force = -4096*68963;
    assert(!memcmp(n+35,&force,4));
    pro2_input(&s,in,start+7500,n,c);
    assert(n[15]==7 && n[16]==96);
    assert(s.turn[0]>0.05f && s.turn[0]<0.07f && s.turn[0]==s.turn[1] && s.turn[3]>0.99f);
    pro2_input(&s,in,start+11500,n,c);
    assert(n[16]==48);
    s.tick=4094;
    pro2_input(&s,in,start+15000,n,c);
    assert(n[15]==1 && n[16]==48);
    float held=s.turn[0];
    pro2_input(&s,in,start+900000,n,c);
    assert(n[15]==2 && n[16]==16 && s.turn[0]==held);
    for (int i=0;i<3;i++) in.motion[3+i]=20;
    for (int i=0;i<600;i++) pro2_input(&s,in,start+900000+4000*(uint32_t)i,n,c);
    assert(s.bias[0]>19 && s.bias[1]>19 && s.bias[2]>19);
    s.turn[0]=0.9f; s.turn[1]=0; s.turn[2]=0; s.turn[3]=0.43589f;
    for (int i=0;i<3;i++) in.motion[3+i]=0;
    pro2_input(&s,in,start+900000+2400000,n,c);
    assert(s.chart==1 && (n[19]&3)==1);
    in.extended=false;
    pro2_input(&s,in,0,n,c);
    assert(!n[14] && !s.tracking);
    uint8_t r[33]={0};
    r[1]=0x5f; r[17]=0x50;
    DsEffects fx={.profile=DS_REACTIVE,.strength=4};
    assert(pro2_rumble(r,sizeof(r),100,&fx) && !fx.low && !fx.high);
    r[3]=0xfc; r[4]=15; /* high peak on left */
    r[31]=0xc0; r[32]=255; /* low peak in last subframe of right */
    assert(pro2_rumble(r,sizeof(r),50,&fx) && fx.low==128 && fx.high==128);
    assert(fx.profile==DS_REACTIVE && fx.strength==4);
    assert(pro2_rumble(r,sizeof(r),0,&fx) && !fx.low && !fx.high);
    assert(!pro2_rumble(r,sizeof(r)-1,80,&fx));
    assert(!pro2_rumble(r,sizeof(r),101,&fx));
    r[17]=0x61;
    assert(!pro2_rumble(r,sizeof(r),80,&fx));
    puts("Pro 2 inputs, both formats, isolation, bounds and rollover OK");
}
