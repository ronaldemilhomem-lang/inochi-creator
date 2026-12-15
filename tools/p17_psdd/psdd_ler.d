/**
P17 (parte do Claude): lê um PSD com o psd-d fixado (o leitor que o editor usa hoje) e grava o
documento no formato normalizado do piloto do Codex (tools/p17/benchmark.py, commit 1fce819f):
{"width", "height", "layers": [{"name", "left", "top", "width", "height", "opacity", "visible",
"rgba"}]}, com as camadas da frente para trás.

Cada campo sai do mesmo jeito que o importador do editor (source/creator/io/psd.d) o usa:
- ordem: `foreach_reverse(layer; document.layers)` (frente para trás);
- posição e tamanho: `left`, `top`, `width`, `height` da camada;
- visível: `(flags & LayerFlags.Visible) == 0` (o bit "Visible" do psd-d é o bit "oculta" do PSD);
- opacidade: `opacity` (0..255);
- pixels: `extractLayerImage()` -> `data` (RGBA, antes do `inTexPremultiply` do editor).

Fora do formato normalizado, `editor` traz o que o importador decide a partir da camada: se ela
vira grupo (`!layer.type == LayerType.Any`, a expressão exata do editor), o modo de mistura e se
é marcador de fim de grupo.

`compressoes` traz o tipo de compressão de cada canal (0 cru, 1 RLE, 2 ZIP, 3 ZIP com predição),
lido do arquivo no mesmo ponto em que o psd-d lê, antes de extrair. O psd-d 0.6.3 só conhece 0 e
1: com 2 ou 3 ele cai num `assert(0)`, que no build de release vira instrução ilegal (o processo
morre sem exceção que o `catch (Exception)` do editor pegue). Para registrar isso sem perder o
resto, `--so-verificar` grava o relatório sem extrair os pixels.

`arvore` refaz a montagem do editor (incPSDBuildLayerLayout e recurseAdd): caminho de cada
camada pelos grupos, se vira grupo, o modo de mistura que o editor aplica (a mesma tabela do
importador; o que não está nela vira Normal), se o grupo vira Composite (mistura diferente de
Normal e PassThrough) e a visibilidade que a peça recebe (`part.enabled`, só a da própria camada)
ao lado da visibilidade de fato no PSD (a camada e todos os grupos acima dela visíveis).

Uso: psdd_ler read <arquivo.psd> <saida.json> [--so-verificar]

SPDX-License-Identifier: BSD-2-Clause
*/
module psdd_ler;

import psd;
import std.bitmanip : bigEndianToNative;
import std.file : write;
import std.stdio : File;
import std.format : format;
import std.json;
import std.stdio : stderr;

string hex(const(ubyte)[] d) {
    static immutable digitos = "0123456789abcdef";
    auto s = new char[d.length * 2];
    foreach (i, b; d) {
        s[2 * i] = digitos[b >> 4];
        s[2 * i + 1] = digitos[b & 15];
    }
    return cast(string) s;
}

string misturaNoEditor(BlendingMode m) {
    switch (m) {
        case BlendingMode.Normal: return "Normal";
        case BlendingMode.Multiply: return "Multiply";
        case BlendingMode.Screen: return "Screen";
        case BlendingMode.Overlay: return "Overlay";
        case BlendingMode.Darken: return "Darken";
        case BlendingMode.Lighten: return "Lighten";
        case BlendingMode.ColorDodge: return "ColorDodge";
        case BlendingMode.LinearDodge: return "LinearDodge";
        case BlendingMode.ColorBurn: return "ColorBurn";
        case BlendingMode.HardLight: return "HardLight";
        case BlendingMode.SoftLight: return "SoftLight";
        case BlendingMode.Difference: return "Difference";
        case BlendingMode.Exclusion: return "Exclusion";
        case BlendingMode.Subtract: return "Subtract";
        default: return "Normal";
    }
}

