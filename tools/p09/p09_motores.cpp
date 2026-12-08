// P09: Box2D (MIT) e PositionBasedDynamics (MIT, com o Eigen, MPL-2.0) nos mesmos roteiros da
// física do Inochi2D (tools/p09_fisica.py).
//
// Compila um dos dois (-DIVT_BOX2D ou -DIVT_PBD) e roda como o executável de medida em D:
//     h <motor> <config.json> <quadros.txt> <saida.txt>   quadros "t x y" -> "x y" do bob por quadro
//     h custo                                              µs por nó por quadro (32 nós, 60 FPS)
// Motores: box2d_variavel (um b2World_Step por quadro, com o passo do quadro e 4 subpassos),
// box2d_fixo (passos fixos de 1/240 s), pbd (restrição de distância XPBD da biblioteca, passos de
// 1/480 s). O pêndulo é um corpo preso à âncora por uma junta de distância rígida; a mola, pela
// mesma junta com mola (frequência e amortecimento do nó), com o comprimento de repouso que o
// Inochi2D usa (L - g/k). O amortecimento do ângulo vira amortecimento linear do corpo (fração do
// crítico de sqrt(g/L)). Unidades: 1000 px por metro, como o boneco.
//
// SPDX-License-Identifier: BSD-2-Clause
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

struct Config {
    bool mola = false;
    double gravidade = 1, comprimento = 100, frequencia = 1, amortAngulo = 0.5, amortComprimento = 0.5;
    double gravidadeBoneco = 9.8, ppm = 1000;
    double g() const { return gravidade * gravidadeBoneco * ppm; } // px/s²
};

static double campo(const std::string& j, const char* chave, double padrao) {
    std::string k = std::string("\"") + chave + "\"";
    size_t p = j.find(k);
    if (p == std::string::npos) return padrao;
    p = j.find(':', p) + 1;
    while (p < j.size() && j[p] == ' ') p++;
    if (j.compare(p, 4, "true") == 0) return 1;
    if (j.compare(p, 5, "false") == 0) return 0;
    return std::strtod(j.c_str() + p, nullptr);
}

static Config lerConfig(const char* caminho) {
    std::ifstream f(caminho);
    std::stringstream ss;
    ss << f.rdbuf();
    std::string j = ss.str();
    Config c;
    c.mola = campo(j, "mola", 0) != 0;
    c.gravidade = campo(j, "gravidade", 1);
    c.comprimento = campo(j, "comprimento", 100);
    c.frequencia = campo(j, "frequencia", 1);
    c.amortAngulo = campo(j, "amort_angulo", 0.5);
    c.amortComprimento = campo(j, "amort_comprimento", 0.5);
    c.gravidadeBoneco = campo(j, "gravidade_boneco", 9.8);
    c.ppm = campo(j, "pixels_por_metro", 1000);
    return c;
}

struct Quadro { double t, x, y; };

static std::vector<Quadro> lerQuadros(const char* caminho) {
    std::vector<Quadro> q;
    std::ifstream f(caminho);
    Quadro a;
    while (f >> a.t >> a.x >> a.y) q.push_back(a);
    return q;
}

struct Saida { double x, y; };

// Interface comum: avança um passo com a âncora em (ax, ay) e devolve a posição do bob (px).
struct Motor {
    virtual ~Motor() {}
    virtual void passo(double h, double ax, double ay) = 0;
    virtual Saida bob() const = 0;
};

#if defined(IVT_BOX2D)
#include "box2d/box2d.h"

