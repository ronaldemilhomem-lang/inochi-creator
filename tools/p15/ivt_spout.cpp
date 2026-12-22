/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    P15: ivt_spout.dll — ABI C mínima em volta do SpoutGL (leadedge/Spout2, BSD-2-Clause) para o
    editor em D. O editor carrega a DLL só quando o envio ao OBS é ligado (LoadLibrary), então o
    editor continua abrindo sem ela. Nenhuma exceção C++ atravessa a fronteira (ADR-005).

      int   ivt_spout_versao(void);                                  1
      void* ivt_spout_abrir(const char* nome, int forcar_cpu);       NULL se falhar
      int   ivt_spout_enviar(void* s, unsigned textura, unsigned largura, unsigned altura, int inverter);
      int   ivt_spout_info(void* s, char* destino, int tamanho);     JSON; bytes escritos
      void  ivt_spout_fechar(void* s);

    O contexto OpenGL do editor precisa estar ativo na thread que chama abrir, enviar e fechar.
*/
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <stdio.h>
#include <new>
#include "SpoutSender.h"

#define IVT_API extern "C" __declspec(dllexport)

struct IvtSpout {
    SpoutSender sender;
    unsigned long enviados = 0, falhas = 0;
};

IVT_API int ivt_spout_versao(void) { return 1; }

IVT_API void* ivt_spout_abrir(const char* nome, int forcar_cpu)
{
    try {
        IvtSpout* s = new (std::nothrow) IvtSpout();
        if (!s) return nullptr;
        if (forcar_cpu) s->sender.SetCPUmode(true);
        s->sender.SetSenderName(nome && *nome ? nome : "InochiVTuber");
        return s;
    } catch (...) {
        return nullptr;
    }
}

IVT_API int ivt_spout_enviar(void* p, unsigned textura, unsigned largura, unsigned altura, int inverter)
{
    if (!p || !textura || !largura || !altura) return 0;
    IvtSpout* s = (IvtSpout*)p;
    try {
        bool ok = s->sender.SendTexture(textura, GL_TEXTURE_2D, largura, altura, inverter != 0, 0);
        if (ok) s->enviados++; else s->falhas++;
        return ok ? 1 : 0;
    } catch (...) {
        s->falhas++;
        return 0;
    }
}

IVT_API int ivt_spout_info(void* p, char* destino, int tamanho)
{
    if (!p || !destino || tamanho <= 0) return 0;
    IvtSpout* s = (IvtSpout*)p;
    try {
        char adaptador[256] = "";
        s->sender.GetAdapterName(s->sender.GetAdapter(), adaptador, 256);
        for (char* c = adaptador; *c; c++) if (*c == '"' || *c == '\\' || (unsigned char)*c < 0x20) *c = ' ';
        int n = snprintf(destino, (size_t)tamanho,
            "{\"versao_sdk\": \"%s\", \"adaptador_dx11\": \"%s\", \"interop_gldx_disponivel\": %s, \"modo_cpu\": %s, "
            "\"formato_dxgi\": %lu, \"enviados\": %lu, \"falhas\": %lu, \"largura\": %u, \"altura\": %u}",
            spoututils::GetSDKversion().c_str(), adaptador, s->sender.IsGLDXready() ? "true" : "false",
            s->sender.GetCPUshare() ? "true" : "false", (unsigned long)s->sender.spout.GetSenderFormat(),
            s->enviados, s->falhas, s->sender.GetWidth(), s->sender.GetHeight());
        return n < tamanho ? n : tamanho - 1;
    } catch (...) {
        return 0;
    }
}

IVT_API void ivt_spout_fechar(void* p)
{
    if (!p) return;
    IvtSpout* s = (IvtSpout*)p;
    try { s->sender.ReleaseSender(); } catch (...) {}
    delete s;
}
