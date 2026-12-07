// P08: ImCurveEdit (ImGuizmo, MIT) e ImPlot (MIT) no Dear ImGui 1.88 do editor, sem janela.
//
// Compila um dos dois (-DIVT_IMCURVEEDIT ou -DIVT_IMPLOT) contra os fontes do imgui fixados no
// BASE.lock e roda roteiros com entrada simulada (io.AddMouse*Event / AddKeyEvent), como o editor
// receberia do SDL: clique, Shift/Ctrl, caixa, arraste de chave (e se ela passa da vizinha),
// roda, Delete e os ganchos de desfazer; e o custo de desenho (vértices do ImGui e tempo de CPU)
// em animações grandes. As mesmas curvas dos casos do protótipo em D: 4 curvas, 13 chaves a cada
// 10 quadros. Escreve um JSON na saída padrão.
//
// SPDX-License-Identifier: BSD-2-Clause
#include "imgui.h"
#include "imgui_internal.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

#if defined(IVT_IMCURVEEDIT)
#include "ImCurveEdit.h"
#elif defined(IVT_IMPLOT)
#include "implot.h"
#else
#error "defina IVT_IMCURVEEDIT ou IVT_IMPLOT"
#endif

static const float W = 1174, H = 380;

struct Curvas {
    std::vector<std::vector<ImVec2>> pts;
    void grade(int curvas, int chaves, int passo, bool padrao = true) {
        pts.assign(curvas, {});
        for (int c = 0; c < curvas; c++)
            for (int i = 0; i < chaves; i++) {
                float v = padrao ? (((i + c) % 3) - 1) * 0.5f + c * 0.1f
                                 : float(std::sin(i * 0.37 + c * 1.3) * 0.8 + std::sin(i * 2.1) * 0.2);
                pts[c].push_back(ImVec2(float(i * passo), v));
            }
    }
};

static std::string casos;
static int aprovados = 0, total = 0;
static void caso(const char* nome, bool ok, const std::string& dados = "") {
    char b[512];
    snprintf(b, sizeof b, "%s{\"caso\": \"%s\", \"ok\": %s%s%s}", total ? ", " : "", nome, ok ? "true" : "false",
             dados.empty() ? "" : ", \"dados\": ", dados.c_str());
    casos += b;
    total++;
    aprovados += ok;
}
// Recurso que o widget tem (true) ou não (false): registrado como caso com "ok" = o que se viu.
static std::string recursos;
static void recurso(const char* nome, bool tem) {
    char b[256];
    snprintf(b, sizeof b, "%s\"%s\": %s", recursos.empty() ? "" : ", ", nome, tem ? "true" : "false");
    recursos += b;
}

static void key(ImGuiKey k, bool down) { ImGui::GetIO().AddKeyEvent(k, down); }

#if defined(IVT_IMCURVEEDIT)
// ------------------------------------------------------------------------------------------
struct Del : ImCurveEdit::Delegate {
    Curvas* c;
    std::vector<ImCurveEdit::CurveType> tipos;
    ImVec2 mn{-2, -0.7f}, mx{122, 0.95f};
    int inicios = 0, fins = 0;
    size_t GetCurveCount() override { return c->pts.size(); }
    ImCurveEdit::CurveType GetCurveType(size_t i) const override { return tipos.empty() ? ImCurveEdit::CurveLinear : tipos[i]; }
    ImVec2& GetMin() override { return mn; }
    ImVec2& GetMax() override { return mx; }
    size_t GetPointCount(size_t i) override { return c->pts[i].size(); }
    uint32_t GetCurveColor(size_t i) override { return 0xFF3080FF + uint32_t(i) * 0x305020; }
    ImVec2* GetPoints(size_t i) override { return c->pts[i].data(); }
    int EditPoint(size_t i, int p, ImVec2 v) override {
        // como o exemplo do ImGuizmo: grava e reordena pelo tempo, devolvendo o novo índice
        auto& v_ = c->pts[i];
        v_[p] = v;
        std::stable_sort(v_.begin(), v_.end(), [](const ImVec2& a, const ImVec2& b) { return a.x < b.x; });
        for (size_t k = 0; k < v_.size(); k++)
            if (v_[k].x == v.x && v_[k].y == v.y) return int(k);
        return p;
    }
    void AddPoint(size_t i, ImVec2 v) override { c->pts[i].push_back(v); }
    void BeginEdit(int) override { inicios++; }
    void EndEdit() override { fins++; }
};

