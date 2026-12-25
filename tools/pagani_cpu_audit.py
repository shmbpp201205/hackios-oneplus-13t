"""Read-only PKX110 evidence from the supplied firmware and the running Android A slot."""
import hashlib,json,re,struct,subprocess,sys
from pathlib import Path
from pagani_dtbo_audit import audit,parse_fdt
from pagani_select_install import SERIAL,read,shell,require

def overlays(data):
    audit(data)
    _,_,_,stride,count,offset,*_=struct.unpack_from('>8I',data)
    watch=re.compile(r'walt|cpufreq|schedutil|cpu-map|capacity-dmips|cpu@|scmi-perf|sched-boost|upmigrate|downmigrate',re.I)
    for i in range(count):
        length,pos=struct.unpack_from('>II',data,offset+i*stride)
        tree=parse_fdt(data[pos:pos+length]);matches=set()
        for node,props in tree.items():
            for key,value in props.items():
                if watch.search(node+' '+key) or (key in ('target-path','compatible') and watch.search(value.decode('ascii','ignore'))):
                    matches.add(node+'/'+key)
        yield sorted(matches)

def main(archive):
    require(shell('getprop ro.product.model')=='PKX110' and shell('getprop ro.boot.slot_suffix')=='_a','PKX110 A slot required')
    evidence={'version':shell('getprop ro.build.display.id')}
    for name in ('dtbo','cpucp_dtb'):
        path='PKX110-Coloros15.0.2.101CN01/'+name+'.img'
        b=subprocess.check_output(['tar','-xOf',archive,path],timeout=90)
        live=read('cat /dev/block/by-name/'+name+'_a',SERIAL)
        require(b and live.startswith(b) and not any(live[len(b):]),'A slot differs from archive '+name)
        evidence[name]=dict(sha256=hashlib.sha256(b).hexdigest(),bytes=len(b),padding=len(live)-len(b))
        if name=='dtbo':evidence['cpu_overlay_matches']=list(overlays(b))
    cmd='''for f in /sys/devices/system/cpu/cpufreq/policy*/walt/* /sys/devices/system/cpu/cpufreq/policy*/{related_cpus,scaling_driver,scaling_governor,scaling_min_freq,scaling_max_freq,cpuinfo_max_freq,scaling_available_frequencies} /dev/cpuset/*/cpus /proc/sys/walt/input_boost/* /proc/sys/walt/sched_{upmigrate,downmigrate,group_upmigrate,group_downmigrate,pipeline_cpus} /sys/devices/system/cpu/cpu[0-7]/cpu_capacity; do if [ -f "$f" ]; then echo "$f" $(cat "$f"); fi; done'''
    evidence['runtime']={k:v for k,_,v in (line.partition(' ') for line in shell(cmd).splitlines())}
    print(json.dumps(evidence,indent=2))
if __name__=='__main__':main(sys.argv[1])
