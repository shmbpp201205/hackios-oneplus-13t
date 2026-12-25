/* Callback API only. Bound descriptor retention on a busy launch. The
 * inline path remains available if a descriptor cannot be snapshotted. */
static dispatch_queue_t pkx_pipeline_queue;
static unsigned pkx_pipeline_pending,pkx_pipeline_sent,pkx_pipeline_inline,pkx_pipeline_done;

static void pkx_pipeline_stats(void *unused)
{
    (void)unused;
    char line[96];
    int n=snprintf(line,sizeof line,"PKX-WALL pipe %d %u %u %u\n",getpid(),
        __atomic_load_n(&pkx_pipeline_sent,__ATOMIC_RELAXED),
        __atomic_load_n(&pkx_pipeline_done,__ATOMIC_RELAXED),
        __atomic_load_n(&pkx_pipeline_inline,__ATOMIC_RELAXED));
    if (n<=0 || n>=(int)sizeof line) return;
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { (void)write(fd,line,(size_t)n); close(fd); }
}

static id pkx_pipeline_snapshot(id descriptor)
{
    const char *name=getprogname();
    if (!name || (!pkx_flow_resources(name) && strcmp(name,"backboardd")) ||
        ![descriptor isKindOfClass:[MTLRenderPipelineDescriptor class]] ||
        ![descriptor respondsToSelector:@selector(copyWithZone:)]) return nil;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        dispatch_queue_attr_t attr=dispatch_queue_attr_make_with_qos_class(
            DISPATCH_QUEUE_SERIAL,QOS_CLASS_USER_INITIATED,0);
        pkx_pipeline_queue=dispatch_queue_create("annibale.metal.pipeline.signal",attr);
        for (int i=1;i<=61;i+=30)
            dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,i*(int64_t)NSEC_PER_SEC),
                dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),NULL,pkx_pipeline_stats);
    });
    if (!pkx_pipeline_queue) return nil;
    if (__atomic_fetch_add(&pkx_pipeline_pending,1,__ATOMIC_RELAXED)<8) {
        id snapshot=[descriptor copy];
        if (snapshot && snapshot!=descriptor) {
            __atomic_fetch_add(&pkx_pipeline_sent,1,__ATOMIC_RELAXED);
            return snapshot;
        }
        [snapshot release];
    }
    __atomic_fetch_sub(&pkx_pipeline_pending,1,__ATOMIC_RELAXED);
    __atomic_fetch_add(&pkx_pipeline_inline,1,__ATOMIC_RELAXED);
    return nil;
}

static void pkx_pipeline_finished(void)
{
    __atomic_fetch_add(&pkx_pipeline_done,1,__ATOMIC_RELAXED);
    __atomic_fetch_sub(&pkx_pipeline_pending,1,__ATOMIC_RELAXED);
}
