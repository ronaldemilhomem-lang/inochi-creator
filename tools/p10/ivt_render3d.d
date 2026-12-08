/**
P10: render offscreen da referência 3D no contexto OpenGL do próprio editor.

Um framebuffer próprio (cor RGBA8 em textura, profundidade de 24 bits em renderbuffer), um
programa GLSL 330 e um VAO por primitiva. `render` guarda todo estado global que mexe e devolve
igual no fim, para não atrapalhar o Inochi2D nem o ImGui. `capturarEstado` lê uma lista larga de
estados do OpenGL para comparar antes e depois.

Cores: sem luz, a cor sai exatamente cor base × cor do vértice (os marcos da cabeça de referência
são cores puras); com luz, Lambert simples com luz fixa vinda da câmera e de cima.

SPDX-License-Identifier: BSD-2-Clause
*/
module ivt_render3d;

import bindbc.opengl;
import ivt_gltf;
import ivt_proj;
import std.conv : to;
import std.string : toStringz;

// fora do conjunto do bindbc-opengl carregado pelo editor (GL 3.2 core), mas válidos nele
private enum GLenum GL_FRAMEBUFFER_SRGB = 0x8DB9, GL_BLEND_COLOR = 0x8005;

/// Estado global do OpenGL relevante para quem desenha depois (nome e valores).
struct EstadoGL {
    string[] nomes;
    double[][] valores;

    string[] diferencas(const EstadoGL o) const {
        string[] r;
        foreach (i, n; nomes)
            if (valores[i] != o.valores[i]) r ~= n;
        return r;
    }
}

