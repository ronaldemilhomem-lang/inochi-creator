/* Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause */
#include "candidatos.h"
#define GRAPHICS_API_OPENGL_33
#define RLGL_IMPLEMENTATION
#include <rlgl.h>

int32_t p10_raylib_triangle(p10_gl_loader loader, uint32_t *opaque_pixels) {
    enum { size = 64 };
    if (!loader || !opaque_pixels) return 1;
    // Standalone rlgl borrows the host's context. No second window or context is created.
    rlLoadExtensions((void *)loader);
    if (!GLAD_GL_VERSION_3_3) return 2;
    rlglInit(size, size);
    unsigned int texture = rlLoadTexture(NULL, size, size, RL_PIXELFORMAT_UNCOMPRESSED_R8G8B8A8, 1);
    unsigned int framebuffer = rlLoadFramebuffer();
    rlFramebufferAttach(framebuffer, texture, RL_ATTACHMENT_COLOR_CHANNEL0, RL_ATTACHMENT_TEXTURE2D, 0);
    if (!texture || !framebuffer || !rlFramebufferComplete(framebuffer)) {
        rlUnloadFramebuffer(framebuffer);
        rlUnloadTexture(texture);
        rlglClose();
        return 2;
    }
    rlEnableFramebuffer(framebuffer);
    rlViewport(0, 0, size, size);
    rlClearColor(0, 0, 0, 0);
    rlClearScreenBuffers();
    rlDisableDepthTest();
    rlMatrixMode(RL_PROJECTION);
    rlLoadIdentity();
    rlMatrixMode(RL_MODELVIEW);
    rlLoadIdentity();
    rlBegin(RL_TRIANGLES);
    rlColor4ub(90, 170, 250, 255);
    rlVertex3f(-.65f, -.55f, 0);
    rlVertex3f(.65f, -.55f, 0);
    rlVertex3f(0, .65f, 0);
    rlEnd();
    rlDrawRenderBatchActive();
    rlDisableFramebuffer();
    unsigned char *pixels = rlReadTexturePixels(texture, size, size, RL_PIXELFORMAT_UNCOMPRESSED_R8G8B8A8);
    uint32_t count = 0;
    if (pixels) {
        for (int i = 0; i < size * size; i++) {
            if (pixels[i * 4 + 2] == 250 && pixels[i * 4 + 3] == 255) count++;
        }
    }
    RL_FREE(pixels);
    rlUnloadFramebuffer(framebuffer);
    rlUnloadTexture(texture);
    rlglClose();
    if (!count) return 2;
    *opaque_pixels = count;
    return 0;
}
