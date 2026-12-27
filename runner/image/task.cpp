// PID 1 inside a disposable, offline container. This binary never runs on the host.
// Framing uses exact reads so that user input is not consumed by buffered IO.
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <fstream>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/magic.h>
#include <linux/seccomp.h>
#include <signal.h>
#include <string>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

using std::string;
using std::vector;
using Clock = std::chrono::steady_clock;
constexpr unsigned MiB = 1024u * 1024u;

[[noreturn]] static void refuse(const char* message) {
    dprintf(2, "CBGUARD %s\n", message);
    _exit(125);
}

static void transfer(int fd, char* bytes, size_t size, bool output) {
    while (size != 0) {
        ssize_t n = output ? write(fd, bytes, size) : read(fd, bytes, size);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) refuse("incomplete transport");
        bytes += n;
        size -= n;
    }
}

static unsigned number(unsigned maximum) {
    unsigned value;
    transfer(0, reinterpret_cast<char*>(&value), 4, false);
    if (value > maximum) refuse("packet size");
    return value;
}

static string field(unsigned maximum) {
    string value(number(maximum), '\0');
    transfer(0, value.data(), value.size(), false);
    return value;
}

static long long limit_value(const char* file) {
    std::ifstream input(string("/sys/fs/cgroup/") + file);
    long long value;
    if (!(input >> value)) refuse(file);
    return value;
}

static void check_isolation() {
    if (getpid() != 1 || geteuid() != 65534 || getegid() != 65534 ||
        prctl(PR_GET_NO_NEW_PRIVS, 0, 0, 0, 0) != 1 ||
        prctl(PR_GET_SECCOMP, 0, 0, 0, 0) != SECCOMP_MODE_FILTER)
        refuse("identity, no-new-privileges or seccomp");
    if (prctl(PR_SET_DUMPABLE, 0) < 0) refuse("dumpable");

    struct statvfs root {};
    if (statvfs("/", &root) || !(root.f_flag & ST_RDONLY)) refuse("writable root");
    for (const char* path : {"/work", "/tmp"}) {
        struct statfs disk {};
        if (statfs(path, &disk) || disk.f_type != TMPFS_MAGIC ||
            disk.f_blocks * disk.f_bsize > 128 * MiB) refuse("tmpfs");
    }
    if (limit_value("memory.max") > 1024 * MiB || limit_value("memory.swap.max") != 0 ||
        limit_value("pids.max") > 32) refuse("cgroup limits");
    std::ifstream cpu("/sys/fs/cgroup/cpu.max");
    long count, period;
    if (!(cpu >> count >> period) || count > period || period <= 0) refuse("cpu quota");
    std::ifstream status("/proc/self/status");
    string line;
    bool no_caps = false;
    while (std::getline(status, line)) {
        if (line == "CapEff:\t0000000000000000") no_caps = true;
    }
    if (!no_caps) refuse("capabilities");

    if (clearenv() || setenv("PATH", "/usr/local/bin:/usr/bin:/bin", 1) ||
        setenv("LANG", "C.UTF-8", 1) || setenv("HOME", "/tmp", 1) ||
        setenv("ASAN_OPTIONS", "detect_leaks=0:halt_on_error=1:abort_on_error=1", 1) ||
        setenv("UBSAN_OPTIONS", "print_stacktrace=1:halt_on_error=1", 1))
        refuse("environment");
    umask(077);
    if (chdir("/work") < 0) refuse("workdir");
}

// In addition to the Docker default profile. Restrict this image to linux/amd64.
// Process groups may not change after the supervisor has created one for a child.
static void restrict_child() {
#define FORBID(n) \
    BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_##n, 0, 1), \
    BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM)
    sock_filter filter[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, arch)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JGE | BPF_K, 0x40000000, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        FORBID(socket), FORBID(socketpair), FORBID(connect), FORBID(bind),
        FORBID(sendto), FORBID(sendmsg), FORBID(sendmmsg), FORBID(listen),
        FORBID(setns), FORBID(unshare), FORBID(mount), FORBID(umount2),
        FORBID(ptrace), FORBID(process_vm_readv), FORBID(process_vm_writev),
        FORBID(bpf), FORBID(perf_event_open), FORBID(keyctl), FORBID(add_key),
        FORBID(request_key), FORBID(setsid), FORBID(setpgid),
        FORBID(io_uring_setup), FORBID(io_uring_enter), FORBID(io_uring_register),
        FORBID(userfaultfd), FORBID(pidfd_getfd),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
#undef FORBID
    sock_fprog profile{static_cast<unsigned short>(std::size(filter)), filter};
    if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &profile) < 0) refuse("seccomp");
}

