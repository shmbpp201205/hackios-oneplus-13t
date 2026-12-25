/* Part of the loader (included by loader.c, not compiled alone): the log kept across runs: a raw write to a partition (phone only). */
/* ------------------------------------------------------------------------ */
/* Log persistence: raw write to a GPT partition (phone only)               */

static efi_block_io *
find_log_partition(void)
{
	static const efi_guid part_guid = EFI_PARTITION_INFO_GUID;
	static const efi_guid blk_guid = EFI_BLOCK_IO_GUID;
	static const char16 want[] = LOG_PARTITION;
	efi_handle *handles;
	uint64_t count;

	if (EFI_ERROR(BS->locate_handle_buffer(ByProtocol, &part_guid, NULL, &count, &handles))) {
		return NULL;
	}
	for (uint64_t i = 0; i < count; i++) {
		efi_partition_info *info;
		efi_block_io *bio;
		int match = 1;

		if (EFI_ERROR(BS->handle_protocol(handles[i], &part_guid, (void **)&info)) || info->type != 2) {
			continue;
		}
		for (unsigned k = 0; k < sizeof(want) / sizeof(want[0]); k++) {
			if (info->name[k] != want[k]) {
				match = 0;
				break;
			}
		}
		if (match && !EFI_ERROR(BS->handle_protocol(handles[i], &blk_guid, (void **)&bio))) {
			BS->free_pool(handles);
			return bio;
		}
	}
	BS->free_pool(handles);
	return NULL;
}

/*
 * The "staged" buffer holds the loader log followed by the kernel log of the
 * last run. It is what gets written to the log partition and what the host
 * fetches over USB (fastboot get_staged).
 */
static char out_buf[2 * 1024 * 1024];
/* the storage's reads for the kernel land here (block_poll); also where the log is read back */
#define BLOCK_BUFFER_SIZE  (4u << 20)
static uint8_t block_buffer[BLOCK_BUFFER_SIZE] __attribute__((aligned(0x2000)));
static const char *staged_data = out_buf;   /* what "upload" sends: normally the log in out_buf */
static uint64_t staged_len;
/*
 * Where the last run's kernel log is in out_buf, from its separator to its end marker. It stays after the
 * loader's own log until the next run begins: a log composed again ("oem log", a write of the partition)
 * used to be the loader's alone, and a host that asked for the log just after the kernel came back got
 * that and not what the kernel said.
 */
static uint64_t kernel_part_at, kernel_part_len;

/* what compose_logs() leaves for the loader's log beside the kernel's: all of log_buf, the two lines around, a block */
#define KERNEL_PART_ROOM        (sizeof(log_buf) + 2 * 32 + 512)

static void
compose_logs(const char *klog, uint64_t klog_len)
{
	static const char sep[] = "\n== KERNEL LOG ==\n", end[] = "\n== END OF LOG ==\n";
	uint64_t n = log_len;

	staged_data = out_buf;
	if (klog == NULL && kernel_part_len != 0 && n + kernel_part_len <= sizeof(out_buf)) {
		memmove(out_buf + n, out_buf + kernel_part_at, kernel_part_len);     /* (the loader's log may have grown) */
		kernel_part_at = n;
		memcpy(out_buf, log_buf, log_len);
		n += kernel_part_len;
		memset(out_buf + n, 0, sizeof(out_buf) - n);
		staged_len = n;
		return;
	}
	memset(out_buf, 0, sizeof(out_buf));
	memcpy(out_buf, log_buf, log_len);
	kernel_part_len = 0;
	if (klog != NULL) {
		/*
		 * (room left for the loader's log to grow to its whole size, and the two lines around the kernel's: else a later
		 * compose_logs(NULL) would find no room for the kernel's part and leave it out for good)
		 */
		if (klog_len > sizeof(out_buf) - n - (KERNEL_PART_ROOM)) {
			klog_len = sizeof(out_buf) - n - (KERNEL_PART_ROOM);
		}
		kernel_part_at = n;
		memcpy(out_buf + n, sep, sizeof(sep) - 1);
		n += sizeof(sep) - 1;
		memcpy(out_buf + n, klog, klog_len);
		n += klog_len;
		memcpy(out_buf + n, end, sizeof(end) - 1);
		n += sizeof(end) - 1;
		kernel_part_len = n - kernel_part_at;
	}
	staged_len = n;
}

