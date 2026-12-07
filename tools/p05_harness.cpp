// P05: deformation candidates on a triangle mesh, built against libigl and Eigen (pinned by
// tools/p05_candidates.py; nothing of them is stored in this repository).
//
// Input (text, written by tools/p05_candidates.py):
//   V n            then n lines "x y"            rest vertices, pixels
//   F m            then m lines "a b c"          triangles
//   H k            then k blocks:                control points
//     "px py c" and c vertex indices             rest position and handle vertices
//   C m            then m lines "x y"            rest curve (the path given to path deformers)
//   P q            then q blocks:                poses
//     "name strength"
//     k lines "qx qy theta"                      posed control point and frame angle
//     "t" and t lines "i x y"                    target of each handle vertex
//     m lines "x y"                              posed curve
// Methods:
//   arap          igl::arap (2D, default energy, 30 iterations from the rest mesh), handle
//                 vertices fixed at their targets;
//   biharmonica   displacements minimizing the biharmonic energy (cotangent Laplacian and
//                 Voronoi mass), handle vertices fixed: igl::min_quad_with_fixed;
//   bbw-lbs       bounded biharmonic weights (igl::bbw, rows normalized after) of the k control
//                 points, then linear blend skinning with each control point's frame;
//   bbw-lbs4      the same weights cut to the 4 largest per vertex, negatives set to zero and
//                 renormalized (the R08 form: non-negative, sum 1, at most 4 influences);
//   idw-lbs       inverse squared distance weights (Shepard), then the same skinning;
//   plastic       the Plastic deformer of OpenToonz adapted to Eigen (tools/p05_plastic.hpp,
//                 BSD-3-Clause): Igarashi's ARAP in three linear steps, the handle vertices as
//                 point handles;
//   nijilive-caminho  the path deformer of nijilive (tools/p05_nijilive_path.hpp, BSD-2-Clause)
//                 on the same curve given to the editor's Path Deform;
//   pesos-bbw4    only the bbw-lbs4 weights, written as "matriz_pesos" (one row per vertex, one
//                 column per handle); used by the P06 bone rigs (the handles are the bones).
// Output: JSON with the precomputation time, one entry per pose (time, vertices) and, for the
// weight methods, weight statistics. A failure (singular system, solver refusal) is an "erro".
// SPDX-License-Identifier: BSD-2-Clause
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

#include <Eigen/Core>
#include <Eigen/Sparse>
#include <igl/arap.h>
#include <igl/bbw.h>
#include <igl/cotmatrix.h>
#include <igl/invert_diag.h>
#include <igl/massmatrix.h>
#include <igl/min_quad_with_fixed.h>

#include "p05_nijilive_path.hpp"
#include "p05_plastic.hpp"

