#include "pro2.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>

static const uint8_t layout[DS_INPUTS] = {
    28,1,2,3,4,5,6,7,8,9,10,11,12,13,19,15,16,17,18,29,30,20,21,22,23,24,25,26,27
};

int main(void) {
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
    assert(n[11]==0x30 && !n[12] && !n[13] && !n[14]);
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
    puts("Pro 2 inputs, both formats, isolation, bounds and rollover OK");
}
