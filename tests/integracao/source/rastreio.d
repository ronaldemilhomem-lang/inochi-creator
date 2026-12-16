/* SPDX-License-Identifier: BSD-2-Clause
   Q03, segundo incremento: o fluxo do rastreio com os módulos que já existem, em D.

   celular (P14, ivt_celular: VTube Studio e iFacialMocap) -> filtro (P13, ivt_filtros: One Euro)
   -> parâmetros do SDK inochi2d fixado -> vínculos -> nó deformado.

   A tabela que liga o canal do rastreio ao parâmetro do modelo ainda não existe no produto (é o
   catálogo da H01 e o adaptador da I01). Aqui ela é só de teste, a mais simples possível, para
   exercitar as fronteiras entre os módulos: unidades, nomes, valores fora da faixa, perda de
   rosto, pacote ruim no meio do fluxo, taxa do celular diferente da do editor e o receptor de
   verdade numa rede local de mentira (127.0.0.1). Nada daqui vai para o editor. */
module rastreio;

import inochi2d;
import inmath;
import ivt_celular;
import ivt_filtros;
import quadro;
import core.thread : Thread;
import core.time : msecs, seconds, MonoTime;
import std.format : format;
import std.json;
import std.math : abs, isFinite;
import std.socket;
import std.stdio : writefln;
import std.file : write;
import std.getopt : getopt;

// ------------------------------------------------------------------------------------ fluxo

/// Um canal do rastreio ligado a um eixo de um parâmetro, com a faixa de entrada.
struct Ligacao {
    string canal;   /// "rot.x", "rot.y", "rot.z" ou "forma:<nome>"
    string param;
    int eixo;
    double entMin, entMax;
}

double ler(const ref Amostra a, string canal) {
    if (!a.rosto) return double.nan;
    switch (canal) {
        case "rot.x": return a.rot[0];
        case "rot.y": return a.rot[1];
        case "rot.z": return a.rot[2];
        default:
            if (canal.length > 6 && canal[0 .. 6] == "forma:") {
                if (auto v = canal[6 .. $] in a.formas) return *v;
                return double.nan;
            }
            return double.nan;
    }
}

/// Fluxo de teste: amostra -> One Euro por canal -> faixa do parâmetro (limitada) -> vínculos.
final class Fluxo {
    Ligacao[] ligacoes;
    UmEuro[] filtros;
    Parameter[string] params;
    Node[] nos;
    long ultimoMs = long.min;
    size_t escritasInvalidas;

    this(Ligacao[] l, Parameter[] ps, Node[] ns) {
        ligacoes = l;
        foreach (_; l) filtros ~= new UmEuro(0.5, 0.1);
        foreach (p; ps) params[p.name] = p;
        nos = ns;
    }

    /// dt pelo relógio da amostra (não pelo quadro do editor); 1/60 s na primeira.
    void aplicar(const ref Amostra a) {
        // Apenas neste fluxo de teste: amostras duplicadas ou antigas não
        // alteram o filtro. O contrato temporal do produto ainda é I01/I03.
        if (a.ms < 0 || (ultimoMs != long.min && a.ms <= ultimoMs)) return;
        immutable dt = ultimoMs == long.min ? 1.0 / 60 :
            (cast(double) a.ms - cast(double) ultimoMs) / 1000.0;
        ultimoMs = a.ms;
        foreach (i, l; ligacoes) {
            immutable x = ler(a, l.canal);
            if (!isFinite(x)) continue; // evita contaminar o estado com ±Inf/NaN
            immutable y = filtros[i].filtrar(x, dt);
            if (!isFinite(y)) continue;  // ainda sem valor: o parâmetro fica como está
            auto p = params[l.param];
            immutable t = (y - l.entMin) / (l.entMax - l.entMin);
            immutable v = p.min.vector[l.eixo] + (t < 0 ? 0 : t > 1 ? 1 : t) * (p.max.vector[l.eixo] - p.min.vector[l.eixo]);
            if (!isFinite(v)) { escritasInvalidas++; continue; }
            auto valor = p.value;
            valor.vector[l.eixo] = cast(float) v;
            p.value = valor;
        }
        foreach (n; nos) n.beginUpdate();
        foreach (p; params) p.update();
    }
}

