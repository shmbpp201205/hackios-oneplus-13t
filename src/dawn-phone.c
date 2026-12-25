/*
 * /sbin/launchd of the small image, when the kernel starts from it (rd=md0 is the small image, no
 * system image in memory): the first program the kernel runs, for a root read from the phone's
 * storage as it is needed.
 *
 * The Darwin system volume is the Android DSU image on the phone's storage, which
 * the loader serves block by block as the partition "dsu" (ufs=2; the kernel's /dev/ufs_darwin,
 * bsd/dev/board/ufs.c): only what is read comes off the storage, so the system can be as big as
 * the DSU slot (15 GiB) instead of what fits in the kernel's memory window. This program mounts that
 * volume read only on /flash, makes it the root -- this image goes to /hakios, where the system
 * volume has the directory stage0 mounts it on otherwise (init/stage0.c) -- and runs init from there,
 * as stage0 does: from then on all is as in a boot from the system image in memory.
 */
#include "mini.h"

int
main(int argc, char **argv, char **envp)
{
	char *init_argv[] = { "/hakios/sbin/init", NULL };
	static const char switch_to[] = "/flash hakios";
	int fd = open("/dev/console", O_RDWR, 0), tries;

	(void)argc, (void)argv;
	dup2(fd, 0);
	dup2(fd, 1);
	dup2(fd, 2);
	if (fd > 2) {
		close(fd);
	}
	printf("\n=== stage0dsu: the system volume from the phone's storage (/dev/ufs_darwin) ===\n");
	/* (the node is made before the first process runs; a few tries in case it is not there yet) */
	for (tries = 0; tries < 50; tries++) {
		if (mount("apfs", "/flash", MNT_RDONLY, (void *)"/dev/ufs_darwin") == 0) {
			break;
		}
		usleep(100000);
	}
	if (tries == 50) {
		printf("stage0dsu: cannot mount /dev/ufs_darwin on /flash: %s\n", strerror(errno));
	} else if (sysctlbyname("kern.hakios_switch_root", NULL, NULL, switch_to, sizeof(switch_to) - 1) != 0) {
		printf("stage0dsu: switching the root: %s\n", strerror(errno));
	} else {
		chdir("/");
		printf("stage0dsu: the system volume is the root, this image on /hakios\n");
		if (mount("bindfs","/System/Library/Audio/Plug-Ins",MNT_RDONLY,(void *)"/hakios/overlay/Audio/Plug-Ins")) { printf("stage0dsu: bind Audio/Plug-Ins failed %d\n",errno); goto out; }
		if (mount("bindfs","/System/Library/LaunchDaemons",MNT_RDONLY,(void *)"/hakios/overlay/LaunchDaemons")) { printf("stage0dsu: bind LaunchDaemons failed %d\n",errno); goto out; }
		if (mount("bindfs","/System/Library/xpc",MNT_RDONLY,(void *)"/hakios/overlay/xpc")) { printf("stage0dsu: bind xpc failed %d\n",errno); goto out; }
		if (mount("bindfs","/System/Library/UserNotifications/Bundles",MNT_RDONLY,(void *)"/hakios/overlay/UserNotifications/Bundles")) { printf("stage0dsu: bind UserNotifications/Bundles failed %d\n",errno); goto out; }
		struct stat st;
		if (stat("/System/Library/Audio/Plug-Ins/HAL/BTAudioHALPlugin.driver/BTAudioHALPlugin",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=817984) { printf("stage0dsu: stat Audio/Plug-Ins/HAL/BTAudioHALPlugin.driver/BTAudioHALPlugin failed\n"); goto out; }
		if (stat("/System/Library/Audio/Plug-Ins/HAL/usbaudiodxpc.driver/usbaudiodxpc",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=94000) { printf("stage0dsu: stat Audio/Plug-Ins/HAL/usbaudiodxpc.driver/usbaudiodxpc failed\n"); goto out; }
		if (stat("/System/Library/Audio/Plug-Ins/HAL/HakiosAudio.driver/HakiosAudio",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=70208) { printf("stage0dsu: stat Audio/Plug-Ins/HAL/HakiosAudio.driver/HakiosAudio failed\n"); goto out; }
		if (stat("/System/Library/Audio/Plug-Ins/usbaudio.bundle/usbaudiod",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=1683072) { printf("stage0dsu: stat Audio/Plug-Ins/usbaudio.bundle/usbaudiod failed\n"); goto out; }
		if (stat("/System/Library/UserNotifications/Bundles/com.apple.safetyalerts.gen.bundle/safetyAlertsSettings.loctable",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=250929) { printf("stage0dsu: stat UserNotifications/Bundles/com.apple.safetyalerts.gen.bundle/safetyAlertsSettings.loctable failed\n"); goto out; }
		if (stat("/System/Library/LaunchDaemons/com.apple.usbaudiod.plist",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=432) { printf("stage0dsu: stat LaunchDaemons/com.apple.usbaudiod.plist failed\n"); goto out; }
		if (stat("/System/Library/xpc/launchd.plist",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=1122597) { printf("stage0dsu: stat xpc/launchd.plist failed\n"); goto out; }
		printf("stage0dsu: PKX110 24B119 overlay 4 ro mounts 7 files verified\n");
		if (mount("bindfs","/System/Library/PrivateFrameworks/FontServices.framework",MNT_RDONLY,(void *)"/hakios/localization/System/Library/PrivateFrameworks/FontServices.framework")) { printf("stage0dsu: bind FontServices failed %d\n",errno); goto out; }
		if (mount("bindfs","/System/Library/PrivateFrameworks/SetupAssistant.framework",MNT_RDONLY,(void *)"/hakios/localization/System/Library/PrivateFrameworks/SetupAssistant.framework")) { printf("stage0dsu: bind SetupAssistant failed %d\n",errno); goto out; }
		if (mount("bindfs","/System/Library/PrivateFrameworks/SetupAssistantUI.framework",MNT_RDONLY,(void *)"/hakios/localization/System/Library/PrivateFrameworks/SetupAssistantUI.framework")) { printf("stage0dsu: bind SetupAssistantUI failed %d\n",errno); goto out; }
		if (mount("bindfs","/System/Library/PrivateFrameworks/OnBoardingKit.framework",MNT_RDONLY,(void *)"/hakios/localization/System/Library/PrivateFrameworks/OnBoardingKit.framework")) { printf("stage0dsu: bind OnBoardingKit failed %d\n",errno); goto out; }
		if (stat("/System/Library/PrivateFrameworks/FontServices.framework/CorePrivate/PingFangUI.ttc",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=61473880) goto out;
		printf("stage0dsu: 24B119 PingFangUI 61473880 and 3 localized frameworks mounted ro\n");
		if (stat("/hakios/fw/gen80000_gmu.bin",&st) || st.st_size!=88896) goto out;
		if (stat("/hakios/fw/gen80000_sqe.fw",&st) || st.st_size!=111476) goto out;
		if (stat("/hakios/fw/gen80000_aqe.fw",&st) || st.st_size!=25044) goto out;
		if (stat("/hakios/fw/gen80000_zap.mbn",&st) || st.st_size!=12088) goto out;
		printf("stage0dsu: PKX110 4 stock Adreno firmware files verified by size\n");
		if (mount("bindfs","/hakios/wall-stock",MNT_RDONLY,(void *)"/Library/Wallpaper/Collections")) goto out;
		if (mount("bindfs","/Library/Wallpaper",MNT_RDONLY,(void *)"/hakios/wall")) goto out;
		if (stat("/Library/Wallpaper/DefaultWallpapers~iphone.plist",&st) || st.st_size!=391) goto out;
		if (stat("/Library/Wallpaper/Collections/Titanium-D83-D84.wallpaperCollection/Wallpapers/7580.Titanium_Blue-D83.wallpaper/Wallpaper.plist",&st) || st.st_size!=594) goto out;
		printf("stage0dsu: PKX110 native Titanium 7580 405w collection available\n");
		if (stat("/Library/Wallpaper/Collections/Titanium-D83-D84.wallpaperCollection/Wallpapers/7580.Titanium_Blue-D83.wallpaper/7580.Titanium_Blue_Background-405w-880h@3x~iphone.ca/assets/HOME.HEIC",&st) || st.st_size!=2450856) goto out;
		if (stat("/hakios/lib/libpagani-poster.dylib",&st) || st.st_size<4096) goto out;
		printf("stage0dsu: PKX110 native poster trial\n");
		printf("stage0dsu: PKX110 frame timing and color probes\n");
		printf("stage0dsu: PKX110 UIKit blur probe\n");
		if (stat("/hakios/etc/pkx-desktop-24B119",&st) || st.st_size!=33) goto out;
		printf("stage0dsu: PKX110 24B119 disposable desktop\n");
		if (stat("/hakios/etc/pkx-offline-24B119",&st) || st.st_size!=30) goto out;
		printf("stage0dsu: PKX110 offline UI test 24B119\n");
		if (stat("/hakios/var/mobile/Library/Preferences/com.apple.purplebuddy.notbackedup.plist",&st) || st.st_size!=76) goto out;
		printf("stage0dsu: PKX110 24B119 persistent Data seed\n");
		if (stat("/hakios/var/mobile/Library/Preferences/com.apple.purplebuddy.plist",&st) || st.st_size!=210) goto out;
		if (stat("/hakios/lib/libpagani-home.dylib",&st) || st.st_size<4096) goto out;
		printf("stage0dsu: HakiOS SETUP=0 disposable RAM seed present\n");
		if (stat("/hakios/lib/libannibaleair.dylib",&st) || st.st_size!=13023888) goto out;
		if (stat("/hakios/lib/HakiosMetal.bundle/Info.plist",&st) || st.st_size!=692) goto out;
		if (stat("/hakios/lib/HakiosMetal.bundle/HakiosMetal",&st) || st.st_size!=489456) goto out;
		if (stat("/hakios/bin/pkx_draw",&st) || st.st_size<4096) goto out;
		printf("stage0dsu: PKX110 Metal bundle, AIR and draw test present\n");
		if (stat("/System/Library/Frameworks/MetalPerformanceShaders.framework/Frameworks/MPSCore.framework/default.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=34982512) goto out;
		if (stat("/System/Library/Frameworks/MetalPerformanceShaders.framework/Frameworks/MPSImage.framework/default.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=18328388) goto out;
		if (stat("/System/Library/Frameworks/MetalPerformanceShaders.framework/Frameworks/MPSFunctions.framework/default.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=239260) goto out;
		if (stat("/System/Library/PrivateFrameworks/RenderBox.framework/default.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=1948604) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/CoreImage.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=139140) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/default.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=391276) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/ci_filters.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=767464) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/ci_filters_stitchable.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=5054116) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/ci_stdlib.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=225144) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/ci_stdlib_h.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=227130) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/ci_stdlib_stitchable.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=1696464) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/ci_stdlib_stitchable_h.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=1655636) goto out;
		if (stat("/System/Library/Frameworks/CoreImage.framework/ci_ubershader.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=740204) goto out;
		if (stat("/System/Library/PrivateFrameworks/IconRendering.framework/binary.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=66512) goto out;
		if (stat("/System/Library/PrivateFrameworks/IconRendering.framework/default.metallib",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!=95984) goto out;
		printf("stage0dsu: 24B119 MPSCore MPSImage MPSFunctions RenderBox CoreImage IconRendering 15 shader files on full system volume\n");
		execve(init_argv[0], init_argv, envp);
		printf("stage0dsu: cannot run %s: %s\n", init_argv[0], strerror(errno));
	}
out:
	reboot(0x08 /* RB_HALT */);
	return 1;
}
