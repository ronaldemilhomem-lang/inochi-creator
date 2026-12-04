/* Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause */
#ifndef IVT_P09_FISICA_H
#define IVT_P09_FISICA_H

#include <stdint.h>

#if defined(_WIN32)
#define P09_API __declspec(dllexport)
#else
#define P09_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef struct P09Scene P09Scene;

enum {
    P09_PBD_RIGID = 0,
    P09_XPBD_SPRING,
    P09_BOX2D_RIGID,
    P09_BOX2D_SPRING
};

enum {
    P09_OK = 0,
    P09_ARGUMENT = -1,
    P09_SIMULATION = -2
};

typedef struct P09Config {
    float length_m;
    float gravity_m_s2;
    float frequency_hz;
    float angle_damping;
    float length_damping;
} P09Config;

typedef struct P09Sample {
    float x;
    float y;
} P09Sample;

P09_API uint32_t p09_abi_version(void);
/* Copies the fixed-size configuration. On success the caller owns *scene. */
P09_API int32_t p09_create(uint32_t model, const P09Config* config, P09Scene** scene);
/* Positions use meters, with down as positive Y. Each tick is 1/120 s.
 * Advance simulates at most 1,200 ticks, holding the anchor for the call.
 * It writes one sample of normalized displacement, with positive Y up. */
P09_API int32_t p09_advance(P09Scene* scene, uint32_t ticks, float x, float y, P09Sample* sample);
P09_API int32_t p09_reset(P09Scene* scene, float x, float y);
P09_API void p09_destroy(P09Scene* scene);

#ifdef __cplusplus
}
#endif

#endif
