/* PKX110, 24B119, default light palette. Only accept the matching stock
 * bundle and a verified color loss. A failed lookup keeps the stock result.
 * Interior values in the 8-bit sRGB space, with a one-pixel ring excluded. */
#pragma once
#include <stdint.h>
#include <string.h>
enum { PKX_NO_ART, PKX_SETTINGS, PKX_HEALTH, PKX_GAMES, PKX_WALLET, PKX_MAIL, PKX_ART_END };
struct pkx_color_stats {
    unsigned pixels,r,g,b,spread,pale;
};
static inline unsigned pkx_icon_kind(const char *leaf)
{
    if (!leaf) return 0;
    static const char *const app[]={NULL,"com.apple.Preferences","com.apple.Health",
        "com.apple.games","com.apple.Passbook","com.apple.mobilemail"};
    for (unsigned i=1;i<PKX_ART_END;i++) if (!strcmp(app[i],leaf)) return i;
    return PKX_NO_ART;
}
static inline struct pkx_color_stats pkx_icon_stats(const uint8_t *rgba)
{
    struct pkx_color_stats c={0};
    if (!rgba) return c;
    unsigned lo[3]={255,255,255},hi[3]={0},sum[3]={0};
    for (unsigned y=3;y<29;y++) for (unsigned x=3;x<29;x++) {
        const uint8_t *p=rgba+4*(32*y+x);
        if (p[3]<230) continue;
        ++c.pixels;
        c.pale+=(p[0]>=228 && p[1]>=228 && p[2]>=228);
        for (unsigned i=0;i<3;i++) {
            sum[i]+=p[i];
            if (p[i]<lo[i]) lo[i]=p[i];
            if (p[i]>hi[i]) hi[i]=p[i];
        }
    }
    if (!c.pixels) return c;
    for (unsigned i=0;i<3;i++)
        if (hi[i]-lo[i]>c.spread) c.spread=hi[i]-lo[i];
    c.r=sum[0]/c.pixels;
    c.g=sum[1]/c.pixels;
    c.b=sum[2]/c.pixels;
    c.pale=(15*c.pale+c.pixels/2)/c.pixels;
    return c;
}
static inline int pkx_icon_damaged(unsigned kind,struct pkx_color_stats c)
{
    if (c.pixels<610 || c.pixels>676 || c.pale>15 || c.spread>255 ||
        c.r>255 || c.g>255 || c.b>255) return 0;
    switch (kind) {
    case PKX_SETTINGS: case PKX_HEALTH:
        return c.r>=234 && c.g>=232 && c.b>=230 && c.pale>=14;
    case PKX_GAMES: return c.r>=222 && c.g>=204 && c.b>=197 && c.spread<160;
    case PKX_WALLET: return c.r>=195 && c.g>=203 && c.b>=175 && c.pale>=4;
    /* The provider's sampled red channel is 141, while the displayed
     * tile reads 164. Keep a distinct blue layer and a faded envelope. */
    case PKX_MAIL: return c.r>=138 && c.r<194 && c.g>=190 && c.b>=238 &&
        c.b>c.r+72 && c.pale>=8 && c.spread>=200;
    default: return 0;
    }
}
static inline int pkx_icon_reference(unsigned kind,struct pkx_color_stats c)
{
    if (c.pixels<640 || c.pixels>676 || c.spread<108 || c.spread>255 ||
        c.pale>15 || c.r>255 || c.g>255 || c.b>255) return 0;
    switch (kind) {
    case PKX_SETTINGS: return c.r>=140 && c.r<=205 && c.g>=140 && c.g<=205 &&
        c.b>=140 && c.b<=210 && c.pale<=7;
    case PKX_HEALTH: return c.r>=228 && c.g>=167 && c.g<228 &&
        c.r>c.g+20 && c.b>c.g && c.pale<=13;
    case PKX_GAMES: return c.r>212 && c.g>=66 && c.g<160 && c.b<166 && c.pale<=5;
    case PKX_WALLET: return c.r>92 && c.r<=180 && c.g>80 && c.g<=180 &&
        c.b>65 && c.b<=155 && c.pale<=3;
    case PKX_MAIL: return c.b>=230 && c.r>=76 && c.r<154 && c.b>c.r+70 &&
        c.g>157 && c.g<=223 && c.pale<=6;
    default: return 0;
    }
}