static ImVector<ImCurveEdit::EditPoint> sel, sel2;
static bool doisEditores = false;
static Curvas outras;
static Del outro;

static int frame(Del& d) {
    ImGuiIO& io = ImGui::GetIO();
    io.DisplaySize = ImVec2(1400, 900);
    io.DeltaTime = 1.0f / 60.0f;
    ImGui::NewFrame();
    ImGui::SetNextWindowPos(ImVec2(0, 0));
    ImGui::SetNextWindowSize(ImVec2(W + 16, H + 16 + (doisEditores ? H + 4 : 0)));
    ImGui::Begin("curvas", nullptr, ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoResize);
    ImCurveEdit::Edit(d, ImVec2(W, H), 1, nullptr, &sel);
    if (doisEditores) ImCurveEdit::Edit(outro, ImVec2(W, H), 2, nullptr, &sel2);
    ImGui::End();
    ImGui::Render();
    return ImGui::GetDrawData()->TotalVtxCount;
}

// Tela do ponto (ver pointToRange no ImCurveEdit.cpp): filho em WindowPadding (8, 8), sem
// margem interna; x de min a max + 1 ocupa a largura, y de min a max a altura (para cima).
static ImVec2 at(Del& d, ImVec2 p) {
    ImVec2 range(d.mx.x - d.mn.x + 1, d.mx.y - d.mn.y);
    return ImVec2(8 + (p.x - d.mn.x) / range.x * W, 8 + H - (p.y - d.mn.y) / range.y * H);
}

static void mouse(Del& d, ImVec2 p, bool down, int frames = 1) {
    ImGuiIO& io = ImGui::GetIO();
    io.AddMousePosEvent(p.x, p.y);
    io.AddMouseButtonEvent(0, down);
    for (int i = 0; i < frames; i++) frame(d);
}

static void clicar(Del& d, ImVec2 p) {
    mouse(d, p, false);
    mouse(d, p, true, 2);
    mouse(d, p, false, 2);
}

static void caixa(Del& d, float q0, float q1) {
    ImVec2 a(at(d, ImVec2(q0, 0)).x, 10), b(at(d, ImVec2(q1, 0)).x, 8 + H - 2);
    mouse(d, a, false);
    mouse(d, a, true, 2);
    mouse(d, ImVec2((a.x + b.x) / 2, (a.y + b.y) / 2), true);
    mouse(d, b, true);
    mouse(d, b, false, 2);
}