struct MotorBox2D : Motor {
    Config c;
    b2WorldId mundo;
    b2BodyId ancora, corpo;
    double s; // metros por pixel
    int subpassos;
    MotorBox2D(const Config& c_, double ax, double ay, int sub) : c(c_), subpassos(sub) {
        s = 1.0 / c.ppm;
        b2WorldDef wd = b2DefaultWorldDef();
        wd.gravity = b2Vec2{0, float(c.gravidade * c.gravidadeBoneco)};
        mundo = b2CreateWorld(&wd);
        b2BodyDef bd = b2DefaultBodyDef();
        bd.type = b2_kinematicBody;
        bd.position = b2ToPos(b2Vec2{float(ax * s), float(ay * s)});
        ancora = b2CreateBody(mundo, &bd);
        b2BodyDef dd = b2DefaultBodyDef();
        dd.type = b2_dynamicBody;
        dd.enableSleep = false;
        dd.position = b2ToPos(b2Vec2{float(ax * s), float((ay + c.comprimento) * s)});
        double w = std::sqrt(c.g() / c.comprimento);
        dd.linearDamping = float(2 * c.amortAngulo * w);
        corpo = b2CreateBody(mundo, &dd);
        b2ShapeDef sd = b2DefaultShapeDef();
        float r = 0.002f;
        sd.density = float(1.0 / (3.14159265358979 * r * r));
        b2Circle circ{{0, 0}, r};
        b2CreateCircleShape(corpo, &sd, &circ);
        b2DistanceJointDef jd = b2DefaultDistanceJointDef();
        jd.base.bodyIdA = ancora;
        jd.base.bodyIdB = corpo;
        double L = c.comprimento;
        if (c.mola) {
            double k = std::pow(2 * 3.14159265358979 * c.frequencia, 2);
            L = c.comprimento - c.g() / k;
            jd.enableSpring = true;
            jd.hertz = float(c.frequencia);
            jd.dampingRatio = float(c.amortComprimento);
        }
        jd.length = float(L * s);
        b2CreateDistanceJoint(mundo, &jd);
    }
    ~MotorBox2D() { b2DestroyWorld(mundo); }
    void passo(double h, double ax, double ay) override {
        if (h <= 0) return;
        b2WorldTransform alvo{b2ToPos(b2Vec2{float(ax * s), float(ay * s)}), b2MakeRot(0)};
        b2Body_SetTargetTransform(ancora, alvo, float(h), true);
        b2World_Step(mundo, float(h), subpassos);
    }
    Saida bob() const override {
        b2Vec2 p = b2ToVec2(b2Body_GetPosition(corpo));
        return {p.x / s, p.y / s};
    }
    Saida ancoraPx() const {
        b2Vec2 p = b2ToVec2(b2Body_GetPosition(ancora));
        return {p.x / s, p.y / s};
    }
};

#elif defined(IVT_PBD)
#include "PositionBasedDynamics/TimeIntegration.h"
#include "PositionBasedDynamics/XPBD.h"
using namespace PBD;

struct MotorPBD : Motor {
    Config c;
    Vector3r p0, p1, v1;
    Real restLength, rigidez;
    MotorPBD(const Config& c_, double ax, double ay) : c(c_) {
        p0 = Vector3r(Real(ax), Real(ay), 0);
        p1 = Vector3r(Real(ax), Real(ay + c.comprimento), 0);
        v1.setZero();
        double L = c.comprimento;
        rigidez = 0;
        if (c.mola) {
            double k = std::pow(2 * 3.14159265358979 * c.frequencia, 2);
            L = c.comprimento - c.g() / k;
            rigidez = Real(k);
        }
        restLength = Real(L);
    }
    void passo(double h, double ax, double ay) override {
        if (h <= 0) return;
        const Real hr = Real(h);
        p0 = Vector3r(Real(ax), Real(ay), 0);
        Vector3r antigo = p1;
        TimeIntegration::semiImplicitEuler(hr, 1, p1, v1, Vector3r(0, Real(c.g()), 0));
        Real lambda = 0;
        Vector3r c0, c1;
        if (XPBD::solve_DistanceConstraint(p0, 0, p1, 1, restLength, rigidez, hr, lambda, c0, c1)) p1 += c1;
        TimeIntegration::velocityUpdateFirstOrder(hr, 1, p1, antigo, v1);
        // amortecimento como o protótipo em D: fração do crítico no ângulo e no comprimento
        Vector3r d = p1 - p0;
        Real dist = d.norm();
        if (dist > 0) {
            Vector3r n = d / dist;
            Real vr = v1.dot(n);
            Vector3r tang = v1 - vr * n;
            double wa = std::sqrt(c.g() / double(restLength)), wl = 2 * 3.14159265358979 * c.frequencia;
            Real fa = Real(std::exp(-2 * c.amortAngulo * wa * h)), fl = Real(std::exp(-2 * c.amortComprimento * wl * h));
            v1 = tang * fa + n * (c.mola ? vr * fl : vr);
        }
    }
    Saida bob() const override { return {double(p1.x()), double(p1.y())}; }
};
#endif

