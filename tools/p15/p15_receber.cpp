/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    P15: receptor Spout2 de teste, só com DirectX 11 (SpoutDX do SDK oficial), como o plug-in
    Spout2 do OBS recebe. Copia cada quadro novo da textura compartilhada para uma textura de
    leitura, refaz o quadro esperado pelo número do cabeçalho (p15_padrao.h) e compara byte a
    byte, inclusive o alfa. Mede latência, perdas, repetições, quedas e reconexões.

    Uso:
      p15_receber --nome N [--segundos S] [--semente K] [--saida relatorio.json]
      p15_receber --nome N --livre [--gravar arquivo.rgba --gravar-tamanho LxA [--parar-ao-gravar]] ...
    --livre: imagem qualquer (o editor), sem padrão nem cabeçalho; só conta quadros e buracos.
    --gravar: grava em RGBA (de cima para baixo) o quadro de número --gravar-apos (30 por padrão)
    recebido com o tamanho dado, e o primeiro desse tamanho em arquivo.primeiro: logo depois de
    uma troca de tamanho o primeiro quadro ainda pode ser o antigo esticado ou um meio pintado.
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
#include <set>
#include <cmath>
#include "SpoutDX.h"
#include "p15_padrao.h"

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

int main(int argc, char** argv)
{
    std::string nome = "InochiVTuber P15", saida;
    unsigned semente = 0;
    double segundos = 10, limite_fps = 0;
    bool livre = false, gravado = false, parar = false;
    double t_gravado = -1, t_ultimo_visto = -1; // t_ultimo_novo zera na queda; este não
    std::string gravar;
    unsigned gw = 0, gh = 0, gravar_apos = 30, no_tamanho = 0;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto prox = [&]() -> const char* { return i + 1 < argc ? argv[++i] : ""; };
        if (a == "--nome") nome = prox();
        else if (a == "--segundos") segundos = atof(prox());
        else if (a == "--semente") semente = (unsigned)atoi(prox());
        else if (a == "--saida") saida = prox();
        else if (a == "--livre") livre = true;
        else if (a == "--limite-fps") limite_fps = atof(prox());
        else if (a == "--parar-ao-gravar") parar = true;
        else if (a == "--gravar") gravar = prox();
        else if (a == "--gravar-tamanho") sscanf(prox(), "%ux%u", &gw, &gh);
        else if (a == "--gravar-apos") gravar_apos = (unsigned)std::max(1, atoi(prox()));
        else { fprintf(stderr, "argumento desconhecido: %s\n", a.c_str()); return 2; }
    }
    if (!std::isfinite(limite_fps) || limite_fps < 0 || limite_fps > 240 ||
        (limite_fps > 0 && (!livre || !gravar.empty()))) {
        fprintf(stderr, "limite-fps requer modo livre sem gravacao e valor ate 240\n"); return 2;
    }
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    timeBeginPeriod(1);
    LARGE_INTEGER freq, c0; QueryPerformanceFrequency(&freq); QueryPerformanceCounter(&c0);
    auto agora = [&]() { LARGE_INTEGER c; QueryPerformanceCounter(&c); return (double)(c.QuadPart - c0.QuadPart) / freq.QuadPart; };

    spoutDX rx;
    std::string rel = "{\n  \"ferramenta\": \"p15_receber\",\n";
    if (!rx.OpenDirectX11()) {
        rel += "  \"ok\": false,\n  \"erro\": \"sem dispositivo DirectX 11\"\n}\n";
        fputs(rel.c_str(), stdout);
        if (!saida.empty()) { FILE* f = fopen(saida.c_str(), "wb"); if (f) { fputs(rel.c_str(), f); fclose(f); } }
        return 1;
    }
    rx.SetReceiverName(nome.c_str());
    ID3D11Device* dev = rx.GetDX11Device();
    ID3D11DeviceContext* ctx = rx.GetDX11Context();

    ID3D11Texture2D* tex = nullptr;
    ID3D11Texture2D* stg = nullptr;
    unsigned w = 0, h = 0;
    DWORD fmt = 0;
    std::vector<uint8_t> esperado, lido;

    unsigned conexoes = 0, desconexoes = 0, novos = 0, cab_invalido = 0, perdidos = 0, repetidos = 0,
             fora_de_ordem = 0, quadros_rasgados = 0, quadros_corrompidos = 0, quadros_alfa_diferente = 0, atualizacoes = 0,
             quadros_vazios = 0;
    std::vector<std::string> exemplos, buracos;
    unsigned long long bytes_diferentes = 0;
    int max_dif = 0;
    bool conectado = false, tem_ultimo = false, rgba_trocado_visto = false;
    uint32_t ultimo = 0;
    double primeiro = -1, t_ultimo_novo = -1, maior_intervalo = 0;
    std::vector<double> latencias, t_leitura;
    std::set<std::string> tamanhos;
    std::string formatos;

    double proxima_consulta = 0;
    while (agora() < segundos && !(parar && gravado && agora() > t_gravado + 1.0)) {
        // P19: receiver at a realistic polling cadence; P15 default remains unchanged.
        if (limite_fps > 0) {
            while (agora() < proxima_consulta) Sleep(1);
            proxima_consulta = agora() + 1.0 / limite_fps;
        }
        bool ok = rx.ReceiveTexture(&tex);
        if (ok && rx.IsUpdated()) {
            atualizacoes++;
            if (tex) { tex->Release(); tex = nullptr; }
            if (stg) { stg->Release(); stg = nullptr; }
            w = rx.GetSenderWidth(); h = rx.GetSenderHeight(); fmt = (DWORD)rx.GetSenderFormat();
            D3D11_TEXTURE2D_DESC d = {};
            d.Width = w; d.Height = h; d.MipLevels = 1; d.ArraySize = 1;
            d.Format = (DXGI_FORMAT)fmt; d.SampleDesc.Count = 1; d.Usage = D3D11_USAGE_DEFAULT;
            d.BindFlags = D3D11_BIND_SHADER_RESOURCE;
            dev->CreateTexture2D(&d, nullptr, &tex);
            d.Usage = D3D11_USAGE_STAGING; d.BindFlags = 0; d.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
            dev->CreateTexture2D(&d, nullptr, &stg);
            esperado.assign((size_t)w * h * 4, 0);
            lido.assign((size_t)w * h * 4, 0);
            char b[64]; snprintf(b, sizeof b, "%ux%u", w, h); tamanhos.insert(b);
            char f[32]; snprintf(f, sizeof f, "%s%lu", formatos.empty() ? "" : ",", (unsigned long)fmt);
            if (formatos.find(f + (formatos.empty() ? 0 : 1)) == std::string::npos) formatos += f;
            tem_ultimo = false; // remetente novo ou trocado: numeração recomeça
            continue;
        }
        if (ok && !conectado) { conectado = true; conexoes++; }
        if (!ok && conectado) { conectado = false; desconexoes++; tem_ultimo = false; t_ultimo_novo = -1; }
        if (ok && tex && stg && rx.IsFrameNew()) {
            double tr0 = agora();
            // The P19 receiver only checks availability; normal P15 pixel verification is unchanged.
            if (limite_fps == 0) {
            ctx->CopyResource(stg, tex);
            D3D11_MAPPED_SUBRESOURCE m = {};
            if (SUCCEEDED(ctx->Map(stg, 0, D3D11_MAP_READ, 0, &m))) {
                bool bgra = fmt == DXGI_FORMAT_B8G8R8A8_UNORM || fmt == DXGI_FORMAT_B8G8R8X8_UNORM;
                for (unsigned y = 0; y < h; y++) {
                    const uint8_t* src = (const uint8_t*)m.pData + (size_t)y * m.RowPitch;
                    uint8_t* dst = lido.data() + (size_t)y * w * 4;
                    if (bgra) {
                        for (unsigned x = 0; x < w; x++) {
                            dst[x * 4 + 0] = src[x * 4 + 2]; dst[x * 4 + 1] = src[x * 4 + 1];
                            dst[x * 4 + 2] = src[x * 4 + 0]; dst[x * 4 + 3] = src[x * 4 + 3];
                        }
                    } else memcpy(dst, src, (size_t)w * 4);
                }
                ctx->Unmap(stg, 0);
            }
            }
            LARGE_INTEGER agora_qpc; QueryPerformanceCounter(&agora_qpc);
            t_leitura.push_back((agora() - tr0) * 1000);
            double t = agora();
            novos++;
            if (primeiro < 0) primeiro = t;
            if (t_ultimo_novo >= 0) {
                double iv = t - t_ultimo_novo;
                maior_intervalo = std::max(maior_intervalo, iv);
                if (iv > 0.1 && buracos.size() < 50) {
                    char b[96]; snprintf(b, sizeof b, "{\"t\": %.3f, \"ms\": %.1f}", t, iv * 1000); buracos.push_back(b);
                }
            }
            t_ultimo_novo = t;
            t_ultimo_visto = t;
            if (livre) {
                if (!gravar.empty() && !gravado && w == gw && h == gh) {
                    no_tamanho++;
                    auto grava = [&](const std::string& arq) {
                        FILE* f = fopen(arq.c_str(), "wb");
                        if (!f) return false;
                        fwrite(lido.data(), 1, lido.size(), f); fclose(f); return true;
                    };
                    if (no_tamanho == 1) grava(gravar + ".primeiro");
                    if (no_tamanho >= gravar_apos && grava(gravar)) { gravado = true; t_gravado = t; }
                }
                continue;
            }
            bool vazio = true;
            for (size_t i = 0; i < lido.size() && vazio; i += 4093) vazio = lido[i] == 0;
            if (vazio && memcmp(lido.data(), "\0\0\0\0", 4) == 0) { quadros_vazios++; continue; }
            if (w < (unsigned)P15_CABECALHO || memcmp(lido.data(), "IVT5", 4) != 0) {
                // canais trocados também invalidam o cabeçalho: registra para o relatório
                if (w >= 4 && memcmp(lido.data(), "TVI5", 4) == 0) rgba_trocado_visto = true;
                cab_invalido++;
                continue;
            }
            uint32_t q, lo, hi;
            memcpy(&q, lido.data() + 4, 4); memcpy(&lo, lido.data() + 8, 4); memcpy(&hi, lido.data() + 12, 4);
            uint64_t enviado = ((uint64_t)hi << 32) | lo;
            latencias.push_back((double)((long long)agora_qpc.QuadPart - (long long)enviado) * 1000.0 / freq.QuadPart);
            if (tem_ultimo) {
                if (q == ultimo) repetidos++;
                else if (q < ultimo) fora_de_ordem++;
                else perdidos += q - ultimo - 1;
            }
            tem_ultimo = true; ultimo = q;
            // confere 1 linha em 4, em rodízio pelo número do quadro (todas as linhas a cada 4
            // quadros): a conferência inteira em 1080p custava mais que o intervalo entre quadros
            unsigned long long nd = 0; bool alfa = false;
            unsigned l_q = 0, l_ant = 0, l_seg = 0, l_mista = 0, l_outra = 0;
            std::vector<uint8_t> linha((size_t)w * 4);
            for (unsigned y = (q & 3u); y < h; y += 4) {
                const uint8_t* got = lido.data() + (size_t)y * w * 4;
                auto confere = [&](uint32_t qq) -> unsigned long long {
                    for (unsigned x = 0; x < w; x++) p15_pixel(linha.data() + x * 4, x, y, qq, semente);
                    if (y == 0 && w >= (unsigned)P15_CABECALHO) memcpy(linha.data(), got, P15_CABECALHO * 4);
                    unsigned long long n = 0;
                    for (size_t i = 0; i < linha.size(); i++) n += linha[i] != got[i];
                    return n;
                };
                unsigned long long n = confere(q);
                if (!n) { l_q++; continue; }
                for (size_t i = 0; i < linha.size(); i++) {
                    int dd = abs((int)linha[i] - (int)got[i]);
                    if (dd) { nd++; if (dd > max_dif) max_dif = dd; if ((i & 3) == 3) alfa = true; }
                }
                if (q > 0 && !confere(q - 1)) l_ant++;
                else if (!confere(q + 1)) l_seg++;
                else {
                    // linha mista: cada pixel é de q, q-1 ou q+1 (o corte caiu no meio dela)
                    std::vector<uint8_t> a((size_t)w * 4), b((size_t)w * 4), c((size_t)w * 4);
                    for (unsigned x = 0; x < w; x++) {
                        p15_pixel(a.data() + x * 4, x, y, q, semente);
                        p15_pixel(b.data() + x * 4, x, y, q ? q - 1 : q, semente);
                        p15_pixel(c.data() + x * 4, x, y, q + 1, semente);
                    }
                    bool valida = true;
                    for (unsigned x = (y == 0 ? (unsigned)P15_CABECALHO : 0); x < w && valida; x++) {
                        const uint8_t* g = got + x * 4;
                        valida = !memcmp(g, a.data() + x * 4, 4) || !memcmp(g, b.data() + x * 4, 4) || !memcmp(g, c.data() + x * 4, 4);
                    }
                    if (valida) l_mista++; else l_outra++;
                }
            }
            if (nd) {
                bytes_diferentes += nd;
                // rasgado: todo pixel conferido é do quadro ou de um vizinho; corrompido: algum
                // pixel não é de quadro nenhum
                if (l_outra > 0) { quadros_corrompidos++; if (alfa) quadros_alfa_diferente++; }
                else quadros_rasgados++;
                if (exemplos.size() < 12) {
                    char b[240];
                    snprintf(b, sizeof b, "{\"quadro\": %u, \"linhas_do_quadro\": %u, \"linhas_do_anterior\": %u, \"linhas_do_seguinte\": %u, \"linhas_mistas\": %u, \"linhas_de_nenhum\": %u}",
                             q, l_q, l_ant, l_seg, l_mista, l_outra);
                    exemplos.push_back(b);
                }
            }
        } else {
            Sleep(1);
        }
    }
    double dur = agora();
    std::string tams;
    for (auto& s : tamanhos) { tams += tams.empty() ? "\"" : ", \""; tams += s; tams += "\""; }
    char adaptador[256] = "";
    rx.GetAdapterName(rx.GetAdapter(), adaptador, 256);
    unsigned validos = novos - cab_invalido - quadros_vazios;
    bool aprovado = livre ? (novos > 0 && (gravar.empty() || gravado))
                          : validos > 0 && quadros_corrompidos == 0 && cab_invalido == 0 && fora_de_ordem == 0;
    std::string bs;
    for (auto& e : buracos) { bs += bs.empty() ? "" : ", "; bs += e; }
    std::string exs;
    for (auto& e : exemplos) { exs += exs.empty() ? "" : ", "; exs += e; }
    char buf[8192];
    snprintf(buf, sizeof buf,
        "  \"ok\": %s,\n  \"nome\": \"%s\",\n  \"adaptador_dx11\": \"%s\",\n  \"segundos\": %.3f,\n"
        "  \"primeiro_quadro_s\": %.3f,\n  \"conexoes\": %u,\n  \"desconexoes\": %u,\n  \"atualizacoes_de_remetente\": %u,\n"
        "  \"tamanhos\": [%s],\n  \"formatos_dxgi\": [%s],\n"
        "  \"quadros_novos\": %u,\n  \"quadros_validos\": %u,\n  \"cabecalho_invalido\": %u,\n  \"canais_trocados\": %s,\n"
        "  \"perdidos\": %u,\n  \"repetidos\": %u,\n  \"fora_de_ordem\": %u,\n"
        "  \"quadros_vazios\": %u,\n  \"quadros_rasgados\": %u,\n  \"quadros_corrompidos\": %u,\n  \"quadros_com_alfa_diferente\": %u,\n  \"bytes_diferentes\": %llu,\n  \"maior_diferenca\": %d,\n"
        "  \"fps_recebido\": %.3f,\n  \"maior_intervalo_ms\": %.3f,\n"
        "  \"latencia_ms\": {\"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f, \"max\": %.3f},\n"
        "  \"ms_leitura\": {\"p50\": %.3f, \"p95\": %.3f, \"max\": %.3f},\n  \"exemplos_diferentes\": [%s],\n"
        "  \"limite_fps\": %.3f,\n  \"livre\": %s,\n  \"gravado\": %s,\n  \"quadros_no_tamanho_gravado\": %u,\n  \"buracos_acima_de_100ms\": [%s]\n",
        aprovado ? "true" : "false", esc(nome.c_str()).c_str(), esc(adaptador).c_str(), dur,
        primeiro, conexoes, desconexoes, atualizacoes, tams.c_str(), formatos.c_str(),
        novos, validos, cab_invalido, rgba_trocado_visto ? "true" : "false",
        perdidos, repetidos, fora_de_ordem, quadros_vazios, quadros_rasgados, quadros_corrompidos, quadros_alfa_diferente, bytes_diferentes, max_dif,
        primeiro >= 0 && t_ultimo_visto > primeiro ? (validos - 1) / (t_ultimo_visto - primeiro) : 0.0,
        maior_intervalo * 1000,
        pct(latencias, .5), pct(latencias, .95), pct(latencias, .99), pct(latencias, 1),
        pct(t_leitura, .5), pct(t_leitura, .95), pct(t_leitura, 1), exs.c_str(),
        limite_fps, livre ? "true" : "false", gravado ? "true" : "false", no_tamanho, bs.c_str());
    rel += buf;
    rel += "}\n";
    if (tex) tex->Release();
    if (stg) stg->Release();
    rx.ReleaseReceiver();
    rx.CloseDirectX11();
    timeEndPeriod(1);
    fputs(rel.c_str(), stdout);
    if (!saida.empty()) { FILE* f = fopen(saida.c_str(), "wb"); if (f) { fputs(rel.c_str(), f); fclose(f); } }
    return aprovado ? 0 : 1;
}

