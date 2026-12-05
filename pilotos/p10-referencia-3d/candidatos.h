/* Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause */
#ifndef IVT_P10_CANDIDATES_H
#define IVT_P10_CANDIDATES_H

#include <stdint.h>

#ifdef _WIN32
#define IVT_P10_EXPORT __declspec(dllexport)
#else
#define IVT_P10_EXPORT __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef void *(*p10_gl_loader)(const char *name);

IVT_P10_EXPORT uint32_t p10_abi_version(void);
/* Call on the thread with the active OpenGL 3.3 context, after the host draw tests. */
IVT_P10_EXPORT int32_t p10_raylib_triangle(p10_gl_loader loader, uint32_t *opaque_pixels);
/* Reads the embedded glTF fixture, with no caller data or files. */
IVT_P10_EXPORT int32_t p10_gltf_triangle(uint32_t *decoded_vertices);
/* Output pointers refer to one caller-owned uint32_t, written only on success.
   Status: 0 success, 1 invalid argument, 2 library or fixture failure. */

#ifdef __cplusplus
}
#endif

#endif
