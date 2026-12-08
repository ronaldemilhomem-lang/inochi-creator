/**
P10: medidas do leitor glTF em D (tools/p10/ivt_gltf.d), sem interface.

    p10_gltf ler <arquivo>...      por arquivo: vértices, triângulos, primitivas, partes ignoradas
                                   e o melhor tempo de 20 leituras (ms)
    p10_gltf lote <lista.txt>      um arquivo por linha; escreve "<arquivo>\t<resultado>" assim que
                                   termina cada um (resultado: ok, erro ou falha), para o fuzz

O mesmo formato de saída do teste de fastgltf e cgltf (tools/p10/p10_leitores.cpp).

SPDX-License-Identifier: BSD-2-Clause
*/
module p10_gltf;

import ivt_gltf;
import std.datetime.stopwatch : AutoStart, StopWatch;
import std.functional : toDelegate;
import std.file : read;
import std.path : dirName;
import std.stdio : File, stdout, writefln, writeln;
import std.string : splitLines, strip;

ubyte[] lerArquivo(string p) { return cast(ubyte[]) read(p); }

int main(string[] args) {
    if (args.length >= 3 && args[1] == "ler") {
        writeln("[");
        foreach (i, arq; args[2 .. $]) {
            auto dados = lerArquivo(arq);
            string res;
            try {
                double melhor = double.max;
                Cena c;
                foreach (_; 0 .. 20) {
                    auto sw = StopWatch(AutoStart.yes);
                    c = lerGltf(dados, dirName(arq), toDelegate(&lerArquivo));
                    immutable ms = sw.peek.total!"usecs" / 1000.0;
                    if (ms < melhor) melhor = ms;
                }
                import std.format : format;
                import std.array : join;
                import std.string : replace;
                res = format(`{"arquivo": "%s", "ok": true, "vertices": %d, "triangulos": %d, "primitivas": %d, "ms": %.4f, "ignorados": [%s]}`,
                             arq.replace(`\`, `/`), c.vertices, c.triangulos, c.primitivas.length, melhor,
                             c.ignorados.length ? `"` ~ c.ignorados.join(`", "`) ~ `"` : "");
            } catch (Exception e) {
                import std.format : format;
                import std.string : replace;
                res = format(`{"arquivo": "%s", "ok": false, "erro": "%s"}`, arq.replace(`\`, `/`),
                             e.msg.replace(`\`, `/`).replace(`"`, `'`));
            }
            writeln(res, i + 3 < args.length ? "," : "");
        }
        writeln("]");
        return 0;
    }
    if (args.length == 3 && args[1] == "lote") {
        foreach (linha; (cast(string) read(args[2])).splitLines) {
            immutable arq = linha.strip;
            if (!arq.length) continue;
            string res;
            try {
                lerGltf(lerArquivo(arq), dirName(arq), toDelegate(&lerArquivo));
                res = "ok";
            } catch (Exception e) res = "erro";
            catch (Throwable t) res = "falha"; // erro de programa (limite de vetor, asserção): defeito do leitor
            writefln("%s\t%s", arq, res);
            stdout.flush();
        }
        return 0;
    }
    writeln("uso: p10_gltf ler <arquivo>... | lote <lista.txt>");
    return 2;
}
