// P05: path deformation of nijilive, adapted for the comparison harness.
//
// Adapted from nijilive at commit 0d9589a0e53343f158925adfbd5218d5014aaee0 (P02 catalog,
// decision "adaptar"):
//   source/nijilive/core/nodes/deformer/path.d   PathDeformer.deformChildren, cacheClosestPoints
//   source/nijilive/core/nodes/deformer/curve.d  SplineCurve (uniform Catmull-Rom on t in [0, 1])
//   source/nijilive/math/veca_ops.d              projection on and composition from the axes
// Each vertex is mapped once to the parameter t of the closest point of the rest curve (local
// minimum of the squared distance on [0, 1], as std.numeric.findLocalMin), and kept as its normal
// and tangential distances to that point. A pose rebuilds it from the posed curve at the same t:
// unlike the editor's Path Deform, the tangential distance is kept, so vertices beyond the ends
// follow the end frames. Float arithmetic, as the original. Changes from the original: plain
// scalar code instead of its SIMD lanes; Brent's minimizer written from the algorithm (Phobos'
// findLocalMin is not copied); no node transforms (vertices and curve in the same space).
//
// Original notice (nijilive LICENSE):
//   BSD 2-Clause License
//   Copyright (c) 2020, Inochi2D Project
//   Copyright (c) 2024, nijigenerate Project
//   All rights reserved.
//   Redistribution and use in source and binary forms, with or without modification, are
//   permitted provided that the following conditions are met:
//   1. Redistributions of source code must retain the above copyright notice, this list of
//      conditions and the following disclaimer.
//   2. Redistributions in binary form must reproduce the above copyright notice, this list of
//      conditions and the following disclaimer in the documentation and/or other materials
//      provided with the distribution.
//   THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS
//   OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF
//   MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
//   COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
//   EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE
//   GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED
//   AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
//   NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
//   OF THE POSSIBILITY OF SUCH DAMAGE.
// SPDX-License-Identifier: BSD-2-Clause
#pragma once

#include <algorithm>
#include <cmath>
#include <limits>
#include <vector>

namespace nijilive {

struct V2 {
    float x = 0, y = 0;
};

// SplineCurve.evaluatePoints / evaluateDerivatives (len >= 2). For t = 1 the segment index is
// len - 1, clamped to len - 2 while the local parameter stays 0, as in the original.
class Spline {
public:
    explicit Spline(std::vector<V2> points) : p_(std::move(points)) {}

    V2 point(float t) const {
        int n = int(p_.size());
        if (n == 2) return {p_[0].x * (1 - t) + p_[1].x * t, p_[0].y * (1 - t) + p_[1].y * t};
        Seg s = segment(t);
        float lt = s.lt, lt2 = lt * lt, lt3 = lt2 * lt;
        return {0.5f * (s.A.x + s.B.x * lt + s.C.x * lt2 + s.D.x * lt3), 0.5f * (s.A.y + s.B.y * lt + s.C.y * lt2 + s.D.y * lt3)};
    }

    V2 derivative(float t) const {
        int n = int(p_.size());
        if (n == 2) return {p_[1].x - p_[0].x, p_[1].y - p_[0].y};
        Seg s = segment(t);
        float lt = s.lt, lt2 = lt * lt;
        return {0.5f * (s.B.x + 2.0f * s.C.x * lt + 3.0f * s.D.x * lt2), 0.5f * (s.B.y + 2.0f * s.C.y * lt + 3.0f * s.D.y * lt2)};
    }

private:
    struct Seg {
        float lt;
        V2 A, B, C, D;
    };

    Seg segment(float t) const {
        int len = int(p_.size());
        float seg = t * float(len - 1);
        int index = int(seg);
        int i1 = std::clamp(index, 0, len - 2), i0 = std::max(0, i1 - 1), i2 = std::min(len - 1, i1 + 1),
            i3 = std::min(len - 1, i2 + 1);
        const V2 &p0 = p_[i0], &p1 = p_[i1], &p2 = p_[i2], &p3 = p_[i3];
        Seg s;
        s.lt = seg - float(index);
        s.A = {2.0f * p1.x, 2.0f * p1.y};
        s.B = {p2.x - p0.x, p2.y - p0.y};
        s.C = {2.0f * p0.x - 5.0f * p1.x + 4.0f * p2.x - p3.x, 2.0f * p0.y - 5.0f * p1.y + 4.0f * p2.y - p3.y};
        s.D = {-p0.x + 3.0f * p1.x - 3.0f * p2.x + p3.x, -p0.y + 3.0f * p1.y - 3.0f * p2.y + p3.y};
        return s;
    }

