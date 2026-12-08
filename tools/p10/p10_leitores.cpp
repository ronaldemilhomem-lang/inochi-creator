// P10: o mesmo teste do leitor em D (tools/p10/p10_gltf.d) para fastgltf e cgltf.
//
//     p10_leitores ler <arquivo>...      por arquivo: vértices, triângulos, primitivas e o melhor
//                                        tempo de 20 leituras (ms), em JSON
//     p10_leitores lote <lista.txt>      "<arquivo>\t<ok|erro>" assim que termina cada um (fuzz;
//                                        uma queda do processo é contada por quem chama)
//
// Compilar com -DIVT_FASTGLTF (fastgltf + simdjson + simdutf) ou -DIVT_CGLTF (cgltf). A leitura
// faz o que o editor precisa: lê o arquivo e os buffers, percorre a cena com as transformações,
// e copia posição, normal, cor e índices de cada primitiva de triângulos, conferindo o tipo do
// acessor e os índices como o leitor em D. Cada biblioteca é usada do jeito da sua documentação
// (fastgltf: validate + iterateSceneNodes + copyFromAccessor; cgltf: cgltf_validate +
// cgltf_node_transform_world + cgltf_accessor_unpack_floats).
//
// SPDX-License-Identifier: BSD-2-Clause

#include <chrono>
#include <cstdio>
#include <cstdint>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

struct Resultado {
    bool ok = false;
    size_t vertices = 0, triangulos = 0, primitivas = 0;
    std::string erro;
};

