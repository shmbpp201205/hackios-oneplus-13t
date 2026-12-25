/* Only active on the persistent PKX110 Data volume. Never infer a language at boot. */
#import <CoreFoundation/CoreFoundation.h>
static dispatch_queue_t pkxLocaleQueue;
static unsigned pkxLocaleTicket;
static int pkxLanguageWatch;
static BOOL pkxLanguageList(id value)
{
    if (![value isKindOfClass:[NSArray class]] || ![value count] || [value count]>128) return NO;
    for (id code in value) {
        if (![code isKindOfClass:[NSString class]] || ![code length] || [code length]>96) return NO;
    }
    return YES;
}
static void pkxLocaleSave(void *ctx)
{
    if ((uintptr_t)ctx!=pkxLocaleTicket) return;
    @autoreleasepool {
        CFStringRef all=kCFPreferencesAnyApplication,user=kCFPreferencesCurrentUser,host=kCFPreferencesAnyHost;
        CFPropertyListRef raw=CFPreferencesCopyValue(CFSTR("AppleLanguages"),all,user,host);
        NSArray *languages=(NSArray *)raw;
        if (!pkxLanguageList(languages)) languages=[NSLocale preferredLanguages];
        if (pkxLanguageList(languages)) {
            if (!pkxLanguageList((id)raw)) CFPreferencesSetValue(CFSTR("AppleLanguages"),(CFArrayRef)languages,all,user,host);
            Boolean ok=CFPreferencesSynchronize(all,user,host);
            pkxStockLog("locale sync=%d count=%u",ok,(unsigned)[languages count]);
        }
        if (raw) CFRelease(raw);
    }
}
static void pkxLocaleSchedule(void *unused)
{
    (void)unused;
    dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,250*NSEC_PER_MSEC),pkxLocaleQueue,
                     (void *)(uintptr_t)++pkxLocaleTicket,pkxLocaleSave);
}
static void pkxLocaleChanged(CFNotificationCenterRef center,void *observer,CFStringRef name,const void *object,CFDictionaryRef info)
{
    (void)center;(void)observer;(void)name;(void)object;(void)info;
    dispatch_async_f(pkxLocaleQueue,NULL,pkxLocaleSchedule);
}
static void pkxWatchLanguage(void)
{
    pkxLocaleQueue=dispatch_queue_create("pkx.language",DISPATCH_QUEUE_SERIAL);
    if (!pkxLocaleQueue) return;
    CFNotificationCenterRef c=CFNotificationCenterGetDarwinNotifyCenter();
    CFNotificationCenterAddObserver(c,&pkxLanguageWatch,pkxLocaleChanged,CFSTR("com.apple.language.change"),NULL,CFNotificationSuspensionBehaviorDeliverImmediately);
    CFNotificationCenterAddObserver(c,&pkxLanguageWatch,pkxLocaleChanged,CFSTR("com.apple.language.changed"),NULL,CFNotificationSuspensionBehaviorDeliverImmediately);
}
