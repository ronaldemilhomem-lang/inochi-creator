// SPDX-License-Identifier: BSD-2-Clause
// Q07 static-analysis calibration only. Deliberate defect is NEVER executed.
#ifdef Q07_POSITIVE
int q07_control() {
    int* value = nullptr;
    return *value;
}
#else
int q07_control() { return 0; }
#endif
