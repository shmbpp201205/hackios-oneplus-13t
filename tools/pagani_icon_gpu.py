"""A/B the stock K90 Metal profile in the icon renderer alone.

Keep QuartzCore on its measured profile. No Core Image or UIKit code is
changed. Only static event numbers (no graph labels or shader data) enter
the diagnostic log. A failure always returns to the caller as before.
"""
from pathlib import Path
import sys
from pagani_palette import replace


def configure(src,diagnostic):
    device=src/"annibalemetal_device.inc"
    where='\t\tprofile = 4;\n\t\tif (sysctlbyname("kern.bootargs",'
    replace(device,where,'''		profile = 4;
		if (strcmp(getprogname(),"iconservicesagent") && sysctlbyname("kern.bootargs",''')
    if not diagnostic:
        return
    main=src/"annibalemetal.m"
    marker='static void\nrw_print(const char *fmt, ...)\n{'
    replace(main,marker,r'''static void pkx_ci_stage(unsigned n)
{
    static unsigned seen;
    if (n>=31 || strcmp(getprogname(),"iconservicesagent") ||
        (__atomic_fetch_or(&seen,1u<<n,__ATOMIC_RELAXED)&(1u<<n))) return;
    char line[48];
    int len=snprintf(line,sizeof(line),"PKX-ART ci %u,%u\n",(unsigned)getpid(),n);
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        if (len>0 && len<(int)sizeof(line)) (void)write(fd,line,(size_t)len);
        close(fd);
    }
}
'''+marker)
    marker='\t\trw_print("feature profile %lu,'
    replace(device,marker,'\t\tif (profile==4) pkx_ci_stage(0);\n'+marker)
    stitch=src/"annibalemetal_stitch.inc"
    for token,event in [('if (rw_stitch_dump_begin("newLibraryWithStitchedDescriptor:error:"))',1),
                        ('NSString *why = [NSString stringWithFormat:@"stitched function %@: the output "',2),
                        ('[function release];\n\t\t\tif (error != NULL)',3),
                        ('[made addObject:function];',4)]:
        replace(stitch,token,f'pkx_ci_stage({event});\n\t'+token)
    caps=src/"annibalemetal_device_caps.inc"
    for token,event in [('BOOL valid = rw_stitched_nodes(function, &graph, scratch, &kernel);',5),
                        ('static unsigned compute_refused_logged;',6),
                        ('static unsigned compute_created_logged;',7)]:
        replace(caps,token,f'pkx_ci_stage({event});\n\t\t'+token)
    marker='rw_linked_free(scratch);\n\t} else {\n\t\tif (![function respondsToSelector:bitcode])'
    replace(caps,marker,'pkx_ci_stage(compute ? 8 : 9);\n\t\t'+marker)
    reflect=src/"annibalemetal_function_reflection.inc"
    for token,event in [('NSData *module = [self respondsToSelector:sel_getUid("bitcodeData")]',10),
                        ('if (arguments != nil && why == nil) {',11)]:
        replace(reflect,token,token+'\n\t\tpkx_ci_stage(11);' if event==11 else 'pkx_ci_stage(10);\n\t'+token)


if __name__=="__main__":
    configure(Path(sys.argv[1]),sys.argv[2]=="diagnostic")
