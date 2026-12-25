/* Metal setBytes snapshots the caller's bytes immediately. Keep each binding
 * distinct, offset zero and exact length, even for repeated identical data.
 * Encoders borrow from the command. Work still takes its usual references. */
- (id)pkxUpload:(const void *)bytes length:(NSUInteger)length
{
    AnnibaleMetalDevice *device=[_queue device];
    if (pkx_can_upload(_pkxUploads,bytes,length) && [device mesaDevice] &&
        __atomic_load_n(&_phase,__ATOMIC_ACQUIRE)==RW_CB_PHASE_RECORDING) {
        if (!_pkxUploads) _pkxUploads=calloc(1,sizeof(*_pkxUploads));
        if (_pkxUploads) {
            AnnibaleMetalBuffer *buffer=[device pkxTakeUpload:length];
            if (buffer) {
                memcpy([buffer contents],bytes,length);
                _pkxUploads->hits++;
            } else {
                buffer=[device newBufferWithBytes:bytes length:length options:0];
                if (!buffer || ![buffer mesaBuffer] || ![buffer contents])
                    return [buffer autorelease];
            }
            _pkxUploads->items[_pkxUploads->count++]=(struct pkx_upload){buffer,(unsigned)length};
            return buffer;
        }
    }
    return [[device newBufferWithBytes:bytes length:length options:0] autorelease];
}
