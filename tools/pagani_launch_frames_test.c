#include <assert.h>
#include <stdio.h>
#include "pagani_launch_frames.h"
int main(void)
{
    struct pkx_launch_window w={0},cold={0};
    uint64_t start=225000000;
    pkx_launch_sample(&w,&cold,1,start,start+10000,1);
    pkx_launch_sample(&w,&cold,1,start,start+10000,1);
    pkx_launch_sample(&w,&cold,1,start,start+35000,2);
    assert(cold.runs==1 && cold.count==1 && cold.elapsed==25000 &&
           cold.first_total==10000 && cold.first_peak==10000 && cold.timed_runs==1);
    pkx_launch_present(&w,2,start,start-1,2);
    pkx_launch_present(&w,2,start,start+1,0);
    assert(!w.runs && !pkx_launch_p95(&w));
    for (unsigned turn=2;turn<=32;turn++,start+=1100000) {
        unsigned first=turn*1000;
        for (unsigned k=0;k<20;k++) {
            uint64_t t=start+k*8300;
            pkx_launch_present(&w,turn,start,t,first+k);
            pkx_launch_present(&w,turn,start,t+20,first+k);
            pkx_launch_present(&w,turn,start,t-1,first+k+1);
        }
        pkx_launch_present(&w,turn,start,start+19*8300+50000,first+20);
    }
    assert(w.runs==31 && w.count==31*20 && w.elapsed==31*(19*8300+50000));
    assert(w.late==31 && w.severe==31 && w.peak==50000 && pkx_launch_p95(&w)==9000);
    assert(w.first_total==0 && w.first_peak==0 && w.timed_runs==31);
    assert(cold.runs==1 && cold.count==1); /* Later warm work cannot hide cold. */
    pkx_launch_present(&w,33,start,start+10000,40001);
    pkx_launch_present(&w,30,start,start+20000,40002);
    assert(w.runs==31 && w.count==620);
    struct pkx_launch_window outlier={0};
    pkx_launch_present(&outlier,2,start,start,5);
    pkx_launch_present(&outlier,2,start,start+130544,6);
    assert(pkx_launch_p95(&outlier)==130544);
    struct pkx_launch_window short_run={0};
    pkx_launch_present(&short_run,2,start,start+60000,7);
    pkx_launch_present(&short_run,3,start+1000000,start+1010000,8);
    assert(short_run.runs==2 && short_run.timed_runs==0 && !short_run.count);
    pkx_launch_present(&short_run,3,start+1000000,start+1018300,9);
    assert(short_run.timed_runs==1 && short_run.first_total==70000 &&
           short_run.first_peak==60000);
    puts("PASS separate cold/warm output fences, first-output delay and per-gesture coverage");
}
