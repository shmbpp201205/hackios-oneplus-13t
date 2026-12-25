"""Summarize the trial's cumulative counters without treating idle gaps as FPS."""
from pathlib import Path
import sys

def parse(blob):
    rows=[]
    if len(blob)>1200*1200: raise ValueError('size')
    for line in blob.splitlines():
        cells=line.split(b',')
        if (len(rows)>=1200 or len(line)>=1200 or len(cells) not in (29,45,69,89,95) or (rows and len(cells)!=len(rows[0])) or
                not all(0<len(c)<=20 and c.isdigit() for c in cells)):raise ValueError('record')
        r=list(map(int,cells))
        if r[1] not in (0,1) or r[2] not in (0,1) or (rows and r[0]<=rows[-1][0]):raise ValueError('invalid sample')
        if len(r)>=89 and (max(r[82:86])>64 or r[86]>2**32-1 or r[87]>8 or r[88]>1500):raise ValueError('invalid gauge')
        if len(r)==95 and (r[89]>2 or r[94]>255): raise ValueError('invalid handoff counters')
        if rows and r[1] and rows[-1][1] and any(a<b for a,b in zip(r[9:86],rows[-1][9:86])):raise ValueError('counter reset')
        if rows and r[1] and rows[-1][1] and any(a<b for a,b in zip(r[89:94],rows[-1][89:94])):raise ValueError('handoff reset')
        rows.append(r)
    if len(rows)<2:raise ValueError('insufficient latency records')
    return rows

def show(rows):
    print('rows, sysctl, cpu',len(rows),sum(r[1] for r in rows),sum(r[2] for r in rows))
    print('first/last perf',rows[0][9:],rows[-1][9:]); print('boot empty swaps, dark samples, first direct us, first lit us',rows[-1][23:27])
    def report(a,b):
        x,y=rows[a],rows[b];delta=[j-i for i,j in zip(x,y)];v=delta[9:];ticks=sum(delta[3:7]);busy=100*(ticks-delta[5])/ticks if ticks>0 and x[2] and y[2] else -1
        delay=max(max(r[7:9]) for r in rows[a:b+1]);elapsed=delta[0]*1000
        print('%5.1f-%5.1f CPU=%3.0f%% main=%4dms'%(x[0]/1000,y[0]/1000,busy,delay),end=' ')
        if not x[1] or not y[1]:print('no kernel sample');return
        print('hit=%4d read/sys,var,write=%.1f,%.1f,%.1f%% lock/sys,var=%.1f,%.1f%% frames=%4d gaps=%3d gap_ms=%4d wait,copy,prep,sync,other=%.1f,%.1f,%.1f,%.1f,%.1f%% wait_major=%d'%(
            v[0],*(k*100/elapsed for k in v[1:6]),v[6],v[7],v[8]/1000,*(100*k/max(1,v[8]) for k in v[9:13]),100*(v[8]-sum(v[9:13]))/max(1,v[8]),v[13]))
    a=0
    for i in range(1,len(rows)):
        if rows[i][0]-rows[a][0]>=10000 or i==len(rows)-1:report(a,i);a=i
    report(0,len(rows)-1)
    if len(rows[0])>=45:
        queue_report(rows)
    if len(rows[0])>=69:
        gallery_report(rows)
    if len(rows[0])>=89:
        stride_report(rows)


def stride_report(rows):
    good=[r for r in rows if r[1]]
    if len(good)<2: return
    print('active CPU counts (0 unknown)',sorted({r[87] for r in good}),
          'max sensor tenths C (0 unknown)',max(r[88] for r in good),
          'min free pages',min(r[86] for r in good))
    for a,b in zip(good,good[1:]):
        if b[83:86]!=a[83:86]:
            print(a[0],b[0],'boot swaps, bottom removed, indirect dark/lit totals',b[82:86])
    print('boot swaps, bottom removed, indirect dark/lit totals',good[-1][82:86])
    if len(good[0])==95:
        from collections import Counter
        print('boot logo holds, periodic pageout bytes/count, periodic commit us, msync errors',good[-1][89:94])
        print('SpringBoard startup main thread hints (255 unavailable)',
              dict(Counter(x[94] for x in good if x[8]>=250 and x[0]<=90000)))
        for a,b in zip(good,good[1:]):
            if b[89]>a[89]: print('boot logo preserved',a[0],b[0],b[89]-a[89])
    print('ms, strategy bytes/calls/async/reused, VNOP_WRITE bytes, pageout bytes/privileged/errors,',
          'Data completed write/read bytes, >=8ms mailbox system count/system us/Data us')
    a=good[0]
    for b in good[1:]:
        if b[0]-a[0]>=10000 or b is good[-1]:
            print(a[0],b[0],*[j-i for i,j in zip(a[69:82],b[69:82])])
            if len(b)==95:
                print('  periodic pageout bytes/count, commit us, msync errors',
                      *[j-i for i,j in zip(a[90:94],b[90:94])])
            a=b


def gallery_report(rows):
    good=[r for r in rows if r[1]]
    if len(good)<2:
        return
    print('long gaps: primary-layer samples, lock us, fence us, cache us',good[-1][65:69])
    for pos,app in enumerate(('SpringBoard','Preferences','backboardd','iconservicesagent','posters')):
        i=45+pos*4
        print(app,'GPU submissions, submit us (includes queue), queue us, timed fence us',good[-1][i:i+4])
        intervals=[(b[i+3]-a[i+3]+b[i+2]-a[i+2],a,b) for a,b in zip(good,good[1:])]
        for wait,a,b in sorted(intervals,key=lambda t:-t[0])[:3]:
            if wait<8000:
                break
            print('  %d-%dms submissions=%d queue=%dus fence=%dus SB_main=%dms' %
                  (a[0],b[0],b[i]-a[i],b[i+2]-a[i+2],b[i+3]-a[i+3],max(b[7:9])))


def queue_report(rows):
    good=[r for r in rows if r[1]]
    if not good:
        print('No queue measurements')
        return
    print('boot totals: pressure signals, forced attempts, commits, push scans',good[-1][29:33])
    for i,name in ((33,'SpringBoard'),(37,'Preferences'),(41,'iconservicesagent')):
        print(name,'read/pagein calls, sys us, Data us, >=8ms',good[-1][i:i+4])
        # Totals are accounted at return, not the instant the request began.
        timed=[(b[i+3]-a[i+3],a,b) for a,b in zip(rows,rows[1:]) if
               a[1] and b[1] and b[i+3]>a[i+3]]
        for slow,a,b in sorted(timed,key=lambda x:-x[0])[:4]:
            print('  %d-%dms slow=%d sys=%dus Data=%dus sys_lock=%dus commits=%d SB_main=%dms' %
                  (a[0],b[0],slow,b[i+1]-a[i+1],b[i+2]-a[i+2],b[13]-a[13],
                   b[31]-a[31],max(b[7:9])))


def contention(rows,start=60000,end=173000):
    """Exploratory bins, with overlapping stalls counted once per sample, not per event."""
    active=[r for r in rows if start<=r[0]<end]
    for lo,hi in ((0,10000),(10000,100000),(100000,2**64)):
        intervals=[(a,b) for a,b in zip(active,active[1:]) if a[1] and b[1] and lo<=b[13]-a[13]<hi]
        print('lock_us >=',lo,'samples',len(intervals),'main >=50ms',sum(max(b[7:9])>=50 for a,b in intervals),
              'long-gap prep us',sum(b[20]-a[20] for a,b in intervals))

if __name__=='__main__':
    rows=parse(Path(sys.argv[1]).read_bytes())
    show(rows)
    contention(rows)
