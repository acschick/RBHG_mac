/* Universal, dependency-free entry point selecting a bundled native payload. */
#include <CoreFoundation/CoreFoundation.h>
#include <mach-o/dyld.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    (void)argc;
    char executable[PATH_MAX], resolved[PATH_MAX], target[PATH_MAX];
    uint32_t size = sizeof executable;
    if (_NSGetExecutablePath(executable, &size) != 0 || !realpath(executable, resolved))
        return 1;
    char *slash = strrchr(resolved, '/');
    if (!slash) return 1;
    *slash = '\0';
#if defined(__aarch64__) || defined(__arm64__)
    const char *architecture = "arm64";
#else
    const char *architecture = "x86_64";
#endif
    int length = snprintf(target, sizeof target,
        "%s/../Helpers/RBHG-%s.app/Contents/MacOS/RBHG Local", resolved, architecture);
    if (length < 0 || length >= (int)sizeof target) return 1;
    argv[0] = target;
    execv(target, argv);
    CFUserNotificationDisplayAlert(0, kCFUserNotificationStopAlertLevel, NULL, NULL, NULL,
        CFSTR("RBHG Local could not start"),
        CFSTR("The bundled application could not be opened. Please copy the complete RBHG Local.app again."),
        CFSTR("OK"), NULL, NULL, NULL);
    return 1;
}