/// A árvore do jeito que o editor monta (mesma pilha de grupos de incPSDBuildLayerLayout).
JSONValue[] arvore(ref PSD doc) {
    struct No { string caminho; bool visivel; }
    No[] pilha;
    JSONValue[] saida;
    foreach_reverse (layer; doc.layers) {
        if (layer.name == "</Layer set>" || layer.name == "</Layer group>") {
            if (pilha.length) pilha.length--;
            else saida ~= JSONValue(["erro": JSONValue("fim de grupo sem começo")]);
            continue;
        }
        immutable grupo = !layer.type == LayerType.Any;
        immutable proprio = (layer.flags & LayerFlags.Visible) == 0;
        immutable pai = pilha.length ? pilha[$ - 1] : No("", true);
        immutable caminho = pai.caminho ~ "/" ~ layer.name;
        saida ~= JSONValue([
            "caminho": JSONValue(caminho),
            "grupo": JSONValue(grupo),
            "mistura_psd": JSONValue(format("%s", layer.blendModeKey)),
            "mistura_no_editor": JSONValue(misturaNoEditor(layer.blendModeKey)),
            "vira_composite": JSONValue(grupo && layer.blendModeKey != BlendingMode.PassThrough
                                        && layer.blendModeKey != BlendingMode.Normal),
            "visivel_no_editor": JSONValue(proprio),
            "visivel_no_psd": JSONValue(proprio && pai.visivel),
            "opacidade": JSONValue(cast(int) layer.opacity),
            "mascaras": JSONValue(layer.layerMask.length),
        ]);
        if (grupo) pilha ~= No(caminho, proprio && pai.visivel);
    }
    return saida;
}

int main(string[] args) {
    if (args.length < 4 || args.length > 5 || args[1] != "read" || (args.length == 5 && args[4] != "--so-verificar")) {
        stderr.writeln("uso: psdd_ler read <arquivo.psd> <saida.json> [--so-verificar]");
        return 2;
    }
    immutable soVerificar = args.length == 5;
    PSD doc = parseDocument(args[2]);
    auto bruto = File(args[2], "rb");
    bool suportado = true;
    JSONValue[] camadas;
    JSONValue[] editor;
    foreach_reverse (layer; doc.layers) {
        immutable marcador = layer.name == "</Layer set>" || layer.name == "</Layer group>";
        JSONValue[] compressoes;
        foreach (ref c; layer.channels) {
            ubyte[2] b;
            bruto.seek(c.fileOffset);
            bruto.rawRead(b[]);
            immutable tipo = bigEndianToNative!ushort(b);
            compressoes ~= JSONValue(cast(int) tipo);
            if (tipo > 1) suportado = false;
        }
        editor ~= JSONValue([
            "name": JSONValue(layer.name),
            "grupo_pelo_editor": JSONValue(!layer.type == LayerType.Any),
            "grupo_pelo_psd_d": JSONValue(layer.isLayerGroup()),
            "fim_de_grupo": JSONValue(marcador),
            "tipo": JSONValue(cast(int) layer.type),
            "flags": JSONValue(cast(int) layer.flags),
            "mistura": JSONValue(format("%s", layer.blendModeKey)),
            "canais": JSONValue(layer.channels.length),
            "compressoes": JSONValue(compressoes),
        ]);
        if (marcador || layer.isLayerGroup() || soVerificar) continue;
        layer.extractLayerImage();
        camadas ~= JSONValue([
            "name": JSONValue(layer.name),
            "left": JSONValue(layer.left),
            "top": JSONValue(layer.top),
            "width": JSONValue(cast(long) layer.width),
            "height": JSONValue(cast(long) layer.height),
            "opacity": JSONValue(cast(int) layer.opacity),
            "visible": JSONValue((layer.flags & LayerFlags.Visible) == 0),
            "rgba": JSONValue(hex(layer.data)),
        ]);
    }
    auto saida = JSONValue([
        "width": JSONValue(cast(long) doc.width),
        "height": JSONValue(cast(long) doc.height),
        "layers": JSONValue(camadas),
        "editor": JSONValue(editor),
        "arvore": JSONValue(arvore(doc)),
        "compressao_suportada_pelo_psd_d": JSONValue(suportado),
        "pixels_extraidos": JSONValue(!soVerificar),
    ]);
    write(args[3], saida.toString());
    return 0;
}
