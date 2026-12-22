/**
P15: saída do avatar para o OBS pelo Spout2, dentro do editor.

`SpoutDll` carrega `ivt_spout.dll` (tools/p15/ivt_spout.cpp, SDK oficial do Spout2) só quando o
envio é ligado: sem a DLL, o editor abre e funciona igual. `SaidaSpout` desenha o boneco com fundo
transparente (alfa pré-multiplicado, como o Inochi2D compõe) no framebuffer do Inochi2D, copia a
imagem para uma textura própria e manda essa textura.

Por que a cópia: o Inochi2D 0.8 tem um framebuffer só, que o viewport do editor redesenha a cada
quadro. A textura própria guarda o que foi mandado (para reenviar e conferir) e deixa o tamanho de
saída independente do viewport.

Dois modos de tamanho:
- igual ao viewport: desenha no framebuffer do jeito que está, sem realocar nada;
- tamanho próprio: troca o tamanho do framebuffer do Inochi2D para o da saída e volta. Cada troca
  realoca 8 texturas (inSetViewport), duas vezes por quadro: o custo é medido.

Tudo que é mexido no estado do OpenGL é guardado e devolvido (conferido com `capturarEstado` da
P10).

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_spout;

version (Windows):

import bindbc.opengl;
import core.sys.windows.windows : HMODULE, LoadLibraryA, GetProcAddress, FreeLibrary, GetLastError;
import core.time : MonoTime;
import inochi2d;
import ivt_serie : Serie, Fase;
import std.string : toStringz, fromStringz;

extern (C) nothrow @nogc {
    alias FnVersao = int function();
    alias FnAbrir = void* function(const(char)* nome, int forcarCpu);
    alias FnEnviar = int function(void* s, uint tex, uint largura, uint altura, int inverter);
    alias FnInfo = int function(void* s, char* destino, int tamanho);
    alias FnFechar = void function(void* s);
}

/// ivt_spout.dll carregada sob demanda.
struct SpoutDll {
    HMODULE mod;
    FnVersao versao;
    FnAbrir abrir;
    FnEnviar enviar;
    FnInfo info;
    FnFechar fechar;
    string erro;

    bool carregar(string caminho) {
        mod = LoadLibraryA(caminho.toStringz);
        if (mod is null) {
            import std.conv : to;
            erro = "LoadLibrary falhou (erro " ~ GetLastError().to!string ~ "): " ~ caminho;
            return false;
        }
        versao = cast(FnVersao) GetProcAddress(mod, "ivt_spout_versao");
        abrir = cast(FnAbrir) GetProcAddress(mod, "ivt_spout_abrir");
        enviar = cast(FnEnviar) GetProcAddress(mod, "ivt_spout_enviar");
        info = cast(FnInfo) GetProcAddress(mod, "ivt_spout_info");
        fechar = cast(FnFechar) GetProcAddress(mod, "ivt_spout_fechar");
        if (!versao || !abrir || !enviar || !info || !fechar) { erro = "DLL sem as funções esperadas"; descarregar(); return false; }
        if (versao() != 1) { erro = "versão da ABI diferente de 1"; descarregar(); return false; }
        return true;
    }

    void descarregar() {
        if (mod !is null) FreeLibrary(mod);
        mod = null;
    }
}

private void liga(GLenum cap, GLboolean v) {
    if (v) glEnable(cap); else glDisable(cap);
}

final class SaidaSpout {
    SpoutDll dll;
    void* remetente;
    GLuint fbo, tex;
    int largura, altura;   // 0: igual ao viewport
    int texL, texA;        // tamanho atual da textura própria
    ulong quadros, falhas;
    ulong trocasTamanho;   // o SDK recusa o quadro em que o remetente muda de tamanho
    int envL, envA;        // último tamanho mandado
    Serie msDesenho, msCopia, msEnvio;   // memória fixa (Q13): horas de envio não crescem o editor
    Fase[] fases;          // começa com "inicio"; cada spout_fase abre outra
    ulong mandados;        // quadros mandados (ok ou não)
    string erro;

    /// Carrega a DLL e cria o remetente. largura/altura 0: usa o tamanho do viewport.
    bool abrir(string dllCaminho, string nome, bool forcarCpu, int largura, int altura) {
        if (!dll.carregar(dllCaminho)) { erro = dll.erro; return false; }
        remetente = dll.abrir(nome.toStringz, forcarCpu ? 1 : 0);
        if (remetente is null) { erro = "ivt_spout_abrir falhou"; dll.descarregar(); return false; }
        this.largura = largura;
        this.altura = altura;
        glGenFramebuffers(1, &fbo);
        glGenTextures(1, &tex);
        return true;
    }

    private void garantirTextura(int l, int a) {
        if (l == texL && a == texA) return;
        GLint texAnt, fbAnt;
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &texAnt);
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &fbAnt);
        glBindTexture(GL_TEXTURE_2D, tex);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, l, a, 0, GL_RGBA, GL_UNSIGNED_BYTE, null);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbo);
        glFramebufferTexture2D(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbAnt);
        glBindTexture(GL_TEXTURE_2D, texAnt);
        texL = l;
        texA = a;
    }

    /// Desenha o boneco com fundo transparente na textura própria (sem mandar).
    void desenhar(Puppet p) {
        auto t0 = MonoTime.currTime;
        int vl, va;
        inGetViewport(vl, va);
        int l = largura > 0 ? largura : vl, a = altura > 0 ? altura : va;
        float cr, cg, cb, ca;
        inGetClearColor(cr, cg, cb, ca);
        GLint fbD, fbL, texAnt, progAnt, vaoAnt, ativa;
        GLint[4] vp;
        GLboolean blend, profundidade, face, tesoura;
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &fbD);
        glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &fbL);
        glGetIntegerv(GL_ACTIVE_TEXTURE, &ativa);
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &texAnt);
        glGetIntegerv(GL_CURRENT_PROGRAM, &progAnt);
        glGetIntegerv(GL_VERTEX_ARRAY_BINDING, &vaoAnt);
        glGetIntegerv(GL_VIEWPORT, vp.ptr);
        GLint bSrcRgb, bDstRgb, bSrcA, bDstA;
        glGetIntegerv(GL_BLEND_SRC_RGB, &bSrcRgb);
        glGetIntegerv(GL_BLEND_DST_RGB, &bDstRgb);
        glGetIntegerv(GL_BLEND_SRC_ALPHA, &bSrcA);
        glGetIntegerv(GL_BLEND_DST_ALPHA, &bDstA);
        blend = glIsEnabled(GL_BLEND);
        profundidade = glIsEnabled(GL_DEPTH_TEST);
        face = glIsEnabled(GL_CULL_FACE);
        tesoura = glIsEnabled(GL_SCISSOR_TEST);
        GLfloat[4] corLimpa;
        glGetFloatv(GL_COLOR_CLEAR_VALUE, corLimpa.ptr);

        glDisable(GL_SCISSOR_TEST);
        if (l != vl || a != va) inSetViewport(l, a);
        inSetClearColor(0, 0, 0, 0);
        inBeginScene();
        p.draw();
        inEndScene();
        auto t1 = MonoTime.currTime;
        garantirTextura(l, a);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, inGetFramebuffer());
        glReadBuffer(GL_COLOR_ATTACHMENT0);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbo);
        glDrawBuffer(GL_COLOR_ATTACHMENT0);
        glBlitFramebuffer(0, 0, l, a, 0, 0, l, a, GL_COLOR_BUFFER_BIT, GL_NEAREST);
        inSetClearColor(cr, cg, cb, ca);
        if (l != vl || a != va) inSetViewport(vl, va);

        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbD);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbL);
        if (fbD == 0) glDrawBuffer(GL_BACK);
        if (fbL == 0) glReadBuffer(GL_BACK);
        glActiveTexture(ativa);
        glBindTexture(GL_TEXTURE_2D, texAnt);
        glUseProgram(progAnt);
        glBindVertexArray(vaoAnt);
        glViewport(vp[0], vp[1], vp[2], vp[3]);
        glBlendFuncSeparate(bSrcRgb, bDstRgb, bSrcA, bDstA);
        liga(GL_BLEND, blend);
        liga(GL_DEPTH_TEST, profundidade);
        liga(GL_CULL_FACE, face);
        liga(GL_SCISSOR_TEST, tesoura);
        glClearColor(corLimpa[0], corLimpa[1], corLimpa[2], corLimpa[3]);
        auto t2 = MonoTime.currTime;
        msDesenho.add((t1 - t0).total!"usecs" / 1000.0);
        msCopia.add((t2 - t1).total!"usecs" / 1000.0);
    }

    /// Manda a textura própria (a última desenhada). inverter: o OpenGL guarda de baixo para cima.
    bool enviar() {
        if (remetente is null || !texL) return false;
        if (!fases.length) fases ~= Fase("inicio");
        fases[$ - 1].quadro(MonoTime.currTime);
        mandados++;
        if (envL && (envL != texL || envA != texA)) trocasTamanho++;
        envL = texL; envA = texA;
        auto t0 = MonoTime.currTime;
        bool ok = dll.enviar(remetente, tex, texL, texA, 1) != 0;
        msEnvio.add((MonoTime.currTime - t0).total!"usecs" / 1000.0);
        if (ok) quadros++; else falhas++;
        return ok;
    }

    /// Lê a textura própria de cima para baixo, como o receptor recebe (RGBA pré-multiplicado).
    ubyte[] ler() {
        ubyte[] px = new ubyte[cast(size_t) texL * texA * 4];
        GLint texAnt, pack;
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &texAnt);
        glGetIntegerv(GL_PACK_ALIGNMENT, &pack);
        glPixelStorei(GL_PACK_ALIGNMENT, 4);
        glBindTexture(GL_TEXTURE_2D, tex);
        glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_UNSIGNED_BYTE, px.ptr);
        glBindTexture(GL_TEXTURE_2D, texAnt);
        glPixelStorei(GL_PACK_ALIGNMENT, pack);
        ubyte[] r = new ubyte[px.length];
        size_t linha = cast(size_t) texL * 4;
        foreach (y; 0 .. texA)
            r[y * linha .. (y + 1) * linha] = px[(texA - 1 - y) * linha .. (texA - y) * linha];
        return r;
    }

    /// Abre uma fase nova dos tempos (spout_fase).
    void novaFase(string nome) {
        if (!fases.length) fases ~= Fase("inicio");
        fases ~= Fase(nome);
    }

    string info() {
        if (remetente is null) return "{}";
        char[1024] b;
        int n = dll.info(remetente, b.ptr, cast(int) b.length);
        return n > 0 ? b[0 .. n].idup : "{}";
    }

    void fechar() {
        if (remetente !is null) dll.fechar(remetente);
        remetente = null;
        if (tex) glDeleteTextures(1, &tex);
        if (fbo) glDeleteFramebuffers(1, &fbo);
        tex = fbo = 0;
        texL = texA = 0;
        dll.descarregar();
    }
}