/// Modelo de teste: "Cabeca" (2D, -30..30 graus nos dois eixos) move o nó em x e y; "Piscar"
/// (1D, 0..1) move outro nó em y. Vínculos lineares de 2 pontos.
struct Modelo {
    Parameter cabeca, piscar;
    Node no, olho;
}

Modelo modelo() {
    Modelo m;
    m.no = new Node(cast(Node) null);
    m.olho = new Node(cast(Node) null);
    m.cabeca = new Parameter("Cabeca", true);
    m.cabeca.min = vec2(-30, -30);
    m.cabeca.max = vec2(30, 30);
    m.cabeca.value = vec2(0, 0);
    auto bx = cast(ValueParameterBinding) m.cabeca.getOrAddBinding(m.no, "transform.t.x");
    auto by = cast(ValueParameterBinding) m.cabeca.getOrAddBinding(m.no, "transform.t.y");
    foreach (i; 0 .. 2) foreach (j; 0 .. 2) {
        bx.setValue(vec2u(i, j), i ? 100 : -100);
        by.setValue(vec2u(i, j), j ? 50 : -50);
    }
    m.piscar = new Parameter("Piscar", false);
    m.piscar.min = vec2(0, 0);
    m.piscar.max = vec2(1, 1);
    auto bp = cast(ValueParameterBinding) m.piscar.getOrAddBinding(m.olho, "transform.t.y");
    bp.setValue(vec2u(0, 0), 0);
    bp.setValue(vec2u(1, 0), 10);
    return m;
}

Fluxo fluxoPara(ref Modelo m, string formaPiscar) {
    return new Fluxo([Ligacao("rot.y", "Cabeca", 0, -30, 30), Ligacao("rot.x", "Cabeca", 1, -30, 30),
                      Ligacao("forma:" ~ formaPiscar, "Piscar", 0, 0, 1)],
                     [m.cabeca, m.piscar], [m.no, m.olho]);
}

float tx(Node n) { return n.getValue("transform.t.x"); }
float ty(Node n) { return n.getValue("transform.t.y"); }

// ------------------------------------------------------------------------- pacotes de teste

string pacoteVTS(float rx, float ry, float rz, float piscar, bool rosto = true, long ts = 0) {
    return format(`{"Timestamp":%d,"Hotkey":-1,"FaceFound":%s,"Rotation":{"x":%g,"y":%g,"z":%g},`
                  ~ `"Position":{"x":0,"y":0,"z":0},"EyeLeft":{"x":0,"y":0,"z":0},"EyeRight":{"x":0,"y":0,"z":0},`
                  ~ `"BlendShapes":[{"k":"EyeBlinkLeft","v":%g},{"k":"JawOpen","v":0.1}]}`,
                  ts, rosto ? "true" : "false", rx, ry, rz, piscar);
}

/// iFacialMocap: formas em 0..100, cabeça em graus (rx, ry, rz) e posição.
string pacoteIFM(float rx, float ry, float rz, int piscar) {
    return format("eyeBlink_L-%d|jawOpen-10|=head#%g,%g,%g,0,0,0|rightEye#0,0,0|leftEye#0,0,0|", piscar, rx, ry, rz);
}

Amostra lerOuFalha(string pacote, bool vts, long ms) {
    Amostra a;
    Motivo mot;
    immutable ok = vts ? lerVTS(cast(const(ubyte)[]) pacote, a, mot) : lerIFM(cast(const(ubyte)[]) pacote, a, mot);
    exige(ok, format("pacote recusado (%s): %s", mot, pacote));
    a.ms = ms;
    return a;
}

// ------------------------------------------------------------------------------------ casos

