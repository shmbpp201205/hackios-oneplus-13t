/* No caller-managed, NoCopy, or IOSurface allocation enters this pool. */
- (id)pkxTakeUpload:(NSUInteger)length
{
    os_unfair_lock_lock(&_pkxIdleLock);
    id buffer=(id)pkx_upload_take(&_pkxIdle,(unsigned)length);
    os_unfair_lock_unlock(&_pkxIdleLock);
    return buffer;
}

- (void)pkxReturnUploads:(struct pkx_command_uploads *)uploads
{
    os_unfair_lock_lock(&_pkxIdleLock);
    pkx_upload_return(&_pkxIdle,uploads);
    os_unfair_lock_unlock(&_pkxIdleLock);
}
