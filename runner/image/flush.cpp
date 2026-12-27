// A diagnostic rerun only. Its outcome never substitutes for the original.
#include <cstdio>
#include <iostream>

namespace {
struct FlushOutput {
    FlushOutput() {
        std::setvbuf(stdout, nullptr, _IONBF, 0);
        std::cout.setf(std::ios::unitbuf);
    }
} force;
}