EstadoGL capturarEstado() {
    EstadoGL e;
    void inteiros(string nome, GLenum q, int n = 1) {
        GLint[16] v;
        glGetIntegerv(q, v.ptr);
        double[] d;
        foreach (i; 0 .. n) d ~= v[i];
        e.nomes ~= nome;
        e.valores ~= d;
    }
    void reais(string nome, GLenum q, int n = 1) {
        GLfloat[16] v;
        glGetFloatv(q, v.ptr);
        double[] d;
        foreach (i; 0 .. n) d ~= v[i];
        e.nomes ~= nome;
        e.valores ~= d;
    }
    void ligado(string nome, GLenum cap) {
        e.nomes ~= nome;
        e.valores ~= [glIsEnabled(cap) ? 1.0 : 0.0];
    }
    inteiros("DRAW_FRAMEBUFFER_BINDING", GL_DRAW_FRAMEBUFFER_BINDING);
    inteiros("READ_FRAMEBUFFER_BINDING", GL_READ_FRAMEBUFFER_BINDING);
    inteiros("RENDERBUFFER_BINDING", GL_RENDERBUFFER_BINDING);
    inteiros("CURRENT_PROGRAM", GL_CURRENT_PROGRAM);
    inteiros("VERTEX_ARRAY_BINDING", GL_VERTEX_ARRAY_BINDING);
    inteiros("ARRAY_BUFFER_BINDING", GL_ARRAY_BUFFER_BINDING);
    inteiros("ELEMENT_ARRAY_BUFFER_BINDING", GL_ELEMENT_ARRAY_BUFFER_BINDING);
    inteiros("ACTIVE_TEXTURE", GL_ACTIVE_TEXTURE);
    GLint ativa;
    glGetIntegerv(GL_ACTIVE_TEXTURE, &ativa);
    foreach (u; 0 .. 4) {
        glActiveTexture(GL_TEXTURE0 + u);
        inteiros("TEXTURE_BINDING_2D[" ~ u.to!string ~ "]", GL_TEXTURE_BINDING_2D);
    }
    glActiveTexture(ativa);
    inteiros("VIEWPORT", GL_VIEWPORT, 4);
    inteiros("SCISSOR_BOX", GL_SCISSOR_BOX, 4);
    foreach (nome, cap; ["BLEND": GL_BLEND, "DEPTH_TEST": GL_DEPTH_TEST, "CULL_FACE": GL_CULL_FACE,
                         "SCISSOR_TEST": GL_SCISSOR_TEST, "STENCIL_TEST": GL_STENCIL_TEST,
                         "POLYGON_OFFSET_FILL": GL_POLYGON_OFFSET_FILL, "MULTISAMPLE": GL_MULTISAMPLE,
                         "FRAMEBUFFER_SRGB": GL_FRAMEBUFFER_SRGB, "PRIMITIVE_RESTART": GL_PRIMITIVE_RESTART])
        ligado(nome, cap);
    foreach (i; 0 .. 3) {
        e.nomes ~= "BLEND[" ~ i.to!string ~ "]";
        e.valores ~= [glIsEnabledi(GL_BLEND, i) ? 1.0 : 0.0];
    }
    inteiros("BLEND_SRC_RGB", GL_BLEND_SRC_RGB);
    inteiros("BLEND_DST_RGB", GL_BLEND_DST_RGB);
    inteiros("BLEND_SRC_ALPHA", GL_BLEND_SRC_ALPHA);
    inteiros("BLEND_DST_ALPHA", GL_BLEND_DST_ALPHA);
    inteiros("BLEND_EQUATION_RGB", GL_BLEND_EQUATION_RGB);
    inteiros("BLEND_EQUATION_ALPHA", GL_BLEND_EQUATION_ALPHA);
    reais("BLEND_COLOR", GL_BLEND_COLOR, 4);
    inteiros("DEPTH_FUNC", GL_DEPTH_FUNC);
    inteiros("DEPTH_WRITEMASK", GL_DEPTH_WRITEMASK);
    inteiros("COLOR_WRITEMASK", GL_COLOR_WRITEMASK, 4);
    inteiros("STENCIL_FUNC", GL_STENCIL_FUNC);
    inteiros("STENCIL_REF", GL_STENCIL_REF);
    inteiros("STENCIL_VALUE_MASK", GL_STENCIL_VALUE_MASK);
    inteiros("STENCIL_WRITEMASK", GL_STENCIL_WRITEMASK);
    inteiros("STENCIL_FAIL", GL_STENCIL_FAIL);
    inteiros("STENCIL_PASS_DEPTH_PASS", GL_STENCIL_PASS_DEPTH_PASS);
    inteiros("FRONT_FACE", GL_FRONT_FACE);
    inteiros("CULL_FACE_MODE", GL_CULL_FACE_MODE);
    inteiros("POLYGON_MODE", GL_POLYGON_MODE, 2);
    reais("COLOR_CLEAR_VALUE", GL_COLOR_CLEAR_VALUE, 4);
    reais("DEPTH_CLEAR_VALUE", GL_DEPTH_CLEAR_VALUE);
    inteiros("STENCIL_CLEAR_VALUE", GL_STENCIL_CLEAR_VALUE);
    reais("DEPTH_RANGE", GL_DEPTH_RANGE, 2);
    reais("LINE_WIDTH", GL_LINE_WIDTH);
    inteiros("PACK_ALIGNMENT", GL_PACK_ALIGNMENT);
    inteiros("UNPACK_ALIGNMENT", GL_UNPACK_ALIGNMENT);
    inteiros("PACK_ROW_LENGTH", GL_PACK_ROW_LENGTH);
    inteiros("UNPACK_ROW_LENGTH", GL_UNPACK_ROW_LENGTH);
    foreach (i; 0 .. 3) inteiros("DRAW_BUFFER" ~ i.to!string, GL_DRAW_BUFFER0 + i);
    inteiros("READ_BUFFER", GL_READ_BUFFER);
    return e;
}

private void definir(GLenum cap, int ligado) {
    if (ligado) glEnable(cap);
    else glDisable(cap);
}

/// Objetos do OpenGL criados (para conferir que foram apagados).
struct Objetos {
    GLuint[] texturas, framebuffers, renderbuffers, buffers, vaos, programas, shaders;
}

// Programa de shader comum a todas as referências 3D do contexto, com contagem de uso: compilar um
// programa novo a cada modelo faz a memória do driver crescer (medido no llvmpipe: ver P10).
private __gshared GLuint progComum;
private __gshared int usosComum;