static void roteiros(std::string& out) {
    Curvas cs;
    cs.grade(4, 13, 10);
    Del d;
    d.c = &cs;
    frame(d);
    clicar(d, at(d, cs.pts[0][4]));
    bool um = sel.size() == 1 && sel[0].curveIndex == 0 && sel[0].pointIndex == 4;
    key(ImGuiKey_ModShift, true);
    clicar(d, at(d, cs.pts[2][5]));
    key(ImGuiKey_ModShift, false);
    bool soma = sel.size() == 2;
    key(ImGuiKey_ModCtrl, true);
    clicar(d, at(d, cs.pts[0][4]));
    key(ImGuiKey_ModCtrl, false);
    caso("clique_seleciona_1", um);
    caso("shift_clique_soma", soma);
    recurso("ctrl_alterna", sel.size() == 1);
    // caixa nos quadros 25..75 e caixa com Shift nos quadros 95..105
    caixa(d, 25, 75);
    int nCaixa = sel.size();
    key(ImGuiKey_ModShift, true);
    caixa(d, 95, 105);
    key(ImGuiKey_ModShift, false);
    int nShift = sel.size();
    char b[160];
    snprintf(b, sizeof b, "{\"caixa\": %d, \"com_shift\": %d}", nCaixa, nShift);
    caso("caixa_e_caixa_com_shift", nCaixa == 20 && nShift == 24, b);
    // clique no vazio limpa
    clicar(d, ImVec2(at(d, ImVec2(5, 0)).x, 12));
    caso("vazio_limpa", sel.size() == 0);
    // arrastar a chave (0, 4) 3,4 quadros e 30 px para cima
    clicar(d, at(d, cs.pts[0][4]));
    float pq = at(d, ImVec2(1, 0)).x - at(d, ImVec2(0, 0)).x;
    ImVec2 p0 = at(d, cs.pts[0][4]);
    int ini = d.inicios, fim = d.fins;
    mouse(d, p0, true, 2);
    mouse(d, ImVec2(p0.x + 1.5f * pq, p0.y - 10), true);
    mouse(d, ImVec2(p0.x + 3.4f * pq, p0.y - 30), true);
    mouse(d, ImVec2(p0.x + 3.4f * pq, p0.y - 30), false, 2);
    ImVec2 k = cs.pts[0][sel.size() ? sel[0].pointIndex : 4];
    snprintf(b, sizeof b, "{\"quadro\": %.4f, \"valor\": %.4f, \"begin_edit\": %d, \"end_edit\": %d}", k.x, k.y,
             d.inicios - ini, d.fins - fim);
    // o widget guarda a origem do arraste no primeiro quadro com movimento, já deslocado: o
    // primeiro movimento (1,5 quadro aqui) se perde
    caso("arrastar_chave", k.x > 40.5f && k.y > 0.05f, b);
    recurso("chave_acompanha_o_cursor", std::fabs(k.x - 43.4f) < 0.05f);
    recurso("prende_ao_quadro", std::fabs(k.x - std::round(k.x)) < 1e-4f);
    recurso("ganchos_de_desfazer", d.inicios - ini == 1 && d.fins - fim == 1);
    // passar da vizinha (quadro 50): o widget não impede; a ordem fica por conta do delegate
    p0 = at(d, k);
    mouse(d, p0, true, 2);
    mouse(d, ImVec2(p0.x + 12 * pq, p0.y), true);
    mouse(d, ImVec2(p0.x + 12 * pq, p0.y), false, 2);
    float qx = sel.size() ? cs.pts[0][sel[0].pointIndex].x : -1;
    snprintf(b, sizeof b, "{\"quadro\": %.4f, \"indice\": %d}", qx, sel.size() ? sel[0].pointIndex : -1);
    recurso("impede_passar_da_vizinha", qx < 50);
    caso("passar_da_vizinha_registrado", qx > 50 || qx < 50, b);
    // Delete
    size_t antes = cs.pts[0].size();
    key(ImGuiKey_Delete, true);
    frame(d);
    key(ImGuiKey_Delete, false);
    frame(d);
    recurso("delete_apaga", cs.pts[0].size() != antes);
    // roda no centro: só o eixo do valor muda
    ImVec2 mn0 = d.mn, mx0 = d.mx;
    ImGuiIO& io = ImGui::GetIO();
    io.AddMousePosEvent(8 + W / 2, 8 + H / 2);
    io.AddMouseWheelEvent(0, 3);
    frame(d);
    frame(d);
    recurso("zoom_no_valor", d.mn.y != mn0.y || d.mx.y != mx0.y);
    recurso("zoom_no_tempo", d.mn.x != mn0.x || d.mx.x != mx0.x);
    // Ctrl+roda tampouco mexe no tempo
    key(ImGuiKey_ModCtrl, true);
    io.AddMouseWheelEvent(0, 3);
    frame(d);
    key(ImGuiKey_ModCtrl, false);
    frame(d);
    recurso("ctrl_roda_no_tempo", d.mn.x != mn0.x || d.mx.x != mx0.x);
    recurso("alcas_de_tangente", false); // não há na API (Delegate só tem pontos)
    // seleção estática: um segundo editor na mesma janela vê a seleção do primeiro
    outras.grade(4, 13, 10);
    outro.c = &outras;
    doisEditores = true;
    d.mn = mn0;
    d.mx = mx0;
    clicar(d, at(d, cs.pts[1][2]));
    frame(d);
    snprintf(b, sizeof b, "{\"primeiro\": %d, \"segundo\": %d}", sel.size(), sel2.size());
    recurso("selecao_compartilhada_entre_editores", sel.size() == 1 && sel2.size() == 1);
    caso("dois_editores", true, b);
    doisEditores = false;
    frame(d);
    // Bezier: o tipo existe mas não desenha a curva (só os pontos)
    Curvas uma;
    uma.grade(1, 13, 10);
    Del db;
    db.c = &uma;
    db.tipos = {ImCurveEdit::CurveLinear};
    io.AddMousePosEvent(-100, -100);
    int vLinear = frame(db);
    db.tipos = {ImCurveEdit::CurveBezier};
    int vBezier = frame(db);
    db.tipos = {ImCurveEdit::CurveNone};
    int vNada = frame(db);
    db.tipos = {ImCurveEdit::CurveSmooth};
    int vSuave = frame(db);
    snprintf(b, sizeof b, "{\"linear\": %d, \"bezier\": %d, \"none\": %d, \"smooth\": %d}", vLinear, vBezier, vNada, vSuave);
    recurso("bezier_desenha_curva", vBezier > vLinear);
    caso("vertices_por_tipo", true, b);
    out += "\"widget\": \"ImCurveEdit\", \"recursos\": {" + recursos + "}";
}

