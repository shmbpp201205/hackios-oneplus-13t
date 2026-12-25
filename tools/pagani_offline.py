from pagani_dual_plan import BACKUP

def instrument(p,mode,edit):
    base=BACKUP/'dual128'
    h,m=[(base/n).read_bytes() for n in ('primary.bin','secondary.bin')]
    assert mode in ('probe','migrate')
    old=''.join('static const uint8_t old_'+name+'[]={'+','.join(map(str,data))+'};\n' for name,data in [('primary',h[4096:8192]),('backup',m[-4096:]),('table',m[:4096])])
    edit(p,'static void ufs_partitions(struct ufs_unit *unit)',old+'static void ufs_partitions(struct ufs_unit *unit)')
    edit(p,'if (unit->lun || bs!=4096', '''if (unit->lun || bs!=4096 || unit->media.last_block!=124186623ULL || !bytes_same(b,old_primary,4096)) return;
    if (ufs_read_blocks(&unit->bio,1,124186623ULL,bs,b)!=EFI_SUCCESS || !bytes_same(b,old_backup,4096) ||
        ufs_read_blocks(&unit->bio,1,124186619ULL,bs,b)!=EFI_SUCCESS || !bytes_same(b,old_table,4096) ||
        ufs_read_blocks(&unit->bio,1,2,bs,b)!=EFI_SUCCESS || !bytes_same(b,old_table,4096)) return;
    for (unsigned i=0;i<8;i++) puts_("PKX128 MATCHED BOTH OLD GPT COPIES\\n");
    return;
    if (unit->lun || bs!=4096''')
    edit(p,'\tufs_start();','\tufs_start();\n\trt_reset_system(0,0,0,NULL);')

    if mode=='migrate':
        from pagani_dual_efi import expected,out,tools
        import json
        checks=json.loads((out/'checks.json').read_bytes())
        assert len(checks)==260 and checks[0][:2]==[4020972,512] and checks[1][0]==90631936
        assert all(a+b==c for (a,b,_),(c,_,_) in zip(checks[1:256],checks[2:257]))
        assert sum(b for a,b,_ in checks[1:257])*4096==17167732736
        assert [x[:2] for x in checks[257:]]==[[96923392,285],[96951345,8],[96951355,24]]
        defs='static const uint32_t checks[][3]='+json.dumps(checks).replace('[','{').replace(']','}')+';\n'
        target=dict(expected())
        for key,sector in [('primary',h[4096:8192]),('backup',m[-4096:])]:
            defs+='static const uint8_t new_'+key+'[]={'+','.join(map(str,target[key]+sector[92:]))+'};\n'
        edit(p,'static void ufs_partitions(struct ufs_unit *unit)',defs+(tools/'pagani_offline.inc').read_text()+'\nstatic void ufs_partitions(struct ufs_unit *unit)')
        edit(p,'pkx_cdb(pkx_ready,lun,cdb,cdb_len,bytes)', '''!lun && cdb_len==10 && bytes==4096 && cdb[0]==0x2a && !cdb[1] && !cdb[6] && !cdb[7] && cdb[8]==1 && !cdb[9] &&
        be32(cdb+2)==(uint32_t)pkx_ready && (pkx_ready==1 || pkx_ready==2 || pkx_ready==124186619 || pkx_ready==124186623)''')
        edit(p,'    return;\n    if (unit->lun || bs!=4096','    migrate(unit);\n    return;\n    if (unit->lun || bs!=4096')
        edit(p,'OpenDuet / read-only storage','OpenDuet / offline migration')
