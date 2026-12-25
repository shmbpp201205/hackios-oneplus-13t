/* Called under the existing console line lock. Fixed numeric records only.
 * Published rows never change. Readers copy out without taking that lock. */
#pragma once
#define PKX_GLIDE 1
#define PKX_TEMPO 1
#define PKX_EVENT_ROWS 448u
static inline int pkx_event_uint(const char **s, uint32_t *out)
{
    const char *p=*s;
    uint64_t v=0;
    if (*p<'0' || *p>'9') return 0;
    do {
        if (p-*s>=10) return 0;
        v=v*10u+(unsigned)(*p++-'0');
        if (v>0xffffffffu) return 0;
    } while (*p>='0' && *p<='9');
    *s=p; *out=(uint32_t)v;
    return 1;
}
static inline int pkx_event_parse(const char *line,uint32_t row[8])
{
    if (__builtin_strncmp(line,"PKX-",4)) return 0;
    static const struct { const char *prefix; unsigned length,fields; } types[]={
        {"ART load ",9,2},{"ART active ",11,3},{"ART pulse ",10,2},
        {"ART cost ",9,6},{"GAL beat ",9,5},{"GAL slow ",9,5},
        {"ART early ",10,1},{"ART warm ",9,6},{"WALL format ",12,2},{"WALL used ",10,2},
        {"ART launch ",11,5},{"GAL done ",9,4},
        {"GAL stop ",9,6},{"WALL sid ",9,6},{"WALL flow ",10,5},
        {"GAL wait ",9,6},{"WALL pipe ",10,4},{"GAL site ",9,6},
#ifdef PKX_TEMPO
        {"MTL span ",9,6},{"MTL work ",9,6},{"MTL pool ",9,6},{"MTL build ",10,6},
#ifdef PKX_GLIDE
        {"MTL read ",9,6},{"MTL state ",10,6},{"MTL seed ",9,6},{"MTL late ",9,6},
#ifdef PKX_DAWN
        {"WALL png ",9,5},
#endif
#endif
#endif
    };
    const char *p=line+4;
    unsigned i=0;
    for (;i<sizeof(types)/sizeof(types[0]);i++)
        if (!__builtin_strncmp(p,types[i].prefix,types[i].length)) break;
    if (i==sizeof(types)/sizeof(types[0])) return 0;
    p+=types[i].length;
    row[0]=i+1;
    if (i==8 || i==9) {
        static const char *const clients[]={"SpringBoard","Preferences","PosterBoard",
                                             "CollectionsPoster","MercuryPosterExtension",
                                             "AegirPoster","WeatherPoster"};
        for (unsigned c=0;c<sizeof(clients)/sizeof(clients[0]);c++) {
            const char *q=clients[c], *r=p;
            while (*q && *q==*r) { ++r; ++q; }
            if (*q || __builtin_strncmp(r," v=",3)) continue;
            r+=3;
            row[1]=c;
            return pkx_event_uint(&r,&row[2]) && row[2]<=3 && !*r;
        }
        return 0;
    }
    for (unsigned j=0;j<types[i].fields;j++) {
        if (j) {
            static const char *const warm[]={""," ","/"," bytes="," start="," ms="};
            const char *sep=i==7 ? warm[j] : " ";
            while (*sep) if (*p++!=*sep++) return 0;
        }
        if (!pkx_event_uint(&p,&row[j+1])) return 0;
    }
    if (i==14) {
        /* Keep the three instantaneous wait counts and all timing fields.
         * The refresh totals remain in the original EFI line. */
        uint32_t v[5];
        for (unsigned k=0;k<5;k++)
            if (*p++!=' ' || !pkx_event_uint(&p,&v[k])) return 0;
        if (!row[1] || !row[2] || row[2]>360000 || !row[3] ||
            v[0]>1023 || v[1]>1023 || v[2]>1023) return 0;
        row[6]=v[0] | (v[1]<<10) | (v[2]<<20);
    }
    if (i==12 && (!row[1] || row[1]>6 || !row[2] || row[3]>127)) return 0;
    if (i==13 && !row[1]) return 0;
    if ((i==11 || i==15 || i==17) && !row[1]) {
#ifdef PKX_DAWN
        if (!row[2] || row[3]<45000 || row[3]>90000) return 0;
        if (i==11 && (row[4]<row[3]+750 || row[4]>285000)) return 0;
#else
        return 0;
#endif
    }
    if (i==15 && (row[1]>4 || !row[2] || !row[3] || row[3]>285000 ||
                  row[4]>254 || row[5]>127 || row[6]>360000)) return 0;
    if (i==16 && !row[1]) return 0;
    if (i==17) {
        if (row[1]>4 || !row[2] || !row[3] || row[3]>285000 || !row[4]) return 0;
        unsigned ended=0;
        for (unsigned j=0;j<12;j++) {
            unsigned id=(row[4+j/4]>>(8*(j%4)))&255u;
#ifdef PKX_TEMPO
            if (id>64 || (ended && id)) return 0;
#else
            if (id>32 || (ended && id)) return 0;
#endif
            if (!id) ended=1;
        }
    }
#ifdef PKX_TEMPO
#ifdef PKX_DAWN
    if (i==26)
        return row[1] && row[2]<=3 && row[3] && row[3]<=90000 && row[5]<=1 &&
               ((!row[4] && !row[5]) || (row[4]>=row[3] && row[4]<=285000)) && !*p;
#endif
    if (i>=18) {
        /* Low two bits identify the measured role. Keep pid across restarts. */
        if (!(row[1]>>2) || ((row[1]&3u)!=1 && (row[1]&3u)!=2) ||
            !row[2] || row[2]>285000 || (i==20 && row[4]>row[3])) return 0;
    }
#endif
    return !*p;
}
