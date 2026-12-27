// Cooperative breakpoints. No ptrace, network, shell or expression interpreter.
// Trusted code is linked to the untrusted process and is itself treated as untrusted.
// libbacktrace is supplied by Debian's GCC package, inside the pinned GCC image.
#include <backtrace.h>
#include <atomic>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <unistd.h>

namespace {
constexpr int channel = 10;
constexpr int max_stops = 30;
struct Point { int line; char file[193]; };
struct Location {
    int line;
    char file[193];
    char function[119];
};
struct Trace {
    int size = 0;
    Location rows[7] {};
};
struct Cache {
    uintptr_t pc;
    Location loc;
};

struct backtrace_state* state;
Point points[64];
Cache seen[4096];
int point_count, count;
bool every = true, done;
std::atomic_flag inside = ATOMIC_FLAG_INIT;

static void ignore_error(void*, const char*, int) {}

static void init() {
    FILE* file = fopen("cb-break.dat", "r");
    if (!file) { done = true; return; }
    char line[256];
    while (point_count < 64 && fgets(line, sizeof line, file)) {
        auto& next = points[point_count];
        if (sscanf(line, "%d\t%192[^\n]", &next.line, next.file) == 2) {
            if (next.line) every = false;
            ++point_count;
        }
    }
    fclose(file);
    state = backtrace_create_state("/work/program.bin", 0, ignore_error, nullptr);
    if (!state || !point_count) done = true;
}

static const char* path(const char* file) {
    if (!file) return nullptr;
    if (!strncmp(file, "/work/", 6)) file += 6;
    while (!strncmp(file, "./", 2)) file += 2;
    for (int i = 0; i < point_count; ++i)
        if (points[i].line == 0 && !strcmp(points[i].file, file)) return points[i].file;
    return nullptr;
}

static int add(void* raw, uintptr_t, const char* file, int line, const char* symbol) {
    auto* stack = static_cast<Trace*>(raw);
    auto* name = path(file);
    if (!name || line <= 0) return 0;
    if (stack->size >= 7) return 1;
    auto& loc = stack->rows[stack->size++];
    loc.line = line;
    snprintf(loc.file, sizeof loc.file, "%s", name);
    snprintf(loc.function, sizeof loc.function, "%s", symbol ? symbol : "");
    return stack->size >= 7;
}

static void safe_text(const char* source, char* result, int capacity) {
    // JSON control characters and quoting cannot change the event's structure.
    int n = 0;
    for (; *source && n + 1 < capacity; ++source) {
        unsigned char c = static_cast<unsigned char>(*source);
        result[n++] = (c < 32 || c == '"' || c == '\\') ? '?' : char(c);
    }
    result[n] = '\0';
}

static void pause_at(const Location& here, bool explicit_stop) {
    if (!here.line || done) return;
    if (!every && !explicit_stop) {
        bool match = false;
        for (int i = 0; i < point_count; ++i)
            if (points[i].line == here.line && !strcmp(points[i].file, here.file)) match = true;
        if (!match) return;
    }
    Trace trace;
    backtrace_full(state, 0, add, ignore_error, &trace);
    // The first frame is the call site, mapped to the probe's exact position.
    if (!trace.size) trace.size = 1;
    trace.rows[0] = here;
    char line[3200];
    int used = snprintf(line, sizeof line, "\nCBSTOP {\"stack\":[");
    for (int i = 0; i < trace.size; ++i) {
        auto& loc = trace.rows[i];
        char function[120];
        safe_text(loc.function, function, sizeof function);
        int n = snprintf(line + used, sizeof line - used,
                         "%s{\"file\":\"%s\",\"line\":%d,\"function\":\"%s\"}",
                         i ? "," : "", loc.file, loc.line, function);
        if (n < 0 || used+n+4 >= int(sizeof line)) { done = true; return; }
        used += n;
    }
    used += snprintf(line + used, sizeof line - used, "]}\n");
    // The pipe transports diagnostics only; all records are bounded and treated as data.
    if (write(2, line, used) != used) { done = true; return; }
    char command = 0;
    ssize_t received;
    do {
        received = read(channel, &command, 1);
    } while (received < 0 && errno == EINTR);
    every = command == 's';
    if ((command != 's' && command != 'c') || ++count >= max_stops) done = true;
}

static void observe(uintptr_t pc, const char* file, int line, const char* symbol) {
    if (inside.test_and_set(std::memory_order_relaxed)) return;
    int saved = errno;
    if (!state && !done) init();
    if (!done && file) {
        Trace one;
        add(&one, pc, file, line, symbol);
        if (one.size) pause_at(one.rows[0], true);
    } else if (!done) {
        auto& item = seen[(pc >> 2) & 4095];
        if (item.pc != pc) {
            Trace stack;
            backtrace_pcinfo(state, pc, add, ignore_error, &stack);
            item.pc = pc;
            item.loc = stack.rows[0];
        }
        pause_at(item.loc, false);
    }
    errno = saved;
    inside.clear(std::memory_order_relaxed);
}
} // namespace

extern "C" void __sanitizer_cov_trace_pc() {
    observe(reinterpret_cast<uintptr_t>(__builtin_return_address(0)) - 1, nullptr, 0, nullptr);
}

extern "C" void __cb_explicit_stop(const char* file, int line, const char* symbol) {
    observe(0, file, line, symbol);
}
