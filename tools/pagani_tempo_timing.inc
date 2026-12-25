/* Sample these two roles on the existing stall watch thread. The commit
 * and completion counters share rw_timing_lock. No I/O under either lock. */
struct pkx_metal_window {
    uint64_t commits,encode,refresh,flush,front,fence,draw,uploads,hits,selected,full;
};
static struct pkx_metal_window pkx_mtl;

static unsigned pkx_mtl_bound(uint64_t value)
{
    return value>UINT32_MAX ? UINT32_MAX : (unsigned)value;
}

static void pkx_mtl_line(int fd,const char *kind,unsigned token,unsigned end,
                         uint64_t a,uint64_t b,uint64_t c,uint64_t d)
{
    char line[112];
    int n=snprintf(line,sizeof line,"PKX-MTL %s %u %u %u %u %u %u\n",kind,token,end,
        pkx_mtl_bound(a),pkx_mtl_bound(b),pkx_mtl_bound(c),pkx_mtl_bound(d));
    if (n>0 && n<(int)sizeof line) (void)write(fd,line,(size_t)n);
}

static void pkx_mtl_sample(uint64_t now)
{
    static unsigned last;
    if (now>285000000 || now/10000000<=last) return;
    last=(unsigned)(now/10000000);
    const char *name=getprogname();
    if (!name) return;
    unsigned role=!strcmp(name,"backboardd") ? 1u : !strcmp(name,"iconservicesagent") ? 2u : 0u;
    if (!role) return;
    unsigned token=((unsigned)getpid()<<2)|role;
    unsigned end=(unsigned)(now/1000);
    pthread_mutex_lock(&rw_timing_lock);
    struct pkx_metal_window s=pkx_mtl;
    pkx_mtl=(struct pkx_metal_window){0};
    pthread_mutex_unlock(&rw_timing_lock);
    uint64_t compile=rw_ticks_us(__atomic_exchange_n(&pkx_create_ticks,0,__ATOMIC_RELAXED));
    unsigned builds[4],any=0;
    for (unsigned i=0;i<4;i++) {
        builds[i]=__atomic_exchange_n(&pkx_builds[i],0,__ATOMIC_RELAXED);
        any|=builds[i];
    }
    if (!s.commits && !s.fence && !compile && !any) return;
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd<0) return;
    pkx_mtl_line(fd,"span",token,end,s.commits,s.encode,s.refresh,s.flush);
    pkx_mtl_line(fd,"work",token,end,s.front,s.fence,compile,s.draw);
    pkx_mtl_line(fd,"pool",token,end,s.uploads,s.hits,s.selected,s.full);
    if (any) pkx_mtl_line(fd,"build",token,end,builds[0],builds[1],builds[2],builds[3]);
    close(fd);
}
