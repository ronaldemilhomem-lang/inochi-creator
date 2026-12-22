/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    P15: remetente Spout2 de teste. Cria um contexto OpenGL numa janela oculta (como o editor,
    que desenha com OpenGL), desenha o padrão de p15_padrao.h numa textura RGBA e manda pelo
    SpoutGL do SDK oficial (leadedge/Spout2), o mesmo caminho que o editor usaria com a textura
    do viewport. Com o Mesa llvmpipe (sem interop GL/DX) o SDK cai sozinho no modo CPU.

    Uso:
      p15_enviar --nome N [--largura W --altura H] [--fps F] [--segundos S] [--semente K]
                 [--cpu] [--tamanhos WxH@s,WxH@s...] [--saida relatorio.json]
      p15_enviar --info [--saida relatorio.json]
*/
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <mmsystem.h>
#include <stdio.h>
#include <stdlib.h>
#include <string>
#include <vector>
#include <algorithm>
#include "SpoutSender.h"
#include "p15_padrao.h"

#ifndef GL_BGRA
#define GL_BGRA 0x80E1
#endif

struct Tamanho { unsigned w, h; double t; };

static double agora_s(LARGE_INTEGER f)
{
    LARGE_INTEGER c; QueryPerformanceCounter(&c);
    return (double)c.QuadPart / (double)f.QuadPart;
}

static double pct(std::vector<double> v, double p)
{
    if (v.empty()) return -1;
    std::sort(v.begin(), v.end());
    size_t i = (size_t)(p * (v.size() - 1) + 0.5);
    return v[std::min(i, v.size() - 1)];
}

static std::string esc(const char* s)
{
    std::string o;
    for (; s && *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') { o += '\\'; o += (char)c; }
        else if (c < 0x20) { char b[8]; snprintf(b, sizeof b, "\\u%04x", c); o += b; }
        else o += (char)c;
    }
    return o;
}

static HWND criar_contexto(HGLRC* rc)
{
    WNDCLASSA wc = {};
    wc.style = CS_OWNDC;
    wc.lpfnWndProc = DefWindowProcA;
    wc.hInstance = GetModuleHandleA(nullptr);
    wc.lpszClassName = "p15_enviar";
    RegisterClassA(&wc);
    // janela nunca mostrada: o remetente precisa seguir mandando sem foco e minimizado
    HWND h = CreateWindowA("p15_enviar", "p15_enviar", WS_OVERLAPPEDWINDOW, 0, 0, 64, 64,
                           nullptr, nullptr, wc.hInstance, nullptr);
    if (!h) return nullptr;
    HDC dc = GetDC(h);
    PIXELFORMATDESCRIPTOR pfd = {};
    pfd.nSize = sizeof pfd;
    pfd.nVersion = 1;
    pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
    pfd.iPixelType = PFD_TYPE_RGBA;
    pfd.cColorBits = 32;
    pfd.cAlphaBits = 8;
    pfd.cDepthBits = 24;
    int pf = ChoosePixelFormat(dc, &pfd);
    if (!pf || !SetPixelFormat(dc, pf, &pfd)) return nullptr;
    *rc = wglCreateContext(dc);
    if (!*rc || !wglMakeCurrent(dc, *rc)) return nullptr;
    return h;
}

