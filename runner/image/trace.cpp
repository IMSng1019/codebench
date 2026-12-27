// Source-level replay in debug builds only. No ptrace and no command interpreter.
#include <atomic>
#include <cstdio>
#include <unistd.h>

extern "C" void __sanitizer_cov_trace_pc() {
    static std::atomic<unsigned> samples{0};
    if (samples.load(std::memory_order_relaxed) >= 256) return;
    if (samples.fetch_add(1, std::memory_order_relaxed) >= 256) return;
    unsigned long pc = reinterpret_cast<unsigned long>(__builtin_return_address(0));
    char record[48];
    int len = std::snprintf(record, sizeof record, "\nCBPC %lx\n", pc - 1);
    if (len > 0 && size_t(len) < sizeof record) (void)write(2, record, len);
}
