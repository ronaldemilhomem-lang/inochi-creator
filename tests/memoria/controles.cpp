// SPDX-License-Identifier: BSD-2-Clause
// Q08 compiler calibration: intentional defects only in subprocesses.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <climits>

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const char* mode = argv[1];
    const int offset = argc > 2 ? std::atoi(argv[2]) : 16;
    if (!std::strcmp(mode, "undefined")) {
        volatile int value = INT_MAX;
        std::printf("%d\n", value + offset);
        return 0;
    }
    unsigned char* p = static_cast<unsigned char*>(std::malloc(8));
    *static_cast<volatile unsigned char*>(p) = 42;
    if (!std::strcmp(mode, "uaf")) {
        std::free(p); std::printf("%u\n", static_cast<unsigned>(*static_cast<volatile unsigned char*>(p))); return 0;
    }
    if (!std::strcmp(mode, "overflow")) {
        std::printf("%u\n", static_cast<unsigned>(*static_cast<volatile unsigned char*>(p + offset)));
        std::free(p); return 0;
    }
    if (!std::strcmp(mode, "clean")) { std::printf("%u\n", static_cast<unsigned>(*p)); std::free(p); return 0; }
    std::free(p); return 2;
}