/// IR01: VTS -> filtro -> parâmetro -> nó. Pose parada por 2 s converge para o valor exato.
void vtsAteONo() {
    auto m = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft");
    foreach (k; 0 .. 120) {
        auto a = lerOuFalha(pacoteVTS(15, -15, 0, 1), true, k * 1000 / 60);
        f.aplicar(a);
    }
    exigePerto(m.cabeca.value.x, -15, 1e-3, "yaw -15 graus no parâmetro");
    exigePerto(m.cabeca.value.y, 15, 1e-3, "pitch 15 graus no parâmetro");
    exigePerto(tx(m.no), -50, 1e-2, "nó em x: -15/30 de 100");
    exigePerto(ty(m.no), 25, 1e-2, "nó em y: 15/30 de 50");
    exigePerto(ty(m.olho), 10, 1e-3, "piscada inteira move o olho 10");
}

/// IR02: a mesma pose pelos dois protocolos dá os mesmos parâmetros, desde que a tabela use o
/// nome de forma de cada um. Trava o achado: os nomes e a escala das formas não são os mesmos.
void doisProtocolos() {
    auto vts = lerOuFalha(pacoteVTS(10, 20, 5, 0.6), true, 0);
    auto ifm = lerOuFalha(pacoteIFM(10, 20, 5, 60), false, 0);
    exigeIgual(vts.rot, ifm.rot, "cabeça em graus nos dois");
    exigePerto(ifm.formas["eyeBlink_L"], vts.formas["EyeBlinkLeft"], 1e-6, "forma: 0..100 do iFacialMocap vira 0..1");
    exige(("EyeBlinkLeft" in ifm.formas) is null && ("eyeBlink_L" in vts.formas) is null,
          "os nomes das formas diferem entre protocolos");
    observa("achado: VTS manda 'EyeBlinkLeft', iFacialMocap manda 'eyeBlink_L' para a mesma forma; "
            ~ "o receptor repassa o nome cru. A tabela de nomes comuns (ARKit) fica para a H01/I01.");
    auto mv = modelo(), mi = modelo();
    auto fv = fluxoPara(mv, "EyeBlinkLeft"), fi = fluxoPara(mi, "eyeBlink_L");
    fv.aplicar(vts);
    fi.aplicar(ifm);
    exigeIgual(mv.cabeca.value, mi.cabeca.value, "cabeça igual");
    exigePerto(mv.piscar.value.x, mi.piscar.value.x, 1e-6, "piscada igual");
    auto errado = modelo();
    auto fe = fluxoPara(errado, "EyeBlinkLeft");
    fe.aplicar(ifm);
    exigeIgual(errado.piscar.value.x, 0f, "com o nome do outro protocolo, a forma simplesmente não chega");
}

/// IR03: pacotes ruins no meio do fluxo são recusados sem exceção e não mexem em nada.
void pacotesRuins() {
    auto m = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft");
    foreach (k; 0 .. 60) {
        auto a = lerOuFalha(pacoteVTS(0, 10, 0, 0.5), true, k * 16);
        f.aplicar(a);
    }
    immutable antes = m.cabeca.value, olho = ty(m.olho);
    string[] ruins = [``, `{`, `[]`, pacoteVTS(0, 10, 0, 0.5)[0 .. 40],
                      `{"FaceFound":true,"Rotation":{"x":1e999,"y":0,"z":0},"Position":{"x":0,"y":0,"z":0},`
                      ~ `"EyeLeft":{"x":0,"y":0,"z":0},"EyeRight":{"x":0,"y":0,"z":0},"BlendShapes":[]}`,
                      `{"FaceFound":true,"BlendShapes":[{"k":"EyeBlinkLeft","v":"NaN"}]}`];
    string[] aceitos;
    foreach (r; ruins) {
        Amostra a;
        Motivo mot;
        if (lerVTS(cast(const(ubyte)[]) r, a, mot)) {
            aceitos ~= r;
            f.aplicar(a);
        }
    }
    exige(aceitos.length == 0, format("pacotes ruins aceitos: %s", aceitos));
    // Pacote sem os campos da cabeça e sem FaceFound: o receptor aceita (campos opcionais) como
    // "sem rosto". Pelo fluxo, isso não pode mexer no modelo.
    Amostra vazio;
    Motivo mv;
    exige(lerVTS(cast(const(ubyte)[]) `{"BlendShapes":[]}`, vazio, mv) && !vazio.rosto, "pacote mínimo vira sem rosto");
    f.aplicar(vazio);
    observa("pacote VTS só com BlendShapes vazio é aceito como 'sem rosto' (campos opcionais no P14)");
    exigeIgual(m.cabeca.value, antes, "parâmetro intacto");
    exigeIgual(ty(m.olho), olho, "nó intacto");
    exigeIgual(f.escritasInvalidas, 0, "nenhum valor não finito chegou ao parâmetro");
}

