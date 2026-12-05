/* Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause */
module creator.referencia3d.modelo;

import inmath : mat4, vec2, vec3, vec4;
import std.algorithm : clamp, max;
import std.math : PI, cos, isFinite, sin, tan;

struct ReferenceVertex {
    vec3 position, normal, color;
}

private void ellipsoid(ref ReferenceVertex[] vertices, vec3 center, vec3 radius, vec3 color) {
    enum meridians = 24, bands = 16;

    ReferenceVertex vertex(int band, int meridian) {
        const latitude = PI * band / bands;
        const longitude = 2 * PI * meridian / meridians;
        auto unit = vec3(cast(float)(sin(latitude) * cos(longitude)), cast(float)cos(latitude),
                         cast(float)(sin(latitude) * sin(longitude)));
        auto position = center + vec3(unit.x * radius.x, unit.y * radius.y, unit.z * radius.z);
        auto normal = vec3(unit.x / radius.x, unit.y / radius.y, unit.z / radius.z).normalized;
        return ReferenceVertex(position, normal, color);
    }

    foreach (i; 0 .. bands) {
        foreach (j; 0 .. meridians) {
            auto a = vertex(i, j), b = vertex(i, j + 1);
            auto c = vertex(i + 1, j + 1), d = vertex(i + 1, j);
            if (i > 0) vertices ~= [a, b, d];
            if (i < bands - 1) vertices ~= [b, c, d];
        }
    }
}

/// An original procedural bust, centered in a right-handed Y-up reference space.
ReferenceVertex[] referenceBust() {
    ReferenceVertex[] vertices;
    const shell = vec3(.72, .76, .89);
    const recess = vec3(.29, .30, .48);
    const iris = vec3(.24, .62, .88);
    ellipsoid(vertices, vec3(0, -.73, 0), vec3(.83, .50, .30), vec3(.21, .27, .44));
    ellipsoid(vertices, vec3(0, -.27, .02), vec3(.26, .18, .24), vec3(.38, .43, .68));
    ellipsoid(vertices, vec3(0, -.06, .01), vec3(.17, .31, .18), shell);
    ellipsoid(vertices, vec3(0, .53, .02), vec3(.53, .70, .43), shell);
    foreach (sign; [-1f, 1f]) {
        ellipsoid(vertices, vec3(sign*.49, .48, .035), vec3(.108, .16, .089), shell);
        ellipsoid(vertices, vec3(sign*.55, .49, .09), vec3(.061, .096, .036), recess);
        ellipsoid(vertices, vec3(sign*.207, .61, .391), vec3(.116, .058, .041), recess);
        ellipsoid(vertices, vec3(sign*.196, .615, .424), vec3(.054, .049, .019), iris);
        ellipsoid(vertices, vec3(sign*.205, .733, .369), vec3(.106, .023, .027), recess);
    }
    ellipsoid(vertices, vec3(0, .476, .438), vec3(.078, .126, .121), shell);
    ellipsoid(vertices, vec3(0, .284, .407), vec3(.126, .024, .036), recess);
    return vertices;
}

struct ReferencePose {
    float yaw = 0;
    float pitch = 0;
    float roll = 0;
}

enum ReferenceProjection { orthographic, perspective }

private float finiteAngle(float degrees, float limit) {
    return isFinite(degrees) ? clamp(degrees, -limit, limit) : 0;
}

mat4 referenceRotation(ReferencePose pose) {
    enum radians = PI / 180;
    // inmath's rotation convention uses the opposite sign for column vectors.
    return mat4.rotation(-finiteAngle(pose.roll, 180) * radians, 0, 0, 1)
         * mat4.rotation(-finiteAngle(pose.pitch, 89) * radians, 1, 0, 0)
         * mat4.rotation(-finiteAngle(pose.yaw, 180) * radians, 0, 1, 0);
}

mat4 referenceCamera(int width, int height, ReferenceProjection projection) {
    const aspect = cast(float)max(width, 1) / max(height, 1);
    const fit = max(1f, 1f / aspect);
    enum near = .2f, far = 12f;
    const view = mat4.translation(0, 0, -4.35);
    if (projection == ReferenceProjection.orthographic) {
        const top = 1.47f * fit;
        return mat4.orthographic(-top * aspect, top * aspect, -top, top, near, far) * view;
    }
    const scale = 1f / (fit * tan(cast(float)(PI / 9)));
    mat4 perspective;
    perspective.clear(0);
    perspective.matrix[0][0] = scale / aspect;
    perspective.matrix[1][1] = scale;
    perspective.matrix[2][2] = -(far + near) / (far - near);
    perspective.matrix[2][3] = -2 * far * near / (far - near);
    perspective.matrix[3][2] = -1;
    return perspective * view;
}

/// Coordinates in the displayed preview, with the origin at the top left.
vec2 referencePixel(vec3 position, ReferencePose pose, ReferenceProjection projection, int width, int height) {
    const clip = referenceCamera(width, height, projection) * referenceRotation(pose) * vec4(position, 1);
    return vec2((.5f + .5f * clip.x / clip.w) * width, (.5f - .5f * clip.y / clip.w) * height);
}
