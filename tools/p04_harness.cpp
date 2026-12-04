// P04: mesh generation candidates over the alpha mask of an image.
//
// Pipeline shared by every candidate (alpha threshold 15, as the editor):
//   1. marching squares over the pixel centers -> closed loops, opaque side on the left;
//      diagonal opaque pixels are joined (saddle cells keep the center opaque);
//   2. loops with |area| < --area-min px^2 are dropped (isolated noise pixels and tiny holes);
//   3. Clipper2 offset by --margin px (miter joins): the contour passes only 0.35-0.5 px from
//      the pixel centers, so simplifying it directly moves edges onto opaque centers, and a
//      thin band (the 2 px diagonal is 1.4 px wide across) can collapse;
//   4. Ramer-Douglas-Peucker (Clipper2) with --eps px (eps <= margin keeps every opaque center
//      inside: each original point stays within eps of the simplified boundary);
//   5. Clipper2 intersection with the image rectangle, Positive fill rule -> simple rings,
//      outers and holes, all inside [0,w]x[0,h].
// Candidates (triangulation of the rings):
//   earcut       mapbox/earcut.hpp, rings only;
//   cdt          artem-ogre/CDT, constrained Delaunay over the rings, outside and holes erased;
//   cdt-interno  CDT with ring edges split to <= --spacing px and interior grid points
//                (--spacing px apart, at least spacing/2 from the boundary), for deformation;
//   clipper2     Clipper2 Triangulate (beta in Clipper2 2.0.1), rings only.
// Output per candidate: JSON with vertices (pixel coordinates, image spans [0,w]x[0,h]),
// triangle indices, timings and counters. Vertices with identical coordinates are merged.
// Third-party sources are fetched at pinned commits by tools/p04_candidates.py; none is
// stored in this repository.
// SPDX-License-Identifier: BSD-2-Clause
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

#include "clipper2/clipper.h"
#include "CDT.h"
#include "mapbox/earcut.hpp"

