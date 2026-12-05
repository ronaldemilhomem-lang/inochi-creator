/* Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause */
#include "candidatos.h"
#include <fastgltf/core.hpp>
#include <fastgltf/tools.hpp>

uint32_t p10_abi_version() { return 1; }

int32_t p10_gltf_triangle(uint32_t *decoded_vertices) {
    if (!decoded_vertices) return 1;
    // One original triangle with the vertex data inline and no filesystem resources.
    const char fixture[] = R"({
      "asset":{"version":"2.0"},"scene":0,"scenes":[{"nodes":[0]}],"nodes":[{"mesh":0}],
      "meshes":[{"primitives":[{"attributes":{"POSITION":0}}]}],
      "buffers":[{"byteLength":36,"uri":"data:application/octet-stream;base64,AACAvwAAAAAAAAAAAACAPwAAAAAAAAAAAAAAAAAAgD8AAAAA"}],
      "bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":36}],
      "accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","min":[-1,0,0],"max":[1,1,0]}]
    })";
    try {
        auto bytes = fastgltf::GltfDataBuffer::FromBytes(reinterpret_cast<const std::byte *>(fixture), sizeof(fixture) - 1);
        if (!bytes) return 2;
        fastgltf::Parser parser;
        auto loaded = parser.loadGltf(bytes.get(), {});
        if (!loaded) return 2;
        const auto &asset = loaded.get();
        if (fastgltf::validate(asset) != fastgltf::Error::None || asset.meshes.size() != 1 ||
            asset.meshes[0].primitives.size() != 1 || asset.accessors.size() != 1) return 2;
        const auto &primitive = asset.meshes[0].primitives[0];
        const auto positions = primitive.findAttribute("POSITION");
        if (positions == primitive.attributes.end() || positions->accessorIndex != 0) return 2;
        const auto &accessor = asset.accessors[0];
        if (accessor.count != 3 || accessor.type != fastgltf::AccessorType::Vec3) return 2;
        const auto left = fastgltf::getAccessorElement<fastgltf::math::fvec3>(asset, accessor, 0);
        const auto right = fastgltf::getAccessorElement<fastgltf::math::fvec3>(asset, accessor, 1);
        const auto top = fastgltf::getAccessorElement<fastgltf::math::fvec3>(asset, accessor, 2);
        if (left != fastgltf::math::fvec3(-1, 0, 0) || right != fastgltf::math::fvec3(1, 0, 0) ||
            top != fastgltf::math::fvec3(0, 1, 0)) return 2;
        *decoded_vertices = 3;
        return 0;
    } catch (...) {
        return 2;
    }
}