// Passos fixos com a âncora em reta dentro do quadro; a saída é a âncora do quadro mais o vetor
// âncora->bob do último passo (no máximo um passo de atraso; estes motores não copiam estado).
static std::vector<Saida> passoFixo(Motor& m, const std::vector<Quadro>& q, double h) {
    std::vector<Saida> r;
    double acc = 0, ax = q[0].x, ay = q[0].y;
    Saida b = m.bob();
    r.push_back(b);
    for (size_t i = 1; i < q.size(); i++) {
        double dt = std::fmin(q[i].t - q[i - 1].t, 10.0);
        acc += dt;
        while (acc >= h) {
            double u = dt > 0 ? std::fmin(1.0, (dt - (acc - h)) / dt) : 1;
            ax = q[i - 1].x + (q[i].x - q[i - 1].x) * u;
            ay = q[i - 1].y + (q[i].y - q[i - 1].y) * u;
            m.passo(h, ax, ay);
            acc -= h;
        }
        Saida bb = m.bob();
        r.push_back({q[i].x + (bb.x - ax), q[i].y + (bb.y - ay)});
    }
    return r;
}

static std::vector<Saida> porQuadro(Motor& m, const std::vector<Quadro>& q) {
    std::vector<Saida> r;
    r.push_back(m.bob());
    for (size_t i = 1; i < q.size(); i++) {
        m.passo(std::fmin(q[i].t - q[i - 1].t, 10.0), q[i].x, q[i].y);
        r.push_back(m.bob());
    }
    return r;
}

static std::vector<Saida> rodar(const std::string& motor, const Config& c, const std::vector<Quadro>& q) {
#if defined(IVT_BOX2D)
    if (motor == "box2d_variavel") {
        MotorBox2D m(c, q[0].x, q[0].y, 4);
        return porQuadro(m, q);
    }
    if (motor == "box2d_fixo") {
        MotorBox2D m(c, q[0].x, q[0].y, 1);
        return passoFixo(m, q, 1.0 / 240);
    }
#elif defined(IVT_PBD)
    if (motor == "pbd") {
        MotorPBD m(c, q[0].x, q[0].y);
        return passoFixo(m, q, 1.0 / 480);
    }
#endif
    std::fprintf(stderr, "motor desconhecido: %s\n", motor.c_str());
    std::exit(2);
}

static int custo() {
    std::vector<Quadro> q;
    for (int i = 0; i < 600; i++) q.push_back({i / 60.0, 50 * std::sin(2 * 3.14159265358979 * 0.5 * i / 60.0), 0});
#if defined(IVT_BOX2D)
    const char* motores[] = {"box2d_variavel", "box2d_fixo"};
#else
    const char* motores[] = {"pbd"};
#endif
    std::printf("{\"casos\": [");
    bool primeiro = true;
    for (const char* m : motores)
        for (int mola = 0; mola < 2; mola++) {
            Config c;
            c.mola = mola;
            c.frequencia = 2;
            double melhor = 1e30;
            for (int rep = 0; rep < 5; rep++) {
                auto t0 = std::chrono::steady_clock::now();
                for (int k = 0; k < 32; k++) rodar(m, c, q);
                double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
                melhor = std::fmin(melhor, us / (32.0 * q.size()));
            }
            std::printf("%s{\"motor\": \"%s\", \"mola\": %s, \"us_por_no_por_quadro\": %.4f}", primeiro ? "" : ", ", m,
                        mola ? "true" : "false", melhor);
            primeiro = false;
        }
    std::printf("]}\n");
    return 0;
}

int main(int argc, char** argv) {
    if (argc == 2 && std::strcmp(argv[1], "custo") == 0) return custo();
    if (argc != 5) {
        std::fprintf(stderr, "uso: %s <motor> <config.json> <quadros.txt> <saida.txt> | custo\n", argv[0]);
        return 2;
    }
    Config c = lerConfig(argv[2]);
    auto q = lerQuadros(argv[3]);
    auto t0 = std::chrono::steady_clock::now();
    auto r = rodar(argv[1], c, q);
    double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
    FILE* f = std::fopen(argv[4], "w");
    std::fprintf(f, "# motor=%s quadros=%zu reversoes=0 us=%.1f\n", argv[1], q.size(), us);
    for (auto& s : r) std::fprintf(f, "%.9g %.9g\n", s.x, s.y);
    std::fclose(f);
    return 0;
}