namespace {

using Clipper2Lib::Path64;
using Clipper2Lib::Paths64;
using Clipper2Lib::Point64;

const int ALPHA_THRESHOLD = 15;
// Clipper2 works on integers. In half-pixel units, the rounding of intersection points made
// rings cross each other (fuzz: CDT refused 3-6% of random masks, earcut and clipper2 overlapped
// triangles), so the rings use 1/1024 px.
const int64_t UNIT = 1024;

struct Params {
    double eps = 1.0;
    double margin = 1.0;
    double area_min = 4.0;
    double spacing = 32.0;
    int reps = 5;
};

struct Image {
    int w = 0, h = 0;
    std::vector<uint8_t> alpha;
};

struct Mesh {
    std::vector<double> xy;          // pixel coordinates, x0 y0 x1 y1 ...
    std::vector<uint32_t> indices;
    std::string error;
};

struct Rings {
    std::unique_ptr<Clipper2Lib::PolyTree64> tree = std::make_unique<Clipper2Lib::PolyTree64>();  // UNIT coordinates
    Paths64 flat;
    int loops = 0, dropped_area = 0, dropped_rdp = 0;
};

Image read_pgm(const char* path) {
    FILE* f = std::fopen(path, "rb");
    if (!f) throw std::runtime_error("cannot open input");
    char magic[3] = {0};
    int w, h, maxval;
    if (std::fscanf(f, "%2s %d %d %d", magic, &w, &h, &maxval) != 4 || std::strcmp(magic, "P5") || maxval != 255)
        throw std::runtime_error("input must be a binary PGM with maxval 255");
    std::fgetc(f);
    Image img;
    img.w = w;
    img.h = h;
    img.alpha.resize(size_t(w) * h);
    if (std::fread(img.alpha.data(), 1, img.alpha.size(), f) != img.alpha.size())
        throw std::runtime_error("truncated PGM");
    std::fclose(f);
    return img;
}

inline uint64_t key(int64_t x, int64_t y) { return (uint64_t(uint32_t(x)) << 32) | uint32_t(y); }

// Marching squares over the padded grid of pixel centers. Sample (i, j), i in [0, w+1], is pixel
// (i-1, j-1); its doubled coordinate is (2i-1, 2j-1). Edge midpoints have doubled integer coordinates.
Paths64 march(const Image& img) {
    auto opaque = [&](int i, int j) {
        int x = i - 1, y = j - 1;
        return x >= 0 && y >= 0 && x < img.w && y < img.h && img.alpha[size_t(y) * img.w + x] >= ALPHA_THRESHOLD;
    };
    std::unordered_map<uint64_t, Point64> next;
    std::vector<uint64_t> starts;
    auto add = [&](Point64 a, Point64 b, double px, double py) {
        // Orient a->b so the opaque reference point (px, py) lies on the positive side.
        double cross = double(b.x - a.x) * (py - a.y) - double(b.y - a.y) * (px - a.x);
        if (cross < 0) std::swap(a, b);
        next[key(a.x, a.y)] = b;
        starts.push_back(key(a.x, a.y));
    };
    for (int j = 0; j <= img.h; ++j) {
        for (int i = 0; i <= img.w; ++i) {
            bool tl = opaque(i, j), tr = opaque(i + 1, j), br = opaque(i + 1, j + 1), bl = opaque(i, j + 1);
            int count = tl + tr + br + bl;
            if (count == 0 || count == 4) continue;
            Point64 top(2 * i, 2 * j - 1), right(2 * i + 1, 2 * j), bottom(2 * i, 2 * j + 1), left(2 * i - 1, 2 * j);
            double cx = 2.0 * i, cy = 2.0 * j;  // cell center
            Point64 ctl(2 * i - 1, 2 * j - 1), ctr(2 * i + 1, 2 * j - 1), cbr(2 * i + 1, 2 * j + 1), cbl(2 * i - 1, 2 * j + 1);
            if (count == 2 && tl == br) {
                // Saddle: opaque diagonal joined, the two transparent corners are cut off.
                if (tl) { add(top, right, cx, cy); add(bottom, left, cx, cy); }
                else { add(left, top, cx, cy); add(right, bottom, cx, cy); }
                continue;
            }
            std::vector<Point64> cross;
            if (tl != tr) cross.push_back(top);
            if (tr != br) cross.push_back(right);
            if (br != bl) cross.push_back(bottom);
            if (bl != tl) cross.push_back(left);
            Point64 ref = tl ? ctl : tr ? ctr : br ? cbr : cbl;
            add(cross[0], cross[1], double(ref.x), double(ref.y));
        }
    }
    Paths64 loops;
    std::unordered_map<uint64_t, bool> used;
    for (uint64_t s : starts) {
        if (used[s]) continue;
        Path64 loop;
        uint64_t k = s;
        while (!used[k]) {
            used[k] = true;
            Point64 p(int64_t(int32_t(k >> 32)), int64_t(int32_t(k & 0xffffffffu)));
            loop.push_back(p);
            Point64 n = next.at(k);
            k = key(n.x, n.y);
        }
        loops.push_back(std::move(loop));
    }
    return loops;
}

void flatten(const Clipper2Lib::PolyPath64& node, Paths64& out) {
    for (const auto& child : node) {
        out.push_back(child->Polygon());
        flatten(*child, out);
    }
}

Rings prepare(const Image& img, const Params& p) {
    Rings r;
    Paths64 loops = march(img);
    r.loops = int(loops.size());
    double total = 0;
    for (const auto& l : loops) total += Clipper2Lib::Area(l);
    Paths64 kept;
    for (auto& l : loops) {
        for (auto& q : l) { q.x *= UNIT / 2; q.y *= UNIT / 2; }  // half pixels -> UNIT
        if (total < 0) std::reverse(l.begin(), l.end());  // outers positive, holes negative
        if (std::fabs(Clipper2Lib::Area(l)) / double(UNIT * UNIT) < p.area_min) { ++r.dropped_area; continue; }
        kept.push_back(std::move(l));
    }
    Paths64 grown = p.margin > 0
        ? Clipper2Lib::InflatePaths(kept, double(UNIT) * p.margin, Clipper2Lib::JoinType::Miter, Clipper2Lib::EndType::Polygon, 2.0)
        : kept;
    Paths64 simple;
    for (const auto& g : grown) {
        Path64 s = Clipper2Lib::RamerDouglasPeucker(g, double(UNIT) * p.eps);
        if (s.size() < 3) { ++r.dropped_rdp; continue; }
        simple.push_back(std::move(s));
    }
    const int64_t fw = UNIT * img.w, fh = UNIT * img.h, zero = 0;
    Path64 frame = {Point64(zero, zero), Point64(fw, zero), Point64(fw, fh), Point64(zero, fh)};
    if (Clipper2Lib::Area(frame) < 0) std::reverse(frame.begin(), frame.end());
    Clipper2Lib::Clipper64 clipper;
    clipper.PreserveCollinear(false);
    clipper.AddSubject(simple);
    clipper.AddClip(Paths64{frame});
    clipper.Execute(Clipper2Lib::ClipType::Intersection, Clipper2Lib::FillRule::Positive, *r.tree);
    flatten(*r.tree, r.flat);
    return r;
}

// Merge identical coordinates; triangles keep their order.
Mesh build(const std::vector<double>& xy, const std::vector<uint32_t>& tri) {
    Mesh m;
    std::map<std::pair<double, double>, uint32_t> seen;
    std::vector<uint32_t> remap(xy.size() / 2);
    for (size_t i = 0; i < xy.size() / 2; ++i) {
        auto k = std::make_pair(xy[2 * i], xy[2 * i + 1]);
        auto it = seen.find(k);
        if (it == seen.end()) {
            it = seen.emplace(k, uint32_t(m.xy.size() / 2)).first;
            m.xy.push_back(k.first);
            m.xy.push_back(k.second);
        }
        remap[i] = it->second;
    }
    m.indices.reserve(tri.size());
    for (uint32_t t : tri) m.indices.push_back(remap[t]);
    return m;
}

void earcut_node(const Clipper2Lib::PolyPath64& node, std::vector<double>& xy, std::vector<uint32_t>& tri) {
    for (const auto& outer : node) {
        std::vector<std::vector<std::array<double, 2>>> poly;
        auto ring = [&](const Path64& path) {
            std::vector<std::array<double, 2>> r;
            for (const auto& q : path) r.push_back({double(q.x) / UNIT, double(q.y) / UNIT});
            poly.push_back(std::move(r));
        };
        ring(outer->Polygon());
        for (const auto& hole : *outer) ring(hole->Polygon());
        uint32_t base = uint32_t(xy.size() / 2);
        for (const auto& r : poly)
            for (const auto& q : r) { xy.push_back(q[0]); xy.push_back(q[1]); }
        for (uint32_t i : mapbox::earcut<uint32_t>(poly)) tri.push_back(base + i);
        for (const auto& hole : *outer) earcut_node(*hole, xy, tri);  // islands inside holes
    }
}

Mesh run_earcut(const Rings& r) {
    std::vector<double> xy;
    std::vector<uint32_t> tri;
    earcut_node(*r.tree, xy, tri);
    return build(xy, tri);
}

double seg_dist(double px, double py, double ax, double ay, double bx, double by) {
    double dx = bx - ax, dy = by - ay, len2 = dx * dx + dy * dy;
    double t = len2 > 0 ? std::max(0.0, std::min(1.0, ((px - ax) * dx + (py - ay) * dy) / len2)) : 0.0;
    double ex = ax + t * dx - px, ey = ay + t * dy - py;
    return std::sqrt(ex * ex + ey * ey);
}

Mesh run_cdt(const Rings& r, bool interior, const Params& p) {
    std::vector<CDT::V2d<double>> verts;
    std::vector<CDT::Edge> edges;
    std::vector<std::array<double, 4>> segments;  // boundary in pixel coordinates
    for (const auto& path : r.flat) {
        CDT::VertInd first = CDT::VertInd(verts.size());
        for (size_t i = 0; i < path.size(); ++i) {
            double ax = double(path[i].x) / UNIT, ay = double(path[i].y) / UNIT;
            const auto& nq = path[(i + 1) % path.size()];
            double bx = double(nq.x) / UNIT, by = double(nq.y) / UNIT;
            segments.push_back({ax, ay, bx, by});
            int parts = interior ? std::max(1, int(std::ceil(std::hypot(bx - ax, by - ay) / p.spacing))) : 1;
            for (int k = 0; k < parts; ++k) {
                double t = double(k) / parts;
                verts.emplace_back(ax + t * (bx - ax), ay + t * (by - ay));
            }
        }
        CDT::VertInd count = CDT::VertInd(verts.size()) - first;
        for (CDT::VertInd i = 0; i < count; ++i) edges.emplace_back(first + i, first + (i + 1) % count);
    }
    if (interior && !segments.empty()) {
        double max_x = 0, max_y = 0;
        for (const auto& s : segments) {
            max_x = std::max({max_x, s[0], s[2]});
            max_y = std::max({max_y, s[1], s[3]});
        }
        // Grid aligned to the image origin, so the points do not depend on the contour.
        for (double y = p.spacing / 2; y < max_y; y += p.spacing) {
            for (double x = p.spacing / 2; x < max_x; x += p.spacing) {
                bool inside = false;  // even-odd over every ring
                double nearest = 1e300;
                for (const auto& s : segments) {
                    if ((s[1] > y) != (s[3] > y) && x < s[0] + (y - s[1]) * (s[2] - s[0]) / (s[3] - s[1])) inside = !inside;
                    nearest = std::min(nearest, seg_dist(x, y, s[0], s[1], s[2], s[3]));
                }
                if (inside && nearest >= p.spacing / 2) verts.emplace_back(x, y);
            }
        }
    }
    Mesh m;
    if (edges.empty()) return m;
    CDT::RemoveDuplicatesAndRemapEdges(verts, edges);
    CDT::Triangulation<double> cdt(CDT::VertexInsertionOrder::Auto, CDT::IntersectingConstraintEdges::NotAllowed, 0.0);
    cdt.insertVertices(verts);
    cdt.insertEdges(edges);
    cdt.eraseOuterTrianglesAndHoles();
    std::vector<double> xy;
    for (const auto& v : cdt.vertices) { xy.push_back(v.x); xy.push_back(v.y); }
    std::vector<uint32_t> tri;
    for (const auto& t : cdt.triangles)
        for (auto v : t.vertices) tri.push_back(uint32_t(v));
    return build(xy, tri);
}

Mesh run_clipper2(const Rings& r) {
    Mesh m;
    if (r.flat.empty()) return m;
    Paths64 solution;
    auto result = Clipper2Lib::Triangulate(r.flat, solution, true);
    if (result != Clipper2Lib::TriangulateResult::success) {
        static const char* names[] = {"success", "fail", "no_polygons", "paths_intersect"};
        m.error = std::string("Triangulate: ") + names[int(result)];
        return m;
    }
    std::vector<double> xy;
    std::vector<uint32_t> tri;
    for (const auto& t : solution) {
        if (t.size() != 3) { m.error = "Triangulate returned a path with " + std::to_string(t.size()) + " points"; return m; }
        for (const auto& q : t) {
            tri.push_back(uint32_t(xy.size() / 2));
            xy.push_back(double(q.x) / UNIT);
            xy.push_back(double(q.y) / UNIT);
        }
    }
    return build(xy, tri);
}

Mesh run(const std::string& name, const Image& img, const Params& p, Rings& rings, double& prep_ms) {
    auto t0 = std::chrono::steady_clock::now();
    rings = prepare(img, p);
    auto t1 = std::chrono::steady_clock::now();
    prep_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    if (name == "earcut") return run_earcut(rings);
    if (name == "cdt") return run_cdt(rings, false, p);
    if (name == "cdt-interno") return run_cdt(rings, true, p);
    if (name == "clipper2") return run_clipper2(rings);
    throw std::runtime_error("unknown candidate " + name);
}

std::string escape(const std::string& s) {
    std::string out;
    for (char c : s) {
        if (c == '"' || c == '\\') out += '\\';
        if (static_cast<unsigned char>(c) >= 0x20) out += c;
    }
    return out;
}

void write_json(const char* path, const std::string& image, const std::string& name, const Image& img, const Params& p,
                const Mesh& m, const Rings& rings, const std::vector<double>& total, const std::vector<double>& prep) {
    FILE* f = std::fopen(path, "wb");
    if (!f) throw std::runtime_error("cannot write output");
    auto median = [](std::vector<double> v) { std::sort(v.begin(), v.end()); return v[v.size() / 2]; };
    std::fprintf(f, "{\"imagem\": \"%s\", \"processador\": \"%s\", \"largura\": %d, \"altura\": %d,\n", escape(image).c_str(),
                 name.c_str(), img.w, img.h);
    std::fprintf(f, " \"parametros\": {\"limiar_alfa\": %d, \"eps_px\": %.17g, \"margem_px\": %.17g, \"area_minima_px2\": %.17g, \"espacamento_px\": %.17g, \"repeticoes\": %d},\n",
                 ALPHA_THRESHOLD, p.eps, p.margin, p.area_min, name == "cdt-interno" ? p.spacing : 0.0, p.reps);
    std::fprintf(f, " \"contornos\": {\"lacos\": %d, \"descartados_area\": %d, \"descartados_rdp\": %d, \"aneis\": %d},\n",
                 rings.loops, rings.dropped_area, rings.dropped_rdp, int(rings.flat.size()));
    std::fprintf(f, " \"tempo_ms\": %.6f, \"tempo_preparo_ms\": %.6f, \"tempos_ms\": [", median(total), median(prep));
    for (size_t i = 0; i < total.size(); ++i) std::fprintf(f, "%s%.6f", i ? ", " : "", total[i]);
    std::fprintf(f, "],\n \"erro\": %s%s%s,\n \"vertices\": [", m.error.empty() ? "null" : "\"",
                 escape(m.error).c_str(), m.error.empty() ? "" : "\"");
    for (size_t i = 0; i < m.xy.size() / 2; ++i)
        std::fprintf(f, "%s[%.17g, %.17g]", i ? ", " : "", m.xy[2 * i], m.xy[2 * i + 1]);
    std::fprintf(f, "],\n \"indices\": [");
    for (size_t i = 0; i < m.indices.size(); ++i) std::fprintf(f, "%s%u", i ? ", " : "", m.indices[i]);
    std::fprintf(f, "]}\n");
    std::fclose(f);
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 5) {
        std::fprintf(stderr, "usage: %s CANDIDATE INPUT.pgm IMAGE_NAME OUTPUT.json [--eps E] [--margin M] [--area-min A] [--spacing S] [--reps N]\n", argv[0]);
        return 2;
    }
    Params p;
    for (int i = 5; i + 1 < argc; i += 2) {
        std::string opt = argv[i];
        double v = std::atof(argv[i + 1]);
        if (opt == "--eps") p.eps = v;
        else if (opt == "--margin") p.margin = v;
        else if (opt == "--area-min") p.area_min = v;
        else if (opt == "--spacing") p.spacing = v;
        else if (opt == "--reps") p.reps = std::max(1, int(v));
        else { std::fprintf(stderr, "unknown option %s\n", opt.c_str()); return 2; }
    }
    try {
        Image img = read_pgm(argv[2]);
        std::vector<double> total, prep;
        Mesh mesh;
        Rings rings;
        for (int k = 0; k < p.reps; ++k) {
            double prep_ms = 0;
            auto t0 = std::chrono::steady_clock::now();
            Mesh m;
            try {
                m = run(argv[1], img, p, rings, prep_ms);
            } catch (const std::exception& e) {  // the candidate failed on this image: recorded, not fatal
                m = Mesh();
                m.error = e.what();
            }
            total.push_back(std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count());
            prep.push_back(prep_ms);
            bool failed = !m.error.empty();
            if (k == 0) mesh = std::move(m);
            if (failed) break;
        }
        write_json(argv[4], argv[3], argv[1], img, p, mesh, rings, total, prep);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "p04_harness: %s\n", e.what());
        return 1;
    }
    return 0;
}
