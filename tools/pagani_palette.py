"""Bounded diagnostics for the stock icon renderer. Preserve normal errors."""
from pathlib import Path
import sys


def replace(src, old, new):
    text = src.read_text()
    if text.count(old) != 1:
        raise ValueError((src.name, old))
    src.write_text(text.replace(old, new))


def configure(src,studio=False):
    where = "static void\nrw_print(const char *fmt, ...)\n{"
    replace(src / "annibalemetal.m", where, r'''
/* No dynamic message arguments or object addresses in the return log.
 * Report each format once, up to eight distinct warnings per client. */
static void pkx_stock_warning(const char *fmt)
{
    const char *name=getprogname();
    unsigned client=name && !strcmp(name,"iconservicesagent") ? 1 :
                    name && !strcmp(name,"SpringBoard") ? 2 :
                    name && !strcmp(name,"Preferences") ? 3 : 0;
    if (!client || !fmt || !(strstr(fmt,"refus") || strstr(fmt,"failed") ||
        strstr(fmt,"unavailable") || strstr(fmt,"AIRFAIL begin") || strstr(fmt,"could not") ||
        strstr(fmt,"unsupported") || strstr(fmt,"not implemented") || strstr(fmt,"cannot") ||
        strstr(fmt,"did not") || strstr(fmt,"would not") || strstr(fmt,"unknown") ||
        strstr(fmt,"does not") || strstr(fmt,"not support"))) return;
    static const char *seen[8];
    for (unsigned i=0;i<8;i++) {
        const char *prior=NULL;
        if (!__atomic_compare_exchange_n(&seen[i],&prior,fmt,0,__ATOMIC_RELAXED,__ATOMIC_RELAXED)) {
            if (prior==fmt) return;
            continue;
        }
        char line[145];
        int n=snprintf(line,sizeof line,"PKX-FX warning %u,%u %.90s",client,i,fmt);
        if (n<=0 || n+1>=(int)sizeof line) break;
        for (int j=0;j<n;j++) if (line[j]<32 || line[j]>=127) line[j]=' ';
        line[n++]='\n';
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) { (void)write(fd,line,(size_t)n); close(fd); }
        break;
    }
}
''' + where + '\n\tpkx_stock_warning(fmt);')
    replace(src / "annibalemetal_commandbuffer.inc",
            '!strcmp(getprogname(),"MercuryPosterExtension")',
            '''!strcmp(getprogname(),"MercuryPosterExtension") ||
        !strcmp(getprogname(),"iconservicesagent") || !strcmp(getprogname(),"Preferences")''')
    anchor = 'unsigned this_commit = ++commit_count;'
    replace(src / "annibalemetal_commandbuffer_submit.inc", anchor, anchor + r'''
    if ((this_commit==1 || this_commit==32 || this_commit==128 || this_commit==512) &&
        (!strcmp(getprogname(),"iconservicesagent") || !strcmp(getprogname(),"Preferences"))) {
        char line[80];
        int n=snprintf(line,sizeof line,"PKX-FX work %u,%u,%u\n",
            !strcmp(getprogname(),"Preferences")?3:1,(unsigned)getpid(),this_commit);
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            if (n>0 && n<(int)sizeof line) (void)write(fd,line,(size_t)n);
            close(fd);
        }
    }''')
    if studio:
        # Retain the existing unimplemented-method diagnostics. Name the SPI
        # only, with no arguments or app data. Prewarm harvesting is optional.
        replace(src / "annibalemetal.m","if (!client || !fmt || !(",
                'if (!client || !fmt || strstr(fmt,"prewarm harvest:") || !(')
        anchor=r'rw_print("texture layout selector %s is not implemented\n", sel_getName(invocation.selector));'
        replace(src / "annibalemetal_texture_layout.inc",anchor,anchor+r'''
    static unsigned count;
    if (!strcmp(getprogname(),"SpringBoard") && !__atomic_exchange_n(&count,1,__ATOMIC_RELAXED)) {
        char line[172];
        int n=snprintf(line,sizeof line,"PKX-FX warning layout %lu %.127s\n",
          (unsigned long)length,sel_getName(invocation.selector));
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            if (n>0 && n<(int)sizeof line) (void)write(fd,line,(size_t)n);
            close(fd);
        }
    }''')
        replace(src / "annibalemetal_commandbuffer_submit.inc",
                "(this_commit==1 || this_commit==32 || this_commit==128 || this_commit==512)",
                "(this_commit==1 || this_commit==512)")


if __name__ == "__main__":
    configure(Path(sys.argv[1]),sys.argv[2:]==["2"])
