/**
P14: receptor do celular para o InochiVTuber — protocolos do VTube Studio e do iFacialMocap, os
dois que o MeowFace (Android) fala. Protótipo para a I03.

Diferenças de propósito em relação ao facetrack-d (o que o editor usa hoje):
- **Pareamento pelo IP do celular:** só aceita pacote que vem do IP informado. O resto é contado
  e jogado fora antes de qualquer leitura.
- **Escuta só na placa de rede que leva ao celular** (não em 0.0.0.0).
- **Limites:** tamanho do pacote, número de parâmetros, nome, valores finitos e numa faixa,
  profundidade do JSON e pacotes por segundo.
- **Nada de exceção nem de espera por pacote ruim:** o leitor devolve falso com o motivo; a linha
  de recepção nunca dorme por causa de um pacote.
- **O último vence:** quem consome pega só a amostra mais nova (sem fila que cresce).
- **Perda e volta:** sem pacote válido por 500 ms, o estado vira "perdido" e o pedido ou o aperto
  de mão continua sendo mandado; quando volta, conta uma reconexão.

Protocolos:
- VTube Studio: a cada 1 s manda para a porta 21412 do celular
  {"messageType":"iOSTrackingDataRequest","time":3,"sentBy":"InochiVTuber","ports":[porta]}.
  O celular manda um JSON por quadro (Timestamp, FaceFound, Rotation, Position, EyeLeft, EyeRight,
  BlendShapes [{"k","v"}]) para o IP que pediu, na porta listada.
- iFacialMocap: manda "iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719" para a porta 49983 do
  celular (de novo a cada 1 s enquanto não chega nada). O celular manda para a porta 49983:
  "nome-inteiro|...|=head#rx,ry,rz,px,py,pz|rightEye#x,y,z|leftEye#x,y,z|".

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_celular;

import core.sync.mutex : Mutex;
import core.atomic : atomicLoad, atomicStore;
import core.thread : Thread;
import core.time : MonoTime, msecs, seconds, Duration;
import std.conv : to;
import std.json;
import std.math : isFinite, abs;
import std.socket;

enum Protocolo { vts, ifm }
enum Estado { parado, procurando, recebendo, perdido }

enum PORTA_VTS = 21412;
enum PORTA_IFM = 49983;
enum HANDSHAKE_IFM = "iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719";

/// Limites (os pacotes reais têm uns 1,8 kB no VTS e 0,9 kB no iFacialMocap, com 52 parâmetros).
enum MAX_BYTES = 16 * 1024;
enum MAX_PARAMETROS = 96;
enum MAX_NOME = 48;
enum MAX_PACOTES_POR_SEGUNDO = 500;
enum PERDA_MS = 500;

struct Amostra {
    ulong seq;
    long ms;            /// relógio de parede (ms) na chegada
    bool rosto;
    float[3] rot = 0, pos = 0, olhoE = 0, olhoD = 0;
    float[string] formas;
}

enum Motivo { origem, tamanho, formato, valor, excesso, taxa }

struct Estatisticas {
    ulong validos, envios, reconexoes;
    ulong[Motivo.max + 1] rejeitados;
}

// ---------------------------------------------------------------------------------------------
// leitores: nunca lançam; devolvem falso e o motivo

private bool nomeOk(const(char)[] k) @safe pure nothrow @nogc {
    if (k.length == 0 || k.length > MAX_NOME) return false;
    foreach (c; k)
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '.')) return false;
    return true;
}

private bool numero(const JSONValue v, out float f) @trusted nothrow {
    try {
        double d;
        switch (v.type) {
        case JSONType.float_: d = v.floating; break;
        case JSONType.integer: d = v.integer; break;
        case JSONType.uinteger: d = v.uinteger; break;
        default: return false;
        }
        if (!isFinite(d) || abs(d) > 1e6) return false;
        f = cast(float) d;
        return true;
    } catch (Exception) {
        return false;
    }
}

private bool vetor(const JSONValue o, string campo, ref float[3] alvo) @trusted nothrow {
    try {
        auto p = campo in o.object;
        if (p is null) return true;   // campo opcional
        if (p.type != JSONType.object) return false;
        foreach (i, eixo; ["x", "y", "z"]) {
            auto e = eixo in p.object;
            if (e is null) continue;
            if (!numero(*e, alvo[i])) return false;
        }
        return true;
    } catch (Exception) {
        return false;
    }
}

bool lerVTS(const(ubyte)[] d, ref Amostra a, out Motivo motivo) @trusted nothrow {
    if (d.length == 0 || d.length > MAX_BYTES) {
        motivo = Motivo.tamanho;
        return false;
    }
    try {
        // profundidade máxima 4: objeto > BlendShapes > entrada > valor
        auto j = parseJSON(cast(const(char)[]) d, 4);
        if (j.type != JSONType.object) {
            motivo = Motivo.formato;
            return false;
        }
        auto bs = "BlendShapes" in j.object;
        if (bs is null || bs.type != JSONType.array) {
            motivo = Motivo.formato;
            return false;
        }
        if (bs.array.length > MAX_PARAMETROS) {
            motivo = Motivo.excesso;
            return false;
        }
        float[string] formas;
        foreach (e; bs.array) {
            if (e.type != JSONType.object) {
                motivo = Motivo.formato;
                return false;
            }
            auto k = "k" in e.object, v = "v" in e.object;
            if (k is null || v is null || k.type != JSONType.string || !nomeOk(k.str)) {
                motivo = Motivo.formato;
                return false;
            }
            float f;
            if (!numero(*v, f) || f < -2 || f > 2) {
                motivo = Motivo.valor;
                return false;
            }
            formas[k.str] = f;
        }
        Amostra n;
        if (!vetor(j, "Rotation", n.rot) || !vetor(j, "Position", n.pos) || !vetor(j, "EyeLeft", n.olhoE)
                || !vetor(j, "EyeRight", n.olhoD)) {
            motivo = Motivo.valor;
            return false;
        }
        if (auto ff = "FaceFound" in j.object)
            n.rosto = ff.type == JSONType.true_;
        n.formas = formas;
        a = n;
        return true;
    } catch (Exception) {
        motivo = Motivo.formato;
        return false;
    }
}

private bool inteiro(const(char)[] s, out int v) @safe pure nothrow @nogc {
    if (s.length == 0 || s.length > 5) return false;
    bool neg = s[0] == '-';
    size_t i = neg ? 1 : 0;
    if (i >= s.length) return false;
    int r = 0;
    for (; i < s.length; i++) {
        if (s[i] < '0' || s[i] > '9') return false;
        r = r * 10 + (s[i] - '0');
    }
    v = neg ? -r : r;
    return true;
}

private bool flutuantes(const(char)[] s, float[] saida) @trusted nothrow {
    size_t n = 0, ini = 0;
    for (size_t i = 0; i <= s.length; i++) {
        if (i == s.length || s[i] == ',') {
            if (n >= saida.length) return false;
            auto t = s[ini .. i];
            if (t.length == 0 || t.length > 24) return false;
            foreach (c; t)
                if (!((c >= '0' && c <= '9') || c == '-' || c == '+' || c == '.' || c == 'e' || c == 'E')) return false;
            try {
                auto f = t.to!float;
                if (!isFinite(f) || abs(f) > 1e6) return false;
                saida[n++] = f;
            } catch (Exception) {
                return false;
            }
            ini = i + 1;
        }
    }
    return n == saida.length;
}

bool lerIFM(const(ubyte)[] d, ref Amostra a, out Motivo motivo) @trusted nothrow {
    if (d.length == 0 || d.length > MAX_BYTES) {
        motivo = Motivo.tamanho;
        return false;
    }
    foreach (b; d)
        if (b < 0x20 || b > 0x7e) {
            motivo = Motivo.formato;
            return false;
        }
    auto s = cast(const(char)[]) d;
    size_t igual = size_t.max;
    foreach (i, c; s)
        if (c == '=') {
            igual = i;
            break;
        }
    if (igual == size_t.max) {
        motivo = Motivo.formato;
        return false;
    }
    Amostra n;
    float[string] formas;
    size_t ini = 0;
    // parâmetros: "nome-valor" ou "nome&valor", separados por '|'
    for (size_t i = 0; i <= igual; i++) {
        if (i < igual && s[i] != '|') continue;
        auto parte = s[ini .. i];
        ini = i + 1;
        while (parte.length && parte[0] == ' ') parte = parte[1 .. $];
        while (parte.length && parte[$ - 1] == ' ') parte = parte[0 .. $ - 1];
        if (parte.length == 0) continue;
        size_t sep = size_t.max;
        foreach (j, c; parte)
            if (c == '-' || c == '&') {
                sep = j;
                break;
            }
        int v;
        if (sep == size_t.max || !nomeOk(parte[0 .. sep]) || !inteiro(parte[sep + 1 .. $], v)) {
            motivo = Motivo.formato;
            return false;
        }
        if (v < -100 || v > 200) {
            motivo = Motivo.valor;
            return false;
        }
        if (formas.length >= MAX_PARAMETROS) {
            motivo = Motivo.excesso;
            return false;
        }
        formas[parte[0 .. sep].idup] = v / 100.0f;
    }
    // cabeça e olhos: "head#6 números|rightEye#3|leftEye#3|"
    bool cabeca;
    ini = igual + 1;
    for (size_t i = igual + 1; i <= s.length; i++) {
        if (i < s.length && s[i] != '|') continue;
        auto parte = s[ini .. i];
        ini = i + 1;
        if (parte.length == 0) continue;
        size_t h = size_t.max;
        foreach (j, c; parte)
            if (c == '#') {
                h = j;
                break;
            }
        if (h == size_t.max) {
            motivo = Motivo.formato;
            return false;
        }
        auto nome = parte[0 .. h], vals = parte[h + 1 .. $];
        if (nome == "head") {
            float[6] f;
            if (!flutuantes(vals, f[])) {
                motivo = Motivo.valor;
                return false;
            }
            n.rot = f[0 .. 3];
            n.pos = f[3 .. 6];
            cabeca = true;
        } else if (nome == "rightEye" || nome == "leftEye") {
            float[3] f;
            if (!flutuantes(vals, f[])) {
                motivo = Motivo.valor;
                return false;
            }
            if (nome == "rightEye") n.olhoD = f;
            else n.olhoE = f;
        } // outras seções são ignoradas
    }
    if (!cabeca || formas.length == 0) {
        motivo = Motivo.formato;
        return false;
    }
    n.rosto = true;
    n.formas = formas;
    a = n;
    return true;
}

// ---------------------------------------------------------------------------------------------

private uint ipv4(string s) {
    auto a = new InternetAddress(s, 0);
    return a.addr;
}

/// IP desta máquina na rota para o celular (sem mandar nada: UDP "connect" só escolhe a rota).
string ipLocalPara(string ipCelular) {
    auto s = new UdpSocket();
    scope (exit) s.close();
    s.connect(new InternetAddress(ipCelular, 9));
    return s.localAddress.toAddrString();
}

private long agoraMs() {
    import std.datetime.systime : Clock;
    return (Clock.currStdTime - 621_355_968_000_000_000L) / 10_000;
}

class Receptor {
    private {
        Protocolo proto;
        string ipCel, ipLocal;
        uint ipCelNum;
        ushort portaLocal, portaCel;
        UdpSocket sock;
        Thread linha;
        shared bool fim;
        Mutex mtx;
        Amostra ultima;
        bool temNova;
        Estatisticas st;
        Estado est = Estado.parado;
        MonoTime ultimoValido;
        bool jaRecebeu;
    }

    /// portaLocal 0: no VTS escolhe uma porta livre; no iFacialMocap é sempre 49983.
    this(Protocolo p, string ipCelular, string ipLocal = null, ushort portaLocal = 0, ushort portaCelular = 0) {
        proto = p;
        ipCel = ipCelular;
        ipCelNum = ipv4(ipCelular);
        this.ipLocal = ipLocal.length ? ipLocal : ipLocalPara(ipCelular);
        this.portaLocal = p == Protocolo.ifm ? PORTA_IFM : portaLocal;
        portaCel = portaCelular ? portaCelular : (p == Protocolo.vts ? PORTA_VTS : PORTA_IFM);
        mtx = new Mutex();
    }

    /// Chamadas de ciclo de vida são serializadas pela thread controladora.
    /// Contadores são cumulativos; cada início começa sem amostra pendente.
    void iniciar() {
        if (linha !is null) return;
        sock = new UdpSocket();
        scope (failure) {
            sock.close();
            sock = null;
            linha = null;
            limparSessao(Estado.parado);
        }
        sock.bind(new InternetAddress(ipLocal, portaLocal));
        sock.setOption(SocketOptionLevel.SOCKET, SocketOption.RCVTIMEO, 20.msecs);
        portaLocal = (cast(InternetAddress) sock.localAddress).port;
        atomicStore(fim, false);
        limparSessao(Estado.procurando);
        linha = new Thread(&rodar);
        linha.isDaemon = true;
        linha.start();
    }

    void parar() {
        if (linha is null) return;
        atomicStore(fim, true);
        linha.join(false);
        sock.close();
        sock = null;
        linha = null;
        limparSessao(Estado.parado);
    }

    // Antes de iniciar a thread ou depois de join: o relógio e a indicação de
    // recebimento pertencem à sessão, não aos contadores históricos.
    private void limparSessao(Estado novoEstado) {
        mtx.lock();
        scope (exit) mtx.unlock();
        ultima = Amostra.init;
        temNova = false;
        jaRecebeu = false;
        ultimoValido = MonoTime.zero;
        est = novoEstado;
    }

    ushort porta() const {
        return portaLocal;
    }

    /// A amostra mais nova, se chegou alguma desde a última chamada.
    bool nova(out Amostra a) {
        mtx.lock();
        scope (exit) mtx.unlock();
        if (!temNova) return false;
        a = ultima;
        temNova = false;
        return true;
    }

    Estado estado() {
        mtx.lock();
        scope (exit) mtx.unlock();
        return est;
    }

    Estatisticas estatisticas() {
        mtx.lock();
        scope (exit) mtx.unlock();
        return st;
    }

    private void mandar() {
        try {
            auto dest = new InternetAddress(ipCel, portaCel);
            if (proto == Protocolo.vts) {
                import std.format : format;
                sock.sendTo(format(`{"messageType":"iOSTrackingDataRequest","time":3.0,"sentBy":"InochiVTuber","ports":[%d]}`,
                                   portaLocal), dest);
            } else {
                sock.sendTo(HANDSHAKE_IFM, dest);
            }
            mtx.lock();
            st.envios++;
            mtx.unlock();
        } catch (Exception) {
            // rede fora: tenta de novo no próximo ciclo
        }
    }

    private void rodar() {
        ubyte[MAX_BYTES + 1] buf;   // um byte a mais: pacote maior que o limite é detectado
        auto de = new InternetAddress(InternetAddress.ADDR_ANY, 0);
        auto ultimoEnvio = MonoTime.zero;
        auto janela = MonoTime.currTime;
        uint nesteSegundo = 0;
        while (!atomicLoad(fim)) {
            auto agora = MonoTime.currTime;
            // pedido do VTS a cada 1 s; aperto de mão do iFacialMocap a cada 1 s só sem dados
            bool semDados = !jaRecebeu || agora - ultimoValido > 1.seconds;
            if (agora - ultimoEnvio >= 1.seconds && (proto == Protocolo.vts || semDados)) {
                mandar();
                ultimoEnvio = agora;
            }
            if (jaRecebeu && agora - ultimoValido > PERDA_MS.msecs) {
                mtx.lock();
                if (est == Estado.recebendo) {
                    est = Estado.perdido;
                    // Não entregar uma pose pendente da conexão já perdida.
                    temNova = false;
                    ultima = Amostra.init;
                }
                mtx.unlock();
            }
            Address deA = de;
            ptrdiff_t n;
            try {
                n = sock.receiveFrom(buf[], SocketFlags.NONE, deA);
            } catch (Exception) {
                continue;
            }
            if (n <= 0) continue;
            auto ia = cast(InternetAddress) deA;
            Motivo m;
            bool ok;
            Amostra a;
            if (ia is null || ia.addr != ipCelNum) {
                m = Motivo.origem;
            } else if (n > MAX_BYTES) {
                m = Motivo.tamanho;
            } else {
                if (agora - janela >= 1.seconds) {
                    janela = agora;
                    nesteSegundo = 0;
                }
                if (++nesteSegundo > MAX_PACOTES_POR_SEGUNDO) m = Motivo.taxa;
                else ok = proto == Protocolo.vts ? lerVTS(buf[0 .. n], a, m) : lerIFM(buf[0 .. n], a, m);
            }
            mtx.lock();
            if (ok) {
                a.seq = ++st.validos;
                a.ms = agoraMs();
                ultima = a;
                temNova = true;
                if (est == Estado.perdido) st.reconexoes++;
                est = Estado.recebendo;
                ultimoValido = MonoTime.currTime;
                jaRecebeu = true;
            } else {
                st.rejeitados[m]++;
            }
            mtx.unlock();
        }
    }
}

unittest {
    import std.random : Random, uniform;
    // VTS válido
    Amostra a;
    Motivo m;
    auto ok = lerVTS(cast(const(ubyte)[]) (`{"Timestamp":1,"FaceFound":true,"Rotation":{"x":1,"y":2,"z":3},"Position":{"x":0,"y":0,"z":0.3},`
                     ~ `"BlendShapes":[{"k":"jawOpen","v":0.5},{"k":"eyeBlinkLeft","v":1}]}`), a, m);
    assert(ok && a.rosto && a.formas["jawOpen"] == 0.5f && a.rot[2] == 3);
    // iFacialMocap válido, com espaços e '&'
    ok = lerIFM(cast(const(ubyte)[]) "jawOpen-50| eyeBlink_L&100 |=head#1.5,-2,3,0.1,0.2,0.3|rightEye#1,2,3|leftEye#4,5,6|", a, m);
    assert(ok && a.formas["jawOpen"] == 0.5f && a.formas["eyeBlink_L"] == 1.0f && a.rot[0] == 1.5f && a.olhoE[2] == 6);
    // ruins: nenhum lança e nenhum passa
    string[] ruinsV = [``, `[]`, `{"BlendShapes":"x"}`, `{"Rotation":{"x":1e999},"BlendShapes":[]}`, `[[[[[[[[[[]]]]]]]]]]`,
                       `{"BlendShapes":[{"k":"a b","v":1}]}`, `{"BlendShapes":[{"k":"a","v":99}]}`];
    foreach (r; ruinsV) assert(!lerVTS(cast(const(ubyte)[]) r, a, m), r);
    string[] ruinsI = [``, `=head#1,2,3,4,5,6,7,8,9|`, `jawOpen-50|=head#1,2,3|`, `jawOpen-50|   `, `|||||`,
                       `jawOpen-abc|=head#1,2,3,4,5,6|`, `leftEye#1,2,3,4,5,6,7|`, `jawOpen-50|=head#a,b,c,d,e,f|`,
                       `jawOpen-999|=head#1,2,3,4,5,6|`, `jawOpen-50|=head#nan,2,3,4,5,6|`];
    foreach (r; ruinsI) assert(!lerIFM(cast(const(ubyte)[]) r, a, m), r);
    // lixo aleatório: nunca lança (os leitores são nothrow) e quase nunca passa
    auto rng = Random(14);
    ubyte[] buf = new ubyte[2048];
    foreach (k; 0 .. 20_000) {
        auto n = uniform(0, buf.length, rng);
        foreach (ref b; buf[0 .. n]) b = cast(ubyte) uniform(0, 256, rng);
        lerVTS(buf[0 .. n], a, m);
        lerIFM(buf[0 .. n], a, m);
    }
}