    std::vector<V2> p_;
};

// Brent's local minimizer on [a, b] (golden section with parabolic steps), tolerances
// sqrt(float epsilon) as findLocalMin's defaults.
template <typename F>
float local_min(F f, float a, float b) {
    const float golden = 0.3819660112501051f;
    const float tol = std::sqrt(std::numeric_limits<float>::epsilon());
    float x = a + golden * (b - a), w = x, v = x;
    float fx = f(x), fw = fx, fv = fx;
    float d = 0, e = 0;
    for (int iter = 0; iter < 200; ++iter) {
        float m = 0.5f * (a + b);
        float tol1 = tol * std::fabs(x) + tol, tol2 = 2 * tol1;
        if (std::fabs(x - m) <= tol2 - 0.5f * (b - a)) break;
        bool golden_step = true;
        if (std::fabs(e) > tol1) {
            float r = (x - w) * (fx - fv), q = (x - v) * (fx - fw), p = (x - v) * q - (x - w) * r;
            q = 2 * (q - r);
            if (q > 0) p = -p;
            q = std::fabs(q);
            float etemp = e;
            e = d;
            if (std::fabs(p) < std::fabs(0.5f * q * etemp) && p > q * (a - x) && p < q * (b - x)) {
                d = p / q;
                float u = x + d;
                if (u - a < tol2 || b - u < tol2) d = (x < m) ? tol1 : -tol1;
                golden_step = false;
            }
        }
        if (golden_step) {
            e = (x < m) ? b - x : a - x;
            d = golden * e;
        }
        float u = (std::fabs(d) >= tol1) ? x + d : x + (d > 0 ? tol1 : -tol1);
        float fu = f(u);
        if (fu <= fx) {
            if (u < x) b = x; else a = x;
            v = w; fv = fw; w = x; fw = fx; x = u; fx = fu;
        } else {
            if (u < x) a = u; else b = u;
            if (fu <= fw || w == x) { v = w; fv = fw; w = u; fw = fu; }
            else if (fu <= fv || v == x || v == w) { v = u; fv = fu; }
        }
    }
    return x;
}

inline V2 unit(V2 t, V2 fallback) {
    float len = std::sqrt(t.x * t.x + t.y * t.y);
    if (!(len > 1e-8f) || !std::isfinite(len)) return fallback;
    return {t.x / len, t.y / len};
}

class PathDeformer {
public:
    PathDeformer(const std::vector<V2>& vertices, const std::vector<V2>& restCurve) : rest_(restCurve) {
        t_.resize(vertices.size());
        a_.resize(vertices.size());
        b_.resize(vertices.size());
        for (size_t i = 0; i < vertices.size(); ++i) {
            V2 v = vertices[i];
            float t = local_min([&](float s) {
                V2 c = rest_.point(s);
                float dx = c.x - v.x, dy = c.y - v.y;
                return dx * dx + dy * dy;
            }, 0.0f, 1.0f);
            V2 base = rest_.point(t), tangent = unit(rest_.derivative(t), {1, 0}), normal{-tangent.y, tangent.x};
            float dx = v.x - base.x, dy = v.y - base.y;
            t_[i] = t;
            a_[i] = dx * normal.x + dy * normal.y;
            b_[i] = dx * tangent.x + dy * tangent.y;
            tangent0_.push_back(tangent);
        }
    }

    std::vector<V2> deform(const std::vector<V2>& posedCurve) const {
        Spline posed(posedCurve);
        std::vector<V2> out(t_.size());
        for (size_t i = 0; i < t_.size(); ++i) {
            V2 base = posed.point(t_[i]), tangent = unit(posed.derivative(t_[i]), tangent0_[i]), normal{-tangent.y, tangent.x};
            out[i] = {base.x + a_[i] * normal.x + b_[i] * tangent.x, base.y + a_[i] * normal.y + b_[i] * tangent.y};
        }
        return out;
    }

private:
    Spline rest_;
    std::vector<float> t_, a_, b_;
    std::vector<V2> tangent0_;
};

}  // namespace nijilive