static void desenho(std::string& out) {
    out += ", \"desenho\": [";
    struct Cen { int curvas, chaves, passo; ImCurveEdit::CurveType tipo; const char* nome; };
    Cen cens[] = {{8, 60, 10, ImCurveEdit::CurveSmooth, "8x60_smooth"}, {8, 600, 10, ImCurveEdit::CurveSmooth, "8x600_smooth"},
                  {32, 3600, 10, ImCurveEdit::CurveSmooth, "32x3600_smooth"}, {32, 3600, 10, ImCurveEdit::CurveLinear, "32x3600_linear"},
                  {32, 36000, 1, ImCurveEdit::CurveLinear, "32x36000_linear"}};
    bool primeiro = true;
    for (auto& c : cens) {
        Curvas cs;
        cs.grade(c.curvas, c.chaves, c.passo, false);
        Del d;
        d.c = &cs;
        d.tipos.assign(c.curvas, c.tipo);
        d.mn = ImVec2(0, -1.2f);
        d.mx = ImVec2(float(c.chaves * c.passo), 1.2f);
        ImGui::GetIO().AddMousePosEvent(-100, -100);
        int v = frame(d);
        auto t0 = std::chrono::steady_clock::now();
        const int rep = 3;
        for (int i = 0; i < rep; i++) frame(d);
        double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count() / rep;
        char b[256];
        snprintf(b, sizeof b, "%s{\"cenario\": \"%s\", \"vertices\": %d, \"indices\": %d, \"ms_por_quadro\": %.3f}",
                 primeiro ? "" : ", ", c.nome, v, ImGui::GetDrawData()->TotalIdxCount, ms);
        out += b;
        primeiro = false;
    }
    out += "]";
}

#elif defined(IVT_IMPLOT)
// ------------------------------------------------------------------------------------------
static Curvas cs;
static std::vector<std::vector<double>> xs, ys;          // chaves em double (DragPoint)
static std::vector<std::vector<ImVec2>> tela;            // posição de cada chave no último quadro
static bool arrastaveis = true;
static ImPlotRect limites;
static int modificados = 0;

static void carregar(int curvas, int chaves, int passo, bool padrao) {
    cs.grade(curvas, chaves, passo, padrao);
    xs.assign(curvas, {});
    ys.assign(curvas, {});
    for (int c = 0; c < curvas; c++)
        for (auto& p : cs.pts[c]) {
            xs[c].push_back(p.x);
            ys[c].push_back(p.y);
        }
    tela.assign(curvas, std::vector<ImVec2>(chaves));
}

static double x0Lim = -2, x1Lim = 122, y0Lim = -0.7, y1Lim = 0.95;
static bool reajustar = true;