/// IR04: rosto perdido -> o filtro segura o último valor -> o parâmetro não salta nem vira NaN.
void rostoPerdido() {
    auto m = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft");
    foreach (k; 0 .. 60) {
        auto a = lerOuFalha(pacoteVTS(5, -20, 0, 0.3), true, k * 16);
        f.aplicar(a);
    }
    immutable antes = m.cabeca.value;
    foreach (k; 60 .. 120) {
        auto a = lerOuFalha(pacoteVTS(0, 0, 0, 0, false), true, k * 16);
        f.aplicar(a);
    }
    exigeIgual(m.cabeca.value, antes, "sem rosto o parâmetro fica onde estava");
    exige(isFinite(tx(m.no)) && isFinite(ty(m.no)), "nó finito");
    auto a = lerOuFalha(pacoteVTS(5, -20, 0, 0.3), true, 120 * 16);
    f.aplicar(a);
    exigePerto(m.cabeca.value.x, antes.x, 0.05, "na volta continua de onde parou, sem salto");
}

/// IR05: ângulo além da faixa do modelo fica no limite; o SDK não recebe valor fora de min/max.
void foraDaFaixa() {
    auto m = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft");
    foreach (k; 0 .. 120) {
        auto a = lerOuFalha(pacoteVTS(-80, 170, 0, 1.8), true, k * 16);
        f.aplicar(a);
    }
    exigePerto(m.cabeca.value.x, 30, 1e-4, "yaw 170 graus fica em 30");
    exigePerto(m.cabeca.value.y, -30, 1e-4, "pitch -80 graus fica em -30");
    exigePerto(m.piscar.value.x, 1, 1e-6, "forma 1,8 fica em 1");
    exigePerto(tx(m.no), 100, 1e-3, "nó no extremo");
}

/// IR06: SDK recebendo NaN direto (sem o fluxo) — caracteriza por que o fluxo tem de filtrar.
void nanNoSdk() {
    auto m = modelo();
    m.cabeca.value = vec2(float.nan, 0);
    m.no.beginUpdate();
    m.cabeca.update();
    immutable x = tx(m.no);
    observa(format("SDK com valor NaN no parâmetro: t.x do nó = %s", x));
    exige(!isFinite(x), "o SDK não protege contra NaN: a proteção tem de ficar no adaptador (I01)");
}

/// IR07: celular a 60 Hz, editor a 144 Hz e a 30 Hz: o filtro usa o relógio da amostra, então o
/// resultado não depende da taxa do editor; o consumidor só pega a mais nova (sem fila).
void taxasDiferentes() {
    float[2] finais;
    foreach (idx, hzEditor; [144, 30]) {
        auto m = modelo();
        auto f = fluxoPara(m, "EyeBlinkLeft");
        Amostra ultima;
        long ultimaAplicada = -1;
        // 1 s de celular a 60 Hz com a cabeça girando de 0 a 30 graus
        foreach (q; 0 .. hzEditor) {
            immutable agoraMs = q * 1000 / hzEditor;
            immutable k = agoraMs * 60 / 1000;          // a amostra mais nova que já chegou
            if (k == ultimaAplicada) continue;          // nada novo neste quadro
            ultimaAplicada = k;
            ultima = lerOuFalha(pacoteVTS(0, cast(float)(k * 30.0 / 60), 0, 0), true, k * 1000 / 60);
            f.aplicar(ultima);
        }
        finais[idx] = m.cabeca.value.x;
    }
    observa(format("yaw final: editor 144 Hz %.4f, editor 30 Hz %.4f", finais[0], finais[1]));
    exige(abs(finais[0] - finais[1]) < 1.5, "a taxa do editor muda pouco o resultado (< 1,5 grau)");
}

