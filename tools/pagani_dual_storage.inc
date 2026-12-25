/* The OpenDuet instance only publishes partitions on the verified LUN 0. */
    block_dsu_part = block_write_part = -1;
    if (EFI_ERROR(BS->locate_handle_buffer(ByProtocol,&part_guid,NULL,&count,&handles))) return;
    for (unsigned k=0;k<2;k++) {
        struct loader_block_part *bp=&block_shared.part[k];
        efi_block_io *selected=NULL;
        for (uint64_t i=0;i<count;i++) {
            efi_partition_info *info;
            efi_block_io *bio;
            efi_device_path *dp;
            if (EFI_ERROR(BS->handle_protocol(handles[i],&part_guid,(void **)&info)) || info->type!=2 ||
                memcmp(&info->type_guid,pkx_table+(15+k)*128,128)) continue;
            if (selected || EFI_ERROR(BS->handle_protocol(handles[i],&blk_guid,(void **)&bio)) ||
                EFI_ERROR(BS->handle_protocol(handles[i],&dp_guid,(void **)&dp)) ||
                memcmp(dp,"\x03\x19\x06\x00\x00\x00\x04\x01\x2a\x00",10) ||
                !bio->media->logical || bio->media->block_size!=4096 ||
                bio->media->last_block!=info->end_lba-info->start_lba ||
                (k && block_write_requested && bio->media->read_only)) return;
            selected=bio;
            ufs_name(info,bp->name,sizeof(bp->name));
            bp->block_size=4096;
            bp->start_lba=info->start_lba;
            bp->blocks=bio->media->last_block+1;
        }
        if (!selected || EFI_ERROR(selected->read_blocks(selected,selected->media->media_id,0,4096,block_buffer)) ||
            memcmp(block_buffer+32,"NXSB",4) || ((uint32_t *)block_buffer)[9]!=4096 ||
            !((uint64_t *)block_buffer)[5] || ((uint64_t *)block_buffer)[5]>bp->blocks ||
            (k && ((uint64_t *)block_buffer)[5]!=bp->blocks)) return;
        block_bios[block_shared.parts++]=selected;
        block_keep_last();
    }
    if (!pkx_layout(&block_shared)) return;
    if (block_write_requested) block_write_part=1;