static int frame() {
    ImGuiIO& io = ImGui::GetIO();
    io.DisplaySize = ImVec2(1400, 900);
    io.DeltaTime = 1.0f / 60.0f;
    ImGui::NewFrame();
    ImGui::SetNextWindowPos(ImVec2(0, 0));
    ImGui::SetNextWindowSize(ImVec2(W + 16, H + 16));
    ImGui::Begin("curvas", nullptr, ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoResize);
    if (ImPlot::BeginPlot("##curvas", ImVec2(W, H), ImPlotFlags_NoLegend | ImPlotFlags_NoTitle)) {
        ImPlot::SetupAxes(nullptr, nullptr, ImPlotAxisFlags_NoInitialFit, ImPlotAxisFlags_NoInitialFit);
        ImPlot::SetupAxesLimits(x0Lim, x1Lim, y0Lim, y1Lim, reajustar ? ImPlotCond_Always : ImPlotCond_Once);
        reajustar = false;
        for (size_t c = 0; c < xs.size(); c++) {
            char id[16];
            snprintf(id, sizeof id, "c%zu", c);
            ImPlot::PlotLine(id, xs[c].data(), ys[c].data(), int(xs[c].size()));
            if (arrastaveis)
                for (size_t i = 0; i < xs[c].size(); i++) {
                    if (ImPlot::DragPoint(int(c * 100000 + i), &xs[c][i], &ys[c][i], ImVec4(1, 0.6f, 0.2f, 1), 4)) modificados++;
                    tela[c][i] = ImPlot::PlotToPixels(xs[c][i], ys[c][i]);
                }
        }
        limites = ImPlot::GetPlotLimits();
        ImPlot::EndPlot();
    }
    ImGui::End();
    ImGui::Render();
    return ImGui::GetDrawData()->TotalVtxCount;
}

static void mouse(ImVec2 p, int botao, bool down, int frames = 1) {
    ImGuiIO& io = ImGui::GetIO();
    io.AddMousePosEvent(p.x, p.y);
    io.AddMouseButtonEvent(botao, down);
    for (int i = 0; i < frames; i++) frame();
}

static void roteiros(std::string& out) {
    carregar(4, 13, 10, true);
    frame();
    frame();
    char b[200];
    // arrastar a chave (0, 4) 3,4 quadros e 30 px para cima
    ImVec2 p0 = tela[0][4];
    float pq = tela[0][5].x - tela[0][4].x;
    pq /= 10;
    mouse(p0, 0, false);
    mouse(p0, 0, true, 2);
    mouse(ImVec2(p0.x + 1.5f * pq, p0.y - 10), 0, true);
    mouse(ImVec2(p0.x + 3.4f * pq, p0.y - 30), 0, true);
    mouse(ImVec2(p0.x + 3.4f * pq, p0.y - 30), 0, false, 2);
    snprintf(b, sizeof b, "{\"quadro\": %.4f, \"valor\": %.4f, \"retornos_modificado\": %d}", xs[0][4], ys[0][4], modificados);
    caso("arrastar_chave", std::fabs(xs[0][4] - 43.4) < 0.1 && ys[0][4] > 0.05, b);
    recurso("prende_ao_quadro", std::fabs(xs[0][4] - std::round(xs[0][4])) < 1e-6);
    // passar da vizinha (quadro 50)
    p0 = tela[0][4];
    mouse(p0, 0, true, 2);
    mouse(ImVec2(p0.x + 12 * pq, p0.y), 0, true);
    mouse(ImVec2(p0.x + 12 * pq, p0.y), 0, false, 2);
    snprintf(b, sizeof b, "{\"quadro\": %.4f}", xs[0][4]);
    recurso("impede_passar_da_vizinha", xs[0][4] < 50);
    caso("passar_da_vizinha_registrado", true, b);
    // seleção: DragPoint não tem; Shift+clique em duas chaves e arrastar uma move só ela
    double y25 = ys[2][5];
    ImGuiIO& io = ImGui::GetIO();
    io.AddKeyEvent(ImGuiKey_ModShift, true);
    mouse(tela[2][5], 0, true, 2);
    mouse(tela[2][5], 0, false, 2);
    io.AddKeyEvent(ImGuiKey_ModShift, false);
    p0 = tela[1][7];
    mouse(p0, 0, true, 2);
    mouse(ImVec2(p0.x, p0.y - 20), 0, true);
    mouse(ImVec2(p0.x, p0.y - 20), 0, false, 2);
    recurso("selecao_de_varias_chaves", ys[2][5] != y25);
    // roda: zoom nos dois eixos, ancorado no cursor
    ImPlotRect l0 = limites;
    ImVec2 centro(8 + W / 2, 8 + H / 2);
    io.AddMousePosEvent(centro.x, centro.y);
    frame();
    io.AddMouseWheelEvent(0, 3);
    frame();
    frame();
    snprintf(b, sizeof b, "{\"x\": [%.3f, %.3f], \"y\": [%.3f, %.3f]}", limites.X.Min, limites.X.Max, limites.Y.Min, limites.Y.Max);
    recurso("zoom_no_tempo", limites.X.Size() < l0.X.Size());
    recurso("zoom_no_valor", limites.Y.Size() < l0.Y.Size());
    caso("roda", true, b);
    // arraste com o botão esquerdo no vazio: rola a vista (não seleciona)
    ImPlotRect l1 = limites;
    ImVec2 vazio(8 + W * 0.9f, 8 + H * 0.1f);
    mouse(vazio, 0, false);
    mouse(vazio, 0, true, 2);
    mouse(ImVec2(vazio.x - 80, vazio.y), 0, true, 2);
    mouse(ImVec2(vazio.x - 80, vazio.y), 0, false, 2);
    recurso("arraste_no_vazio_rola", limites.X.Min != l1.X.Min);
    // botão direito arrastado: caixa de zoom (não de seleção)
    ImPlotRect l2 = limites;
    mouse(vazio, 1, false);
    mouse(vazio, 1, true, 2);
    mouse(ImVec2(vazio.x - 200, vazio.y + 150), 1, true, 2);
    mouse(ImVec2(vazio.x - 200, vazio.y + 150), 1, false, 3);
    recurso("caixa_com_botao_direito_faz_zoom", limites.X.Size() < l2.X.Size());
    recurso("caixa_seleciona_chaves", false); // não há seleção de chaves na API
    // Delete
    size_t antes = xs[0].size();
    io.AddKeyEvent(ImGuiKey_Delete, true);
    frame();
    io.AddKeyEvent(ImGuiKey_Delete, false);
    frame();
    recurso("delete_apaga", xs[0].size() != antes);
    recurso("ganchos_de_desfazer", false); // DragPoint só devolve se mudou no quadro
    recurso("alcas_de_tangente", false);   // possíveis como mais DragPoint, feitos pela aplicação
    out += "\"widget\": \"ImPlot " IMPLOT_VERSION "\", \"recursos\": {" + recursos + "}";
}

