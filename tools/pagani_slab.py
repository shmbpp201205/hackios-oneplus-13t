"""Use XNU's 32 KiB direct copy threshold for protected texture reads.

The pinned arm64 XNU defines msg_ool_size_small as KHEAP_MAX_SIZE.
Larger calls can set up VM copy entries even for a temporary read into
driver-owned scratch. Keep the entire source in the comparison.
"""
from pathlib import Path
from pagani_mirror import patch
import sys


def air(path):
    begin='   uint64_t pull_start=stats ? mach_absolute_time() : 0;'
    end='   if (stats) stats[5]+=mach_absolute_time()-pull_start;'
    patch(path,[
        ('#ifndef PKX_MIRROR_CHUNK', '''#include <mach/mach_time.h>
#define PKX_MIRROR_CHUNK (32u*1024u)
#define PKX_READ_TIMES 1
#ifndef PKX_MIRROR_CHUNK'''),
        (begin,begin+'''
   const uint64_t calls=pkx_main_reader.calls,ticks=pkx_main_reader.ticks;
   const uint64_t retry=pkx_main_reader.retry,lost=pkx_main_reader.fail;'''),
        (end,end+'''
   if (stats) {
      stats[16]+=pkx_main_reader.calls-calls;
      stats[17]+=pkx_main_reader.ticks-ticks;
      stats[18]+=pkx_main_reader.retry-retry;
      stats[19]+=pkx_main_reader.fail-lost;
   }''')])


def metal(src):
    patch(src/'annibalemetal_commandbuffer_submit.inc',[
        ('static uint64_t pkx_stats[16];','static uint64_t pkx_stats[20];'),
        ('char text[105];','char text[160];'),
        ('hit=%u vm=%u large=%u\\n','hit=%u vm=%u large=%u nr=%u us=%u retry=%u fail=%u\\n'),
        ('(unsigned)(pkx_stats[15]/1024));','''(unsigned)(pkx_stats[15]/1024),
                        (unsigned)(pkx_stats[16]/pkx_live_count),
                        (unsigned)(rw_ticks_us(pkx_stats[17])/pkx_live_count),
                        (unsigned)pkx_stats[18],(unsigned)pkx_stats[19]);'''),
        # Stay below the console's 128-byte line limit, even at 3-digit
        # fallback counts. `kb` is the full requested span.
        ('why=%u priv=%u read=%u ref=%u','why=%u priv=%u ref=%u'),
        (',(unsigned)(pkx_stats[11]/1024/pkx_frames)','')])


if __name__=='__main__':
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
