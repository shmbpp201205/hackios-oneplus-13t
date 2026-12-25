"""Build isolated PKX110 one-shot OpenDuet and EFI loader. Never install to a device."""
import os, json, shutil, struct, tempfile, uuid, zlib, subprocess
from pathlib import Path
from pagani_pack import project, repo, duet
from pagani_dual_plan import B, plan, BACKUP

tools=project/'tools'
out=project/'private/ios27-24B119/build/full-128/dual-lab'

mode=os.getenv('PKX_STAGE','lab')
if mode not in ('lab','direct','diagnostic','fastcrc','resources','latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn','probe','migrate'): raise ValueError(mode)
if mode!='lab': out=out.with_name('dual-'+mode)

def expected():
    base=BACKUP/'dual128'
    h,m=[(base/n).read_bytes() for n in ('primary.bin','secondary.bin')]
    ref=json.loads((BACKUP/'snapshot.json').read_bytes())['gpt']['sda']
    parts=plan(h,m,124186624,ref)['partitions']
    table=bytearray(h[2*B:3*B])
    disk=uuid.UUID(bytes_le=h[B+56:B+72])
    for i,p in enumerate(parts,14):
        off=i*128
        if i>14:
            table[off:off+16]=uuid.UUID('0fc63daf-8483-4772-8e79-3d69d8477de4').bytes_le
            table[off+16:off+32]=uuid.uuid5(disk,'PKX110/'+p['name']).bytes_le
            name=p['name'].encode('utf-16le')
            table[off+56:off+56+len(name)]=name
        struct.pack_into('<QQ',table,off+32,p['first_lba'],p['last_lba'])
    yield 'table',table
    for name,header in [('primary',h[B:B+92]),('backup',m[-B:][:92])]:
        d=bytearray(header)
        struct.pack_into('<I',d,88,zlib.crc32(table))
        struct.pack_into('<I',d,16,0)
        struct.pack_into('<I',d,16,zlib.crc32(d))
        yield name,d

def edit(p,old,new):
    s=p.read_text()
    if s.count(old)!=1: raise ValueError((p,old))
    p.write_text(s.replace(old,new))

