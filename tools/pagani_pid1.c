/* Minimal HakiOS diagnostic only. Stays on the APFS RAM disk. */
#include "mini.h"

int main(int argc, char **argv, char **envp)
{
    (void)argc; (void)argv; (void)envp;
    int fd = open("/dev/console", O_RDWR, 0);
    dup2(fd, 0);
    dup2(fd, 1);
    dup2(fd, 2);
    if (fd > 2) close(fd);
    const char *keys[] = {"kern.ostype", "kern.osrelease", "hw.machine", "hw.model"};
    printf("PAGANI-APFS pid=%d\n", getpid());
    for (unsigned i = 0; i < 4; ++i) {
        char buf[128] = {0};
        size_t n = sizeof(buf) - 1;
        int ret = sysctlbyname(keys[i], buf, &n, NULL, 0);
        printf("PAGANI %s=%s ret=%d\n", keys[i], buf, ret);
    }
    for (;;) usleep(250000);
}