namespace {

struct Pose {
    std::string name;
    double strength = 1;
    Eigen::MatrixXd frames;  // k x 3: qx qy theta
    Eigen::VectorXi targetIndex;
    Eigen::MatrixXd target;  // t x 2
    Eigen::MatrixXd curve;   // m x 2, posed path
};

struct Problem {
    Eigen::MatrixXd V;
    Eigen::MatrixXi F;
    Eigen::MatrixXd P;                     // k x 2
    std::vector<std::vector<int>> regions;  // handle vertices per control point
    Eigen::MatrixXd curve;                  // m x 2, rest path
    std::vector<Pose> poses;
};

Problem read(const char* path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open input");
    Problem p;
    std::string tag;
    int n, m, k, q;
    in >> tag >> n;
    p.V.resize(n, 2);
    for (int i = 0; i < n; ++i) in >> p.V(i, 0) >> p.V(i, 1);
    in >> tag >> m;
    p.F.resize(m, 3);
    for (int i = 0; i < m; ++i) in >> p.F(i, 0) >> p.F(i, 1) >> p.F(i, 2);
    in >> tag >> k;
    p.P.resize(k, 2);
    p.regions.resize(k);
    for (int j = 0; j < k; ++j) {
        int c;
        in >> p.P(j, 0) >> p.P(j, 1) >> c;
        p.regions[j].resize(c);
        for (int& v : p.regions[j]) in >> v;
    }
    int mc;
    in >> tag >> mc;
    if (tag != "C") throw std::runtime_error("expected the curve block C");
    p.curve.resize(mc, 2);
    for (int i = 0; i < mc; ++i) in >> p.curve(i, 0) >> p.curve(i, 1);
    in >> tag >> q;
    p.poses.resize(q);
    for (auto& pose : p.poses) {
        in >> pose.name >> pose.strength;
        pose.frames.resize(k, 3);
        for (int j = 0; j < k; ++j) in >> pose.frames(j, 0) >> pose.frames(j, 1) >> pose.frames(j, 2);
        int t;
        in >> t;
        pose.targetIndex.resize(t);
        pose.target.resize(t, 2);
        for (int i = 0; i < t; ++i) in >> pose.targetIndex(i) >> pose.target(i, 0) >> pose.target(i, 1);
        pose.curve.resize(mc, 2);
        for (int i = 0; i < mc; ++i) in >> pose.curve(i, 0) >> pose.curve(i, 1);
    }
    if (!in) throw std::runtime_error("truncated input");
    return p;
}

double ms_since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

struct Result {
    std::string error;
    double prep_ms = 0;
    std::vector<double> pose_ms;
    std::vector<Eigen::MatrixXd> U;
    std::string weights;  // JSON object or empty
    Eigen::MatrixXd W;    // weights, kept by the weight methods
};

// Handle vertices (each pose fixes the same ones, in the same order).
Eigen::VectorXi handle_vertices(const Problem& p) { return p.poses.empty() ? Eigen::VectorXi() : p.poses[0].targetIndex; }

void check_finite(const Eigen::MatrixXd& U, const char* what) {
    if (!U.allFinite()) throw std::runtime_error(std::string(what) + ": non-finite vertices");
}

Result run_arap(const Problem& p) {
    Result r;
    Eigen::VectorXi b = handle_vertices(p);
    igl::ARAPData data;
    data.max_iter = 30;
    auto t0 = std::chrono::steady_clock::now();
    if (!igl::arap_precomputation(p.V, p.F, 2, b, data)) throw std::runtime_error("arap_precomputation failed");
    r.prep_ms = ms_since(t0);
    for (const auto& pose : p.poses) {
        Eigen::MatrixXd U = p.V;
        auto t1 = std::chrono::steady_clock::now();
        if (!igl::arap_solve(pose.target, data, U)) throw std::runtime_error("arap_solve failed");
        r.pose_ms.push_back(ms_since(t1));
        check_finite(U, "arap");
        r.U.push_back(U);
    }
    return r;
}

Result run_biharmonic(const Problem& p) {
    Result r;
    Eigen::VectorXi b = handle_vertices(p);
    auto t0 = std::chrono::steady_clock::now();
    Eigen::SparseMatrix<double> L, M, Minv;
    igl::cotmatrix(p.V, p.F, L);
    igl::massmatrix(p.V, p.F, igl::MASSMATRIX_TYPE_VORONOI, M);
    igl::invert_diag(M, Minv);
    Eigen::SparseMatrix<double> Q = L.transpose() * Minv * L;
    igl::min_quad_with_fixed_data<double> data;
    Eigen::SparseMatrix<double> Aeq;
    if (!igl::min_quad_with_fixed_precompute(Q, b, Aeq, true, data))
        throw std::runtime_error("min_quad_with_fixed_precompute failed");
    r.prep_ms = ms_since(t0);
    for (const auto& pose : p.poses) {
        auto t1 = std::chrono::steady_clock::now();
        Eigen::MatrixXd bc(b.size(), 2);
        for (int i = 0; i < b.size(); ++i) bc.row(i) = pose.target.row(i) - p.V.row(b(i));
        Eigen::MatrixXd B = Eigen::MatrixXd::Zero(p.V.rows(), 2), Beq, D;
        if (!igl::min_quad_with_fixed_solve(data, B, bc, Beq, D)) throw std::runtime_error("min_quad_with_fixed_solve failed");
        Eigen::MatrixXd U = p.V + D;
        r.pose_ms.push_back(ms_since(t1));
        check_finite(U, "biharmonica");
        r.U.push_back(U);
    }
    return r;
}

std::string weight_stats(const Eigen::MatrixXd& raw, const Eigen::MatrixXd& W) {
    int none = 0, over4 = 0;
    double minw = raw.size() ? raw.minCoeff() : 0, maxdev = 0, maxdev_final = 0;
    for (int i = 0; i < W.rows(); ++i) {
        if (raw.row(i).maxCoeff() < 1e-6) ++none;
        int count = 0;
        for (int j = 0; j < W.cols(); ++j) count += W(i, j) > 1e-3;
        over4 += count > 4;
        maxdev = std::max(maxdev, std::fabs(raw.row(i).sum() - 1));
        maxdev_final = std::max(maxdev_final, std::fabs(W.row(i).sum() - 1));
    }
    char buf[512];
    std::snprintf(buf, sizeof buf,
                  "{\"peso_minimo_bruto\": %.9g, \"desvio_soma_bruto\": %.9g, \"desvio_soma_final\": %.9g, "
                  "\"peso_minimo_final\": %.9g, \"vertices_sem_influencia\": %d, \"vertices_com_mais_de_4\": %d, \"alcas\": %d}",
                  minw, maxdev, maxdev_final, W.size() ? W.minCoeff() : 0.0, none, over4, int(W.cols()));
    return buf;
}

void skin(const Problem& p, const Eigen::MatrixXd& W, Result& r) {
    for (const auto& pose : p.poses) {
        auto t1 = std::chrono::steady_clock::now();
        Eigen::MatrixXd U = Eigen::MatrixXd::Zero(p.V.rows(), 2);
        for (int j = 0; j < W.cols(); ++j) {
            double c = std::cos(pose.frames(j, 2)), s = std::sin(pose.frames(j, 2));
            for (int i = 0; i < p.V.rows(); ++i) {
                double w = W(i, j);
                if (w == 0) continue;
                double dx = p.V(i, 0) - p.P(j, 0), dy = p.V(i, 1) - p.P(j, 1);
                U(i, 0) += w * (pose.frames(j, 0) + c * dx - s * dy);
                U(i, 1) += w * (pose.frames(j, 1) + s * dx + c * dy);
            }
        }
        r.pose_ms.push_back(ms_since(t1));
        check_finite(U, "lbs");
        r.U.push_back(U);
    }
}

Eigen::MatrixXd normalize_rows(const Eigen::MatrixXd& W) {
    Eigen::MatrixXd N = W;
    for (int i = 0; i < N.rows(); ++i) {
        double sum = N.row(i).sum();
        if (sum > 0) N.row(i) /= sum;
        else N.row(i).setConstant(std::nan(""));  // no influence: reported, the skinning fails
    }
    return N;
}

Eigen::MatrixXd keep_largest(const Eigen::MatrixXd& W, int keep) {
    Eigen::MatrixXd out = Eigen::MatrixXd::Zero(W.rows(), W.cols());
    for (int i = 0; i < W.rows(); ++i) {
        std::vector<int> order(W.cols());
        for (int j = 0; j < W.cols(); ++j) order[j] = j;
        std::sort(order.begin(), order.end(), [&](int a, int b) { return W(i, a) > W(i, b) || (W(i, a) == W(i, b) && a < b); });
        for (int j = 0; j < std::min<int>(keep, int(W.cols())); ++j) out(i, order[j]) = std::max(0.0, W(i, order[j]));
    }
    return normalize_rows(out);
}

Result run_bbw(const Problem& p, int keep) {
    Result r;
    std::vector<int> bs;
    std::vector<int> owner;
    for (int j = 0; j < int(p.regions.size()); ++j)
        for (int v : p.regions[j])
            if (std::find(bs.begin(), bs.end(), v) == bs.end()) { bs.push_back(v); owner.push_back(j); }
    Eigen::VectorXi b(bs.size());
    Eigen::MatrixXd bc = Eigen::MatrixXd::Zero(bs.size(), p.regions.size());
    for (size_t i = 0; i < bs.size(); ++i) { b(i) = bs[i]; bc(i, owner[i]) = 1; }
    igl::BBWData data;
    data.active_set_params.max_iter = 8;
    data.verbosity = 0;
    data.partition_unity = false;  // not implemented in libigl (assert): rows are normalized below
    Eigen::MatrixXd raw;
    auto t0 = std::chrono::steady_clock::now();
    if (!igl::bbw(p.V, p.F, b, bc, data, raw)) throw std::runtime_error("bbw failed");
    Eigen::MatrixXd W = keep > 0 ? keep_largest(raw, keep) : normalize_rows(raw);
    r.prep_ms = ms_since(t0);
    r.weights = weight_stats(raw, W);
    r.W = W;
    skin(p, W, r);
    return r;
}

Result run_idw(const Problem& p) {
    Result r;
    auto t0 = std::chrono::steady_clock::now();
    Eigen::MatrixXd raw(p.V.rows(), p.P.rows());
    for (int i = 0; i < p.V.rows(); ++i)
        for (int j = 0; j < p.P.rows(); ++j) {
            double d2 = (p.V.row(i) - p.P.row(j)).squaredNorm();
            raw(i, j) = 1.0 / std::max(d2, 1e-12);
        }
    Eigen::MatrixXd W = normalize_rows(raw);
    r.prep_ms = ms_since(t0);
    r.weights = weight_stats(W, W);
    skin(p, W, r);
    return r;
}

Result run_plastic(const Problem& p) {
    Result r;
    Eigen::VectorXi b = handle_vertices(p);
    std::vector<int> handles(b.data(), b.data() + b.size());
    auto t0 = std::chrono::steady_clock::now();
    plastic::Deformer deformer(p.V, p.F, handles);
    r.prep_ms = ms_since(t0);
    for (const auto& pose : p.poses) {
        auto t1 = std::chrono::steady_clock::now();
        Eigen::MatrixXd U = deformer.deform(pose.target);
        r.pose_ms.push_back(ms_since(t1));
        check_finite(U, "plastic");
        r.U.push_back(U);
    }
    return r;
}

std::vector<nijilive::V2> to_v2(const Eigen::MatrixXd& M) {
    std::vector<nijilive::V2> out(M.rows());
    for (int i = 0; i < M.rows(); ++i) out[i] = {float(M(i, 0)), float(M(i, 1))};
    return out;
}

Result run_nijilive_path(const Problem& p) {
    Result r;
    if (p.curve.rows() < 2) throw std::runtime_error("nijilive-caminho: path with fewer than 2 points");
    auto t0 = std::chrono::steady_clock::now();
    nijilive::PathDeformer deformer(to_v2(p.V), to_v2(p.curve));
    r.prep_ms = ms_since(t0);
    for (const auto& pose : p.poses) {
        auto t1 = std::chrono::steady_clock::now();
        std::vector<nijilive::V2> out = deformer.deform(to_v2(pose.curve));
        Eigen::MatrixXd U(p.V.rows(), 2);
        for (int i = 0; i < p.V.rows(); ++i) U(i, 0) = out[i].x, U(i, 1) = out[i].y;
        r.pose_ms.push_back(ms_since(t1));
        r.U.push_back(U);  // non-finite vertices are measured, not refused
    }
    return r;
}

void write(const char* path, const std::string& method, const Problem& p, const Result& r) {
    FILE* f = std::fopen(path, "wb");
    if (!f) throw std::runtime_error("cannot write output");
    std::fprintf(f, "{\"metodo\": \"%s\", \"erro\": ", method.c_str());
    if (r.error.empty()) std::fprintf(f, "null");
    else {
        std::string e;
        for (char c : r.error) if (c != '"' && c != '\\' && static_cast<unsigned char>(c) >= 0x20) e += c;
        std::fprintf(f, "\"%s\"", e.c_str());
    }
    std::fprintf(f, ", \"tempo_preparo_ms\": %.6f, \"pesos\": %s, \"poses\": [", r.prep_ms, r.weights.empty() ? "null" : r.weights.c_str());
    for (size_t k = 0; k < r.U.size(); ++k) {
        std::fprintf(f, "%s\n {\"nome\": \"%s\", \"intensidade\": %.17g, \"tempo_pose_ms\": %.6f, \"vertices\": [", k ? "," : "",
                     p.poses[k].name.c_str(), p.poses[k].strength, r.pose_ms[k]);
        for (int i = 0; i < r.U[k].rows(); ++i)
            std::fprintf(f, "%s[%.17g, %.17g]", i ? ", " : "", r.U[k](i, 0), r.U[k](i, 1));
        std::fprintf(f, "]}");
    }
    std::fprintf(f, "]");
    if (method == "pesos-bbw4" && r.error.empty()) {
        std::fprintf(f, ", \"matriz_pesos\": [");
        for (int i = 0; i < r.W.rows(); ++i) {
            std::fprintf(f, "%s[", i ? ",\n" : "");
            for (int j = 0; j < r.W.cols(); ++j) std::fprintf(f, "%s%.17g", j ? ", " : "", r.W(i, j));
            std::fprintf(f, "]");
        }
        std::fprintf(f, "]");
    }
    std::fprintf(f, "}\n");
    std::fclose(f);
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 4) {
        std::fprintf(stderr, "usage: %s METHOD INPUT.txt OUTPUT.json\n", argv[0]);
        return 2;
    }
    std::string method = argv[1];
    if (method != "arap" && method != "biharmonica" && method != "bbw-lbs" && method != "bbw-lbs4" && method != "idw-lbs" &&
        method != "plastic" && method != "nijilive-caminho" && method != "pesos-bbw4") {
        std::fprintf(stderr, "unknown method %s\n", argv[1]);
        return 2;
    }
    try {
        Problem p = read(argv[2]);
        Result r;
        try {
            if (method == "arap") r = run_arap(p);
            else if (method == "biharmonica") r = run_biharmonic(p);
            else if (method == "bbw-lbs") r = run_bbw(p, 0);
            else if (method == "bbw-lbs4" || method == "pesos-bbw4") r = run_bbw(p, 4);
            else if (method == "plastic") r = run_plastic(p);
            else if (method == "nijilive-caminho") r = run_nijilive_path(p);
            else r = run_idw(p);
        } catch (const std::exception& e) {  // the method failed on this mesh: recorded
            r = Result();
            r.error = e.what();
        }
        write(argv[3], method, p, r);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "p05_harness: %s\n", e.what());
        return 1;
    }
    return 0;
}
