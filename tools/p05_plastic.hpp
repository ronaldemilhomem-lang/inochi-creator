// P05: Plastic deformer of OpenToonz, adapted to Eigen for the comparison harness.
//
// Adapted from OpenToonz, toonz/sources/tnzext/plasticdeformer.cpp at commit
// 7dc554613a3a2254128cc854c61d0db152143743 (P02 catalog, decision "adaptar"). It implements
// Igarashi, Moscovich and Hughes, "As-Rigid-As-Possible Shape Manipulation" (2005) in three
// linear steps: (1) similarity-invariant positions with the handles as Lagrange constraints,
// (2) each triangle fitted rigidly to step 1 and rescaled to its rest size, (3) the fitted
// triangles glued by least squares with the handles fixed. Changes from the original:
//   - tlin/SuperLU replaced by Eigen::SparseLU (steps 1 and 3) and a dense 4x4 solve (step 2);
//   - handles are mesh vertices (a constraint on one vertex), not free points in a face;
//   - every vertex has rigidity 1 (OpenToonz lets the user paint it);
//   - a failed factorization is reported as an error; OpenToonz copies the rest mesh instead.
//
// Original notice (OpenToonz LICENSE.txt):
//   All contributions by DWANGO: Copyright (c) 2016 - 2026, DWANGO Co., Ltd. All rights reserved.
//   All other contributions: Copyright (c) 2016 - 2026, the respective contributors.
//   All rights reserved.
//   Redistribution and use in source and binary forms, with or without modification, are
//   permitted provided that the following conditions are met:
//   1. Redistributions of source code must retain the above copyright notice, this list of
//      conditions and the following disclaimer.
//   2. Redistributions in binary form must reproduce the above copyright notice, this list of
//      conditions and the following disclaimer in the documentation and/or other materials
//      provided with the distribution.
//   3. Neither the name of the copyright holder nor the names of its contributors may be used
//      to endorse or promote products derived from this software without specific prior
//      written permission.
//   THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS
//   OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF
//   MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
//   COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
//   EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE
//   GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED
//   AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
//   NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
//   OF THE POSSIBILITY OF SUCH DAMAGE.
// SPDX-License-Identifier: BSD-3-Clause
#pragma once

#include <algorithm>
#include <cmath>
#include <map>
#include <memory>
#include <stdexcept>
#include <utility>
#include <vector>

#include <Eigen/Dense>
#include <Eigen/Sparse>

