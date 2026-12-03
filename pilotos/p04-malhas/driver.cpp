// Copyright (c) 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
// Isolated research process; never linked to the editor or included in an installer.
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <locale>
#include <stdexcept>
#include <string>
#include <vector>
#if defined(P04_cdt)
#include <CDT.h>
#else
#include <mapbox/earcut.hpp>
#endif

using Point = std::array<double, 2>;
using Ring = std::vector<Point>;
struct Component { std::vector<Ring> rings; Ring interior; };
constexpr std::uint32_t max_vertices = 4096;
constexpr std::uint32_t max_triangles = 4 * max_vertices;

std::uint32_t count(std::uint32_t maximum) {
    std::uint64_t value = 0;
    if (!(std::cin >> value) || value > maximum) throw std::runtime_error("invalid count");
    return static_cast<std::uint32_t>(value);
}
Point point() {
    Point p{};
    if (!(std::cin >> p[0] >> p[1]) || !std::isfinite(p[0]) || !std::isfinite(p[1]) ||
        std::abs(p[0]) > 1e6 || std::abs(p[1]) > 1e6) throw std::runtime_error("invalid point");
    return p;
}

int main(int argc, char** argv) {
    try {
        std::cin.imbue(std::locale::classic());
        std::cout.imbue(std::locale::classic());
        bool cloud = false, refine = false;
        for (int i = 1; i < argc; ++i) {
            const std::string flag(argv[i]);
            if (flag == "--point-cloud") cloud = true;
            else if (flag == "--refine") refine = true;
            else throw std::runtime_error("unknown option");
        }
#if defined(P04_cdt)
        if (refine) throw std::runtime_error("refine is an earcut-only variant");
#else
        if (cloud) throw std::runtime_error("earcut requires polygon rings");
#endif
        std::string magic;
        if (!(std::cin >> std::setw(32) >> magic) || magic != "P04_INPUT_V1") throw std::runtime_error("protocol version");
        const auto component_count = count(64);
        if (!component_count) throw std::runtime_error("empty input");
        std::vector<Component> components;
        std::vector<Point> points;
        for (std::uint32_t c = 0; c < component_count; ++c) {
            Component component;
            const auto rings = count(128), interior = count(max_vertices);
            if (!rings) throw std::runtime_error("missing outer ring");
            for (std::uint32_t r = 0; r < rings; ++r) {
                const auto n = count(max_vertices);
                if (n < 3 || points.size() + n > max_vertices) throw std::runtime_error("ring size");
                Ring ring;
                for (std::uint32_t j = 0; j < n; ++j) { const auto p = point(); ring.push_back(p); points.push_back(p); }
                component.rings.push_back(ring);
            }
            if (points.size() + interior > max_vertices) throw std::runtime_error("vertex limit");
            for (std::uint32_t j = 0; j < interior; ++j) { const auto p = point(); component.interior.push_back(p); points.push_back(p); }
            components.push_back(component);
        }
        std::cin >> std::ws;
        if (std::cin.peek() != std::char_traits<char>::eof()) throw std::runtime_error("trailing input");
        const auto begin = std::chrono::steady_clock::now();
        std::vector<std::uint32_t> indices;
#if defined(P04_cdt)
        std::vector<CDT::V2d<double>> vertices;
        std::vector<CDT::Edge> edges;
        std::uint32_t offset = 0;
        for (const auto& component : components) {
            for (const auto& ring : component.rings) {
                const auto n = static_cast<std::uint32_t>(ring.size());
                for (std::uint32_t i = 0; i < n; ++i) edges.emplace_back(offset + i, offset + (i + 1) % n);
                offset += n;
            }
            offset += static_cast<std::uint32_t>(component.interior.size());
        }
        for (const auto& p : points) vertices.emplace_back(p[0], p[1]);
        CDT::Triangulation<double> triangulation(CDT::VertexInsertionOrder::AsProvided);
        triangulation.insertVertices(vertices);
        if (cloud) triangulation.eraseSuperTriangle();
        else { triangulation.insertEdges(edges); triangulation.eraseOuterTrianglesAndHoles(); }
        points.clear();
        for (const auto& p : triangulation.vertices) points.push_back({p.x, p.y});
        for (const auto& t : triangulation.triangles) for (const auto i : t.vertices) indices.push_back(i);
#else
        std::uint32_t offset = 0;
        for (const auto& component : components) {
            auto polygon = component.rings;
            // Earcut's documented single-point hole represents a Steiner point.
            for (const auto& p : component.interior) polygon.push_back(Ring{p});
            auto local = mapbox::earcut<std::uint32_t>(polygon);
            if (refine) {
                Ring coords;
                for (const auto& ring : polygon) coords.insert(coords.end(), ring.begin(), ring.end());
                mapbox::refine(local, coords);
            }
            for (const auto index : local) indices.push_back(offset + index);
            for (const auto& ring : polygon) offset += static_cast<std::uint32_t>(ring.size());
        }
#endif
        const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now() - begin).count();
        if (points.size() > max_vertices || indices.size() % 3 || indices.size() / 3 > max_triangles) throw std::runtime_error("output limit");
        std::cout << "P04_RESULT_V1 " << points.size() << ' ' << indices.size() / 3 << ' ' << elapsed << '\n' << std::setprecision(17);
        for (const auto& p : points) std::cout << p[0] << ' ' << p[1] << '\n';
        for (std::size_t i = 0; i < indices.size(); i += 3) std::cout << indices[i] << ' ' << indices[i+1] << ' ' << indices[i+2] << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << std::string(error.what()).substr(0, 512) << '\n';
        return 2;
    } catch (...) { std::cerr << "unknown candidate failure\n"; return 3; }
}