/// IR08: o receptor de verdade numa rede de mentira (127.0.0.1): pede, recebe, só a mais nova,
/// pacote de outra origem descartado, e o fluxo leva até o nó.
void receptorLoopback() {
    auto celular = new UdpSocket();
    celular.bind(new InternetAddress("127.0.0.1", 0));
    celular.setOption(SocketOptionLevel.SOCKET, SocketOption.RCVTIMEO, 2000.msecs);
    immutable portaCel = (cast(InternetAddress) celular.localAddress).port;
    auto r = new Receptor(Protocolo.vts, "127.0.0.1", "127.0.0.1", 0, portaCel);
    r.iniciar();
    scope (exit) { r.parar(); celular.close(); }
    ubyte[2048] buf;
    Address de;
    immutable n = celular.receiveFrom(buf[], de);
    exige(n > 0, "o receptor pediu os dados ao celular");
    auto pedido = parseJSON(cast(string) buf[0 .. n].idup);
    exigeIgual(pedido["messageType"].str, "iOSTrackingDataRequest", "pedido do VTube Studio");
    immutable porta = cast(ushort) pedido["ports"].array[0].integer;
    auto destino = new InternetAddress("127.0.0.1", porta);
    foreach (k; 0 .. 20) {
        celular.sendTo(pacoteVTS(0, cast(float) k, 0, 0.5, true, k), destino);
        Thread.sleep(2.msecs);
    }
    Thread.sleep(100.msecs);
    Amostra a;
    exige(r.nova(a), "chegou amostra");
    exigePerto(a.rot[1], 19, 1e-6, "o último vence: a amostra é a mais nova");
    Amostra outra;
    exige(!r.nova(outra), "sem fila: a mesma amostra não volta");
    auto st = r.estatisticas();
    observa(format("receptor: %s", st));
    auto m = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft");
    a.ms = 0;
    f.aplicar(a);
    exigePerto(m.cabeca.value.x, 19, 1e-4, "do socket até o parâmetro");
    exigeIgual(r.estado(), Estado.recebendo, "estado recebendo");
    Thread.sleep(700.msecs);
    exigeIgual(r.estado(), Estado.perdido, "sem pacote por 500 ms vira perdido");
}

// Terceiro incremento: ciclo de vida real do receptor e fronteiras do filtro.
void esperar(bool delegate() condicao, string descricao) {
    immutable fim = MonoTime.currTime + 3.seconds;
    while (!condicao() && MonoTime.currTime < fim) Thread.sleep(10.msecs);
    exige(condicao(), descricao);
}

