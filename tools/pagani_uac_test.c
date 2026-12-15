#include "pagani_uac.h"
#include <stdio.h>
#include <assert.h>
#include <string.h>

int main(void)
{
    uint8_t cfg[]={
        9,2,64,0,1,1,0,128,50,
        9,4,0,0,0,1,2,0,0,
        9,4,0,1,1,1,2,0,0,
        7,0x24,1,1,1,1,0,
        14,0x24,2,1,2,2,16,2,0x44,0xac,0,0x80,0xbb,0,
        9,5,1,0xd,192,0,1,0,0,
        7,0x25,1,1,0,0,0
    };
    assert(cfg[2]==sizeof(cfg));
    struct pkx_uac_format f={0};
    assert(pkx_uac_select(cfg,sizeof(cfg),1,0,1,&f) && f.set_rate && f.max_packet==192 && f.ep==1);
    assert(!pkx_uac_select(cfg,sizeof(cfg),0,0,1,&f));
    for (unsigned i=0;i<sizeof(cfg);i++) {
        cfg[2]=(uint8_t)i;
        assert(!pkx_uac_select(cfg,i,1,0,1,&f));
    }
    cfg[2]=sizeof(cfg);
    const unsigned indices[]={9,18,27,34,48,57,32,38,39,40,41,46,50,51,52,54,60};
    for (unsigned i=0;i<sizeof(indices)/sizeof(*indices);i++) {
        unsigned off=indices[i];
        uint8_t save=cfg[off]; cfg[off]=0;
        assert(!pkx_uac_select(cfg,sizeof(cfg),1,0,1,&f));
        cfg[off]=save;
    }
    for (unsigned i=0;i<sizeof(cfg);i++) {
        uint8_t save=cfg[i];
        for (unsigned j=0;j<256;j++) {
            cfg[i]=(uint8_t)j;
            if (pkx_uac_select(cfg,sizeof(cfg),1,0,1,&f))
                assert(f.ep>0 && f.ep<=15 && f.max_packet>=192 && f.max_packet<=1023);
        }
        cfg[i]=save;
    }
    struct pkx_uac_queue q={.head=UINT32_MAX-96,.tail=UINT32_MAX-96};
    int16_t data[PKX_UAC_CAPACITY*2];
    uint8_t packet[PKX_UAC_BYTES];
    for (unsigned i=0;i<PKX_UAC_CAPACITY;i++) {
        data[i*2]=(int16_t)i; data[i*2+1]=(int16_t)~i;
    }
    for (unsigned round=0;round<1000;round++) {
        assert(pkx_uac_enqueue(&q,data,UINT32_MAX)==PKX_UAC_CAPACITY);
        assert(!pkx_uac_enqueue(&q,data,1));
        assert(!pkx_uac_packet(&q,packet,sizeof(packet)-1));
        unsigned pos=0;
        while (pos<PKX_UAC_CAPACITY) {
            unsigned n=pkx_uac_packet(&q,packet,sizeof(packet));
            assert(n && n<=48);
            for (unsigned j=0;j<n;j++,pos++) {
                assert(packet[4*j]==(uint8_t)pos && packet[4*j+1]==(uint8_t)(pos>>8));
                assert(packet[4*j+2]==(uint8_t)~pos && packet[4*j+3]==(uint8_t)(~pos>>8));
            }
            for (unsigned j=n*4;j<sizeof(packet);j++) assert(!packet[j]);
        }
        assert(!pkx_uac_packet(&q,packet,sizeof(packet)));
        for (unsigned j=0;j<sizeof(packet);j++) assert(!packet[j]);
    }
    printf("PASS: %zu descriptor mutations, %zu truncations, 2048000 PCM frames, wraparound, overflow and silent underrun. Host only.\n",
           sizeof(cfg)*256,sizeof(cfg));
}