final class Ref3D {
    int largura, altura;
    GLuint fbo, cor, prof, prog;
    Objetos criados;
    private bool programaProprio;
    private struct Desenho {
        GLuint vao, vbo, ebo;
        GLsizei n;
        float[4] corBase;
        bool semLuz;
        Mat4 mundo;
        bool temCor;
    }
    private Desenho[] desenhos;
    private GLint uMvp, uModelo, uCor, uSemLuz, uLuz;

    /// programaProprio: compila um programa só seu (para medir); senão usa o comum do contexto.
    this(const Cena cena, int largura, int altura, bool programaProprio = false) {
        this.programaProprio = programaProprio;
        if (programaProprio) prog = compilar(criados);
        else {
            if (usosComum == 0) {
                Objetos descartados;
                progComum = compilar(descartados);
            }
            usosComum++;
            prog = progComum;
        }
        uMvp = glGetUniformLocation(prog, "mvp");
        uModelo = glGetUniformLocation(prog, "modelo");
        uCor = glGetUniformLocation(prog, "corBase");
        uSemLuz = glGetUniformLocation(prog, "semLuz");
        uLuz = glGetUniformLocation(prog, "luz");
        criarAlvo(largura, altura);
        foreach (ref p; cena.primitivas) enviar(p);
    }

    private static GLuint shader(GLenum tipo, string fonte, ref Objetos criados) {
        GLuint s = glCreateShader(tipo);
        criados.shaders ~= s;
        const(char)* src = fonte.toStringz;
        glShaderSource(s, 1, &src, null);
        glCompileShader(s);
        GLint ok;
        glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
        if (!ok) {
            char[1024] log;
            GLsizei n;
            glGetShaderInfoLog(s, 1024, &n, log.ptr);
            throw new Exception("shader: " ~ log[0 .. n].idup);
        }
        return s;
    }

    private static GLuint compilar(ref Objetos criados) {
        GLuint vs = shader(GL_VERTEX_SHADER, `#version 330
layout(location = 0) in vec3 pos;
layout(location = 1) in vec3 nor;
layout(location = 2) in vec4 cor;
uniform mat4 mvp;
uniform mat4 modelo;
out vec3 vn;
out vec4 vc;
void main() {
    gl_Position = mvp * vec4(pos, 1.0);
    vn = mat3(modelo) * nor;
    vc = cor;
}`, criados);
        GLuint fs = shader(GL_FRAGMENT_SHADER, `#version 330
in vec3 vn;
in vec4 vc;
uniform vec4 corBase;
uniform int semLuz;
uniform vec3 luz;
out vec4 saida;
void main() {
    vec4 c = corBase * vc;
    if (semLuz == 0) {
        float l = 0.35 + 0.65 * max(dot(normalize(vn), luz), 0.0);
        c = vec4(c.rgb * l, c.a);
    }
    saida = c;
}`, criados);
        GLuint prog = glCreateProgram();
        criados.programas ~= prog;
        glAttachShader(prog, vs);
        glAttachShader(prog, fs);
        glLinkProgram(prog);
        GLint ok;
        glGetProgramiv(prog, GL_LINK_STATUS, &ok);
        if (!ok) throw new Exception("programa não ligou");
        glDetachShader(prog, vs);
        glDetachShader(prog, fs);
        glDeleteShader(vs);
        glDeleteShader(fs);
        return prog;
    }

