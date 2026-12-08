/**
P10: cgltf (C) chamado do D pelo ImportC do LDC, com a mesma leitura do teste em C++
(tools/p10/p10_leitores.cpp, modo cgltf) e a mesma saída do leitor em D (tools/p10/p10_gltf.d):

    p10_cgltf_d ler <arquivo>...      vértices, triângulos, primitivas e o melhor de 20 leituras (ms)
    p10_cgltf_d lote <lista.txt>      "<arquivo>\t<ok|erro>" a cada arquivo (fuzz)

Compilar: ldc2 -O -P-I<pasta do cgltf.h> tools/p10/p10_cgltf_d.d tools/p10/cgltf_impl.c

SPDX-License-Identifier: BSD-2-Clause
*/
module p10_cgltf_d;

import cgltf_impl;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.file : read;
import std.format : format;
import std.stdio : stdout, writefln, writeln;
import std.string : replace, splitLines, strip, toStringz;

struct Resultado {
    bool ok;
    size_t vertices, triangulos, primitivas;
    string erro;
}

Resultado ler(const(ubyte)[] dados, string caminho) {
    Resultado r;
    cgltf_options o;
    cgltf_data* d;
    if (cgltf_parse(&o, dados.ptr, dados.length, &d) != cgltf_result.cgltf_result_success) {
        r.erro = "parse";
        return r;
    }
    scope (exit) cgltf_free(d);
    if (cgltf_load_buffers(&o, d, caminho.toStringz) != cgltf_result.cgltf_result_success) {
        r.erro = "buffers";
        return r;
    }
    if (cgltf_validate(d) != cgltf_result.cgltf_result_success) {
        r.erro = "validate";
        return r;
    }
    foreach (ref no; d.nodes[0 .. d.nodes_count]) {
        if (no.mesh is null) continue;
        float[16] mundo;
        cgltf_node_transform_world(&no, mundo.ptr);
        foreach (ref p; no.mesh.primitives[0 .. no.mesh.primitives_count]) {
            if (p.type != cgltf_primitive_type.cgltf_primitive_type_triangles) continue;
            cgltf_accessor* ap, an, ac;
            foreach (ref at; p.attributes[0 .. p.attributes_count]) {
                if (at.type == cgltf_attribute_type.cgltf_attribute_type_position) ap = at.data;
                else if (at.type == cgltf_attribute_type.cgltf_attribute_type_normal) an = at.data;
                else if (at.type == cgltf_attribute_type.cgltf_attribute_type_color && at.index == 0) ac = at.data;
            }
            if (ap is null || ap.type != cgltf_type.cgltf_type_vec3) { r.erro = "POSITION"; return r; }
            auto pos = new float[ap.count * 3];
            if (cgltf_accessor_unpack_floats(ap, pos.ptr, pos.length) != pos.length) { r.erro = "POSITION dados"; return r; }
            if (an !is null) {
                if (an.type != cgltf_type.cgltf_type_vec3 || an.count != ap.count) { r.erro = "NORMAL"; return r; }
                auto nor = new float[an.count * 3];
                if (cgltf_accessor_unpack_floats(an, nor.ptr, nor.length) != nor.length) { r.erro = "NORMAL dados"; return r; }
            }
            if (ac !is null) {
                if ((ac.type != cgltf_type.cgltf_type_vec3 && ac.type != cgltf_type.cgltf_type_vec4) || ac.count != ap.count) {
                    r.erro = "COLOR_0";
                    return r;
                }
                auto cor = new float[ac.count * cgltf_num_components(ac.type)];
                if (cgltf_accessor_unpack_floats(ac, cor.ptr, cor.length) != cor.length) { r.erro = "COLOR_0 dados"; return r; }
            }
            size_t ni = ap.count;
            if (p.indices !is null) {
                if (p.indices.type != cgltf_type.cgltf_type_scalar || p.indices.count % 3) { r.erro = "indices"; return r; }
                auto idx = new uint[p.indices.count];
                if (cgltf_accessor_unpack_indices(p.indices, idx.ptr, uint.sizeof, idx.length) != idx.length) {
                    r.erro = "indices dados";
                    return r;
                }
                foreach (v; idx)
                    if (v >= ap.count) { r.erro = "indices fora"; return r; }
                ni = p.indices.count;
            } else if (ap.count % 3) {
                r.erro = "trio";
                return r;
            }
            r.vertices += ap.count;
            r.triangulos += ni / 3;
            r.primitivas++;
        }
    }
    r.ok = true;
    return r;
}

int main(string[] args) {
    if (args.length >= 3 && args[1] == "ler") {
        writeln("[");
        foreach (i, arq; args[2 .. $]) {
            auto dados = cast(ubyte[]) read(arq);
            Resultado r;
            double melhor = double.max;
            foreach (_; 0 .. 20) {
                auto sw = StopWatch(AutoStart.yes);
                r = ler(dados, arq);
                immutable ms = sw.peek.total!"usecs" / 1000.0;
                if (ms < melhor) melhor = ms;
                if (!r.ok) break;
            }
            immutable nome = arq.replace(`\`, `/`).replace(`"`, `'`);
            if (r.ok)
                writeln(format(`{"arquivo": "%s", "leitor": "cgltf via ImportC", "ok": true, "vertices": %d, "triangulos": %d, "primitivas": %d, "ms": %.4f}`,
                               nome, r.vertices, r.triangulos, r.primitivas, melhor), i + 3 < args.length ? "," : "");
            else
                writeln(format(`{"arquivo": "%s", "leitor": "cgltf via ImportC", "ok": false, "erro": "%s"}`, nome, r.erro),
                        i + 3 < args.length ? "," : "");
        }
        writeln("]");
        return 0;
    }
    if (args.length == 3 && args[1] == "lote") {
        foreach (linha; (cast(string) read(args[2])).splitLines) {
            immutable arq = linha.strip;
            if (!arq.length) continue;
            string res;
            try res = ler(cast(ubyte[]) read(arq), arq).ok ? "ok" : "erro";
            catch (Exception e) res = "erro";
            catch (Throwable t) res = "falha";
            writefln("%s\t%s", arq, res);
            stdout.flush();
        }
        return 0;
    }
    writeln("uso: p10_cgltf_d ler <arquivo>... | lote <lista.txt>");
    return 2;
}