void reinicioSemAmostraAntiga() {
    auto celular = new UdpSocket();
    scope (exit) celular.close();
    celular.bind(new InternetAddress("127.0.0.1", 0));
    immutable portaCel = (cast(InternetAddress) celular.localAddress).port;
    auto r = new Receptor(Protocolo.vts, "127.0.0.1", "127.0.0.1", 0, portaCel);
    scope (exit) r.parar();
    r.iniciar();
    immutable porta = r.porta();
    r.iniciar(); // iniciar duas vezes não abre outra thread/socket
    exigeIgual(r.porta(), porta, "início idempotente");
    celular.sendTo(pacoteVTS(0, 24, 0, 0.5), new InternetAddress("127.0.0.1", porta));
    esperar(() => r.estatisticas().validos == 1, "amostra antiga chegou");
    r.parar(); // deliberadamente sem consumir a amostra
    r.parar();
    Amostra a;
    exigeIgual(r.estado(), Estado.parado, "estado parado");
    exige(!r.nova(a), "parar descarta amostra pendente");
    r.iniciar();
    exigeIgual(r.estado(), Estado.procurando, "nova sessão procura conexão");
    exige(!r.nova(a), "reinício não entrega pose da sessão anterior");
    celular.sendTo(pacoteVTS(0, -12, 0, 0.7), new InternetAddress("127.0.0.1", r.porta()));
    esperar(() => r.estatisticas().validos == 2, "amostra da nova sessão chegou");
    exige(r.nova(a), "nova sessão entrega amostra nova");
    exigePerto(a.rot[1], -12, 1e-6, "nova pose após reinício");
    exigeIgual(a.seq, 2UL, "sequência de recepção continua cumulativa");
    exigeIgual(r.estatisticas().reconexoes, 0UL, "reiniciar não conta como reconexão por perda");
    auto m = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft");
    f.aplicar(a);
    exigePerto(tx(m.no), -40, 1e-3, "pose nova chega ao nó");
}

void perdaComAmostraPendente() {
    auto celular = new UdpSocket();
    scope (exit) celular.close();
    celular.bind(new InternetAddress("127.0.0.1", 0));
    auto r = new Receptor(Protocolo.vts, "127.0.0.1", "127.0.0.1", 0,
        (cast(InternetAddress) celular.localAddress).port);
    scope (exit) r.parar();
    r.iniciar();
    auto destino = new InternetAddress("127.0.0.1", r.porta());
    celular.sendTo(pacoteVTS(0, 17, 0, 0.4), destino);
    esperar(() => r.estatisticas().validos == 1, "pacote antes da perda chegou");
    esperar(() => r.estado() == Estado.perdido, "perda detectada sem pacote");
    Amostra a;
    exige(!r.nova(a), "não entregar amostra antiga quando perdido");
    celular.sendTo(pacoteVTS(0, -9, 0, 0.8), destino);
    esperar(() => r.estatisticas().validos == 2, "amostra após reconexão chegou");
    exigeIgual(r.estado(), Estado.recebendo, "estado recuperado");
    exigeIgual(r.estatisticas().reconexoes, 1UL, "reconexão única");
    exige(r.nova(a), "nova pose recebida");
    exigePerto(a.rot[1], -9, 1e-6, "pose atual, não antiga");
    auto m = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft");
    f.aplicar(a);
    exigePerto(tx(m.no), -30, 1e-3, "pose recuperada chega ao nó");
}

void naoFinitosSeguidosDePoseValida() {
    auto m = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft");
    auto a = lerOuFalha(pacoteVTS(5, 10, 0, 0.5), true, 100);
    f.aplicar(a);
    auto antes = m.cabeca.value;
    immutable olho = ty(m.olho);
    a.ms = 116;
    a.rot[0] = float.nan;
    a.rot[1] = float.infinity;
    a.formas["EyeBlinkLeft"] = -float.infinity;
    f.aplicar(a);
    exigeIgual(m.cabeca.value, antes, "não finitos não alteram parâmetro");
    exigeIgual(ty(m.olho), olho, "não finito não altera o olho");
    // O filtro continua funcional, não apenas a checagem final do SDK.
    foreach (i; 0 .. 180) {
        auto b = lerOuFalha(pacoteVTS(0, -15, 0, 0.9), true, 132 + i * 16);
        f.aplicar(b);
    }
    exigePerto(m.cabeca.value.x, -15, 0.05, "filtro recuperado após infinito");
    exigePerto(m.cabeca.value.y, 0, 0.05, "filtro recuperado após NaN");
    exigePerto(ty(m.olho), 9, 0.05, "olho recuperado");
    exige(isFinite(tx(m.no)) && isFinite(ty(m.no)), "nó permanece finito");
}

