/* XNU interface, built for a link test. Only a transport with exclusive
 * ownership of the route may attach after format, rate and volume setup.
 * The transport must serialize attach, detach and packet consumption. */
#include <sys/board/audio.h>
#include "pagani_uac.h"
_Static_assert(HAKIOS_AUDIO_CHANNELS==2 && HAKIOS_AUDIO_FRAME==4 &&
               HAKIOS_AUDIO_RATE==1000*PKX_UAC_FRAMES,"PCM format");
static struct pkx_uac_queue playback;
static uint64_t session;
int pagani_uac_attach(uint64_t owner,const struct pkx_uac_format *fmt,
                      int rate_confirmed,int volume_ready);
void pagani_uac_detach(uint64_t owner);
int pagani_uac_get_packet(uint64_t owner,uint8_t *packet,size_t capacity,unsigned *valid);
int pagani_uac_match(const uint8_t *raw,size_t len,int full_speed,uint8_t interface_number,
                     uint8_t alternate,struct pkx_uac_format *format);
int pagani_uac_match(const uint8_t *raw,size_t len,int full_speed,uint8_t interface_number,
                     uint8_t alternate,struct pkx_uac_format *format)
{
    return pkx_uac_select(raw,len,full_speed,interface_number,alternate,format);
}
static uint32_t pagani_uac_post(const int16_t *src,uint32_t count)
{
    return pkx_uac_enqueue(&playback,src,count);
}
int pagani_uac_attach(uint64_t owner,const struct pkx_uac_format *fmt,
                      int rate_confirmed,int volume_ready)
{
    if (!owner || session || !fmt || !fmt->alt || !fmt->ep || fmt->ep>15 || !fmt->terminal ||
        fmt->max_packet<PKX_UAC_BYTES || fmt->max_packet>1023 ||
        rate_confirmed!=1 || volume_ready!=1) return 0;
    playback.head=playback.tail=0;
    session=owner;
    hakios_audio_set_sink("PKX110 UAC1",pagani_uac_post);
    return 1;
}
void pagani_uac_detach(uint64_t owner)
{
    if (!owner || owner!=session) return;
    /* HakiOS takes audio_lock during set_sink and the writer's callback. */
    hakios_audio_set_sink("disconnected",NULL);
    session=0;
    playback.head=playback.tail=0;
}
int pagani_uac_get_packet(uint64_t owner,uint8_t *packet,size_t capacity,unsigned *valid)
{
    if (!owner || owner!=session || !packet || capacity<PKX_UAC_BYTES || !valid) return 0;
    *valid=pkx_uac_packet(&playback,packet,capacity);
    return PKX_UAC_BYTES;
}
