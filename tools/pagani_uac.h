/* Host-controller independent UAC1 output. Only a full-speed synchronous
 * endpoint, stereo 16-bit PCM, 48 kHz and one 1 ms packet per frame.
 * The caller owns enumeration, route/volume control and xHCI transfers. */
#ifndef PAGANI_UAC_H
#define PAGANI_UAC_H
#include <stdint.h>
#include <stddef.h>

enum { PKX_UAC_FRAMES=48, PKX_UAC_BYTES=192, PKX_UAC_CAPACITY=2048 };
struct pkx_uac_format {
    uint8_t interface_number, alt, terminal, ep, set_rate;
    uint16_t max_packet;
};

static inline uint32_t pkx_uac_le24(const uint8_t *d)
{
    return d[0] | ((uint32_t)d[1]<<8) | ((uint32_t)d[2]<<16);
}

/* Consume exactly the requested interface and alternate setting from a
 * complete configuration. Reject truncated, duplicate or ambiguous records
 * before the caller can use the endpoint. No USB requests here. */
static inline int pkx_uac_select(const uint8_t *buf,size_t bytes,int full_speed,
                                uint8_t interface_number,uint8_t alt,struct pkx_uac_format *out)
{
    if (!buf || !out || !alt || full_speed!=1 || bytes<9 || bytes>65535 ||
        buf[0]!=9 || buf[1]!=2 || (buf[2]|((unsigned)buf[3]<<8))!=bytes || !buf[4] || !buf[5]) return 0;
    struct pkx_uac_format f={interface_number,alt,0,0,0,0};
    int active=0,seen=0,idle=0,general=0,pcm=0,ep=0,cs_ep=0;
    unsigned rates=0;
    for (size_t pos=9;pos<bytes;) {
        const uint8_t *d=buf+pos;
        size_t n=d[0];
        if (n<2 || n>bytes-pos) return 0;
        pos+=n;
        if (d[1]==4) {
            if (n!=9) return 0;
            active=d[2]==interface_number && d[3]==alt;
            if (d[2]==interface_number && !d[3]) {
                if (idle++ || d[4] || d[5]!=1 || d[6]!=2 || d[7]) return 0;
            }
            if (active && (seen++ || d[4]!=1 || d[5]!=1 || d[6]!=2 || d[7])) return 0;
            continue;
        }
        if (!active) continue;
        if (d[1]==0x24 && n==7 && d[2]==1) {
            if (general++ || !d[3] || d[5]!=1 || d[6]) return 0;
            f.terminal=d[3];
        } else if (d[1]==0x24 && n>=11 && d[2]==2) {
            if (!general || pcm++ || d[3]!=1 || d[4]!=2 || d[5]!=2 || d[6]!=16 ||
                !d[7] || n!=8u+3u*d[7]) return 0;
            unsigned matches=0;
            rates=d[7];
            for (unsigned j=0;j<rates;j++) matches+=pkx_uac_le24(d+8+3*j)==48000;
            if (matches!=1) return 0;
        } else if (d[1]==5) {
            if (!pcm || ep++ || n!=9 || !d[2] || d[2]>15 || d[3]!=0x0d ||
                d[6]!=1 || d[7] || d[8]) return 0;
            f.ep=d[2];
            f.max_packet=(uint16_t)(d[4]|((unsigned)d[5]<<8));
            if (f.max_packet<PKX_UAC_BYTES || f.max_packet>1023) return 0;
        } else if (d[1]==0x25) {
            if (!ep || cs_ep++ || n!=7 || d[2]!=1) return 0;
            f.set_rate=d[3]&1u;
        } else return 0;
    }
    if (!seen || !idle || !cs_ep || (rates>1 && !f.set_rate)) return 0;
    *out=f;
    return 1;
}

/* A single audio writer posts frames. A single isochronous queue consumer
 * takes packets. Start with a zeroed queue, unpublish and drain before reset.
 * Host simulation uses little-endian wire bytes even for negative samples. */
struct pkx_uac_queue {
    uint32_t head,tail;
    uint8_t data[PKX_UAC_CAPACITY][4];
};
static inline uint32_t pkx_uac_enqueue(struct pkx_uac_queue *q,const int16_t *src,uint32_t count)
{
    if (!q || !src || !count) return 0;
    uint32_t h=__atomic_load_n(&q->head,__ATOMIC_RELAXED);
    uint32_t used=h-__atomic_load_n(&q->tail,__ATOMIC_ACQUIRE);
    if (used>=PKX_UAC_CAPACITY) return 0;
    if (count>PKX_UAC_CAPACITY-used) count=PKX_UAC_CAPACITY-used;
    for (uint32_t j=0;j<count;j++) {
        uint8_t *p=q->data[(h+j)%PKX_UAC_CAPACITY];
        uint16_t left=(uint16_t)src[j*2],right=(uint16_t)src[j*2+1];
        p[0]=(uint8_t)left; p[1]=(uint8_t)(left>>8);
        p[2]=(uint8_t)right; p[3]=(uint8_t)(right>>8);
    }
    __atomic_store_n(&q->head,h+count,__ATOMIC_RELEASE);
    return count;
}
static inline unsigned pkx_uac_packet(struct pkx_uac_queue *q,uint8_t *dst,size_t bytes)
{
    if (!q || !dst || bytes<PKX_UAC_BYTES) return 0;
    uint32_t t=__atomic_load_n(&q->tail,__ATOMIC_RELAXED);
    uint32_t used=__atomic_load_n(&q->head,__ATOMIC_ACQUIRE)-t;
    if (used>PKX_UAC_CAPACITY) used=0;
    uint32_t take=used<PKX_UAC_FRAMES ? used:PKX_UAC_FRAMES;
    for (uint32_t j=0;j<PKX_UAC_FRAMES;j++)
        for (unsigned b=0;b<4;b++)
            dst[4*j+b]=j<take ? q->data[(t+j)%PKX_UAC_CAPACITY][b] : 0;
    __atomic_store_n(&q->tail,t+take,__ATOMIC_RELEASE);
    return take;
}
#endif
