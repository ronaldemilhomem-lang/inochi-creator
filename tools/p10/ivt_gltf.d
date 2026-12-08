/**
P10: leitor glTF 2.0 mínimo em D, só para malhas de referência (sem animação nem textura).

Lê .glb (cabeçalho, pedaço JSON e pedaço BIN) e .gltf (buffers em `data:` base64 ou em arquivo ao
lado). Acessores em float, byte, short e int, normalizados ou não, com `byteStride` e esparsos.
Primitivas de triângulos (modo 4) com POSITION, NORMAL, COLOR_0 e índices; materiais pela cor base
e `KHR_materials_unlit`. A hierarquia de nós (matriz ou TRS) é achatada: cada primitiva sai com a
matriz do mundo.

Tudo é conferido (limites dos buffers, índices, tipos); arquivo inválido gera `ErroGltf`, nunca
acesso fora do buffer. O resto do glTF (animação, pele, câmeras, texturas) é ignorado e contado.

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_gltf;

import std.algorithm : max, min;
import std.base64 : Base64;
import std.conv : to;
import std.json;
import std.math : isFinite;
import std.path : buildPath, dirName;
import ivt_proj : Mat4;

class ErroGltf : Exception {
    this(string m, string f = __FILE__, size_t l = __LINE__) { super(m, f, l); }
}

struct Primitiva {
    float[] posicoes;  /// x, y, z por vértice
    float[] normais;   /// vazio se o arquivo não tem
    float[] cores;     /// r, g, b, a por vértice (vazio sem COLOR_0)
    uint[] indices;    /// triângulos
    float[4] corBase = [1, 1, 1, 1];
    bool semLuz;
    Mat4 mundo;
    string nome;
}

struct Cena {
    Primitiva[] primitivas;
    size_t vertices, triangulos;
    string[] ignorados; /// partes do glTF que o leitor não usa (para o relatório)
}

private void exigir(bool c, lazy string m) {
    if (!c) throw new ErroGltf(m);
}

/// Limites: o std.json é recursivo (um JSON aninhado fundo estoura a pilha) e a hierarquia de nós
/// também é percorrida por recursão. Um glTF normal fica bem abaixo dos dois.
enum int profundidadeJson = 64, profundidadeNos = 128;

/// O que o std.json deixa passar e o glTF proíbe: chave repetida num objeto ("Names (keys) within
/// JSON objects must be unique") e qualquer coisa depois do fim do JSON. Também corta a
/// profundidade antes do std.json (que é recursivo). Não valida o resto: isso fica para o std.json.
private void conferirJson(const(char)[] t) {
    struct Nivel {
        bool objeto;
        bool[string] chaves;
    }
    Nivel[] pilha;
    char anterior = 0;   // último sinal: '{', '[', ',', ':' ou 'v' (fim de um valor)
    bool fechou;
    size_t i;
    while (i < t.length) {
        immutable char c = t[i];
        if (c == ' ' || c == '\t' || c == '\n' || c == '\r') {
            i++;
            continue;
        }
        exigir(!fechou, "json: conteúdo depois do fim");
        if (c == '"') {
            size_t j = i + 1;
            while (j < t.length && t[j] != '"') j += t[j] == '\\' ? 2 : 1;
            exigir(j < t.length, "json: texto sem fim");
            if (pilha.length && pilha[$ - 1].objeto && (anterior == '{' || anterior == ',')) {
                auto chave = cast(string) t[i + 1 .. j];   // só vive nesta função
                exigir((chave in pilha[$ - 1].chaves) is null, "json: chave repetida: " ~ chave.idup);
                pilha[$ - 1].chaves[chave] = true;
            }
            anterior = 'v';
            i = j + 1;
            continue;
        }
        if (c == '{' || c == '[') {
            pilha ~= Nivel(c == '{');
            exigir(pilha.length <= profundidadeJson, "json: aninhado fundo demais");
            anterior = c;
        } else if (c == '}' || c == ']') {
            exigir(pilha.length > 0, "json: fecha sem abrir");
            pilha = pilha[0 .. $ - 1];
            anterior = 'v';
            fechou = pilha.length == 0;
        } else if (c == ',' || c == ':') anterior = c;
        else anterior = 'v';
        i++;
    }
}

private JSONValue lerJson(const(char)[] texto) {
    conferirJson(texto);
    try return parseJSON(texto, profundidadeJson);
    catch (JSONException e) throw new ErroGltf("json: " ~ e.msg);
}

unittest {
    bool recusa(string s) {
        try conferirJson(s);
        catch (ErroGltf) return true;
        return false;
    }
    assert(!recusa(`{"a": {"b": 1}, "c": [{"b": 2}, {"b": "x\\\"y"}], "d": "{[,"}`));
    assert(recusa(`{"a": 1, "a": 2}`));
    assert(recusa(`{"a": {"b": 1, "b": 1}}`));
    assert(recusa(`{"a": 1} {"a": 1}`));
    assert(recusa(`{"a": 1}  x`));
    assert(!recusa("{\"a\": 1}\n\n"));
    assert(recusa(`{"a": "sem fim}`));
    import std.array : replicate;
    assert(recusa(`{"a": ` ~ "[".replicate(100) ~ "]".replicate(100) ~ "}"));
    assert(!recusa(`{"a": ` ~ "[".replicate(60) ~ "]".replicate(60) ~ "}"));
}

/// Lê um .glb ou .gltf da memória; `pasta` resolve buffers em arquivo.
Cena lerGltf(const(ubyte)[] dados, string pasta = ".", ubyte[] delegate(string) lerArquivo = null) {
    JSONValue doc;
    const(ubyte)[] binGlb;
    if (dados.length >= 12 && dados[0 .. 4] == cast(const(ubyte)[]) "glTF") {
        immutable uint versao = le32(dados, 4), total = le32(dados, 8);
        exigir(versao == 2, "glb: versão " ~ versao.to!string);
        exigir(total <= dados.length && total >= 20, "glb: tamanho");
        size_t p = 12;
        bool temJson;
        while (p + 8 <= total) {
            immutable uint tam = le32(dados, p), tipo = le32(dados, p + 4);
            exigir(tam <= total - p - 8, "glb: pedaço maior que o arquivo");
            const pedaco = dados[p + 8 .. p + 8 + tam];
            if (tipo == 0x4E4F534A) { // JSON
                exigir(!temJson, "glb: dois pedaços JSON");
                doc = lerJson(cast(const(char)[]) pedaco);
                temJson = true;
            } else if (tipo == 0x004E4942 && binGlb is null) binGlb = pedaco;
            p += 8 + tam;
            p = (p + 3) & ~cast(size_t) 3;
        }
        exigir(temJson, "glb: sem JSON");
    } else doc = lerJson(cast(const(char)[]) dados);
    exigir(doc.type == JSONType.object, "glTF: raiz não é objeto");
    return montar(doc, binGlb, pasta, lerArquivo);
}

private uint le32(const(ubyte)[] d, size_t p) {
    exigir(p + 4 <= d.length, "fim inesperado");
    return d[p] | (d[p + 1] << 8) | (d[p + 2] << 16) | (cast(uint) d[p + 3] << 24);
}

private JSONValue[] lista(JSONValue doc, string chave) {
    if (auto v = chave in doc.object) {
        exigir(v.type == JSONType.array, chave ~ ": não é lista");
        return v.array;
    }
    return [];
}

private long inteiro(JSONValue v, string onde) {
    exigir(v.type == JSONType.integer || v.type == JSONType.uinteger, onde ~ ": não é inteiro");
    immutable long r = v.type == JSONType.integer ? v.integer : cast(long) v.uinteger;
    exigir(r >= 0, onde ~ ": negativo");
    return r;
}

private double numero(JSONValue v, string onde) {
    if (v.type == JSONType.float_) return v.floating;
    if (v.type == JSONType.integer) return v.integer;
    if (v.type == JSONType.uinteger) return v.uinteger;
    throw new ErroGltf(onde ~ ": não é número");
}

private long campo(JSONValue o, string chave, long padrao, string onde) {
    exigir(o.type == JSONType.object, onde ~ ": não é objeto");
    if (auto v = chave in o.object) return inteiro(*v, onde ~ "." ~ chave);
    return padrao;
}

private Cena montar(JSONValue doc, const(ubyte)[] binGlb, string pasta, ubyte[] delegate(string) lerArquivo) {
    // buffers
    const(ubyte)[][] buffers;
    foreach (i, b; lista(doc, "buffers")) {
        immutable long tam = campo(b, "byteLength", -1, "buffers");
        exigir(tam >= 0, "buffers: sem byteLength");
        const(ubyte)[] d;
        if (auto u = "uri" in b.object) {
            exigir(u.type == JSONType.string, "buffers.uri");
            immutable string uri = u.str;
            if (uri.length > 5 && uri[0 .. 5] == "data:") {
                import std.string : indexOf;
                immutable ptrdiff_t v = uri.indexOf(";base64,");
                exigir(v > 0, "buffers: data URI sem base64");
                try d = Base64.decode(uri[v + 8 .. $]);
                catch (Exception e) throw new ErroGltf("buffers: base64 inválido");
            } else {
                exigir(lerArquivo !is null, "buffers: arquivo externo sem leitor");
                d = lerArquivo(buildPath(pasta, uri));
            }
        } else {
            exigir(i == 0 && binGlb !is null, "buffers: sem uri e sem BIN");
            d = binGlb;
        }
        exigir(d.length >= tam, "buffers: menor que byteLength");
        buffers ~= d[0 .. tam];
    }
    // bufferViews
    struct Vista { size_t buffer, ini, tam, passo; }
    Vista[] vistas;
    foreach (v; lista(doc, "bufferViews")) {
        immutable long b = campo(v, "buffer", -1, "bufferViews"), ini = campo(v, "byteOffset", 0, "bufferViews"),
                       tam = campo(v, "byteLength", -1, "bufferViews"), passo = campo(v, "byteStride", 0, "bufferViews");
        exigir(b >= 0 && b < buffers.length, "bufferViews: buffer");
        exigir(tam >= 0 && ini + tam <= buffers[b].length, "bufferViews: fora do buffer");
        exigir(passo == 0 || (passo >= 4 && passo <= 252 && passo % 4 == 0), "bufferViews: byteStride");
        vistas ~= Vista(b, ini, tam, passo);
    }
    // acessores: cada um vira um vetor de double (componentes por elemento)
    auto acessores = lista(doc, "accessors");
    double[][size_t] cache;
    size_t[size_t] comps;

    size_t componentes(string tipo) {
        switch (tipo) {
            case "SCALAR": return 1;
            case "VEC2": return 2;
            case "VEC3": return 3;
            case "VEC4": return 4;
            case "MAT2": return 4;
            case "MAT3": return 9;
            case "MAT4": return 16;
            default: throw new ErroGltf("accessors: tipo " ~ tipo);
        }
    }

    size_t bytesDo(long ct) {
        switch (ct) {
            case 5120, 5121: return 1;
            case 5122, 5123: return 2;
            case 5125, 5126: return 4;
            default: throw new ErroGltf("accessors: componentType " ~ ct.to!string);
        }
    }

    double ler(const(ubyte)[] d, size_t p, long ct, bool normalizado) {
        final switch (bytesDo(ct)) {
            case 1:
                immutable ubyte u = d[p];
                if (ct == 5120) return normalizado ? max(cast(byte) u / 127.0, -1.0) : cast(byte) u;
                return normalizado ? u / 255.0 : u;
            case 2:
                immutable ushort u = cast(ushort)(d[p] | (d[p + 1] << 8));
                if (ct == 5122) return normalizado ? max(cast(short) u / 32767.0, -1.0) : cast(short) u;
                return normalizado ? u / 65535.0 : u;
            case 4:
                immutable uint u = le32(d, p);
                if (ct == 5126) {
                    float f = *cast(float*) &u;
                    exigir(isFinite(f), "accessors: número não finito");
                    return f;
                }
                return u;
        }
    }

    // lê `n` elementos de `nc` componentes de uma bufferView
    double[] lerVista(size_t vi, size_t ini, size_t n, size_t nc, long ct, bool normalizado) {
        exigir(vi < vistas.length, "accessors: bufferView");
        const vista = vistas[vi];
        immutable size_t tb = bytesDo(ct), elem = tb * nc, passo = vista.passo ? vista.passo : elem;
        exigir(passo >= elem, "accessors: byteStride menor que o elemento");
        if (n == 0) return [];
        exigir(ini + passo * (n - 1) + elem <= vista.tam, "accessors: fora da bufferView");
        const d = buffers[vista.buffer][vista.ini .. vista.ini + vista.tam];
        double[] r = new double[n * nc];
        foreach (i; 0 .. n)
            foreach (k; 0 .. nc) r[i * nc + k] = ler(d, ini + i * passo + k * tb, ct, normalizado);
        return r;
    }

    double[] acessor(size_t ai, out size_t nc) {
        exigir(ai < acessores.length, "acessor inexistente");
        if (auto c = ai in cache) {
            nc = comps[ai];
            return *c;
        }
        auto a = acessores[ai];
        exigir(a.type == JSONType.object && ("type" in a.object) && a["type"].type == JSONType.string, "accessors: type");
        nc = componentes(a["type"].str);
        immutable long ct = campo(a, "componentType", -1, "accessors"), n = campo(a, "count", -1, "accessors");
        exigir(n >= 1 && n <= 1 << 26, "accessors: count");
        immutable bool normalizado = ("normalized" in a.object) && a["normalized"].type == JSONType.true_;
        double[] r;
        if ("bufferView" in a.object)
            r = lerVista(cast(size_t) campo(a, "bufferView", 0, "accessors"), cast(size_t) campo(a, "byteOffset", 0, "accessors"),
                         cast(size_t) n, nc, ct, normalizado);
        else r = new double[n * nc], r[] = 0;
        if (auto sp = "sparse" in a.object) {
            immutable long sn = campo(*sp, "count", -1, "sparse");
            exigir(sn >= 1 && sn <= n, "sparse: count");
            exigir(("indices" in sp.object) && ("values" in sp.object), "sparse: indices/values");
            auto si = (*sp)["indices"], sv = (*sp)["values"];
            immutable long ict = campo(si, "componentType", -1, "sparse.indices");
            exigir(ict == 5121 || ict == 5123 || ict == 5125, "sparse: tipo dos índices");
            auto idx = lerVista(cast(size_t) campo(si, "bufferView", -1, "sparse.indices"), cast(size_t) campo(si, "byteOffset", 0, "sparse.indices"),
                                cast(size_t) sn, 1, ict, false);
            auto val = lerVista(cast(size_t) campo(sv, "bufferView", -1, "sparse.values"), cast(size_t) campo(sv, "byteOffset", 0, "sparse.values"),
                                cast(size_t) sn, nc, ct, normalizado);
            foreach (i; 0 .. cast(size_t) sn) {
                immutable size_t alvo = cast(size_t) idx[i];
                exigir(alvo < n, "sparse: índice fora");
                r[alvo * nc .. alvo * nc + nc] = val[i * nc .. i * nc + nc];
            }
        }
        cache[ai] = r;
        comps[ai] = nc;
        return r;
    }

    Cena cena;
    foreach (k; ["animations", "skins", "cameras", "textures", "images"])
        if (lista(doc, k).length) cena.ignorados ~= k;
    auto materiais = lista(doc, "materials");
    auto malhas = lista(doc, "meshes");
    auto nos = lista(doc, "nodes");

    void malha(size_t mi, Mat4 mundo, string nome) {
        exigir(mi < malhas.length, "nodes: mesh");
        foreach (pj; lista(malhas[mi], "primitives")) {
            if (campo(pj, "mode", 4, "primitives") != 4) {
                cena.ignorados ~= "primitiva não triangular";
                continue;
            }
            exigir(("attributes" in pj.object) && pj["attributes"].type == JSONType.object, "primitives: attributes");
            auto at = pj["attributes"];
            exigir(("POSITION" in at.object) !is null, "primitives: sem POSITION");
            Primitiva p;
            p.nome = nome;
            p.mundo = mundo;
            size_t nc;
            auto pos = acessor(cast(size_t) inteiro(at["POSITION"], "POSITION"), nc);
            exigir(nc == 3, "POSITION não é VEC3");
            immutable size_t nv = pos.length / 3;
            p.posicoes = new float[pos.length];
            foreach (i, v; pos) p.posicoes[i] = cast(float) v;
            if (auto n = "NORMAL" in at.object) {
                auto nor = acessor(cast(size_t) inteiro(*n, "NORMAL"), nc);
                exigir(nc == 3 && nor.length == pos.length, "NORMAL");
                p.normais = new float[nor.length];
                foreach (i, v; nor) p.normais[i] = cast(float) v;
            }
            if (auto c = "COLOR_0" in at.object) {
                auto cor = acessor(cast(size_t) inteiro(*c, "COLOR_0"), nc);
                exigir((nc == 3 || nc == 4) && cor.length / nc == nv, "COLOR_0");
                p.cores = new float[nv * 4];
                foreach (i; 0 .. nv)
                    foreach (k; 0 .. 4) p.cores[i * 4 + k] = k < nc ? cast(float) cor[i * nc + k] : 1;
            }
            if (auto ix = "indices" in pj.object) {
                auto idx = acessor(cast(size_t) inteiro(*ix, "indices"), nc);
                exigir(nc == 1 && idx.length % 3 == 0, "indices");
                p.indices = new uint[idx.length];
                foreach (i, v; idx) {
                    exigir(v >= 0 && v < nv && v == cast(uint) v, "indices: fora dos vértices");
                    p.indices[i] = cast(uint) v;
                }
            } else {
                exigir(nv % 3 == 0, "primitiva sem índices com vértices fora de trio");
                p.indices = new uint[nv];
                foreach (i; 0 .. nv) p.indices[i] = cast(uint) i;
            }
            if (auto m = "material" in pj.object) {
                immutable long mi2 = inteiro(*m, "material");
                exigir(mi2 < materiais.length, "material inexistente");
                auto mat = materiais[cast(size_t) mi2];
                if (auto pbr = "pbrMetallicRoughness" in mat.object)
                    if (auto bc = "baseColorFactor" in pbr.object) {
                        exigir(bc.type == JSONType.array && bc.array.length == 4, "baseColorFactor");
                        foreach (k; 0 .. 4) p.corBase[k] = cast(float) numero(bc.array[k], "baseColorFactor");
                    }
                if (auto ext = "extensions" in mat.object)
                    p.semLuz = ext.type == JSONType.object && ("KHR_materials_unlit" in ext.object) !is null;
            }
            cena.vertices += nv;
            cena.triangulos += p.indices.length / 3;
            cena.primitivas ~= p;
        }
    }

    Mat4 local(JSONValue n) {
        Mat4 r;
        if (auto m = "matrix" in n.object) {
            exigir(m.type == JSONType.array && m.array.length == 16, "nodes: matrix");
            foreach (i; 0 .. 16) r.m[i] = numero(m.array[i], "matrix");
            return r;
        }
        double[3] t = [0, 0, 0], s = [1, 1, 1];
        double[4] q = [0, 0, 0, 1];
        if (auto v = "translation" in n.object) foreach (i; 0 .. 3) t[i] = numero(v.array[i], "translation");
        if (auto v = "scale" in n.object) foreach (i; 0 .. 3) s[i] = numero(v.array[i], "scale");
        if (auto v = "rotation" in n.object) foreach (i; 0 .. 4) q[i] = numero(v.array[i], "rotation");
        immutable double x = q[0], y = q[1], z = q[2], w = q[3];
        immutable double[9] R = [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                                 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                                 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)];
        foreach (i; 0 .. 3) {
            foreach (j; 0 .. 3) r[i, j] = R[i * 3 + j] * s[j];
            r[i, 3] = t[i];
        }
        return r;
    }

    bool[] visitado = new bool[nos.length];
    void percorrer(size_t ni, Mat4 pai, int nivel) {
        exigir(ni < nos.length, "nodes: índice");
        exigir(!visitado[ni], "nodes: ciclo ou nó repetido");
        exigir(nivel < profundidadeNos, "nodes: hierarquia funda demais");
        visitado[ni] = true;
        auto n = nos[ni];
        exigir(n.type == JSONType.object, "nodes: não é objeto");
        immutable Mat4 mundo = pai * local(n);
        string nome = ("name" in n.object) && n["name"].type == JSONType.string ? n["name"].str : "";
        if (auto m = "mesh" in n.object) malha(cast(size_t) inteiro(*m, "mesh"), mundo, nome);
        foreach (c; lista(n, "children")) percorrer(cast(size_t) inteiro(c, "children"), mundo, nivel + 1);
    }

    auto cenas = lista(doc, "scenes");
    if (cenas.length) {
        immutable long si = ("scene" in doc.object) ? inteiro(doc["scene"], "scene") : 0;
        exigir(si < cenas.length, "scene inexistente");
        foreach (r; lista(cenas[cast(size_t) si], "nodes")) percorrer(cast(size_t) inteiro(r, "scenes.nodes"), Mat4.init, 0);
    } else
        foreach (i; 0 .. nos.length)
            if (!visitado[i]) percorrer(i, Mat4.init, 0);
    return cena;
}

unittest {
    // um triângulo em .gltf com buffer base64, nó com translação e um acessor esparso
    import std.base64 : Base64;
    float[9] pos = [0, 0, 0, 1, 0, 0, 0, 1, 0];
    float[3] novo = [5, 5, 5];
    ubyte[] bin = cast(ubyte[]) pos[].dup ~ cast(ubyte[])[2, 0, 0, 0] ~ cast(ubyte[]) novo[].dup;
    string b64 = Base64.encode(bin);
    string doc = `{"asset":{"version":"2.0"},"buffers":[{"byteLength":` ~ bin.length.to!string
        ~ `,"uri":"data:application/octet-stream;base64,` ~ b64 ~ `"}],`
        ~ `"bufferViews":[{"buffer":0,"byteLength":36},{"buffer":0,"byteOffset":36,"byteLength":4},{"buffer":0,"byteOffset":40,"byteLength":12}],`
        ~ `"accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3"},`
        ~ `{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","sparse":{"count":1,"indices":{"bufferView":1,"componentType":5125},"values":{"bufferView":2}}}],`
        ~ `"meshes":[{"primitives":[{"attributes":{"POSITION":0}}]},{"primitives":[{"attributes":{"POSITION":1}}]}],`
        ~ `"nodes":[{"mesh":0,"translation":[1,2,3]},{"mesh":1}],"scenes":[{"nodes":[0,1]}]}`;
    auto c = lerGltf(cast(const(ubyte)[]) doc);
    assert(c.primitivas.length == 2 && c.vertices == 6 && c.triangulos == 2);
    assert(c.primitivas[0].mundo[0, 3] == 1 && c.primitivas[0].mundo[2, 3] == 3);
    assert(c.primitivas[1].posicoes[6 .. 9] == [5, 5, 5]);
    // inválidos viram ErroGltf
    foreach (ruim; [`{"buffers":[{"byteLength":99,"uri":"data:x;base64,AAAA"}]}`,
                    `{"accessors":[{"bufferView":7,"componentType":5126,"count":3,"type":"VEC3"}],"meshes":[{"primitives":[{"attributes":{"POSITION":0}}]}],"nodes":[{"mesh":0}]}`,
                    `{"nodes":[{"children":[0]}]}`, `[1,2]`]) {
        bool erro;
        try lerGltf(cast(const(ubyte)[]) ruim);
        catch (ErroGltf) erro = true;
        assert(erro, ruim);
    }
}