def build(tmp):
    out.mkdir(exist_ok=True,parents=True)
    header=''.join('static const uint8_t pkx_'+name+'[]={'+','.join(map(str,data))+'};\n' for name,data in expected())
    shim=tmp/'shim'
    shutil.copytree(duet.SOURCE,shim)
    flags=['-DHAKIOS_PAGANI_'+s for s in ('ONLY','XNU_TEST','NO_SCANOUT','PANEL_COPY','LIVE','ENDURANCE','AUDIO','DSU_TEST')]
    flags+=['-I'+str(tools)]
    p=shim/'OpenDuet.c'
    edit(p,'#define UFS_WRITES      0',header+'''#include "pagani_dual_menu.h"
static int pkx_ready;
#define UFS_WRITES pkx_ready''')
    edit(p,'if (!resume && !read)', '''int write_ok=dir==UFS_OUT && data && bytes<=UFS_BOUNCE && pkx_cdb(pkx_ready,lun,cdb,cdb_len,bytes);
    int sync=pkx_ready && !lun && cdb_len==10 && dir==UFS_NONE && !data && !bytes &&
        bytes_same(cdb,"\\x35\\0\\0\\0\\0\\0\\0\\0\\0\\0",10);
    if (!resume && !read && !write_ok && !sync)''')
    edit(p,'uint32_t header_size = le32(b + 12)', '''if (unit->lun || bs!=4096 || unit->media.last_block!=124186623ULL || !bytes_same(b,pkx_primary,92)) return;
    if (ufs_read_blocks(&unit->bio,1,124186623ULL,bs,b+4096)!=EFI_SUCCESS || !bytes_same(b+4096,pkx_backup,92) ||
        ufs_read_blocks(&unit->bio,1,124186619ULL,bs,b+4096)!=EFI_SUCCESS || !bytes_same(b+4096,pkx_table,4096)) return;
    uint32_t header_size = le32(b + 12)''')
    edit(p,'for (uint32_t i = 0; i < count && ufs_part_count', '''if (bytes!=4096 || !bytes_same(b,pkx_table,4096)) return;
    pkx_ready=1;
    for (uint32_t i = 0; i < count && ufs_part_count''')
    edit(p,'part->media.logical = 1;', 'part->media.logical = 1;\n        part->media.read_only = i!=16 || !pkx_ready;')
    if mode=='lab':
        edit(p,'void duet_main(const uint8_t *dtb, uint8_t *base)\n{','#include "pagani_dual_menu.inc"\nvoid duet_main(const uint8_t *dtb, uint8_t *base)\n{')
        edit(p,'\ttables_build(dtb);','\ttables_build(dtb);\n\tpkx_menu();')
        edit(p,'\tufs_start();','\tufs_start();\n\tif (!pkx_ready) rt_reset_system(0,0,0,NULL);')
        edit(p,'OpenDuet / read-only storage','OpenDuet / dual lab')
    else:
        flags+=['-DPAGANI_TRIAL_ID="pkx-'+mode+'-128"']
        for name in ('root-phone.apfs','var-apfs.tmpl'):
            if mode in ('resources','latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn') and name=='root-phone.apfs':continue
            shutil.copyfile(out.with_name('dual-lab')/name,out/name)
        if mode in ('direct','diagnostic','fastcrc','resources','latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
            edit(p,'\tufs_start();','\tufs_start();\n\tif (!pkx_ready) rt_reset_system(0,0,0,NULL);')
            edit(p,'OpenDuet / read-only storage','OpenDuet / independent APFS')
        else:
            from pagani_offline import instrument
            instrument(p,mode,edit)
    duet.SOURCE=shim
    duet.FLAGS.extend(flags)
    duet.build(out/'OpenDuet-one-shot.bin')
    print(duet.warnings)
    boot=tmp/'boot'
    shutil.copytree(repo/'arch/arm64/boot',boot)
    src=boot/'src'
    if mode=='stride':
        # Do not substitute a prime core if firmware kept an expected core online.
        anchor='uint64_t mpidr = pagani_cpus[core];'
        edit(src/'run.c',anchor,'if (core >= 6) continue;\n\t\t\t\t'+anchor)
    edit(boot/'loader.c','#include "src/dsu_place.c"',header.splitlines()[0]+'\nstatic int dsu_find(efi_block_io **data) { (void)data; return 0; }\n#include "pagani_dual_layout.h"')
    p=src/'ufs_service.c'
    s=p.read_text()
    edit(p,s[s.index('static struct {',s.index('block_start(void)')):s.index('uint64_t nunits = 0;')],'')
    s=p.read_text()
    a=s.index('#ifndef HAKIOS_PAGANI_DSU_TEST',s.index('block_start(void)'))
    b=s.index('hc_refused_reads = 0;',a)
    edit(p,s[a:b], 'block_enabled=0;\n'+(tools/'pagani_dual_storage.inc').read_text())
    edit(p,'block_shared.write_first = BLOCK_WRITE_FIRST;', 'block_shared.write_first = 0;')
    s=p.read_text()
    a=s.index('} else if ((int)part == block_dsu_part)')
    b=s.index('if ((block_part_kept[part].flags',a)
    edit(p,s[a:b],'} else if (op == BLOCK_OP_WRITE) {\n            ')
    edit(p,'#endif\n\t\t} else if (op == BLOCK_OP_READ)', '\t\t} else if (op == BLOCK_OP_READ)')
    edit(p,'lba < BLOCK_WRITE_FIRST','!pkx_data_write(&block_shared,part,lba*4096,bytes)')
    if mode=='same':
        edit(p,'static void\nblock_poll(void)',(tools/'pagani_same.inc').read_text()+'\nstatic void\nblock_poll(void)')
        s=p.read_text();a=s.index('s = bio->write_blocks(');b=s.index('block_write_bytes += bytes;',a)+len('block_write_bytes += bytes;')
        b=s.index('}',b)+1
        edit(p,s[a:b],'''int same=pkx_same_data(bio,lba,bytes,want);
                if (same<0) s=EFI_ERROR_BIT|7;
                else if (same) s=0;
                else {
'''+s[a:b]+'''
                    if (EFI_ERROR(s)) pkx_check_disabled=1;
                }''')
        edit(src/'run.c','print("ufs: %d writes into darwin,', 'print("PKX duplicate checks=%d equal=%d saved=%d changed=%d off=%d\\n",pkx_checked,pkx_equal,pkx_saved,pkx_changed,(uint64_t)pkx_check_disabled);\n        print("ufs: %d writes into darwin,')
    p=src/'run.c'
    edit(p,'hc_requested || block_write_requested || block_probe_requested','hc_requested || ufs_requested!=2 || block_probe_requested')
    edit(p,'block_shared.parts != 1 || block_dsu_part != 0','!pkx_layout(&block_shared) || block_dsu_part != -1')
    edit(p,'block_dsu_part!=0 ||\n\t    block_shared.parts!=1 || block_shared.write_part_plus_one!=0','!pkx_layout(&block_shared)')
    p=src/'othercore_start.c'
    s=p.read_text().replace('|| block_writes)', '|| block_writes_refused)').replace('!block_writes &&','!block_writes_refused &&').replace('!block_writes)', '!block_writes_refused)')
    p.write_text(s)
    if mode in ('stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
        anchor=r'print("pagani: 325s host deadline\n");'
        edit(p,anchor,r'''print("PKX stop time=%d budget=%d beat_age=%d live=%d wdt=%d io_fail=%d refused=%d\n",
                seconds_since(started),budget,seconds_since(last_beat_at),(uint64_t)(live!=0),
                (uint64_t)wdt_armed,(uint64_t)block_shared.answer.failed,(uint64_t)block_writes_refused);
            '''+anchor)
    if mode in ('fastcrc','resources','latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
        survey=src/'ufs_survey.c'
        text=survey.read_text();a=text.index('ufs_crc32(const uint8_t *p, uint64_t n)');b=text.index('\n}',a)+2
        edit(survey,text[a:b],(tools/'pagani_crc.inc').read_text())
    if mode in ('diagnostic','fastcrc','resources','latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
        edit(src/'logstore.c','hal+=line_has(s,len,',r'''static unsigned diag_bytes;
            if (diag_bytes<6200 && len<230 && (line_has(s,len,"apfs-rw:") || line_has(s,len,"data volume") ||
                line_has(s,len,"SpringBoard[") || line_has(s,len,"LaunchServices") || line_has(s,len,"lsd[") ||
                line_has(s,len,"hakios: crash ") || line_has(s,len,"PAGANI-APP SpringBoard") || line_has(s,len,"PAGANI-UI"))) {
                for (unsigned q=0;q<len;q++) put_char(s[q]);
                diag_bytes+=len;
            }
            hal+=line_has(s,len,''')
        edit(src/'othercore_start.c','pagani_observe(seconds_since(started));','''pagani_observe(seconds_since(started));
                print("Data writes=%d bytes=%d served=%d\\n",(uint64_t)block_writes,(uint64_t)block_write_bytes,(uint64_t)block_shared.answer.served);''')
    if mode in ('gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
        import pagani_gallery
        pagani_gallery.journal(src/'logstore.c',edit,early=mode in ('early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'))
        if mode in ('flow','signal','pulse','tempo','glide','dawn'):
            edit(src/'logstore.c','if (HAS("PKX-WALL draw ") ||',
                 'if (HAS("PKX-WALL flow ") || HAS("PKX-WALL draw ") ||')
    flags+=['-DPAYLOAD_MAX_SIZE=0x05000000ULL']+['-DHAKIOS_PAGANI_'+x for x in ('GX_CLIENTS','HOME','TEXTURE','PACE','BLUR','WALL','GRID','ART','DRAM','BACKING','CHAIN')]
    obj=tmp/'loader.obj'
    subprocess.run(['clang','--target=aarch64-unknown-windows','-ffreestanding','-fno-builtin','-fno-stack-protector','-fshort-wchar','-mgeneral-regs-only','-O1','-Wall','-Wno-unused-function','-I',repo/'build/boards','-DPAYLOAD_BASE=0xE8000000ULL',*flags,'-c',boot/'loader.c','-o',obj],check=True)
    subprocess.run(['lld-link','/subsystem:efi_application','/entry:efi_main','/nodefaultlib','/base:0xA1000000','/Brepro','/out:'+str(out/'loader.efi'),obj],check=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d: build(Path(d))