static void desenho(std::string& out) {
    out += ", \"desenho\": [";
    struct Cen { int curvas, chaves, passo; bool arrasta; const char* nome; };
    Cen cens[] = {{8, 60, 10, true, "8x60_dragpoint"}, {8, 600, 10, true, "8x600_dragpoint"},
                  {32, 3600, 10, false, "32x3600_linha"}, {32, 3600, 10, true, "32x3600_dragpoint"},
                  {32, 36000, 1, false, "32x36000_linha"}};
    bool primeiro = true;
    for (auto& c : cens) {
        carregar(c.curvas, c.chaves, c.passo, false);
        arrastaveis = c.arrasta;
        x0Lim = 0;
        x1Lim = c.chaves * c.passo;
        y0Lim = -1.2;
        y1Lim = 1.2;
        reajustar = true;
        ImGui::GetIO().AddMousePosEvent(-100, -100);
        frame();
        int v = frame();
        auto t0 = std::chrono::steady_clock::now();
        const int rep = 3;
        for (int i = 0; i < rep; i++) frame();
        double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count() / rep;
        char b[256];
        snprintf(b, sizeof b, "%s{\"cenario\": \"%s\", \"vertices\": %d, \"indices\": %d, \"ms_por_quadro\": %.3f}",
                 primeiro ? "" : ", ", c.nome, v, ImGui::GetDrawData()->TotalIdxCount, ms);
        out += b;
        primeiro = false;
    }
    out += "]";
}
#endif

int main() {
    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
#if defined(IVT_IMPLOT)
    ImPlot::CreateContext();
#endif
    ImGuiIO& io = ImGui::GetIO();
    unsigned char* px;
    int w, h;
    io.Fonts->GetTexDataAsRGBA32(&px, &w, &h);
    io.BackendFlags |= ImGuiBackendFlags_RendererHasVtxOffset;
    io.IniFilename = nullptr;
    std::string out = "{\"imgui\": \"" IMGUI_VERSION "\", ";
    roteiros(out);
    desenho(out);
    char b[64];
    snprintf(b, sizeof b, ", \"aprovados\": %d, \"total\": %d, ", aprovados, total);
    out += b;
    out += "\"casos\": [" + casos + "]}";
    printf("%s\n", out.c_str());
#if defined(IVT_IMPLOT)
    ImPlot::DestroyContext();
#endif
    ImGui::DestroyContext();
    return 0;
}
