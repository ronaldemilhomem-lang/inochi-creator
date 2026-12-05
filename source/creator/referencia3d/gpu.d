/* Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause */
module creator.referencia3d.gpu;

import bindbc.opengl;
import creator.referencia3d.modelo;
import std.exception : enforce;

bool referenceContextSupported() {
    GLint major, minor;
    glGetIntegerv(GL_MAJOR_VERSION, &major);
    glGetIntegerv(GL_MINOR_VERSION, &minor);
    return major > 3 || (major == 3 && minor >= 2);
}

private enum vertexSource = "#version 150\n"
    ~ "in vec3 point; in vec3 normal; in vec3 color; out vec3 tint;\n"
    ~ "uniform mat4 camera; uniform mat4 orientation;\n"
    ~ "void main(){ vec3 n=normalize(mat3(orientation)*normal);\n"
    ~ "float light=0.34+0.66*max(dot(n,normalize(vec3(-0.4,0.55,0.85))),0.0);\n"
    ~ "tint=color*light; gl_Position=camera*orientation*vec4(point,1.0); }";
private enum fragmentSource = "#version 150\n"
    ~ "in vec3 tint; out vec4 pixel; void main(){ pixel=vec4(tint,1.0); }";

private GLuint compileShader(GLenum stage, const(char)* source) {
    const shader = glCreateShader(stage);
    enforce(shader != 0, "could not create reference shader");
    scope(failure) glDeleteShader(shader);
    glShaderSource(shader, 1, &source, null);
    glCompileShader(shader);
    GLint ok;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
    enforce(ok != 0, "could not compile the reference GLSL 1.50 shader");
    return shader;
}

/// All OpenGL state changed by the reference draw. Indexed flags cover only its first target.
struct ReferenceDrawState {
    GLint drawFramebuffer, program, vao, depthFunction;
    GLint[4] viewport;
    GLboolean blend, depth, cull, scissor, stencil, writeDepth;
    GLboolean[4] writeColor;

    static ReferenceDrawState capture() {
        ReferenceDrawState state;
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &state.drawFramebuffer);
        glGetIntegerv(GL_CURRENT_PROGRAM, &state.program);
        glGetIntegerv(GL_VERTEX_ARRAY_BINDING, &state.vao);
        glGetIntegerv(GL_DEPTH_FUNC, &state.depthFunction);
        glGetIntegerv(GL_VIEWPORT, state.viewport.ptr);
        state.blend = glIsEnabledi(GL_BLEND, 0);
        state.depth = glIsEnabled(GL_DEPTH_TEST);
        state.cull = glIsEnabled(GL_CULL_FACE);
        state.scissor = glIsEnabled(GL_SCISSOR_TEST);
        state.stencil = glIsEnabled(GL_STENCIL_TEST);
        glGetBooleanv(GL_DEPTH_WRITEMASK, &state.writeDepth);
        glGetBooleani_v(GL_COLOR_WRITEMASK, 0, state.writeColor.ptr);
        return state;
    }

    void restore() const {
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, drawFramebuffer);
        glUseProgram(program);
        glBindVertexArray(vao);
        glViewport(viewport[0], viewport[1], viewport[2], viewport[3]);
        glDepthFunc(depthFunction);
        glDepthMask(writeDepth);
        glColorMaski(0, writeColor[0], writeColor[1], writeColor[2], writeColor[3]);
        if (blend) glEnablei(GL_BLEND, 0);
        else glDisablei(GL_BLEND, 0);
        void restoreFlag(GLenum flag, GLboolean enabled) {
            if (enabled) glEnable(flag);
            else glDisable(flag);
        }
        restoreFlag(GL_DEPTH_TEST, depth);
        restoreFlag(GL_CULL_FACE, cull);
        restoreFlag(GL_SCISSOR_TEST, scissor);
        restoreFlag(GL_STENCIL_TEST, stencil);
    }
}

/// A thread-affine renderer. Close it while the Creator's OpenGL context is current.
final class ReferenceRenderer {
    private GLuint program, vao, buffer, color, depth, target;
    private GLint cameraLocation, orientationLocation;
    private GLsizei points;
    private int width, height;

    this() {
        enforce(referenceContextSupported(), "the reference viewport requires OpenGL 3.2");
        scope(failure) close();
        GLint previousVao, previousBuffer;
        glGetIntegerv(GL_VERTEX_ARRAY_BINDING, &previousVao);
        glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &previousBuffer);
        scope(exit) {
            glBindVertexArray(previousVao);
            glBindBuffer(GL_ARRAY_BUFFER, previousBuffer);
        }
        const vert = compileShader(GL_VERTEX_SHADER, vertexSource);
        scope(exit) glDeleteShader(vert);
        const frag = compileShader(GL_FRAGMENT_SHADER, fragmentSource);
        scope(exit) glDeleteShader(frag);
        program = glCreateProgram();
        enforce(program != 0, "could not create reference program");
        glAttachShader(program, vert);
        glAttachShader(program, frag);
        glBindAttribLocation(program, 0, "point");
        glBindAttribLocation(program, 1, "normal");
        glBindAttribLocation(program, 2, "color");
        glLinkProgram(program);
        GLint linked;
        glGetProgramiv(program, GL_LINK_STATUS, &linked);
        enforce(linked != 0, "could not link reference program");
        glDetachShader(program, vert);
        glDetachShader(program, frag);
        cameraLocation = glGetUniformLocation(program, "camera");
        orientationLocation = glGetUniformLocation(program, "orientation");