    private void criarAlvo(int l, int a) {
        largura = l;
        altura = a;
        GLint texAnt, rbAnt, fbAnt;
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &texAnt);
        glGetIntegerv(GL_RENDERBUFFER_BINDING, &rbAnt);
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &fbAnt);
        glGenTextures(1, &cor);
        criados.texturas ~= cor;
        glBindTexture(GL_TEXTURE_2D, cor);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, l, a, 0, GL_RGBA, GL_UNSIGNED_BYTE, null);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glGenRenderbuffers(1, &prof);
        criados.renderbuffers ~= prof;
        glBindRenderbuffer(GL_RENDERBUFFER, prof);
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, l, a);
        glGenFramebuffers(1, &fbo);
        criados.framebuffers ~= fbo;
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbo);
        glFramebufferTexture2D(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, cor, 0);
        glFramebufferRenderbuffer(GL_DRAW_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, prof);
        immutable GLenum st = glCheckFramebufferStatus(GL_DRAW_FRAMEBUFFER);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbAnt);
        glBindRenderbuffer(GL_RENDERBUFFER, rbAnt);
        glBindTexture(GL_TEXTURE_2D, texAnt);
        if (st != GL_FRAMEBUFFER_COMPLETE) throw new Exception("framebuffer incompleto: " ~ st.to!string);
    }

    /// Troca o tamanho da imagem (recria cor e profundidade).
    void redimensionar(int l, int a) {
        glDeleteFramebuffers(1, &fbo);
        glDeleteTextures(1, &cor);
        glDeleteRenderbuffers(1, &prof);
        criarAlvo(l, a);
    }

    private void enviar(const ref Primitiva p) {
        GLint vaoAnt, abAnt;
        glGetIntegerv(GL_VERTEX_ARRAY_BINDING, &vaoAnt);
        glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &abAnt);
        Desenho d;
        d.corBase = p.corBase;
        d.semLuz = p.semLuz;
        d.mundo = p.mundo;
        d.n = cast(GLsizei) p.indices.length;
        immutable size_t nv = p.posicoes.length / 3;
        // intercalado: posição (3), normal (3), cor (4)
        float[] v = new float[nv * 10];
        foreach (i; 0 .. nv) {
            v[i * 10 .. i * 10 + 3] = p.posicoes[i * 3 .. i * 3 + 3];
            if (p.normais.length) v[i * 10 + 3 .. i * 10 + 6] = p.normais[i * 3 .. i * 3 + 3];
            else v[i * 10 + 3 .. i * 10 + 6] = [0, 0, 1];
            if (p.cores.length) v[i * 10 + 6 .. i * 10 + 10] = p.cores[i * 4 .. i * 4 + 4];
            else v[i * 10 + 6 .. i * 10 + 10] = [1, 1, 1, 1];
        }
        glGenVertexArrays(1, &d.vao);
        criados.vaos ~= d.vao;
        glBindVertexArray(d.vao);
        glGenBuffers(1, &d.vbo);
        glGenBuffers(1, &d.ebo);
        criados.buffers ~= [d.vbo, d.ebo];
        glBindBuffer(GL_ARRAY_BUFFER, d.vbo);
        glBufferData(GL_ARRAY_BUFFER, v.length * float.sizeof, v.ptr, GL_STATIC_DRAW);
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, d.ebo);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, p.indices.length * uint.sizeof, p.indices.ptr, GL_STATIC_DRAW);
        foreach (a, ini; [0, 3, 6]) {
            glEnableVertexAttribArray(cast(GLuint) a);
            glVertexAttribPointer(cast(GLuint) a, a == 2 ? 4 : 3, GL_FLOAT, GL_FALSE, 10 * float.sizeof,
                                  cast(void*)(ini * float.sizeof));
        }
        glBindVertexArray(vaoAnt);
        glBindBuffer(GL_ARRAY_BUFFER, abAnt);
        desenhos ~= d;
    }

    /// Desenha a cena com a câmera e a rotação da cabeça; o estado global volta como estava.
    void render(const Camera cam, Mat4 cabeca, float[4] fundo = [0, 0, 0, 0]) {
        // guarda
        GLint fbD, fbL, prog0, vao0;
        GLint[4] vp, mascaraCor;
        GLboolean prof0, cull0, blend0, scissor0, stencil0, depthMask0, srgb0, poly0;
        GLboolean[3] blendi0;
        GLint depthFunc0, frontFace0, cullMode0;
        GLint[2] modoPoligono0;
        GLfloat[4] clear0;
        GLfloat clearDepth0;
        glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &fbD);
        glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &fbL);
        glGetIntegerv(GL_CURRENT_PROGRAM, &prog0);
        glGetIntegerv(GL_VERTEX_ARRAY_BINDING, &vao0);
        glGetIntegerv(GL_VIEWPORT, vp.ptr);
        glGetIntegerv(GL_COLOR_WRITEMASK, mascaraCor.ptr);
        prof0 = glIsEnabled(GL_DEPTH_TEST);
        cull0 = glIsEnabled(GL_CULL_FACE);
        blend0 = glIsEnabled(GL_BLEND);
        foreach (i; 0 .. 3) blendi0[i] = glIsEnabledi(GL_BLEND, i);
        scissor0 = glIsEnabled(GL_SCISSOR_TEST);
        stencil0 = glIsEnabled(GL_STENCIL_TEST);
        srgb0 = glIsEnabled(GL_FRAMEBUFFER_SRGB);
        poly0 = glIsEnabled(GL_POLYGON_OFFSET_FILL);
        glGetBooleanv(GL_DEPTH_WRITEMASK, &depthMask0);
        glGetIntegerv(GL_DEPTH_FUNC, &depthFunc0);
        glGetIntegerv(GL_FRONT_FACE, &frontFace0);
        glGetIntegerv(GL_CULL_FACE_MODE, &cullMode0);
        glGetIntegerv(GL_POLYGON_MODE, modoPoligono0.ptr);
        glGetFloatv(GL_COLOR_CLEAR_VALUE, clear0.ptr);
        glGetFloatv(GL_DEPTH_CLEAR_VALUE, &clearDepth0);

        // desenha
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glViewport(0, 0, largura, altura);
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LESS);
        glDepthMask(GL_TRUE);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        glEnable(GL_CULL_FACE);
        glCullFace(GL_BACK);
        glFrontFace(GL_CCW);
        glDisable(GL_BLEND);
        glDisable(GL_SCISSOR_TEST);
        glDisable(GL_STENCIL_TEST);
        glDisable(GL_FRAMEBUFFER_SRGB);
        glDisable(GL_POLYGON_OFFSET_FILL);
        glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
        glClearColor(fundo[0], fundo[1], fundo[2], fundo[3]);
        glClearDepth(1);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        glUseProgram(prog);
        immutable Mat4 vp_ = cam.projecao(cast(double) largura / altura) * cam.vista();
        glUniform3f(uLuz, 0.3f, 0.5f, 0.81f);
        foreach (ref d; desenhos) {
            immutable Mat4 modelo = cabeca * d.mundo;
            immutable float[16] mvp = (vp_ * modelo).emFloat(), mm = modelo.emFloat();
            glUniformMatrix4fv(uMvp, 1, GL_FALSE, mvp.ptr);
            glUniformMatrix4fv(uModelo, 1, GL_FALSE, mm.ptr);
            glUniform4fv(uCor, 1, d.corBase.ptr);
            glUniform1i(uSemLuz, d.semLuz ? 1 : 0);
            glBindVertexArray(d.vao);
            glDrawElements(GL_TRIANGLES, d.n, GL_UNSIGNED_INT, null);
        }

        // devolve
        glBindVertexArray(vao0);
        glUseProgram(prog0);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbD);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbL);
        glViewport(vp[0], vp[1], vp[2], vp[3]);
        glColorMask(cast(GLboolean) mascaraCor[0], cast(GLboolean) mascaraCor[1], cast(GLboolean) mascaraCor[2],
                    cast(GLboolean) mascaraCor[3]);
        definir(GL_DEPTH_TEST, prof0);
        definir(GL_CULL_FACE, cull0);
        definir(GL_BLEND, blend0);
        foreach (i; 0 .. 3) {
            // glEnable(GL_BLEND) liga todos os índices: cada um volta como estava
            if (blendi0[i]) glEnablei(GL_BLEND, i);
            else glDisablei(GL_BLEND, i);
        }
        definir(GL_SCISSOR_TEST, scissor0);
        definir(GL_STENCIL_TEST, stencil0);
        definir(GL_FRAMEBUFFER_SRGB, srgb0);
        definir(GL_POLYGON_OFFSET_FILL, poly0);
        glDepthMask(depthMask0);
        glDepthFunc(depthFunc0);
        glFrontFace(frontFace0);
        glCullFace(cullMode0);
        glPolygonMode(GL_FRONT_AND_BACK, modoPoligono0[0]);
        glClearColor(clear0[0], clear0[1], clear0[2], clear0[3]);
        glClearDepth(clearDepth0);
    }

    /// Pixels RGBA da última imagem, de cima para baixo.
    ubyte[] lerPixels() {
        GLint fbL, pack, linhaPack, pbo;
        glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &fbL);
        glGetIntegerv(GL_PACK_ALIGNMENT, &pack);
        glGetIntegerv(GL_PACK_ROW_LENGTH, &linhaPack);
        glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING, &pbo);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo);
        glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
        glPixelStorei(GL_PACK_ALIGNMENT, 1);
        glPixelStorei(GL_PACK_ROW_LENGTH, 0);
        ubyte[] px = new ubyte[largura * altura * 4];
        glReadPixels(0, 0, largura, altura, GL_RGBA, GL_UNSIGNED_BYTE, px.ptr);
        glPixelStorei(GL_PACK_ALIGNMENT, pack);
        glPixelStorei(GL_PACK_ROW_LENGTH, linhaPack);
        glBindBuffer(GL_PIXEL_PACK_BUFFER, pbo);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbL);
        // o OpenGL começa de baixo
        ubyte[] r = new ubyte[px.length];
        immutable size_t linha = largura * 4;
        foreach (y; 0 .. altura) r[y * linha .. (y + 1) * linha] = px[(altura - 1 - y) * linha .. (altura - y) * linha];
        return r;
    }

    /// Apaga tudo o que criou; devolve os nomes para conferir com glIs*.
    Objetos destruir() {
        foreach (ref d; desenhos) {
            glDeleteVertexArrays(1, &d.vao);
            GLuint[2] b = [d.vbo, d.ebo];
            glDeleteBuffers(2, b.ptr);
        }
        desenhos = [];
        glDeleteFramebuffers(1, &fbo);
        glDeleteTextures(1, &cor);
        glDeleteRenderbuffers(1, &prof);
        if (programaProprio) glDeleteProgram(prog);
        else if (prog != 0 && --usosComum == 0) {
            glDeleteProgram(progComum);
            progComum = 0;
        }
        prog = 0;
        return criados;
    }
}

