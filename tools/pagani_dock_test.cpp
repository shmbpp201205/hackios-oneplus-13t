#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <vector>
#include "pagani_frame_timing.h"
#include "pagani_chart.h"
#include "pagani_dock.h"

int main()
{
    pkx_dock state={};
    std::vector<uint8_t> pixels(4864u*2640,0);
    for (unsigned i=0;i<6;i++) {
        uint64_t down=1000000ull+1600000ull*i;
        for (unsigned f=0;f<10;f++) {
            unsigned fence=i*10+f+1;
            for (unsigned j=0;j<256;j++) {
                size_t off=4864*(322+(j/16)*107)+4*(78+(j%16)*71);
                pixels[off+1]=(uint8_t)(f%2?255:0);
            }
            for (unsigned row=2280;row<2570;row++)
                for (unsigned x=0;x<1216;x++)
                    pixels[row*4864+4*x+1]=(uint8_t)(110+x/100);
            pkx_dock_sample(&state,pixels.data(),down+32000*f,down,fence);
            pkx_dock_sample(&state,pixels.data(),down+32000*f+1,down,fence);
        }
    }
    assert(state.n==60 && state.motion==6 && state.changed==54 && state.repeat==60);
    assert(!state.flash && !state.black && !state.white && !state.flat && !state.max_jump);
    for (unsigned i=0;i<2;i++) {
        std::fill(pixels.begin(),pixels.end(),i?255:0);
        pkx_dock_sample(&state,pixels.data(),state.last+32000,state.press,61+i);
    }
    assert(state.flat==2 && state.flash==2 && state.white==1 && state.black==1);
    assert(state.min_range==0 && state.min_mean==0 && state.max_mean==255 && state.max_jump==255);
    pkx_dock_sample(&state,pixels.data(),state.press+1000000,state.press,63);
    pkx_dock_sample(&state,pixels.data(),12000000,12000000,64);
    assert(state.n==62 && state.gestures==6);
    puts("PASS moving Home, stationary Dock, blank, flash, duplicate fence, bounds");
}