static void save(const string& path, string data, bool executable) {
    if (path.empty() || path[0] == '/' || path.find('\0') != string::npos ||
        path.find('\\') != string::npos || path.find(':') != string::npos)
        refuse("path");
    size_t pos = 0;
    while (pos < path.size()) {
        size_t split = path.find('/', pos);
        string part = path.substr(pos, split - pos);
        if (part.empty() || part[0] == '.' || part[0] == '-') refuse("path component");
        if (split == string::npos) break;
        if (mkdir(path.substr(0, split).c_str(), 0700) && errno != EEXIST)
            refuse("directory");
        pos = split + 1;
    }
    int fd = open(path.c_str(), O_CREAT | O_EXCL | O_WRONLY | O_NOFOLLOW | O_CLOEXEC,
                  executable ? 0700 : 0600);
    if (fd < 0) refuse("file");
    transfer(fd, data.data(), data.size(), true);
    if (close(fd)) refuse("file close");
}

static void binary() {
    int fd = open("program.bin", O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    struct stat info {};
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) ||
        info.st_size <= 0 || info.st_size > 12 * MiB) refuse("invalid artifact");
    std::array<char, 32768> chunk;
    off_t remaining = info.st_size;
    while (remaining > 0) {
        size_t n = std::min<off_t>(remaining, chunk.size());
        transfer(fd, chunk.data(), n, false);
        transfer(1, chunk.data(), n, true);
        remaining -= n;
    }
    close(fd);
}

static bool oom() {
    std::ifstream events("/sys/fs/cgroup/memory.events");
    string name;
    int count;
    while (events >> name >> count) if (name == "oom_kill" && count) return true;
    return false;
}

int main() {
    check_isolation();
    string stage = field(16), language = field(16), build = field(16), entry = field(192);
    unsigned timeout = number(30000), count = number(48);
    bool compile = stage == "compile", py = language == "python3";
    if ((!compile && stage != "execute" && stage != "symbols") ||
        (!py && language != "cpp17" && language != "cpp20") ||
        (build != "release" && build != "debug" && build != "asan" && build != "ubsan") ||
        timeout < 100 || !count) refuse("configuration");
    vector<string> sources;
    unsigned total = 0;
    for (unsigned i = 0; i < count; ++i) {
        string path = field(192), data = field(12 * MiB);
        total += data.size();
        bool executable = !py && !compile;
        if (total > 12 * MiB || (executable && (path != "program.bin" || count != 1)))
            refuse("payload");
        save(path, std::move(data), executable);
        auto dot = path.rfind('.');
        string ext = dot == string::npos ? "" : path.substr(dot);
        if (ext == ".cpp" || ext == ".cc" || ext == ".cxx" || ext == ".py")
            sources.push_back("./" + path);
    }

    vector<string> args;
    if (compile && !py) {
        args = {"/usr/local/bin/g++", language == "cpp17" ? "-std=gnu++17" : "-std=gnu++20",
                "-pipe", "-I.", "-fmax-errors=16", "-fdiagnostics-color=never",
                "-o", "program.bin"};
        if (build == "release") args.push_back("-O2");
        else {
            args.insert(args.end(), {"-O0", "-g", "-fno-omit-frame-pointer", "-DLOCAL", "-no-pie"});
            if (build == "asan") args.push_back("-fsanitize=address");
            if (build == "ubsan") args.push_back("-fsanitize=undefined");
            if (build == "debug") args.insert(args.end(), {
                "-fsanitize-coverage=trace-pc", "/usr/local/lib/cbtrace.o"
            });
        }
        args.insert(args.end(), sources.begin(), sources.end());
    } else if (compile) {
        args = {"/usr/local/bin/python3", "-I", "-S", "-m", "py_compile"};
        args.insert(args.end(), sources.begin(), sources.end());
    } else if (stage == "symbols" && !py) {
        args = {"/usr/bin/addr2line", "-f", "-C", "-e", "program.bin"};
    } else if (py) {
        if (std::find(sources.begin(), sources.end(), "./" + entry) == sources.end())
            refuse("entry");
        args = {"/usr/local/bin/python3", "-E", "-B", "-s", "-S", "./" + entry};
    } else {
        args = {"./program.bin"};
    }

    vector<char*> argv;
    for (auto& arg : args) argv.push_back(arg.data());
    argv.push_back(nullptr);
    auto start = Clock::now();
    pid_t child = fork();
    if (child < 0) refuse("fork");
    if (child == 0) {
        if (setpgid(0, 0) || (compile && dup2(2, 1) < 0)) refuse("child");
        restrict_child();
        execv(argv[0], argv.data());
        refuse("missing executable");
    }
    int status = 0;
    rusage usage {};
    bool timed_out = false;
    auto millis = [start] {
        return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - start).count();
    };
    while (true) {
        pid_t result = wait4(child, &status, WNOHANG, &usage);
        if (result == child) break;
        if (result < 0 && errno != EINTR) refuse("wait");
        if (millis() >= timeout) {
            timed_out = true;
            kill(child, SIGKILL);
        }
        usleep(1000);
    }
    const long elapsed = millis();
    kill(-child, SIGKILL);
    int code = WIFEXITED(status) ? WEXITSTATUS(status) : -1;
    int signum = WIFSIGNALED(status) ? WTERMSIG(status) : 0;
    if (compile && !py && code == 0 && !timed_out) binary();
    dprintf(2, "\nCBEND %d %ld %ld %d %d %d\n", code, elapsed, usage.ru_maxrss,
            signum, int(timed_out), int(oom()));
    return 0;
}