/// O programa comum ainda existe (há referência 3D viva no contexto).
bool programaComumVivo() { return progComum != 0 && glIsProgram(progComum); }

/// Quantos dos objetos ainda existem para o OpenGL (deveria ser zero depois de `destruir`).
size_t vivos(const Objetos o) {
    size_t n;
    foreach (t; o.texturas) n += glIsTexture(t) ? 1 : 0;
    foreach (f; o.framebuffers) n += glIsFramebuffer(f) ? 1 : 0;
    foreach (r; o.renderbuffers) n += glIsRenderbuffer(r) ? 1 : 0;
    foreach (b; o.buffers) n += glIsBuffer(b) ? 1 : 0;
    foreach (v; o.vaos) n += glIsVertexArray(v) ? 1 : 0;
    foreach (p; o.programas) n += glIsProgram(p) ? 1 : 0;
    foreach (s; o.shaders) n += glIsShader(s) ? 1 : 0;
    return n;
}

/// Contagem e centroide (pixels de cima para baixo, no centro do pixel) de cada cor exata.
struct Marca {
    long pixels;
    double x = 0, y = 0;
}

Marca[] marcas(const ubyte[] rgba, int largura, int altura, const ubyte[3][] cores) {
    Marca[] r = new Marca[cores.length];
    foreach (y; 0 .. altura)
        foreach (x; 0 .. largura) {
            immutable size_t i = (y * largura + x) * 4;
            if (rgba[i + 3] != 255) continue;
            foreach (k, c; cores)
                if (rgba[i] == c[0] && rgba[i + 1] == c[1] && rgba[i + 2] == c[2]) {
                    r[k].pixels++;
                    r[k].x += x + 0.5;
                    r[k].y += y + 0.5;
                }
        }
    foreach (ref m; r)
        if (m.pixels) {
            m.x /= m.pixels;
            m.y /= m.pixels;
        }
    return r;
}
