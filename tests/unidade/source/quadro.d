/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Estrutura mínima de testes da Q02. Não usa assert (desligado em -release, como no
    editor): cada verificação lança Falha. Testes de caracterização travam o comportamento
    atual do SDK; os marcados como "achado" travam um defeito conhecido, para que uma
    correção futura apareça como mudança consciente.
*/
module quadro;

import std.datetime.stopwatch : AutoStart, StopWatch;
import std.format : format;
import std.math : abs, isFinite;
import std.path : baseName;

enum Tipo : string {
    comportamento = "comportamento",
    achado = "achado",
}

struct Resultado {
    string id;
    string area;
    string nome;
    Tipo tipo;
    bool aprovado;
    string detalhe;
    string observacao;
    double ms = 0;
}

struct Caso {
    string id;
    string area;
    string nome;
    Tipo tipo;
    bool precisaGl;
    void function() corpo;
    string observacao;
}

class Falha : Exception {
    this(string mensagem, string arquivo = __FILE__, size_t linha = __LINE__) {
        super(mensagem, arquivo, linha);
    }
}

void exige(bool condicao, lazy string mensagem, string arquivo = __FILE__, size_t linha = __LINE__) {
    if (!condicao)
        throw new Falha(mensagem, arquivo, linha);
}

void exigeIgual(T, U)(T obtido, U esperado, string oque, string arquivo = __FILE__, size_t linha = __LINE__) {
    if (!(obtido == esperado))
        throw new Falha(format("%s: esperado %s, obtido %s", oque, esperado, obtido), arquivo, linha);
}

void exigePerto(double obtido, double esperado, double tolerancia, string oque,
        string arquivo = __FILE__, size_t linha = __LINE__) {
    if (!isFinite(obtido) || abs(obtido - esperado) > tolerancia)
        throw new Falha(format("%s: esperado %.7g ± %.1g, obtido %.7g", oque, esperado, tolerancia, obtido),
                arquivo, linha);
}

/// Observações numéricas do teste em curso (medidas registradas sem critério de aprovação).
__gshared string[] observacoes;

void observa(string texto) {
    observacoes ~= texto;
}

Resultado executa(Caso caso) {
    observacoes = null;
    auto relogio = StopWatch(AutoStart.yes);
    Resultado r = {id: caso.id, area: caso.area, nome: caso.nome, tipo: caso.tipo};
    try {
        caso.corpo();
        r.aprovado = true;
    } catch (Throwable t) {
        r.detalhe = format("%s (%s:%s)", t.msg, baseName(t.file), t.line);
    }
    r.ms = relogio.peek.total!"usecs" / 1000.0;
    import std.array : join;

    r.observacao = (caso.observacao.length ? caso.observacao ~ (observacoes.length ? " | " : "") : "")
        ~ observacoes.join(" | ");
    return r;
}

/// Relógio controlado pelos testes (o SDK lê o tempo por inSetTimingFunc/inUpdate).
__gshared double relogioTeste = 0;

double lerRelogioTeste() {
    return relogioTeste;
}