static std::vector<char> lerArquivo(const std::string& caminho) {
    std::ifstream f(caminho, std::ios::binary);
    return std::vector<char>(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
}

static std::string pastaDe(const std::string& caminho) {
    auto p = caminho.find_last_of("/\\");
    return p == std::string::npos ? std::string(".") : caminho.substr(0, p);
}

#if defined(IVT_FASTGLTF)
#include <fastgltf/core.hpp>
#include <fastgltf/tools.hpp>
#include <fastgltf/types.hpp>

static const char* NOME = "fastgltf";

static Resultado ler(const std::vector<char>& dados, const std::string& caminho) {
    Resultado r;
    try {
        fastgltf::Parser parser(fastgltf::Extensions::KHR_materials_unlit | fastgltf::Extensions::KHR_mesh_quantization |
                                fastgltf::Extensions::KHR_texture_transform);
        auto buf = fastgltf::GltfDataBuffer::FromBytes(reinterpret_cast<const std::byte*>(dados.data()), dados.size());
        if (buf.error() != fastgltf::Error::None) { r.erro = "buffer"; return r; }
        auto asset = parser.loadGltf(buf.get(), pastaDe(caminho), fastgltf::Options::LoadExternalBuffers);
        if (asset.error() != fastgltf::Error::None) { r.erro = std::string(fastgltf::getErrorName(asset.error())); return r; }
        if (auto e = fastgltf::validate(asset.get()); e != fastgltf::Error::None) { r.erro = std::string(fastgltf::getErrorName(e)); return r; }
        auto& a = asset.get();
        if (a.scenes.empty()) { r.erro = "sem cena"; return r; }
        size_t cena = a.defaultScene.value_or(0);
        if (cena >= a.scenes.size()) { r.erro = "cena"; return r; }  // o validate não confere
        bool falhou = false;
        fastgltf::iterateSceneNodes(a, cena, fastgltf::math::fmat4x4(), [&](fastgltf::Node& no, const fastgltf::math::fmat4x4&) {
            if (falhou || !no.meshIndex) return;
            for (auto& p : a.meshes[*no.meshIndex].primitives) {
                if (p.type != fastgltf::PrimitiveType::Triangles) continue;
                auto it = p.findAttribute("POSITION");
                if (it == p.attributes.end()) { falhou = true; r.erro = "sem POSITION"; return; }
                auto& ap = a.accessors[it->accessorIndex];
                if (ap.type != fastgltf::AccessorType::Vec3) { falhou = true; r.erro = "POSITION"; return; }
                std::vector<fastgltf::math::fvec3> pos(ap.count);
                fastgltf::copyFromAccessor<fastgltf::math::fvec3>(a, ap, pos.data());
                if (auto n = p.findAttribute("NORMAL"); n != p.attributes.end()) {
                    auto& an = a.accessors[n->accessorIndex];
                    if (an.type != fastgltf::AccessorType::Vec3 || an.count != ap.count) { falhou = true; r.erro = "NORMAL"; return; }
                    std::vector<fastgltf::math::fvec3> nor(an.count);
                    fastgltf::copyFromAccessor<fastgltf::math::fvec3>(a, an, nor.data());
                }
                if (auto c = p.findAttribute("COLOR_0"); c != p.attributes.end()) {
                    auto& ac = a.accessors[c->accessorIndex];
                    if (ac.count != ap.count) { falhou = true; r.erro = "COLOR_0"; return; }
                    if (ac.type == fastgltf::AccessorType::Vec4) {
                        std::vector<fastgltf::math::fvec4> cor(ac.count);
                        fastgltf::copyFromAccessor<fastgltf::math::fvec4>(a, ac, cor.data());
                    } else if (ac.type == fastgltf::AccessorType::Vec3) {
                        std::vector<fastgltf::math::fvec3> cor(ac.count);
                        fastgltf::copyFromAccessor<fastgltf::math::fvec3>(a, ac, cor.data());
                    } else { falhou = true; r.erro = "COLOR_0"; return; }
                }
                size_t ni = ap.count;
                if (p.indicesAccessor) {
                    auto& ai = a.accessors[*p.indicesAccessor];
                    if (ai.type != fastgltf::AccessorType::Scalar || ai.count % 3) { falhou = true; r.erro = "indices"; return; }
                    std::vector<std::uint32_t> idx(ai.count);
                    fastgltf::copyFromAccessor<std::uint32_t>(a, ai, idx.data());
                    for (auto v : idx)
                        if (v >= ap.count) { falhou = true; r.erro = "indices fora"; return; }
                    ni = ai.count;
                } else if (ap.count % 3) { falhou = true; r.erro = "trio"; return; }
                r.vertices += ap.count;
                r.triangulos += ni / 3;
                r.primitivas++;
            }
        });
        r.ok = !falhou;
    } catch (const std::exception& e) {
        r.erro = e.what();
    }
    return r;
}

#elif defined(IVT_CGLTF)
#define CGLTF_IMPLEMENTATION
#include "cgltf.h"

static const char* NOME = "cgltf";

static Resultado ler(const std::vector<char>& dados, const std::string& caminho) {
    Resultado r;
    cgltf_options o{};
    cgltf_data* d = nullptr;
    if (cgltf_parse(&o, dados.data(), dados.size(), &d) != cgltf_result_success) { r.erro = "parse"; return r; }
    struct Libera { cgltf_data* d; ~Libera() { cgltf_free(d); } } libera{d};
    if (cgltf_load_buffers(&o, d, caminho.c_str()) != cgltf_result_success) { r.erro = "buffers"; return r; }
    if (cgltf_validate(d) != cgltf_result_success) { r.erro = "validate"; return r; }
    for (cgltf_size i = 0; i < d->nodes_count; ++i) {
        cgltf_node* no = &d->nodes[i];
        if (!no->mesh) continue;
        float mundo[16];
        cgltf_node_transform_world(no, mundo);
        for (cgltf_size k = 0; k < no->mesh->primitives_count; ++k) {
            cgltf_primitive* p = &no->mesh->primitives[k];
            if (p->type != cgltf_primitive_type_triangles) continue;
            cgltf_accessor *ap = nullptr, *an = nullptr, *ac = nullptr;
            for (cgltf_size j = 0; j < p->attributes_count; ++j) {
                auto& at = p->attributes[j];
                if (at.type == cgltf_attribute_type_position) ap = at.data;
                else if (at.type == cgltf_attribute_type_normal) an = at.data;
                else if (at.type == cgltf_attribute_type_color && at.index == 0) ac = at.data;
            }
            if (!ap || ap->type != cgltf_type_vec3) { r.erro = "POSITION"; return r; }
            std::vector<float> pos(ap->count * 3);
            if (cgltf_accessor_unpack_floats(ap, pos.data(), pos.size()) != pos.size()) { r.erro = "POSITION dados"; return r; }
            if (an) {
                if (an->type != cgltf_type_vec3 || an->count != ap->count) { r.erro = "NORMAL"; return r; }
                std::vector<float> nor(an->count * 3);
                if (cgltf_accessor_unpack_floats(an, nor.data(), nor.size()) != nor.size()) { r.erro = "NORMAL dados"; return r; }
            }
            if (ac) {
                if ((ac->type != cgltf_type_vec3 && ac->type != cgltf_type_vec4) || ac->count != ap->count) { r.erro = "COLOR_0"; return r; }
                std::vector<float> cor(ac->count * cgltf_num_components(ac->type));
                if (cgltf_accessor_unpack_floats(ac, cor.data(), cor.size()) != cor.size()) { r.erro = "COLOR_0 dados"; return r; }
            }
            size_t ni = ap->count;
            if (p->indices) {
                if (p->indices->type != cgltf_type_scalar || p->indices->count % 3) { r.erro = "indices"; return r; }
                std::vector<std::uint32_t> idx(p->indices->count);
                if (cgltf_accessor_unpack_indices(p->indices, idx.data(), sizeof(std::uint32_t), idx.size()) != idx.size()) {
                    r.erro = "indices dados";
                    return r;
                }
                for (auto v : idx)
                    if (v >= ap->count) { r.erro = "indices fora"; return r; }
                ni = p->indices->count;
            } else if (ap->count % 3) { r.erro = "trio"; return r; }
            r.vertices += ap->count;
            r.triangulos += ni / 3;
            r.primitivas++;
        }
    }
    r.ok = true;
    return r;
}
#else
#error "defina IVT_FASTGLTF ou IVT_CGLTF"
#endif

static std::string escapar(const std::string& s) {
    std::string r;
    for (char c : s) r += (c == '"' || c == '\\') ? '\'' : (static_cast<unsigned char>(c) < 32 ? ' ' : c);
    return r;
}

int main(int argc, char** argv) {
    if (argc >= 3 && std::string(argv[1]) == "ler") {
        std::printf("[\n");
        for (int i = 2; i < argc; ++i) {
            auto dados = lerArquivo(argv[i]);
            Resultado r;
            double melhor = 1e300;
            for (int k = 0; k < 20; ++k) {
                auto t0 = std::chrono::steady_clock::now();
                r = ler(dados, argv[i]);
                double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
                if (ms < melhor) melhor = ms;
                if (!r.ok) break;
            }
            if (r.ok)
                std::printf("{\"arquivo\": \"%s\", \"leitor\": \"%s\", \"ok\": true, \"vertices\": %zu, \"triangulos\": %zu, "
                            "\"primitivas\": %zu, \"ms\": %.4f}%s\n",
                            escapar(argv[i]).c_str(), NOME, r.vertices, r.triangulos, r.primitivas, melhor, i + 1 < argc ? "," : "");
            else
                std::printf("{\"arquivo\": \"%s\", \"leitor\": \"%s\", \"ok\": false, \"erro\": \"%s\"}%s\n", escapar(argv[i]).c_str(), NOME,
                            escapar(r.erro).c_str(), i + 1 < argc ? "," : "");
        }
        std::printf("]\n");
        return 0;
    }
    if (argc == 3 && std::string(argv[1]) == "lote") {
        std::ifstream lista(argv[2]);
        std::string linha;
        while (std::getline(lista, linha)) {
            if (!linha.empty() && linha.back() == '\r') linha.pop_back();
            if (linha.empty()) continue;
            auto r = ler(lerArquivo(linha), linha);
            std::printf("%s\t%s\n", linha.c_str(), r.ok ? "ok" : "erro");
            std::fflush(stdout);
        }
        return 0;
    }
    std::fprintf(stderr, "uso: p10_leitores ler <arquivo>... | lote <lista.txt>\n");
    return 2;
}