        const vertices = referenceBust();
        points = cast(GLsizei)vertices.length;
        glGenVertexArrays(1, &vao);
        glGenBuffers(1, &buffer);
        enforce(vao && buffer, "could not allocate reference geometry");
        glBindVertexArray(vao);
        glBindBuffer(GL_ARRAY_BUFFER, buffer);
        glBufferData(GL_ARRAY_BUFFER, vertices.length * ReferenceVertex.sizeof, vertices.ptr, GL_STATIC_DRAW);
        foreach (i; 0 .. 3) {
            glEnableVertexAttribArray(i);
            glVertexAttribPointer(i, 3, GL_FLOAT, GL_FALSE, ReferenceVertex.sizeof,
                                  cast(const(void)*)(3 * i * float.sizeof));
        }
    }

    private void resize(int w, int h) {
        if (w == width && h == height) return;
        GLint boundTexture, boundDepth, drawFramebuffer, unpackBuffer;
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &boundTexture);
        glGetIntegerv(GL_RENDERBUFFER_BINDING, &boundDepth);
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &drawFramebuffer);
        glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING, &unpackBuffer);
        scope(exit) {
            glBindTexture(GL_TEXTURE_2D, boundTexture);
            glBindRenderbuffer(GL_RENDERBUFFER, boundDepth);
            glBindFramebuffer(GL_DRAW_FRAMEBUFFER, drawFramebuffer);
            glBindBuffer(GL_PIXEL_UNPACK_BUFFER, unpackBuffer);
        }
        GLuint nextColor, nextDepth, nextTarget;
        scope(failure) {
            glDeleteFramebuffers(1, &nextTarget);
            glDeleteRenderbuffers(1, &nextDepth);
            glDeleteTextures(1, &nextColor);
        }
        glGenTextures(1, &nextColor);
        glGenRenderbuffers(1, &nextDepth);
        glGenFramebuffers(1, &nextTarget);
        enforce(nextColor && nextDepth && nextTarget, "could not allocate reference target");
        glBindBuffer(GL_PIXEL_UNPACK_BUFFER, 0);
        glBindTexture(GL_TEXTURE_2D, nextColor);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, null);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glBindRenderbuffer(GL_RENDERBUFFER, nextDepth);
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, w, h);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, nextTarget);
        glFramebufferTexture2D(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, nextColor, 0);
        glFramebufferRenderbuffer(GL_DRAW_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, nextDepth);
        enforce(glCheckFramebufferStatus(GL_DRAW_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE,
                "the reference framebuffer is incomplete");

        // Callers sample the returned texture after the draw, without binding it across a resize.
        glDeleteFramebuffers(1, &target);
        glDeleteRenderbuffers(1, &depth);
        glDeleteTextures(1, &color);
        target = nextTarget;
        color = nextColor;
        depth = nextDepth;
        width = w;
        height = h;
    }

    uint render(ReferencePose pose, ReferenceProjection projection, int w, int h) {
        enforce(program && w > 0 && h > 0 && w <= 1024 && h <= 1024, "invalid reference viewport");
        resize(w, h);
        const state = ReferenceDrawState.capture();
        scope(exit) state.restore();
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, target);
        glViewport(0, 0, w, h);
        glDisable(GL_SCISSOR_TEST);
        glDisable(GL_CULL_FACE);
        glDisable(GL_STENCIL_TEST);
        glDisablei(GL_BLEND, 0);
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LESS);
        glDepthMask(GL_TRUE);
        glColorMaski(0, GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        const GLfloat[4] clear = [0, 0, 0, 0];
        const GLfloat far = 1;
        glClearBufferfv(GL_COLOR, 0, clear.ptr);
        glClearBufferfv(GL_DEPTH, 0, &far);
        glUseProgram(program);
        glBindVertexArray(vao);
        const camera = referenceCamera(w, h, projection);
        const orientation = referenceRotation(pose);
        glUniformMatrix4fv(cameraLocation, 1, GL_TRUE, camera.ptr);
        glUniformMatrix4fv(orientationLocation, 1, GL_TRUE, orientation.ptr);
        glDrawArrays(GL_TRIANGLES, 0, points);
        return color;
    }

    void close() {
        if (!program) return;
        glDeleteProgram(program);
        glDeleteBuffers(1, &buffer);
        glDeleteVertexArrays(1, &vao);
        glDeleteFramebuffers(1, &target);
        glDeleteRenderbuffers(1, &depth);
        glDeleteTextures(1, &color);
        program = buffer = vao = target = depth = color = 0;
        width = height = 0;
    }
}
