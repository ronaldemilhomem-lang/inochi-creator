/* SPDX-License-Identifier: BSD-2-Clause
   Q07 compiler calibration only; never executed or linked into the editor. */
module controle;
version (Q07Positive) {
    deprecated("Q07 controlled deprecation") void oldApi() {}
    void control() { oldApi(); }
} else {
    void control() {}
}
