/* Only the first uncaught exception in this offline SpringBoard. Never log
 * reason, userInfo, labels or query text. Preserve the existing handler. */
static NSUncaughtExceptionHandler *pkxPreviousHandler;
static void pkxExceptionReport(NSException *exception)
{
    static unsigned once;
    if (!__atomic_exchange_n(&once,1,__ATOMIC_RELAXED)) {
        @try {
            unsigned kind=0;
            NSString *name=exception.name;
            if ([name isEqualToString:NSInvalidArgumentException]) kind=1;
            else if ([name isEqualToString:NSInternalInconsistencyException]) kind=2;
            else if ([name isEqualToString:NSRangeException]) kind=3;
            char trace[101]={0};
            size_t used=0;
            for (NSNumber *item in exception.callStackReturnAddresses) {
                unsigned long long pc=item.unsignedLongLongValue;
                if (pc<0x180000000ULL || pc>=0x340000000ULL) continue;
                if (sizeof(trace)-used<11) break;
                int n=snprintf(trace+used,sizeof(trace)-used,",%llx",pc);
                if (n!=10) break;
                used+=10;
            }
            pkxStockLog("stack sb %d,%u%s",getpid(),kind,trace);
        } @catch (NSException *ignored) { (void)ignored; }
    }
    if (pkxPreviousHandler) pkxPreviousHandler(exception);
}
static void pkxInstallExceptionReport(void)
{
    pkxPreviousHandler=NSGetUncaughtExceptionHandler();
    if (pkxPreviousHandler!=pkxExceptionReport) NSSetUncaughtExceptionHandler(pkxExceptionReport);
    else pkxPreviousHandler=NULL;
}
