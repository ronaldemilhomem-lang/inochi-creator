// P07: o ImSequencer do ImGuizmo (MIT) no Dear ImGui 1.88 do editor, sem janela.
//
// Compila o ImSequencer.cpp de um commit fixado contra os fontes do imgui fixados no BASE.lock
// (o fork do Inochi2D) e roda roteiros com entrada simulada (io.AddMouse*Event), como o editor
// receberia do SDL. Mede o que o widget faz com clique, Shift/Ctrl+clique, arraste, roda e o
// custo de desenho em animações grandes. Escreve um JSON na saída padrão.
//
// SPDX-License-Identifier: BSD-2-Clause
#include "imgui.h"
#include "imgui_internal.h"
#include "ImSequencer.h"
#include <cstdio>
#include <string>
#include <vector>

struct Item { int start, end; };

struct Seq : ImSequencer::SequenceInterface {
    int frameMax = 600;
    std::vector<Item> items;
    int GetFrameMin() const override { return 0; }
    int GetFrameMax() const override { return frameMax; }
    int GetItemCount() const override { return (int)items.size(); }
    const char* GetItemLabel(int) const override { return "trilha"; }
    void Get(int index, int** start, int** end, int* type, unsigned int* color) override {
        if (start) *start = &items[index].start;
        if (end) *end = &items[index].end;
        if (type) *type = 0;
        if (color) *color = 0xFFAA8080;
    }
};

static int currentFrame = 0, selected = -1, firstFrame = 0;
static bool expanded = true;
static const float WIN_W = 1190, LEGEND = 200, ITEM_H = 20;

// Um quadro do aplicativo; devolve os vértices desenhados.
static int frame(Seq& s) {
    ImGuiIO& io = ImGui::GetIO();
    io.DisplaySize = ImVec2(1400, 900);
    io.DeltaTime = 1.0f / 60.0f;
    ImGui::NewFrame();
    ImGui::SetNextWindowPos(ImVec2(0, 0));
    ImGui::SetNextWindowSize(ImVec2(WIN_W, 80 + ITEM_H * (float)s.items.size()));
    ImGui::Begin("seq", nullptr, ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoResize);
    ImSequencer::Sequencer(&s, &currentFrame, &expanded, &selected, &firstFrame,
                           ImSequencer::SEQUENCER_EDIT_STARTEND | ImSequencer::SEQUENCER_CHANGE_FRAME);
    ImGui::End();
    ImGui::Render();
    return ImGui::GetDrawData()->TotalVtxCount;
}

// Posição na tela do quadro f da trilha i (ver o cálculo de slotP1 no ImSequencer.cpp):
// janela em (0, 0) com WindowPadding (8, 8); barra de cima de ITEM_H + ItemSpacing.y (4);
// o filho (BeginChildFrame) usa FramePadding (4, 3) como margem.
static ImVec2 at(int item, float f) {
    const ImGuiStyle& st = ImGui::GetStyle();
    float cx = st.WindowPadding.x + st.FramePadding.x, cy = st.WindowPadding.y + ITEM_H + st.ItemSpacing.y + st.FramePadding.y;
    return ImVec2(cx + LEGEND + (f - firstFrame) * 10.0f, cy + ITEM_H * item + ITEM_H / 2);
}

static void mouse(Seq& s, ImVec2 p, bool down, int frames = 1) {
    ImGuiIO& io = ImGui::GetIO();
    io.AddMousePosEvent(p.x, p.y);
    io.AddMouseButtonEvent(0, down);
    for (int i = 0; i < frames; i++) frame(s);
}

static void key(ImGuiKey k, bool down) { ImGui::GetIO().AddKeyEvent(k, down); }

int main() {
    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO& io = ImGui::GetIO();
    unsigned char* px; int w, h;
    io.Fonts->GetTexDataAsRGBA32(&px, &w, &h);
    io.BackendFlags |= ImGuiBackendFlags_RendererHasVtxOffset;

    std::string out = "{\"imgui\": \"" IMGUI_VERSION "\", ";

    // --- interação: 8 trilhas, cada uma um intervalo de 20 a 60
    Seq s;
    for (int i = 0; i < 8; i++) s.items.push_back({20, 60});
    for (int i = 0; i < 3; i++) frame(s);
    mouse(s, at(2, 40), false, 2);
    mouse(s, at(2, 40), true, 2);
    mouse(s, at(2, 40), false, 2);
    int afterClick = selected;
    key(ImGuiKey_ModShift, true);
    mouse(s, at(4, 40), true, 2);
    mouse(s, at(4, 40), false, 2);
    key(ImGuiKey_ModShift, false);
    int afterShift = selected;
    key(ImGuiKey_ModCtrl, true);
    mouse(s, at(6, 40), true, 2);
    mouse(s, at(6, 40), false, 2);
    key(ImGuiKey_ModCtrl, false);
    int afterCtrl = selected;
    // arrastar a trilha 4 por 45 px (4,5 quadros a 10 px por quadro)
    mouse(s, at(4, 40), true, 2);
    ImVec2 p = at(4, 40);
    for (int k = 1; k <= 9; k++) mouse(s, ImVec2(p.x + 5.0f * k, p.y), true, 1);
    mouse(s, ImVec2(p.x + 45, p.y), false, 2);
    Item moved = s.items[4], other = s.items[2];
    // Ctrl + roda sobre as trilhas; depois o mesmo arraste de 45 px mede a escala
    key(ImGuiKey_ModCtrl, true);
    io.AddMousePosEvent(at(1, 40).x, at(1, 40).y);
    for (int k = 0; k < 5; k++) { io.AddMouseWheelEvent(0, 1); frame(s); }
    key(ImGuiKey_ModCtrl, false);
    for (int k = 0; k < 30; k++) frame(s);  // deixa a suavização do zoom assentar
    p = at(1, 40);
    int before1 = s.items[1].start;
    mouse(s, p, true, 2);
    for (int k = 1; k <= 9; k++) mouse(s, ImVec2(p.x + 5.0f * k, p.y), true, 1);
    mouse(s, ImVec2(p.x + 45, p.y), false, 2);
    int afterWheel = s.items[1].start - before1;

    char buf[1024];
    snprintf(buf, sizeof buf,
             "\"interacao\": {\"clique\": %d, \"shift_clique\": %d, \"ctrl_clique\": %d, "
             "\"arraste_45px\": {\"inicio\": %d, \"fim\": %d}, \"outra_trilha\": {\"inicio\": %d, \"fim\": %d}, "
             "\"arraste_45px_depois_da_roda\": %d}, ",
             afterClick, afterShift, afterCtrl, moved.start, moved.end, other.start, other.end, afterWheel);
    out += buf;

    // --- custo de desenho
    out += "\"desenho\": [";
    const int tracks[] = {1, 8, 32};
    const int lengths[] = {600, 3600, 36000, 72000};
    bool first = true;
    for (int t : tracks)
        for (int len : lengths) {
            Seq d;
            d.frameMax = len;
            for (int i = 0; i < t; i++) d.items.push_back({0, len});
            selected = -1;
            firstFrame = 0;
            io.AddMousePosEvent(-1, -1);
            int v = 0;
            for (int k = 0; k < 4; k++) v = frame(d);
            snprintf(buf, sizeof buf, "%s{\"trilhas\": %d, \"quadros\": %d, \"vertices\": %d}", first ? "" : ", ", t, len, v);
            out += buf;
            first = false;
        }
    out += "]}";
    printf("%s\n", out.c_str());
    ImGui::DestroyContext();
    return 0;
}