void tempoDuplicadoOuAntigo() {
    auto m = modelo(), controle = modelo();
    auto f = fluxoPara(m, "EyeBlinkLeft"), c = fluxoPara(controle, "EyeBlinkLeft");
    auto a = lerOuFalha(pacoteVTS(0, 12, 0, 0.4), true, 100);
    f.aplicar(a);
    c.aplicar(a);
    foreach (ms; [100L, 99L, -1L]) {
        auto antigo = lerOuFalha(pacoteVTS(20, -25, 0, 1), true, ms);
        f.aplicar(antigo);
        exigeIgual(m.cabeca.value, controle.cabeca.value, "ignora tempo repetido/antigo");
        exigeIgual(ty(m.olho), ty(controle.olho), "olho intacto");
    }
    auto b = lerOuFalha(pacoteVTS(2, -10, 0, 0.8), true, 116);
    f.aplicar(b);
    c.aplicar(b);
    exigeIgual(m.cabeca.value, controle.cabeca.value, "estado One Euro igual ao controle");
    exigeIgual(ty(m.olho), ty(controle.olho), "nó igual após amostra nova");
}

int main(string[] args) {
    string reportPath;
    getopt(args, "report", &reportPath);
    Caso[] cases = [
        Caso("IR01", "rastreio", "vts_ate_o_no", Tipo.comportamento, false, &vtsAteONo),
        Caso("IR02", "rastreio", "dois_protocolos_nomes_de_forma", Tipo.achado, false, &doisProtocolos),
        Caso("IR03", "rastreio", "pacotes_ruins_nao_mexem", Tipo.comportamento, false, &pacotesRuins),
        Caso("IR04", "rastreio", "rosto_perdido_segura", Tipo.comportamento, false, &rostoPerdido),
        Caso("IR05", "rastreio", "fora_da_faixa_limitado", Tipo.comportamento, false, &foraDaFaixa),
        Caso("IR06", "rastreio", "sdk_aceita_nan", Tipo.achado, false, &nanNoSdk),
        Caso("IR07", "rastreio", "taxa_do_editor", Tipo.comportamento, false, &taxasDiferentes),
        Caso("IR08", "rastreio", "receptor_loopback", Tipo.comportamento, false, &receptorLoopback),
        Caso("IR09", "rastreio", "reinicio_sem_amostra_antiga", Tipo.comportamento, false, &reinicioSemAmostraAntiga),
        Caso("IR10", "rastreio", "reconexao_sem_pose_antiga", Tipo.comportamento, false, &perdaComAmostraPendente),
        Caso("IR11", "rastreio", "nao_finitos_e_recuperacao", Tipo.comportamento, false, &naoFinitosSeguidosDePoseValida),
        Caso("IR12", "rastreio", "tempo_duplicado_ou_antigo", Tipo.comportamento, false, &tempoDuplicadoOuAntigo),
    ];
    JSONValue[] rows;
    size_t failed;
    foreach (test; cases) {
        observacoes = null;
        auto result = executa(test);
        failed += !result.aprovado;
        rows ~= JSONValue(["id": JSONValue(result.id), "name": JSONValue(result.nome), "kind": JSONValue(cast(string) result.tipo),
            "passed": JSONValue(result.aprovado), "detail": JSONValue(result.detalhe),
            "notes": JSONValue(result.observacao), "ms": JSONValue(result.ms)]);
        writefln("%s %s %s %s %s", result.id, result.nome, result.aprovado ? "aprovado" : "REPROVADO", result.detalhe,
                 result.observacao);
    }
    JSONValue report = JSONValue(["stage": JSONValue("Q03"), "increment": JSONValue("rastreio"), "cases": JSONValue(rows),
        "passed": JSONValue(cases.length - failed), "failed": JSONValue(failed),
        "scope": JSONValue("P14 receptor -> P13 One Euro -> parâmetros e vínculos do SDK; tabela de ligação só de teste"),
        "result": JSONValue(failed ? "reprovado" : "aprovado")]);
    if (reportPath.length) write(reportPath, report.toPrettyString ~ "\n");
    return failed ? 1 : 0;
}

