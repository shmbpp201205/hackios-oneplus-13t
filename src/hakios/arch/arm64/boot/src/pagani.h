/* PKX110 only. MPIDRs from the live CPU nodes, in logical CPU order.
 * Aff2 changes at CPU6. A flat shift would target two nonexistent CPUs. */
#ifndef HAKIOS_PAGANI_H
#define HAKIOS_PAGANI_H

static const uint32_t pagani_cpus[8] = {
	0x00000, 0x00100, 0x00200, 0x00300, 0x00400, 0x00500, 0x10000, 0x10100
};

static int
pagani_cpu_index(uint64_t mpidr)
{
	for (int i = 0; i < 8; i++) {
		if (mpidr == pagani_cpus[i]) {
			return i;
		}
	}
	return -1;
}

/* The address alone is shared by other SM8750 phones. Require the panel
 * geometry and a sufficient backing buffer as well. These checks reject
 * mismatches but cannot prove board identity. */
static int
pagani_screen(uint64_t base, uint32_t width, uint32_t height, uint32_t pitch, uint64_t bytes)
{
	/*
	 * The Android logical size is 1080x2344, while the ABL left a native
	 * 1216x2640 scanout in the splash reservation.  OpenDuet and the loader
	 * must use the latter so each row advances by the physical scanout width.
	 */
	return base == 0xfc800000ULL && width == 1216 && height == 2640 &&
	    pitch == 1216 && bytes >= 0xc3f000ULL && bytes <= 0x2b00000ULL;
}
#endif
