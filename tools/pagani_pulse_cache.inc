/* One optional writer. The packed byte array owns the graph, both modules and
 * the key. No encoder, device or Objective-C reference crosses this boundary. */
static unsigned pkx_cache_visible, pkx_cache_failed;
static unsigned pkx_cache_bytes,pkx_cache_jobs;
#define PKX_CACHE_BYTES (4u<<20)
#define PKX_CACHE_JOBS 96u

static bool pkx_cache_known(const unsigned char *key)
{
    unsigned count=__atomic_load_n(&pkx_cache_visible,__ATOMIC_ACQUIRE);
    if (__atomic_load_n(&pkx_cache_failed,__ATOMIC_RELAXED) ||
        count>=RW_HARVEST_MAX_RECORDS) return true;
    /* Published key slots are immutable for the lifetime of the process. */
    for (unsigned i=0;i<count;i++)
        if (!memcmp(rw_harvest_keys[i],key,CC_SHA256_DIGEST_LENGTH)) return true;
    return false;
}

static void pkx_cache_write(uint8_t *record,uint32_t length)
{
    if (!rw_harvest_ready) {
        rw_harvest_ready=true;
        rw_harvest_open();
        if (!rw_harvest_off)
            __atomic_store_n(&pkx_cache_visible,rw_harvest_nkeys,__ATOMIC_RELEASE);
    }
    if (!rw_harvest_off && !pkx_cache_known(record+8)) {
        uint32_t checksum=rw_harvest_fnv1a(record,length-4);
        memcpy(record+length-4,&checksum,4);
        size_t written=0;
        while (written<length) {
            ssize_t n=write(rw_harvest_fd,record+written,length-written);
            if (n<0 && errno==EINTR) continue;
            if (n<=0) {
                rw_harvest_off=true;
                break;
            }
            written+=(size_t)n;
        }
        if (!rw_harvest_off) {
            memcpy(rw_harvest_keys[rw_harvest_nkeys++],record+8,CC_SHA256_DIGEST_LENGTH);
            __atomic_store_n(&pkx_cache_visible,rw_harvest_nkeys,__ATOMIC_RELEASE);
        }
    }
    if (rw_harvest_off) __atomic_store_n(&pkx_cache_failed,1,__ATOMIC_RELEASE);
}

static bool pkx_cache_reserve(uint32_t length)
{
    if (!length || length>PKX_CACHE_BYTES) return false;
    if (__atomic_fetch_add(&pkx_cache_jobs,1,__ATOMIC_RELAXED)<PKX_CACHE_JOBS) {
        if (__atomic_fetch_add(&pkx_cache_bytes,length,__ATOMIC_RELAXED)<=PKX_CACHE_BYTES-length)
            return true;
        __atomic_fetch_sub(&pkx_cache_bytes,length,__ATOMIC_RELAXED);
    }
    __atomic_fetch_sub(&pkx_cache_jobs,1,__ATOMIC_RELAXED);
    return false;
}

static void pkx_cache_return(uint8_t *record,uint32_t length)
{
    free(record);
    __atomic_fetch_sub(&pkx_cache_bytes,length,__ATOMIC_RELAXED);
    __atomic_fetch_sub(&pkx_cache_jobs,1,__ATOMIC_RELAXED);
}

static void pkx_cache_enqueue(uint8_t *record,uint32_t length)
{
    static dispatch_once_t once;
    static dispatch_queue_t writer;
    dispatch_once(&once,^{
        dispatch_queue_attr_t attr=dispatch_queue_attr_make_with_qos_class(
            DISPATCH_QUEUE_SERIAL,QOS_CLASS_UTILITY,0);
        writer=dispatch_queue_create("annibale.metal.cache.writer",attr);
    });
    if (!writer) {
        pkx_cache_return(record,length);
        return;
    }
    dispatch_async(writer,^{
        pkx_cache_write(record,length);
        pkx_cache_return(record,length);
    });
}