namespace plastic {

// p = p0 + x * (p1 - p0) + y * (orthogonal of p1 - p0), as tcg::point_ops::ortCoords.
inline Eigen::Vector2d ort_coords(const Eigen::Vector2d& p, const Eigen::Vector2d& p0, const Eigen::Vector2d& p1) {
    Eigen::Vector2d v01 = p1 - p0, v02 = p - p0;
    double den = v01.squaredNorm();
    return {(v01.x() * v02.x() + v01.y() * v02.y()) / den, (v01.y() * v02.x() - v01.x() * v02.y()) / den};
}

// Sparse matrix assembled by (row, col) += value, like tlin::spmat.
class Builder {
public:
    explicit Builder(int n) : n_(n) {}
    double& at(int r, int c) { return entries_[{r, c}]; }
    double get(int r, int c) const {
        auto it = entries_.find({r, c});
        return it == entries_.end() ? 0.0 : it->second;
    }
    Eigen::SparseMatrix<double> matrix(int n) const {
        std::vector<Eigen::Triplet<double>> t;
        t.reserve(entries_.size());
        for (const auto& [rc, v] : entries_) t.emplace_back(rc.first, rc.second, v);
        Eigen::SparseMatrix<double> m(n, n);
        m.setFromTriplets(t.begin(), t.end());
        m.makeCompressed();
        return m;
    }
    int size() const { return n_; }

private:
    int n_;
    std::map<std::pair<int, int>, double> entries_;
};

// Step 1 entries of one triangle corner, as addGValues (w = rigidity).
inline void add_g(int v0x, int v0y, int v1x, int v1y, int v2x, int v2y, double px, double py, double w, Builder& G) {
    double sqPy = py * py, one_px = 1.0 - px;
    double a = w * (one_px * one_px + sqPy), b = w * (px * one_px - sqPy), c = w * (py * one_px + px * py),
           d = w * (px * px + sqPy);
    sqPy *= w;
    one_px *= w;
    px *= w;
    py *= w;
    G.at(v0x, v0x) += a; G.at(v0x, v1x) += b; G.at(v0x, v1y) += c; G.at(v0x, v2x) -= one_px; G.at(v0x, v2y) -= py;
    G.at(v0y, v0y) += a; G.at(v0y, v1x) -= py; G.at(v0y, v1y) += b; G.at(v0y, v2x) += py; G.at(v0y, v2y) -= one_px;
    G.at(v1x, v0x) += b; G.at(v1x, v0y) += -py; G.at(v1x, v1x) += d; G.at(v1x, v2x) += -px; G.at(v1x, v2y) += py;
    G.at(v1y, v0x) += c; G.at(v1y, v0y) += b; G.at(v1y, v1y) += d; G.at(v1y, v2x) -= py; G.at(v1y, v2y) -= px;
    G.at(v2x, v0x) -= one_px; G.at(v2x, v0y) += py; G.at(v2x, v1x) -= px; G.at(v2x, v1y) -= py; G.at(v2x, v2x) += w;
    G.at(v2y, v0x) -= py; G.at(v2y, v0y) -= one_px; G.at(v2y, v1x) += py; G.at(v2y, v1y) -= px; G.at(v2y, v2y) += w;
}

class Deformer {
public:
    // V: n x 2 rest vertices; F: m x 3 triangles; handles: vertex indices (at least 2).
    Deformer(const Eigen::MatrixXd& V, const Eigen::MatrixXi& F, const std::vector<int>& handles)
        : V_(V), F_(F), handles_(handles) {
        if (handles_.size() < 2) throw std::runtime_error("plastic: fewer than 2 handles");
        const int n = int(V.rows()), h = int(handles_.size());
        // Step 1: C = G plus one 2D Lagrange constraint per handle (handle vertex = target).
        Builder C(2 * (n + h));
        for (int f = 0; f < F.rows(); ++f) {
            int v0 = F(f, 0), v1 = F(f, 1), v2 = F(f, 2);
            Eigen::Vector2d p0 = V.row(v0), p1 = V.row(v1), p2 = V.row(v2);
            Eigen::Vector2d c2 = ort_coords(p2, p0, p1), c0 = ort_coords(p0, p1, p2), c1 = ort_coords(p1, p2, p0);
            add_g(2 * v0, 2 * v0 + 1, 2 * v1, 2 * v1 + 1, 2 * v2, 2 * v2 + 1, c2.x(), c2.y(), 1.0, C);
            add_g(2 * v1, 2 * v1 + 1, 2 * v2, 2 * v2 + 1, 2 * v0, 2 * v0 + 1, c0.x(), c0.y(), 1.0, C);
            add_g(2 * v2, 2 * v2 + 1, 2 * v0, 2 * v0 + 1, 2 * v1, 2 * v1 + 1, c1.x(), c1.y(), 1.0, C);
        }
        for (int i = 0; i < h; ++i) {
            int j = 2 * (n + i), vx = 2 * handles_[i];
            C.at(j, vx) += 1.0;
            C.at(j + 1, vx + 1) += 1.0;
            C.at(vx, j) = C.get(j, vx);
            C.at(vx + 1, j + 1) = C.get(j + 1, vx + 1);
        }
        invC_.compute(C.matrix(2 * (n + h)));
        if (invC_.info() != Eigen::Success) throw std::runtime_error("plastic: step 1 factorization failed");
        // Step 2: one 4x4 system per triangle (buildF), factorized once.
        rel_.resize(F.rows());
        invF_.resize(F.rows());
        for (int f = 0; f < F.rows(); ++f) {
            Eigen::Vector2d p0 = V.row(F(f, 0)), p1 = V.row(F(f, 1)), p2 = V.row(F(f, 2));
            Eigen::Vector2d c = ort_coords(p2, p0, p1);
            rel_[f] = c;
            double px = c.x(), py = c.y(), one_px = 1.0 - px, sqPy = py * py;
            Eigen::Matrix4d M = Eigen::Matrix4d::Zero();
            M(0, 0) = 1.0 + one_px * one_px + sqPy;
            M(1, 1) = M(0, 0);
            M(0, 2) = px * one_px - sqPy;
            M(0, 3) = py * one_px + px * py;
            M(1, 2) = -M(0, 3);
            M(1, 3) = M(0, 2);
            M(2, 0) = M(0, 2);
            M(2, 1) = M(1, 2);
            M(3, 0) = M(0, 3);
            M(3, 1) = M(1, 3);
            M(2, 2) = 1.0 + px * px + sqPy;
            M(3, 3) = M(2, 2);
            invF_[f] = M.partialPivLu();
        }
        // Step 3: K = H (edge Laplacian) plus one 1D constraint per handle.
        Builder K(n + h);
        auto add_h = [&](int a, int b) {
            K.at(a, a) += 1.0;
            K.at(b, a) -= 1.0;
            K.at(a, b) -= 1.0;
            K.at(b, b) += 1.0;
        };
        for (int f = 0; f < F.rows(); ++f) {
            add_h(F(f, 0), F(f, 1));
            add_h(F(f, 1), F(f, 2));
            add_h(F(f, 2), F(f, 0));
        }
        for (int i = 0; i < h; ++i) {
            K.at(n + i, handles_[i]) += 1.0;
            K.at(handles_[i], n + i) = K.get(n + i, handles_[i]);
        }
        invK_.compute(K.matrix(n + h));
        if (invK_.info() != Eigen::Success) throw std::runtime_error("plastic: step 3 factorization failed");
    }