int main(int argc, char** argv)
{
    std::string nome = "InochiVTuber P15", saida;
    unsigned w = 1280, h = 720, semente = 0;
    double fps = 60, segundos = 10;
    bool cpu = false, info = false;
    std::vector<Tamanho> tamanhos;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto prox = [&]() -> const char* { return i + 1 < argc ? argv[++i] : ""; };
        if (a == "--nome") nome = prox();
        else if (a == "--largura") w = (unsigned)atoi(prox());
        else if (a == "--altura") h = (unsigned)atoi(prox());
        else if (a == "--fps") fps = atof(prox());
        else if (a == "--segundos") segundos = atof(prox());
        else if (a == "--semente") semente = (unsigned)atoi(prox());
        else if (a == "--cpu") cpu = true;
        else if (a == "--info") info = true;
        else if (a == "--saida") saida = prox();
        else if (a == "--tamanhos") {
            std::string s = prox();
            size_t p = 0;
            while (p < s.size()) {
                size_t v = s.find(',', p); if (v == std::string::npos) v = s.size();
                Tamanho t = {};
                if (sscanf(s.substr(p, v - p).c_str(), "%ux%u@%lf", &t.w, &t.h, &t.t) == 3) tamanhos.push_back(t);
                p = v + 1;
            }
        } else { fprintf(stderr, "argumento desconhecido: %s\n", a.c_str()); return 2; }
    }
    if (!tamanhos.empty()) { w = tamanhos[0].w; h = tamanhos[0].h; }

    // nada de caixa de mensagem do SDK: travaria o teste sem ninguém para fechar
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    timeBeginPeriod(1); // o padrão de 15,6 ms do Windows pula quadros (achado da P14)
    LARGE_INTEGER freq; QueryPerformanceFrequency(&freq);

    HGLRC rc = nullptr;
    HWND janela = criar_contexto(&rc);
    std::string rel = "{\n  \"ferramenta\": \"p15_enviar\",\n";
    if (!janela) {
        rel += "  \"ok\": false,\n  \"erro\": \"sem contexto OpenGL\"\n}\n";
        fputs(rel.c_str(), stdout);
        if (!saida.empty()) { FILE* f = fopen(saida.c_str(), "wb"); if (f) { fputs(rel.c_str(), f); fclose(f); } }
        return 1;
    }
    const char* glr = (const char*)glGetString(GL_RENDERER);
    const char* glv = (const char*)glGetString(GL_VERSION);
    const char* glf = (const char*)glGetString(GL_VENDOR);

    SpoutSender sender;
    if (cpu) sender.SetCPUmode(true);
    sender.SetSenderName(nome.c_str());

    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, (GLsizei)w, (GLsizei)h, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
    std::vector<uint8_t> px((size_t)w * h * 4);

    std::vector<double> t_gerar, t_subir, t_enviar, atraso;
    unsigned enviados = 0, falhas = 0, trocas = 0, atrasados = 0;
    size_t idx_tam = 0;
    double inicio = agora_s(freq), periodo = 1.0 / fps, prox_q = inicio;
    std::string trocas_json;
    if (info) {
        // um quadro só, para o SDK testar o interop GL/DX de verdade (antes disso ele supõe que há)
        p15_quadro(px.data(), w, h, 0, semente, 0);
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, (GLsizei)w, (GLsizei)h, GL_RGBA, GL_UNSIGNED_BYTE, px.data());
        if (sender.SendTexture(tex, GL_TEXTURE_2D, w, h, false, 0)) enviados++; else falhas++;
    } else {
        for (uint32_t q = 0;; q++) {
            double t = agora_s(freq);
            if (t - inicio >= segundos) break;
            while (idx_tam + 1 < tamanhos.size() && t - inicio >= tamanhos[idx_tam + 1].t) {
                idx_tam++;
                w = tamanhos[idx_tam].w; h = tamanhos[idx_tam].h;
                glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, (GLsizei)w, (GLsizei)h, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
                px.assign((size_t)w * h * 4, 0);
                trocas++;
                char b[128]; snprintf(b, sizeof b, "%s{\"quadro\": %u, \"largura\": %u, \"altura\": %u}", trocas_json.empty() ? "" : ", ", q, w, h);
                trocas_json += b;
            }
            LARGE_INTEGER c0; QueryPerformanceCounter(&c0);
            p15_quadro(px.data(), w, h, q, semente, (uint64_t)c0.QuadPart);
            double t1 = agora_s(freq);
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, (GLsizei)w, (GLsizei)h, GL_RGBA, GL_UNSIGNED_BYTE, px.data());
            glFinish();
            double t2 = agora_s(freq);
            // sem inverter: a linha 0 da textura vira a linha 0 da textura DX11 compartilhada
            bool ok = sender.SendTexture(tex, GL_TEXTURE_2D, w, h, false, 0);
            double t3 = agora_s(freq);
            t_gerar.push_back((t1 - (double)c0.QuadPart / freq.QuadPart) * 1000);
            t_subir.push_back((t2 - t1) * 1000);
            t_enviar.push_back((t3 - t2) * 1000);
            if (ok) enviados++; else falhas++;
            prox_q += periodo;
            double resta = prox_q - agora_s(freq);
            if (resta > 0) Sleep((DWORD)(resta * 1000));
            else { atrasados++; if (resta < -periodo) prox_q = agora_s(freq); }
        }
    }
    double dur = agora_s(freq) - inicio;

    char adaptador[256] = "";
    sender.GetAdapterName(sender.GetAdapter(), adaptador, 256);
    char buf[4096];
    snprintf(buf, sizeof buf,
        "  \"ok\": %s,\n  \"nome\": \"%s\",\n  \"gl_renderer\": \"%s\",\n  \"gl_versao\": \"%s\",\n  \"gl_fabricante\": \"%s\",\n"
        "  \"adaptador_dx11\": \"%s\",\n  \"interop_gldx_disponivel\": %s,\n  \"modo_cpu\": %s,\n  \"cpu_forcado\": %s,\n"
        "  \"formato_dxgi\": %lu,\n  \"versao_sdk\": \"%s\",\n"
        "  \"fps_alvo\": %.3f,\n  \"segundos\": %.3f,\n  \"enviados\": %u,\n  \"falhas_envio\": %u,\n  \"quadros_atrasados\": %u,\n"
        "  \"fps_medido\": %.3f,\n  \"largura_final\": %u,\n  \"altura_final\": %u,\n  \"trocas_de_tamanho\": [%s],\n"
        "  \"ms_gerar\": {\"p50\": %.3f, \"p95\": %.3f, \"max\": %.3f},\n"
        "  \"ms_subir_textura\": {\"p50\": %.3f, \"p95\": %.3f, \"max\": %.3f},\n"
        "  \"ms_send_texture\": {\"p50\": %.3f, \"p95\": %.3f, \"max\": %.3f}\n",
        (info || (enviados > 0 && falhas == 0)) ? "true" : "false",
        esc(nome.c_str()).c_str(), esc(glr).c_str(), esc(glv).c_str(), esc(glf).c_str(), esc(adaptador).c_str(),
        sender.IsGLDXready() ? "true" : "false", sender.GetCPUshare() ? "true" : "false", cpu ? "true" : "false",
        (unsigned long)sender.spout.GetSenderFormat(), esc(spoututils::GetSDKversion().c_str()).c_str(),
        fps, dur, enviados, falhas, atrasados, enviados / (dur > 0 ? dur : 1), w, h, trocas_json.c_str(),
        pct(t_gerar, .5), pct(t_gerar, .95), pct(t_gerar, 1), pct(t_subir, .5), pct(t_subir, .95), pct(t_subir, 1),
        pct(t_enviar, .5), pct(t_enviar, .95), pct(t_enviar, 1));
    rel += buf;
    rel += "}\n";

    sender.ReleaseSender();
    glDeleteTextures(1, &tex);
    wglMakeCurrent(nullptr, nullptr);
    wglDeleteContext(rc);
    DestroyWindow(janela);
    timeEndPeriod(1);
    fputs(rel.c_str(), stdout);
    if (!saida.empty()) { FILE* f = fopen(saida.c_str(), "wb"); if (f) { fputs(rel.c_str(), f); fclose(f); } }
    return (info || (enviados > 0 && falhas == 0)) ? 0 : 1;
}