static int hc_list_is_uefis(void);
static int hc_log_skips;                /* logs not written this run (said twice at most) */
static void hc_print_state(const char *when);
static void hc_take_back(const char *when);

static int
line_has(const char *line, uint64_t length, const char *text)
{
	size_t n = str_len(text);

	if (n == 0 || n > length) {
		return 0;
	}
	for (uint64_t i = 0; i + n <= length; i++) {
		if (memcmp(line + i, text, n) == 0) {
			return 1;
		}
	}
	return 0;
}

#ifdef HAKIOS_PAGANI_GX_CLIENTS
/* Independent byte budgets preserve ordering while reserving space for a
 * late readback, even when a client is continuously presenting frames. */
static int
gx_log_class(const char *s, uint64_t n)
{
#define HAS(t) line_has(s,n,t)
#ifdef HAKIOS_PAGANI_HOME
#ifdef HAKIOS_PAGANI_TEXTURE
#ifdef HAKIOS_PAGANI_PACE
#ifdef HAKIOS_PAGANI_BLUR
#ifdef HAKIOS_PAGANI_WALL
#ifdef HAKIOS_PAGANI_GRID
#ifdef HAKIOS_PAGANI_ART
#ifdef HAKIOS_PAGANI_INTERACTION
	/* Keep first-use/gesture coverage independent of exits and VM samples.
	 * Fault attribution has its own slot; optional stack detail cannot
	 * consume it, even if it arrives before the final timing summaries. */
	if (HAS("PKX-ART cold ") || HAS("PKX-ART starts ") || HAS("PKX-ART unlock")) return 30;
	if (HAS("PKX-ART fault ")) return 31;
#endif
#ifdef HAKIOS_PAGANI_BACKING
	if (HAS("PKX-FX work bo ")) return 29;
#endif
	if (HAS(" checks, ")) return 27;
	if (HAS("PKX-ART tiles ") || HAS("PKX-ART warm ")) return 26;
	if (HAS("PKX-ART fault ") || HAS("PKX-ART stack ") || HAS("PKX-ART image ")) return 28;
	if (HAS("PKX-ART ")) return 25;
#endif
	if (HAS("PKX-FX source ") || HAS("PKX-FX warning ") || HAS("PKX-FX work ")) return 24;
#endif
	if (HAS("PKX-WALL ")) return 23;
#endif
	if (HAS("PKX-FX ")) return 21;
	if (HAS("PKX-CHART ") || HAS("PKX-CARD ") || HAS("PKX-BAND ")) return 22;
#endif
	if (HAS("PKX-PERF ")) return 16;
	if (HAS("PKX-VIEWS ")) return 17;
	if (HAS("PAGANI-HID button ")) return 18;
	if (HAS("pagani: USB report") || HAS("pagani: USB monitor")) return 19;
	if (HAS("exec: abort by audiomxd[") || HAS("hakios: audio: the speaker") ||
	    HAS("hakios: audio: playing")) return 20;
	if (HAS("A830 GPU CP initialization") || HAS("A830 OOB ack=") ||
	    HAS("stage0dsu: the system volume") || HAS("A830 status step=23")) return -1;
#endif
	if (HAS("PAGANI-UI ")) return 15;
	if (HAS("A830 14: secure translation 3a ready:")) return -1;
	if (HAS("A830 GPU CP wrote") || HAS("A830 starting step=23")) return -1;
	if (HAS("A830 Metal ") && !HAS(" pkx_draw ") && !HAS(" SpringBoard ") &&
	    !HAS(" backboardd ")) return -1;
#endif
	if (HAS("PAGANI-HOME ")) return 10;
	if (HAS("PKX-EXIT ") || HAS("exec: SpringBoard[") || HAS("exec: backboardd[") ||
	    HAS("exec: Setup[")) return 13;
	if (HAS("PAGANI-HID keys polls=") || HAS("S3910 synthetic end")) return 12;
	if (HAS("PAGANI-HID type=1 ") || HAS("PAGANI-HID type=3 ")) return 14;
	if (HAS("pagani: A830 display ")) return 6;
	if (HAS("A830 step=") && HAS(" passed") && !HAS("step=22 ") && !HAS("step=23 ")) return -1;
	if (HAS("A830 ") && !HAS("client=pkx_draw ") && (HAS("A830 submit ") ||
	    HAS("A830 done ") || HAS(" submissions in ") || HAS(" waits of "))) return -1;
#endif
	if (HAS("pagani: A830 ")) {
		if (HAS("A830 draw ") || HAS("Metal pkx_draw ") || HAS("client=pkx_draw ")) return 0;
		if (HAS("A830 final HFI") || HAS("A830 reset retained") || HAS("A830 CM3 stopped") ||
		    HAS("A830 GMU translation")) return 6;
		if (HAS("A830 failed step") ||
		    HAS(" timed out") || HAS(" failed") || HAS(" faulted")) return 1;
		if (HAS("A830 present ")) return 7;
		if (HAS("A830 render ")) return 11;
		if (HAS("A830 submit ") || HAS("A830 done ") ||
		    HAS("A830 Metal ") || HAS("A830 accelerator ") || HAS("A830 frame dropped") ||
		    HAS(" submissions in ") || HAS(" waits of ")) return 2;
		if ((HAS("A830 step=") && HAS(" passed")) || HAS("A830 starting step=23") ||
		    HAS("A830 HWSCHED acknowledged=") || HAS("A830 OOB ack=") ||
		    HAS("A830 GPU CP initialization acknowledged") || HAS("A830 zap: PAS") ||
		    HAS("A830 GPU CP wrote") || HAS("A830 context 1 pass ") ||
		    HAS("A830 AnnibaleGPU registered") || HAS("A830 status step=23 ") ||
		    HAS("A830 completed=") || HAS("A830 ready for iOS") ||
		    HAS("DCVS acknowledged speed=")) return 3;
		return -1;
	}
	if (HAS("pkx_draw[") || HAS("panic(cpu") || HAS("panic:") || HAS("TSENS early") ||
	    HAS("gauge early") || HAS("hakios: crash SpringBoard[") ||
	    HAS("hakios: crash backboardd[") || HAS("hakios: crash Setup[") ||
	    HAS("abort by SpringBoard[") || HAS("abort by backboardd[")) return 1;
	if (HAS("SpringBoard: uncaught") || HAS("SpringBoard: thrown from") ||
	    HAS("backboardd: uncaught") || HAS("backboardd: thrown from") ||
	    HAS("MTLReportFailure") || HAS("MTLDebugAssert") || HAS("Metal API Validation") ||
	    HAS("Assertion failed") || HAS("unrecognized selector") || HAS("no drawable (") ||
	    HAS("unsupported rotated IOSurface") || HAS("BUG IN CLIENT OF METAL") ||
	    HAS("PAGANI-MTL ") || HAS("failed assertion")) return 9;
	if (HAS("stage0dsu:") || HAS(" checks, ") || HAS("hakios: caenv:")) return 3;
	if (HAS("PAGANI-UI") && !HAS("zh glyphs=") && !HAS("zh-Hans y=")) return 10;
	if (HAS("PAGANI-UI") || (HAS("PAGANI-APP") && (HAS(" loaded ") || HAS(" main-queue "))) ||
	    HAS("S3910 language") || HAS("S3910 synthetic end") || HAS("PAGANI-HID type=1 ") ||
	    HAS("PAGANI-HID type=3 ")) return 4;
	if (HAS("TSENS sample ") || HAS("gauge pass=") || HAS("S3910 alive ")) return 5;
	return -1;
#undef HAS
}
#endif

