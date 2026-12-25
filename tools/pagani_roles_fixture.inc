/* AnnibaleGPU.cpp, 6d823338cce25fc60fc82036db2eb1f57197d63b */
extern "C" {
bool annibale_gpu_focal_active(uint64_t now);
}
struct gpu_pid_role {
	pid_t    pid;
	uint8_t  role;
	uint32_t gen;
};
#define GPU_PID_ROLES           64
#define GPU_ROLE_BACKGROUND     2u
static IOSimpleLock * gGPURoleLock;
static struct gpu_pid_role gGPURoles[GPU_PID_ROLES];
static uint32_t gGPURoleGen;
static uint64_t gGPUFocalActiveUntil;

static void
gpuRoleSet(pid_t pid, uint8_t role)
{
	uint8_t clamped = role > GPU_ROLE_BACKGROUND ? GPU_ROLE_BACKGROUND : role;
	int empty = -1, oldest = 0;

	if (pid <= 0 || gGPURoleLock == NULL) {
		return;
	}
	IOSimpleLockLock(gGPURoleLock);
	gGPURoleGen++;
	for (int i = 0; i < GPU_PID_ROLES; i++) {
		if (gGPURoles[i].pid == pid) {
			gGPURoles[i].role = clamped;
			gGPURoles[i].gen = gGPURoleGen;
			IOSimpleLockUnlock(gGPURoleLock);
			return;
		}
		if (gGPURoles[i].pid == 0 && empty < 0) {
			empty = i;
		}
		if (gGPURoles[i].gen < gGPURoles[oldest].gen) {
			oldest = i;
		}
	}
	int slot = empty >= 0 ? empty : oldest;
	gGPURoles[slot].pid = pid;
	gGPURoles[slot].role = clamped;
	gGPURoles[slot].gen = gGPURoleGen;
	IOSimpleLockUnlock(gGPURoleLock);
}

static uint8_t
gpuRoleGet(pid_t pid)
{
	uint8_t role = GPU_ROLE_BACKGROUND;

	if (pid <= 0 || gGPURoleLock == NULL) {
		return role;
	}
	IOSimpleLockLock(gGPURoleLock);
	for (int i = 0; i < GPU_PID_ROLES; i++) {
		if (gGPURoles[i].pid == pid) {
			role = gGPURoles[i].role;
			gGPURoles[i].gen = ++gGPURoleGen;
			break;
		}
	}
	IOSimpleLockUnlock(gGPURoleLock);
	return role;
}

static void
gpuNoteSubmit(pid_t pid)
{
	uint64_t boost_ticks, until, cur;

	if (gpuRoleGet(pid) > 1u) {
		return;
	}
	nanoseconds_to_absolutetime(50ULL * NSEC_PER_MSEC, &boost_ticks);
	until = mach_absolute_time() + boost_ticks;
	cur = __atomic_load_n(&gGPUFocalActiveUntil, __ATOMIC_RELAXED);
	while (cur < until &&
	    !__atomic_compare_exchange_n(&gGPUFocalActiveUntil, &cur, until, false, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
	}
}

bool
annibale_gpu_focal_active(uint64_t now)
{
	return now < __atomic_load_n(&gGPUFocalActiveUntil, __ATOMIC_RELAXED);
}
