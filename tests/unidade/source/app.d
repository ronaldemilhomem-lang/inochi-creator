/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Testes unitários da Q02 contra o SDK inochi2d fixado (BASE.lock), compilados como o
    editor (-release -O). Uso:
      unidade --relatorio r.json [--sem-gl] [--corpus DIR] [--filtro PREFIXO]
      unidade --caso-isolado ISO-NN [--sem-gl] [--corpus DIR]   (processo filho)
*/
module app;

import core.time : MonoTime;
import inochi2d;
import isolados;
import quadro;
import std.algorithm : canFind, startsWith;
import std.array : array, join, split;
import std.file : getcwd, mkdirRecurse, thisExePath, write;
import std.path : absolutePath, buildPath;
import std.format : format;
import std.getopt : getopt;
import std.json : JSONValue;
import std.process : Config, execute;
import std.stdio : stdout, writefln, writeln;
import std.string : lineSplitter, strip;

static import geometria, nos, parametros, fisica, serializacao, com_gl;

version (linux) import contexto_gl : criaContextoGl;

/// Sem OpenGL, initRenderer() não roda; registramos o mínimo que a desserialização exige,
/// copiado de inochi2d/core/package.d (initRenderer) e core/nodes/package.d (inInitNodes).
private void preparaSemGl() {
    import fghj : deserializeValue;

    inSetTimingFunc(&lerRelogioTeste);
    inRegisterNodeType!Node;
    inRegisterNodeType!TmpNode;
    inParameterSetFactory((data) {
        Parameter param = new Parameter;
        data.deserializeValue(param);
        return param;
    });
}

int main(string[] args) {
    string relatorio, casoIsolado, corpus, filtro;
    bool semGl;
    getopt(args, "relatorio", &relatorio, "sem-gl", &semGl, "caso-isolado", &casoIsolado,
            "corpus", &corpus, "filtro", &filtro);

    string gl = "não usado (--sem-gl)";
    version (linux) {
        if (!semGl) {
            gl = criaContextoGl();
            inInit(&lerRelogioTeste);
        }
    } else
        semGl = true;
    if (semGl)
        preparaSemGl();

    if (casoIsolado.length) {
        version (Windows) {
            // Falha esperada no filho não pode abrir a caixa do Relatório de Erros do Windows.
            import core.sys.windows.winbase : SEM_FAILCRITICALERRORS, SEM_NOGPFAULTERRORBOX, SetErrorMode;

            SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
        }
        return executaFilho(casoIsolado, corpus);
    }

    // Os filhos rodam em outra pasta: o corpus precisa de caminho absoluto.
    if (corpus.length)
        corpus = absolutePath(corpus);

    Resultado[] resultados;
    string[] pulados;
    auto pastaFilhos = buildPath(getcwd(), "filhos");
    mkdirRecurse(pastaFilhos);
    foreach (c; geometria.casos() ~ nos.casos() ~ parametros.casos() ~ fisica.casos() ~ serializacao.casos() ~ com_gl.casos()) {
        if (filtro.length && !c.id.startsWith(filtro))
            continue;
        if (c.precisaGl && semGl) {
            pulados ~= c.id;
            continue;
        }
        resultados ~= executa(c);
    }
    foreach (iso; isolados.casos()) {
        if (filtro.length && !iso.id.startsWith(filtro))
            continue;
        if ((iso.precisaGl && semGl) || (iso.precisaCorpus && !corpus.length)) {
            pulados ~= iso.id;
            continue;
        }
        string[] comando = [thisExePath, "--caso-isolado", iso.id] ~ (semGl ? ["--sem-gl"] : [])
            ~ (corpus.length ? ["--corpus", corpus] : []);
        // Filhos rodam numa pasta própria: a cobertura (-cov) do processo principal não se mistura.
        auto inicio = MonoTime.currTime;
        auto saida = execute(comando, null, Config.none, size_t.max, pastaFilhos);
        auto duracao = (MonoTime.currTime - inicio).total!"usecs" / 1000.0;
        auto desfecho = classifica(saida.status);
        string[] relatos;
        foreach (linha; saida.output.lineSplitter)
            if (linha.startsWith("ISOLADO="))
                relatos ~= linha["ISOLADO=".length .. $].strip;
        Resultado r = {id: iso.id, area: iso.area, nome: iso.nome, tipo: iso.tipo, ms: duracao};
        auto observado = format("%s (código %s)%s", desfecho, saida.status,
                relatos.length ? ": " ~ relatos.join("; ") : "");
        r.observacao = iso.observacao ~ " | " ~ observado;
        r.aprovado = iso.esperado.length == 0 || iso.esperado.split("|").canFind(desfecho);
        if (!r.aprovado)
            r.detalhe = format("desfecho %s, registrado %s", desfecho, iso.esperado);
        resultados ~= r;
    }

    size_t reprovados;
    foreach (r; resultados) {
        reprovados += !r.aprovado;
        writefln("%-7s %-34s %-13s %s %s%s", r.id, r.nome, r.tipo, r.aprovado ? "aprovado " : "REPROVADO",
                r.detalhe, r.observacao.length ? " | " ~ r.observacao : "");
    }
    writefln("contexto: %s; %s casos, %s reprovados, pulados: %s", gl, resultados.length, reprovados, pulados);
    stdout.flush();

    if (relatorio.length) {
        JSONValue[] itens;
        foreach (r; resultados)
            itens ~= JSONValue([
                "id": JSONValue(r.id), "area": JSONValue(r.area), "nome": JSONValue(r.nome),
                "tipo": JSONValue(cast(string) r.tipo), "resultado": JSONValue(r.aprovado ? "aprovado" : "reprovado"),
                "detalhe": JSONValue(r.detalhe), "observacao": JSONValue(r.observacao), "ms": JSONValue(r.ms)
            ]);
        JSONValue doc = [
            "schema_version": JSONValue(1), "contexto_gl": JSONValue(gl), "sem_gl": JSONValue(semGl),
            "compilador": JSONValue(format("%s %s", __VENDOR__, __VERSION__)),
            "casos": JSONValue(itens), "pulados": JSONValue(pulados),
            "aprovados": JSONValue(resultados.length - reprovados), "reprovados": JSONValue(reprovados),
            "resultado": JSONValue(reprovados == 0 ? "aprovado" : "reprovado"),
        ];
        write(relatorio, doc.toPrettyString ~ "\n");
    }
    return reprovados == 0 ? 0 : 1;
}
