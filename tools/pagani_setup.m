/* Inspect only known language labels, the top controller class and font coverage.
 * Do not log arbitrary UI strings, user input or account data. */
#import <UIKit/UIKit.h>
#import <CoreText/CoreText.h>
#include <fcntl.h>
#include <unistd.h>

static void report(const char *s) {
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { write(fd,s,strlen(s)); close(fd); }
}
static void label(UIView *v, unsigned level, unsigned *budget, BOOL language, UITableViewCell **match) {
    if (level>25 || !*budget || v.hidden || v.alpha<0.05) return;
    --*budget;
    if ([v isKindOfClass:[UILabel class]] && [((UILabel *)v).text isEqualToString:@"简体中文"]) {
        CGRect rect=[v convertRect:v.bounds toView:v.window];
        CGFloat height=v.window.bounds.size.height;
        if (height>0 && CGRectIntersectsRect(rect,v.window.bounds)) {
            char msg[96];
            snprintf(msg,sizeof(msg),"PAGANI-UI zh-Hans y=%d height=%d\n",
                     (int)(65535*CGRectGetMidY(rect)/height),(int)height);
            report(msg);
        }
    }
    if (match && [v isKindOfClass:[UILabel class]]) {
        NSString *s=((UILabel *)v).text;
        if (language ? [s isEqualToString:@"简体中文"] :
            ([s isEqualToString:@"中国大陆"] || [s isEqualToString:@"China mainland"] ||
             [s isEqualToString:@"China Mainland"] || [s isEqualToString:@"中国内地"])) {
            UIView *p=v;
            while (p && ![p isKindOfClass:[UITableViewCell class]]) p=p.superview;
            if (p && !*match) *match=(UITableViewCell *)p;
        }
    }
    for (UIView *child in v.subviews) label(child,level+1,budget,language,match);
}
/* Default size, local setup and languages on their own pages only. */
static void defaultButton(UIView *v, unsigned depth, unsigned *budget,
                          UIButton **match, unsigned *count, BOOL local) {
    if (depth>30 || !*budget || v.hidden || v.alpha<0.05 || !v.userInteractionEnabled) return;
    --*budget;
    if ([v isKindOfClass:[UIButton class]]) {
        UIButton *b=(UIButton *)v;
        if (!b.enabled) return;
        for (NSString *s in @[b.currentTitle ?: @"",b.titleLabel.text ?: @"",b.accessibilityLabel ?: @""]) {
            BOOL correct=local ?
                ([s isEqualToString:@"Set Up Without Another Device"] ||
                 [s isEqualToString:@"不通过另一台设备设置"] || [s isEqualToString:@"PROXIMITY_SETUP_MANUALLY"]) :
                ([s isEqualToString:@"继续"] || [s isEqualToString:@"Continue"] ||
                 [s isEqualToString:@"APPEARANCE_CONTINUE"] || [s isEqualToString:@"MULTILINGUAL_CONTINUE"]);
            if (correct) {
                *match=b;
                ++*count;
                break;
            }
        }
        return;
    }
    for (UIView *child in v.subviews) defaultButton(child,depth+1,budget,match,count,local);
}
static BOOL offlineChoice(NSString *s) {
    return [s isEqualToString:@"继续"] || [s isEqualToString:@"Continue"] ||
           [s isEqualToString:@"Skip"] || [s isEqualToString:@"跳过"] ||
           [s isEqualToString:@"Continue Without Wi‑Fi"] || [s isEqualToString:@"Continue Without Wi-Fi"];
}
static void offlineAction(UIView *v, unsigned depth, unsigned *budget,
                          UIView **found, unsigned *count) {
    if (!*budget || depth>26 || v.hidden || v.alpha<0.05 || !v.userInteractionEnabled) return;
    --*budget;
    if (([v isKindOfClass:[UIButton class]] || (v.isAccessibilityElement &&
          (v.accessibilityTraits & UIAccessibilityTraitButton))) && offlineChoice(v.accessibilityLabel)) {
        if ([v isKindOfClass:[UIControl class]] && !((UIControl *)v).enabled) return;
        *found=v;
        ++*count;
        return;
    }
    for (UIView *child in v.subviews) offlineAction(child,depth+1,budget,found,count);
}
static void probe(void *arg) {
    @autoreleasepool {
        static int previous;
        static Class top;
        static BOOL didRegion, didLanguage;
        static int localeSince, pageSince;
        static BOOL didAppearance, didMultilingual, didOffline, didLocal, scrolled;
        int seconds=(int)(uintptr_t)arg;
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
            if (![scene isKindOfClass:[UIWindowScene class]]) continue;
            for (UIWindow *w in ((UIWindowScene *)scene).windows) {
                if (!w.isKeyWindow || w.hidden) continue;
                UIViewController *c=w.rootViewController;
                for (int i=0;i<12 && c;i++) {
                    UIViewController *next=c.presentedViewController;
                    if (!next && [c isKindOfClass:[UINavigationController class]])
                        next=((UINavigationController *)c).visibleViewController;
                    if (!next) next=c.childViewControllers.lastObject;
                    if (!next || next==c) break;
                    c=next;
                }
                if (top!=c.class) { pageSince=seconds; scrolled=NO; }
                if (top!=c.class || !previous || seconds-previous>=60) {
                    char line[150];
                    snprintf(line,sizeof(line),"PAGANI-UI Setup +%d top=%.85s\n",seconds,
                             c ? NSStringFromClass(c.class).UTF8String : "none");
                    report(line); previous=seconds; top=c.class;
                    unsigned budget=1200;
                    label(w,0,&budget,NO,NULL);
                }
                BOOL appearance=[NSStringFromClass(c.class) isEqualToString:@"Setup.BuddyAppearanceController"];
                BOOL multilingual=[NSStringFromClass(c.class) isEqualToString:@"BuddyMultilingualExpressViewController"];
                BOOL local=[NSStringFromClass(c.class) isEqualToString:@"BuddyProximitySetupController"];
                BOOL offline=[NSStringFromClass(c.class) isEqualToString:@"BuddySkipWiFiAlertController"];
                BOOL stable=seconds-pageSince>=10 && seconds-pageSince<=35 && !c.presentedViewController &&
                    c.isViewLoaded && c.view.window==w && w.userInteractionEnabled &&
                    scene.activationState==UISceneActivationStateForegroundActive;
                if (offline && stable && !didOffline && [c isKindOfClass:[UIAlertController class]]) {
                    UIAlertController *a=(UIAlertController *)c;
                    if (![a.title isEqualToString:@"Continue without Wi‑Fi?"] &&
                        ![a.title isEqualToString:@"不使用Wi‑Fi并继续？"]) continue;
                    unsigned choices=0, count=0, budget=1000;
                    for (UIAlertAction *item in a.actions)
                        if (item.enabled && item.style!=UIAlertActionStyleCancel && offlineChoice(item.title)) choices++;
                    UIView *choice=nil;
                    offlineAction(a.view,0,&budget,&choice,&count);
                    if (choices!=1 || count!=1 || !budget || choice.window!=w) {
                        if (seconds-pageSince==10) report("PAGANI-UI offline no unique accessible action\n");
                        continue;
                    }
                    CGPoint pt=[choice convertPoint:CGPointMake(CGRectGetMidX(choice.bounds),CGRectGetMidY(choice.bounds)) toView:w];
                    UIView *hit=[w hitTest:pt withEvent:nil];
                    if (!CGRectContainsPoint(w.bounds,pt) || !(hit==choice || [hit isDescendantOfView:choice])) continue;
                    didOffline=YES;
                    if ([choice isKindOfClass:[UIButton class]]) {
                        [(UIButton *)choice sendActionsForControlEvents:UIControlEventTouchUpInside];
                        report("PAGANI-UI offline button selected\n");
                    } else {
                        report([choice accessibilityActivate] ? "PAGANI-UI offline action selected\n" :
                               "PAGANI-UI offline action unavailable\n");
                    }
                    continue;
                }
                if (((appearance && !didAppearance) || (multilingual && !didMultilingual) ||
                     (local && !didLocal)) && stable) {
                    UIButton *b=nil;
                    unsigned budget=1800, count=0;
                    defaultButton(c.view,0,&budget,&b,&count,local);
                    if (count!=1 || !budget || b.window!=w) {
                        if (seconds-pageSince==10)
                            report("PAGANI-UI no unique default button\n");
                        continue;
                    }
                    CGPoint mid=[b convertPoint:CGPointMake(CGRectGetMidX(b.bounds),CGRectGetMidY(b.bounds)) toView:w];
                    UIView *hit=[w hitTest:mid withEvent:nil];
                    if (CGRectContainsPoint(w.bounds,mid) && (hit==b || [hit isDescendantOfView:b])) {
                        if (local) didLocal=YES;
                        else if (appearance) didAppearance=YES;
                        else didMultilingual=YES;
                        report(local ? "PAGANI-UI local setup without transfer\n" :
                               appearance ? "PAGANI-UI appearance default continue\n" :
                                           "PAGANI-UI multilingual default continue\n");
                        [b sendActionsForControlEvents:UIControlEventTouchUpInside];
                    } else if (!scrolled) {
                        for (UIView *v=b.superview;v && v!=w;v=v.superview) {
                            if (![v isKindOfClass:[UIScrollView class]]) continue;
                            UIScrollView *scroll=(UIScrollView *)v;
                            if (!scroll.scrollEnabled || scroll.dragging || scroll.decelerating) break;
                            scrolled=YES;
                            [scroll scrollRectToVisible:[b convertRect:b.bounds toView:scroll] animated:NO];
                            report("PAGANI-UI scroll to default button\n");
                            break;
                        }
                    }
                    continue;
                }
                /* Only Setup language/region on the fresh RAM volume. Give
                 * the panel-guarded HID test time to finish first. */
                BOOL language=[NSStringFromClass(c.class) isEqualToString:@"BuddyLanguageController"];
                BOOL region=[NSStringFromClass(c.class) isEqualToString:@"BuddyLocaleController"];
                if (!region) localeSince=0;
                if (region && !localeSince) localeSince=seconds;
                if (language) {
                    if (didRegion || didLanguage || seconds<70 || seconds-pageSince<10 || seconds>260) continue;
                } else if (!region || didRegion || seconds-localeSince<10 || seconds-localeSince>25) continue;
                if (!w.userInteractionEnabled || c.presentedViewController || !c.isViewLoaded || c.view.window!=w)
                    continue;
                unsigned budget=1400;
                UITableViewCell *row=nil;
                label(c.view,0,&budget,language,&row);
                if (!row || !row.userInteractionEnabled) {
                    report(language?"PAGANI-UI zh-Hans not visible\n":"PAGANI-UI locale CN not visible\n");
                    continue;
                }
                UIView *p=row.superview;
                while (p && ![p isKindOfClass:[UITableView class]]) p=p.superview;
                UITableView *table=(UITableView *)p;
                NSIndexPath *path=[table indexPathForCell:row];
                if (!path || table.dragging || table.decelerating || !table.allowsSelection ||
                    ![table.visibleCells containsObject:row] || ![table.delegate respondsToSelector:
                    @selector(tableView:didSelectRowAtIndexPath:)]) continue;
                CGPoint center=CGPointMake(CGRectGetMidX(row.bounds),CGRectGetMidY(row.bounds));
                UIView *hit=[w hitTest:[row convertPoint:center toView:w] withEvent:nil];
                if (hit!=row && ![hit isDescendantOfView:row]) continue;
                if (language) {
                    didLanguage=YES;
                    report("PAGANI-UI zh-Hans visible, selecting via table delegate\n");
                } else {
                    didRegion=YES;
                    report("PAGANI-UI locale CN visible, selecting via table delegate\n");
                }
                [table selectRowAtIndexPath:path animated:NO scrollPosition:UITableViewScrollPositionNone];
                [table.delegate tableView:table didSelectRowAtIndexPath:path];
            }
        }
        if (seconds==15 || seconds==45) {
            CFStringRef str=CFSTR("简体中文");
            CTFontRef f=CTFontCreateUIFontForLanguage(kCTFontUIFontSystem,17,CFSTR("zh-Hans"));
            CTFontRef actual=f ? CTFontCreateForString(f,str,CFRangeMake(0,4)) : NULL;
            UniChar u[4]; CGGlyph g[4]={0};
            CFStringGetCharacters(str,CFRangeMake(0,4),u);
            BOOL ok=actual && CTFontGetGlyphsForCharacters(actual,u,g,4);
            NSString *name=actual ? (NSString *)CTFontCopyPostScriptName(actual) : nil;
            char line[140];
            snprintf(line,sizeof(line),"PAGANI-UI Setup zh glyphs=%d face=%.75s\n",ok,name?name.UTF8String:"none");
            report(line);
            if (name) CFRelease((CFStringRef)name);
            if (actual) CFRelease(actual);
            if (f) CFRelease(f);
        }
    }
}
__attribute__((constructor)) static void observe(void) {
    report("PAGANI-UI Setup observer loaded\n");
    for (int i=5;i<=275;i+=5)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,i*(int64_t)NSEC_PER_SEC),
                         dispatch_get_main_queue(),(void *)(uintptr_t)i,probe);
}
