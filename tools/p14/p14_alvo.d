/**
P14: roda um receptor do celular por N segundos e anota cada amostra nova que o consumidor vê,
como o editor faria a cada quadro. Dois alvos com a mesma saída:

- ivt: o receptor novo (tools/p14/ivt_celular.d);
- ft: os adaptadores do facetrack-d que o editor usa hoje (VTSAdaptor e IFMAdaptor), compilado
  com -version=FT e as fontes fixadas do facetrack-d.

    p14_alvo <ivt|ft> <vts|ifm> <ip_celular> <segundos> <saida.json> [ip_local]

O número do quadro do celular simulado vem em cheekPuff e tongueOut; o valor de jawOpen mostra se
um pacote falso (jawOpen = 1) passou. Se o receptor cair (Error do D, como RangeError), a saída
anota a queda e o que foi visto até ali.

SPDX-License-Identifier: BSD-2-Clause
*/
module p14_alvo;

import core.thread : Thread;
import core.time : MonoTime, msecs;
import std.conv : to;
import std.datetime.systime : Clock;
import std.file : write;
import std.json;
import std.math : round, isNaN;
import std.stdio : stderr;

version (FT) {
    import ft.adaptor;
    import ft.adaptors.vtsproto : VTSAdaptor;
    import ft.adaptors.ifacialmocap : IFMAdaptor;
} else {
    import ivt_celular;
}

version (Windows) {
    pragma(lib, "winmm");
    extern (Windows) uint timeBeginPeriod(uint) nothrow @nogc;
}

long agoraMs() {
    return (Clock.currStdTime - 621_355_968_000_000_000L) / 10_000;
}

int quadroDe(float[string] f) {
    auto a = "cheekPuff" in f, b = "tongueOut" in f;
    if (a is null || b is null) return -1;
    return cast(int) round(*a * 100) + 100 * cast(int) round(*b * 100);
}

int main(string[] args) {
    if (args.length < 6) {
        stderr.writeln("uso: p14_alvo <ivt|ft> <vts|ifm> <ip_celular> <segundos> <saida.json> [ip_local]");
        return 2;
    }
    // no Windows o sleep tem 15,6 ms de resolução por padrão: o consumidor de 8 ms viraria de 16 ms
    version (Windows) timeBeginPeriod(1);
    immutable proto = args[2], ip = args[3];
    immutable seg = args[4].to!double;
    JSONValue[] linhas;   // [ms, quadro, jawOpen, recebendo]
    JSONValue o = JSONValue(string[string].init);
    o["alvo"] = args[1];
    o["protocolo"] = proto;
    string ultimaChave;
    int ultimoQuadro = int.min;
    auto t0 = MonoTime.currTime;
    try {
        version (FT) {
            Adaptor ad = proto == "vts" ? cast(Adaptor) new VTSAdaptor() : cast(Adaptor) new IFMAdaptor();
            ad.start(["phoneIP": ip]);
            o["iniciou"] = ad.isRunning();
            while ((MonoTime.currTime - t0).total!"msecs" < seg * 1000) {
                ad.poll();
                auto f = ad.getBlendshapes();
                // os valores crus: no VTS do MeowFace vêm com o nome do ARKit; no iFacialMocap divididos por 100
                float[string] cru;
                foreach (k, v; f) cru[k] = v;
                int q = quadroDe(cru);
                if (q != ultimoQuadro && q >= 0) {
                    ultimoQuadro = q;
                    auto j = "jawOpen" in cru;
                    linhas ~= JSONValue([JSONValue(agoraMs()), JSONValue(q), JSONValue(j ? *j : -1.0f),
                                         JSONValue(ad.isReceivingData())]);
                }
                Thread.sleep(8.msecs);
            }
            ad.stop();
        } else {
            auto r = new Receptor(proto == "vts" ? Protocolo.vts : Protocolo.ifm, ip, args.length > 6 ? args[6] : null);
            r.iniciar();
            o["iniciou"] = true;
            o["porta_local"] = r.porta();
            Estado antes = Estado.procurando;
            JSONValue[] estados;
            while ((MonoTime.currTime - t0).total!"msecs" < seg * 1000) {
                Amostra a;
                if (r.nova(a)) {
                    int q = quadroDe(a.formas);
                    auto j = "jawOpen" in a.formas;
                    linhas ~= JSONValue([JSONValue(agoraMs()), JSONValue(q), JSONValue(j ? *j : -1.0f), JSONValue(true)]);
                }
                auto e = r.estado();
                if (e != antes) {
                    estados ~= JSONValue([JSONValue(agoraMs()), JSONValue(e.to!string)]);
                    antes = e;
                }
                Thread.sleep(8.msecs);
            }
            auto st = r.estatisticas();
            r.parar();
            JSONValue s = JSONValue(string[string].init);
            s["validos"] = st.validos;
            s["envios"] = st.envios;
            s["reconexoes"] = st.reconexoes;
            foreach (m; [Motivo.origem, Motivo.tamanho, Motivo.formato, Motivo.valor, Motivo.excesso, Motivo.taxa])
                s["rejeitados_" ~ m.to!string] = st.rejeitados[m];
            o["estatisticas"] = s;
            o["estados"] = JSONValue(estados);
        }
        o["caiu"] = JSONValue(null);
    } catch (Throwable t) {
        // Error do D (RangeError, AssertError...) ou exceção que escapou: o editor cairia junto
        o["caiu"] = t.classinfo.name ~ ": " ~ t.msg;
    }
    o["ms_fim"] = agoraMs();
    o["amostras"] = JSONValue(linhas);
    write(args[5], o.toString());
    // sai na hora: depois de um Error, a linha de recepção do adaptador ainda roda e seguraria o processo
    import core.stdc.stdio : fflush, stdout;
    import core.stdc.stdlib : _Exit;
    fflush(stdout);
    _Exit(0);
}