    // targets: h x 2, one row per handle (same order as the constructor).
    Eigen::MatrixXd deform(const Eigen::MatrixXd& targets) const {
        const int n = int(V_.rows()), h = int(handles_.size());
        Eigen::VectorXd q = Eigen::VectorXd::Zero(2 * (n + h));
        for (int i = 0; i < h; ++i) {
            q(2 * (n + i)) = targets(i, 0);
            q(2 * (n + i) + 1) = targets(i, 1);
        }
        Eigen::VectorXd out = invC_.solve(q);
        Eigen::VectorXd fx = Eigen::VectorXd::Zero(n + h), fy = Eigen::VectorXd::Zero(n + h);
        auto add_f = [](int a, int b, double fit0, double fit1, Eigen::VectorXd& f) {
            double d = fit0 - fit1;
            f(a) += d;
            f(b) -= d;
        };
        for (int f = 0; f < F_.rows(); ++f) {
            int v0 = F_(f, 0), v1 = F_(f, 1), v2 = F_(f, 2);
            double px = rel_[f].x(), py = rel_[f].y();
            double ax = out(2 * v0), ay = out(2 * v0 + 1), bx = out(2 * v1), by = out(2 * v1 + 1), cx = out(2 * v2),
                   cy = out(2 * v2 + 1);
            Eigen::Vector4d c(ax + cx * (1.0 - px) + cy * py, ay - cx * py + cy * (1.0 - px), bx + cx * px - cy * py,
                              by + cy * px + cx * py);
            Eigen::Vector4d v = invF_[f].solve(c);
            Eigen::Vector2d t0(v(0), v(1)), t1(v(2), v(3));
            Eigen::Vector2d t2(t0.x() + px * (t1.x() - t0.x()) + py * (t1.y() - t0.y()),
                               t0.y() + px * (t1.y() - t0.y()) + py * (t0.x() - t1.x()));
            Eigen::Vector2d bar = (t0 + t1 + t2) / 3.0;
            Eigen::Vector2d r0 = V_.row(v0), r1 = V_.row(v1);
            double scale = std::sqrt((r1 - r0).squaredNorm() / (t1 - t0).squaredNorm());
            t0 = scale * (t0 - bar) + bar;
            t1 = scale * (t1 - bar) + bar;
            t2 = scale * (t2 - bar) + bar;
            add_f(v0, v1, t0.x(), t1.x(), fx);
            add_f(v0, v1, t0.y(), t1.y(), fy);
            add_f(v1, v2, t1.x(), t2.x(), fx);
            add_f(v1, v2, t1.y(), t2.y(), fy);
            add_f(v2, v0, t2.x(), t0.x(), fx);
            add_f(v2, v0, t2.y(), t0.y(), fy);
        }
        for (int i = 0; i < h; ++i) {
            fx(n + i) = targets(i, 0);
            fy(n + i) = targets(i, 1);
        }
        Eigen::VectorXd x = invK_.solve(fx), y = invK_.solve(fy);
        Eigen::MatrixXd U(n, 2);
        U.col(0) = x.head(n);
        U.col(1) = y.head(n);
        return U;
    }

private:
    Eigen::MatrixXd V_;
    Eigen::MatrixXi F_;
    std::vector<int> handles_;
    Eigen::SparseLU<Eigen::SparseMatrix<double>> invC_, invK_;
    std::vector<Eigen::Vector2d> rel_;
    std::vector<Eigen::PartialPivLU<Eigen::Matrix4d>> invF_;
};

}  // namespace plastic
