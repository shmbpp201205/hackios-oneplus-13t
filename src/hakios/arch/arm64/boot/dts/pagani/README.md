# OnePlus 13T (PKX110)

Host build profile for project 24821, Android 15.0.2.101. One RAM-only boot
was attempted and produced upper-screen scanout corruption, then Android was
restored by a manual reboot. No storage write occurred.
The native ABL scanout is 1216 x 2640 at 0xfc800000 with a 0xc3f000-byte
frame. Android's 1080 x 2344 logical size is not used for the boot canvas.
The S3910 HBP touch controller and Adreno 830 v2 are identified in Android.
Peripheral support remains disabled. No GPT storage target is declared.
