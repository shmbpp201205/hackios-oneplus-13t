/* OpenDuet has verified the board and reserved splash, and installed its mappings. */
static void pkx_menu(void)
{
    volatile const uint32_t *key=(volatile const uint32_t *)(uintptr_t)0x0f161000ULL;
    uint32_t cfg=key[0];
    struct pkx_choice s={0};
    if (duet_config.fb_bpp==32) {
        say("PKX MENU GPIO97 config",cfg);
        screen_ready=1;
        show_text("ONEPLUS 13T  /  HakiOS");
        show_text("Android in 6 seconds");
        show_text("Release, then hold Plus for HakiOS");
        screen_ready=0;
        for (unsigned t=0; t<600; ++t) {
            if (key[0]!=cfg) { puts_("PKX MENU config changed\n"); break; }
            int result=pkx_choose(&s,cfg,key[1]);
            if (result<0) { puts_("PKX MENU invalid input\n"); break; }
            if (result>0) { puts_("PKX MENU HakiOS\n"); return; }
            if (t==599) say("PKX MENU timeout released",s.released);
            bs_stall(10000);
        }
    }
    rt_reset_system(0,0,0,NULL);
}