static void
write_logs(const char *klog, uint64_t klog_len)
{
#ifdef HAKIOS_PAGANI_ONLY
	compose_logs(klog, klog_len);
	/* ConOut is the guarded ramoops sink in the matching OpenDuet build.
	 * Limit the return log so the end survives even after a long run. */
	if (klog && ST->con_out && ST->con_out->output_string) {
		print("\n== PAGANI XNU LOG ==\n");
#ifdef HAKIOS_PAGANI_DSU_TEST
		/* Keep early mount output, service milestones and errors within
		 * the 34 KiB protected reboot log. Never stream a whole system log. */
		uint64_t kept = 0;
#ifdef HAKIOS_PAGANI_GX_CLIENTS
#ifdef HAKIOS_PAGANI_HOME
#ifdef HAKIOS_PAGANI_TEXTURE
#ifdef HAKIOS_PAGANI_PACE
#ifdef HAKIOS_PAGANI_BLUR
#ifdef HAKIOS_PAGANI_WALL
#ifdef HAKIOS_PAGANI_GRID
		/* Keep warnings separate from the final frame and health counters. */
#ifdef HAKIOS_PAGANI_ART
#ifdef HAKIOS_PAGANI_BACKING
#ifdef HAKIOS_PAGANI_CHAIN
		/* This run observes Home, not the Settings stack. Keep the full
		 * stage budget and limit the nonessential stack detail instead. */
#ifdef HAKIOS_PAGANI_INTERACTION
		/* Reassign optional stack and 355 bytes of stage banners. Preserve
		 * all exit, lifecycle, memory, reset and UI heartbeat budgets. */
		unsigned remaining[] = {2780,285,177,805,735,95,345,706,130,196,700,755,0,230,0,240,762,0,0,0,0,967,854,1160,63,516,205,42,0,205,430,85};
#else
		unsigned remaining[] = {2780,285,177,1160,735,95,345,706,130,196,700,755,0,230,0,240,762,0,0,0,0,967,854,1160,63,516,205,42,160,205};
#endif
#else
		/* Redirect unused stage banners to BO milestones. The log stays
		 * below the same 13500-byte ceiling even if every group fills. */
#ifdef HAKIOS_PAGANI_INTERACTION
		unsigned remaining[] = {2780,285,177,660,735,95,345,706,130,196,700,755,0,230,0,240,762,0,0,0,0,967,854,1160,63,580,205,42,0,286,430,85};
#else
		unsigned remaining[] = {2780,285,177,810,735,95,345,706,130,196,700,755,0,230,0,240,762,0,0,0,0,967,854,1160,63,580,205,42,365,286};
#endif
#endif
#else
#ifdef HAKIOS_PAGANI_INTERACTION
		unsigned remaining[] = {2780,285,177,1010,735,95,345,706,130,196,700,755,0,230,0,240,762,0,0,0,0,967,854,1160,63,516,205,42,0,0,430,85};
#else
		unsigned remaining[] = {2780,285,177,1160,735,95,345,706,130,196,700,755,0,230,0,240,762,0,0,0,0,967,854,1160,63,516,205,42,365};
#endif
#endif
#else
		unsigned remaining[] = {2850,285,210,1320,735,106,370,760,130,196,710,850,0,230,0,310,790,0,0,0,0,980,920,1160,480};
#endif
#else
		unsigned remaining[] = {2850,285,210,1370,735,106,370,920,130,196,710,850,0,230,0,340,790,0,0,0,0,980,920,1160};
#endif
#else
		unsigned remaining[] = {2850,285,238,1370,815,106,370,1250,130,196,710,1160,0,230,0,340,735,0,0,0,0,1140,1050};
#endif
#else
		unsigned remaining[] = {2840,290,265,1425,840,145,370,1500,310,240,710,1420,315,235,75,345,735,186,265,335,149};
#endif
#else
		unsigned remaining[] = {2700,440,350,1610,885,305,380,1550,1090,340,710,1520,315,340,95,465};
#endif
#else
		unsigned remaining[] = {2200,610,550,1770,980,400,455,1580,1150,405,850,1260,400,500,160};
#endif
		unsigned exits=0, errors=0, dropped=0, home=0, sb_load=0, bb_load=0;
#else
		unsigned remaining[] = {2670,580,1180,2260,1050,520,320,1000,1440,550,1010,810};
#endif
		unsigned sb_crashes=0, bb_crashes=0, setup_crashes=0, trace=0, first=0;
		uint64_t journal_first=0, journal_last=0;
		unsigned journal_begin=0, journal_end=0, journal_overflow=0, panic_seen=0;
#else
		unsigned threads=0;
#endif
#ifdef HAKIOS_PAGANI_ENDURANCE
#ifndef HAKIOS_PAGANI_GX_CLIENTS
		unsigned fault_frames=0;
#endif
		unsigned safety_faults=0;
#ifdef HAKIOS_PAGANI_AUDIO
		/* Scan the entire retained ring even if the bounded text excerpt fills.
		 * Never copy audio contents, packet bodies, device names or addresses. */
		unsigned hal=0,playing=0,mixer=0,bt_audio=0,usb_audio=0,alerts=0,failures=0;
#ifndef HAKIOS_PAGANI_GX_CLIENTS
		unsigned mixer_trace=0,abort_line=0;
#endif
		for (uint64_t off=0; off<klog_len;) {
			uint64_t begin=off;
			while (off<klog_len && klog[off++]!='\n') {}
			const char *s=klog+begin;
			uint64_t len=off-begin;
#ifdef HAKIOS_PAGANI_GX_CLIENTS
			if (line_has(s,len,"PKX JOURNAL BEGIN")) { journal_first=off; ++journal_begin; }
			if (line_has(s,len,"PKX JOURNAL END")) { journal_last=begin; ++journal_end; }
			if (line_has(s,len,"PKX JOURNAL FULL")) ++journal_overflow;
			if (line_has(s,len,"panic(cpu ") || line_has(s,len,"panic:")) ++panic_seen;
#endif
			hal+=line_has(s,len,"hakios: audio: the speaker is with the HAL");
			playing+=line_has(s,len,"hakios: audio: playing");
			mixer+=line_has(s,len,"/usr/libexec/audiomxd") && !line_has(s,len,".plist");
			bt_audio+=line_has(s,len,"/usr/sbin/bluetoothaudiod") && !line_has(s,len,".plist");
			usb_audio+=line_has(s,len,"/usbaudio.bundle/usbaudiod") && !line_has(s,len,".plist");
			alerts+=line_has(s,len,"hakios: crash safetyalertsd[");
			failures+=line_has(s,len,"hakios: crash audiomxd[");
		}
		print("pagani: audio log hal=%d play=%d mixer=%d bt=%d usb=%d alert_fault=%d mix_fault=%d\n",
		    (uint64_t)hal,(uint64_t)playing,(uint64_t)mixer,(uint64_t)bt_audio,(uint64_t)usb_audio,
		    (uint64_t)alerts,(uint64_t)failures);
#endif
		if (line_has(klog,klog_len,"loader_return_after expired"))
			print("pagani: loader_return_after expired\n");
#endif
#ifdef HAKIOS_PAGANI_GX_CLIENTS
		/* Select exactly one chronological copy. The remainder of the normal
		 * ring still contributes audio, timer and panic observations above. */
		if (panic_seen) print("pagani: panic marker count=%d\n",(uint64_t)panic_seen);
		if (journal_begin==1 && journal_end==1 && journal_first<journal_last && !journal_overflow) {
			klog+=journal_first;
			klog_len=journal_last-journal_first;
			print("pagani: GPU journal complete bytes=%d\n",klog_len);
		} else if (journal_begin || journal_end || journal_overflow) {
			print("pagani: GPU journal incomplete\n");
		}
#endif
		for (uint64_t i = 0; i < klog_len && kept < 13500;) {
			uint64_t start = i;
			while (i < klog_len && klog[i++] != '\n') {}
#ifdef HAKIOS_PAGANI_GX_CLIENTS
			const char *msg=klog+start;
			uint64_t len=i-start;
			int group = gx_log_class(msg,len);
#ifdef HAKIOS_PAGANI_HOME
			exits+=line_has(msg,len,"PKX-EXIT ");
			errors+=line_has(msg,len,"PAGANI-MTL ");
			dropped+=line_has(msg,len,"A830 frame dropped ");
			home+=line_has(msg,len,"PAGANI-HOME ");
			sb_load+=line_has(msg,len,"PAGANI-APP SpringBoard ") && line_has(msg,len," loaded ");
			bb_load+=line_has(msg,len,"PAGANI-APP backboardd ") && line_has(msg,len," loaded ");
#endif
			if (line_has(msg,len,"hakios: crash ")) {
				int target=0;
				if (line_has(msg,len,"crash SpringBoard[")) { ++sb_crashes; target=1; }
				if (line_has(msg,len,"crash backboardd[")) { ++bb_crashes; target=1; }
				if (line_has(msg,len,"crash Setup[")) { ++setup_crashes; target=1; }
				trace=target && !first;
				if (target) first=1;
			} else if (trace && line_has(msg,len,"hakios:   frame ")) {
				if (line_has(msg,len,"frame image ") && !line_has(msg,len,"Metal") &&
				    !line_has(msg,len,"libannibaleair") && !line_has(msg,len,"libpagani")) continue;
				group=8;
			}
			if (group < 0) continue;
			unsigned cost = (i-start > 176 ? 176 : (unsigned)(i-start)) + 2;
			if (remaining[group] < cost) continue;
			remaining[group] -= cost;
#else
			int show = start < 400;
#ifdef HAKIOS_PAGANI_ENDURANCE
#ifdef HAKIOS_PAGANI_AUDIO
			if (line_has(klog+start,i-start,"exec: abort by audiomxd[") && !abort_line++) show=1;
			if (line_has(klog+start,i-start,"exec: audiomxd[") && line_has(klog+start,i-start,"ends by signal")) show=1;
			if (line_has(klog+start,i-start,"adreno8: 2: gpucc") ||
			    line_has(klog+start,i-start,"pagani: USB pass=") ||
			    line_has(klog+start,i-start,"hakios:   thread ") ||
			    line_has(klog+start,i-start,"MiniIOMobileFramebuffer: swap ")) continue;
			if (line_has(klog+start,i-start,"hakios: audio: the speaker is with the HAL") ||
			    line_has(klog+start,i-start,"hakios: audio: playing") ||
			    line_has(klog+start,i-start,"hakios: audio: stopped after")) show=1;
			if (line_has(klog+start,i-start,"adreno8: Apps RSC TCS") ||
			    line_has(klog+start,i-start,"adreno8: 1: RPMh has") ||
			    line_has(klog+start,i-start,"adreno8: 2: gpucc pll0 area")) continue;
#endif
			/* Keep the timer and later UI heartbeats even if an unrelated
			 * daemon repeatedly prints a long backtrace. */
			if (line_has(klog+start,i-start,"hakios: crash ")) {
				if (line_has(klog+start,i-start,"hakios: crash safetyalertsd[") && ++safety_faults>1)
					continue;
				show=1;
				fault_frames=line_has(klog+start,i-start,"backboardd") ||
				    line_has(klog+start,i-start,"SpringBoard") ? 6 : 0;
#ifdef HAKIOS_PAGANI_AUDIO
				if (line_has(klog+start,i-start,"hakios: crash audiomxd[") && !mixer_trace++)
					fault_frames=22;
#endif
			}
			if (line_has(klog+start,i-start,"hakios:   frame ")) {
				if (!fault_frames) continue;
				--fault_frames;
			}
			if (line_has(klog+start,i-start,"pagani: USB ")) show=1;
			if (line_has(klog+start,i-start,"adreno8: 1: RPMh has") ||
			    line_has(klog+start,i-start,"adreno8: 2: gpucc gpu_cc_") ||
			    line_has(klog+start,i-start,"adreno8: 2: gpucc pll0 area, read only (0x3d9000"))
				show=1;
#endif
			if (i-start>=17 && !memcmp(klog+start,"hakios: stacks of",17)) threads=4;
			if (i-start>=16 && !memcmp(klog+start,"hakios:   thread",16)) {
				if (!threads) continue;
				--threads;
				show=1;
			}
			const char *wanted[] = {"stage0dsu:", "ufs: ", "apfs: volume", " checks, ",
			    "launchd.darwin", "SpringBoard.app/", "/usr/libexec/backboardd",
			    "/usr/sbin/wifid", "panic(cpu", "panic:", "hakios: crash SpringBoard",
			    "hakios: SpringBoard:", "PAGANI-APP SpringBoard",
			    "hakios: crash backboardd", "MiniIOMobileFramebuffer: display", "loader_return_after expired",
			    "Darwin Bootstrapper Version", "PAGANI-UI", "exec: SpringBoard", "exec: backboardd",
			    "exec: SIGKILL to SpringBoard", "exec: SIGKILL to backboardd",
			    "abort by SpringBoard", "abort by backboardd", "SpringBoard: uncaught",
			    "backboardd: uncaught", "SpringBoard: thrown from", "backboardd: thrown from",
			    "hakios: crash bluetoothd", "hakios: crash wifid", "exec: wifid[",
			    "MiniIOMobileFramebuffer: swap 1 ", "MiniIOMobileFramebuffer: swap 2 ",
			    "MiniIOMobileFramebuffer: swap request", "MiniIOMobileFramebuffer: opened by backboardd",
			    "SpringBoard quit", "backboardd quit", "pagani: A830", "adreno8: 1: speed bin",
			    "adreno8: Apps RSC DRV2", "adreno8: Apps RSC TCS", "adreno8: 1: completed", "adreno8: 1: FAILED",
			    "pagani: rail ", "pagani: UART", "hakios: caenv:",
			    "adreno8: 1: bin", "adreno8: 1: no cmd_db", "adreno8: over",
			    "adreno8: 2: completed", "adreno8: 2: FAILED", "adreno8: 2: gpucc cx gdscr",
			    "adreno8: 2: gpucc cx hw control",
			    "pagani: TSENS", "pagani: S3910", "PAGANI-HID", "pagani: gauge",
			    "hakios:   frame ", "hakios:   backtrace", "hakios: input: touch screen service",
			    "hakios: libEDR", "hakios: PosterBoard", "hakios: no libEDR", "thermal: pagani",
			    "MiniIOMobileFramebuffer: swap 3 ", "MiniIOMobileFramebuffer: swap 4 ",
			    "MiniIOMobileFramebuffer: swap 8 ", "PAGANI-STATUS", "MiniIOMobileFramebuffer: swap #",
			    "SpringBoard has", "SpringBoard exited", "backboardd exited", "init: library insertion",
			    "init: kern.exec_inject", "hakios: stacks of", "hakios: psci", "GenericARMPE: all ",
			    "pagani: Ganges", "pagani: Peach RC0", "hakios: corebluetooth",
			    "hakios: backlight", "/hakios/lib/libpagani-log", "Watchdog", "watchdog transgression",
			    "PAGANI-DISPLAY", "PAGANI-APP", "PAGANI-DRAW",
			    "Early boot complete.", "terminated by signal", "process exited with status"};
			for (unsigned n = 0; !show && n < sizeof(wanted)/sizeof(wanted[0]); n++) {
				for (uint64_t p = start; p < i && p < start + 225; p++) {
					uint64_t j = 0;
					while (wanted[n][j] && p+j < i && klog[p+j] == wanted[n][j]) j++;
					if (!wanted[n][j]) { show = 1; break; }
				}
			}
			if (!show && line_has(klog + start, i - start, "dyld") &&
			    (line_has(klog + start, i - start, "/hakios/lib/libhakios-backlight.dylib") ||
			     line_has(klog + start, i - start, "/hakios/lib/libpagani-log.dylib"))) {
				show = 1;
			}
			if (!show) continue;
			if (i-start>176 && !(start<400) && i-start>350) continue;
#endif
			for (uint64_t p = start; p < i && p < start+176; p++) {
				if (klog[p] != '\r' && klog[p] != '\n') {
					put_char(klog[p] ? klog[p] : ' ');
					kept++;
				}
			}
			put_char('\n');
			kept += 2;
		}
#ifdef HAKIOS_PAGANI_GX_CLIENTS
#ifdef HAKIOS_PAGANI_HOME
		print("pagani: UI total sb=%d bb=%d exits=%d metal_errors=%d dropped=%d home=%d\n",
		      (uint64_t)sb_load,(uint64_t)bb_load,(uint64_t)exits,(uint64_t)errors,(uint64_t)dropped,(uint64_t)home);
#endif
		print("pagani: UI crashes SpringBoard=%d backboardd=%d Setup=%d\n",
		      (uint64_t)sb_crashes,(uint64_t)bb_crashes,(uint64_t)setup_crashes);
#endif
#ifdef HAKIOS_PAGANI_ENDURANCE
		print("pagani: filtered log bytes=%d safetyalertsd fault lines=%d\n",kept,(uint64_t)safety_faults);
#endif
#else
		for (uint64_t i = klog_len > 163840 ? klog_len - 163840 : 0; i < klog_len; ++i)
			put_char(klog[i] ? klog[i] : ' ');
#endif
		print("\n== END PAGANI XNU LOG ==\n");
	}
#else
	efi_block_io *bio = find_log_partition();


	compose_logs(klog, klog_len);
	if (bio == NULL) {
		/* No log partition (QEMU): echo the returned kernel log on the console instead. */
		if (klog != NULL) {
			print("\n== KERNEL LOG ==\n");
			for (uint64_t i = 0; i < klog_len && i < sizeof(out_buf); i++) {      /* (as much as is staged, no more) */
				put_char(klog[i]);
			}
			print("\n== END OF LOG ==\n");
		}
		return;
	}
	uint64_t bs = bio->media->block_size, len;
	efi_status ws, fs = 0, rs = 0;
	int same = 0;

	/*
	 * Nothing past the partition's end: the log is written from its first block, and a logdump smaller than the
	 * log (or a medium that says its blocks are of no size) is not written at all rather than written beyond.
	 */
	if (bs == 0 || bio->media->last_block >= ~0ULL / bs ||
	    (len = (staged_len + 1 + bs - 1) / bs * bs) > (bio->media->last_block + 1) * bs) {
		print("log: NOT WRITTEN to logdump: %d bytes, the partition has %d blocks of %d\n", staged_len + 1,
		    bio->media->last_block + 1, bs);
		compose_logs(klog, klog_len);
		return;
	}
	/* only through UEFI's own transfer list (see hc_take_back) */
	if (!hc_list_is_uefis()) {
		if (hc_log_skips++ < 2) {
			hc_print_state("log not written");
			print("log: NOT WRITTEN to logdump: UEFI's transfer list is not the one in the controller\n");
		}
		compose_logs(klog, klog_len);
		return;
	}
	ws = bio->write_blocks(bio, bio->media->media_id, 0, len, out_buf);

	if (!EFI_ERROR(ws)) {
		/*
		 * (out of the device's own cache first, and its answer taken: a flush that failed and a read
		 * back from that cache would have said "the same" of blocks that are not on the flash)
		 */
		fs = bio->flush_blocks(bio);
	}
	if (!EFI_ERROR(ws) && !EFI_ERROR(fs)) {
		/*
		 * And read back: that the log is in the partition is what a run of the kernel's own UFS
		 * driver must leave possible (the controller is shared with this one). The line goes into
		 * the copy the host fetches over USB, not into the partition, which already has the rest.
		 */
		if (len <= sizeof(block_buffer)) {
			rs = bio->read_blocks(bio, bio->media->media_id, 0, len, block_buffer);
			same = !EFI_ERROR(rs) && memcmp(block_buffer, out_buf, len) == 0;
		}
	}
	print("log: %d bytes written to logdump (%x), flushed (%x), read back %s (%x)\n", len, ws, fs,
	    EFI_ERROR(ws) ? "not tried" : EFI_ERROR(fs) ? "not tried: the flush FAILED" : same ? "the same" : "DIFFERENT", rs);
	compose_logs(klog, klog_len);
#endif
}

static void
flush_log(void)
{
	write_logs(NULL, 0);
}
