// P10: a cabeça de referência renderizada pela Raylib numa janela escondida, para comparar com o
// render offscreen dentro do editor (tools/p10/ivt_render3d.d).
//
//     p10_raylib <cabeca.glb> <casos.txt> <cores.txt> <tamanho>
//
// casos.txt: "ax ay az perspectiva(0|1)" por linha; cores.txt: "r g b" de cada marco. Escreve em
// JSON: tempo de abrir a janela e de carregar o modelo, memória, versão do OpenGL e, por caso,
// a quantidade e o centroide (pixel de cima para baixo, centro em +0,5) de cada cor exata e o
// tempo de desenhar e ler a imagem. A câmera e os ângulos seguem tools/p10/cabeca.py: câmera em
// (0, 0, 3) olhando para a origem, fov 30 (ortográfica: meia altura 0,8);
// R = Rz(-az) · Rx(-ay) · Ry(ax).
//
// SPDX-License-Identifier: BSD-2-Clause

#include "raylib.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

extern const unsigned char* glGetString(unsigned int);
#define IVT_GL_VERSION 0x1F02
#define IVT_GL_RENDERER 0x1F01

static double agora(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000.0 + t.tv_nsec / 1e6;
}

static long memoria(void) {
    FILE* f = fopen("/proc/self/statm", "r");
    long a = 0, b = 0;
    if (!f) return -1;
    if (fscanf(f, "%ld %ld", &a, &b) != 2) b = -1;
    fclose(f);
    return b * 4096;
}

static void rot(double ax, double ay, double az, double R[3][3]) {
    double a = ax * M_PI / 180, b = -ay * M_PI / 180, c = -az * M_PI / 180;
    double Ry[3][3] = {{cos(a), 0, sin(a)}, {0, 1, 0}, {-sin(a), 0, cos(a)}};
    double Rx[3][3] = {{1, 0, 0}, {0, cos(b), -sin(b)}, {0, sin(b), cos(b)}};
    double Rz[3][3] = {{cos(c), -sin(c), 0}, {sin(c), cos(c), 0}, {0, 0, 1}};
    double T[3][3];
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++) {
            T[i][j] = 0;
            for (int k = 0; k < 3; k++) T[i][j] += Rx[i][k] * Ry[k][j];
        }
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++) {
            R[i][j] = 0;
            for (int k = 0; k < 3; k++) R[i][j] += Rz[i][k] * T[k][j];
        }
}

int main(int argc, char** argv) {
    if (argc != 5) {
        fprintf(stderr, "uso: p10_raylib <cabeca.glb> <casos.txt> <cores.txt> <tamanho>\n");
        return 2;
    }
    const int N = atoi(argv[4]);
    int cores[16][3], nc = 0;
    FILE* fc = fopen(argv[3], "r");
    while (nc < 16 && fscanf(fc, "%d %d %d", &cores[nc][0], &cores[nc][1], &cores[nc][2]) == 3) nc++;
    fclose(fc);

    const long mem0 = memoria();
    double t0 = agora();
    SetTraceLogLevel(LOG_WARNING);
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "p10");
    const double msIniciar = agora() - t0;
    const long mem1 = memoria();
    t0 = agora();
    Model modelo = LoadModel(argv[1]);
    RenderTexture2D alvo = LoadRenderTexture(N, N);
    const double msCarregar = agora() - t0;
    const long mem2 = memoria();
    if (modelo.meshCount == 0 || !IsRenderTextureValid(alvo)) {
        fprintf(stderr, "modelo ou alvo inválido\n");
        return 1;
    }

    printf("{\"ms_iniciar\": %.3f, \"ms_carregar\": %.3f, \"malhas\": %d, \"gl\": {\"versao\": \"%s\", \"renderizador\": \"%s\"}, \"casos\": [",
           msIniciar, msCarregar, modelo.meshCount, glGetString(IVT_GL_VERSION), glGetString(IVT_GL_RENDERER));
    FILE* fk = fopen(argv[2], "r");
    double ax, ay, az;
    int persp, n = 0;
    while (fscanf(fk, "%lf %lf %lf %d", &ax, &ay, &az, &persp) == 4) {
        double R[3][3];
        rot(ax, ay, az, R);
        Matrix m = {0};
        m.m0 = R[0][0]; m.m4 = R[0][1]; m.m8 = R[0][2];
        m.m1 = R[1][0]; m.m5 = R[1][1]; m.m9 = R[1][2];
        m.m2 = R[2][0]; m.m6 = R[2][1]; m.m10 = R[2][2];
        m.m15 = 1;
        modelo.transform = m;
        Camera3D cam = {0};
        cam.position = (Vector3){0, 0, 3};
        cam.target = (Vector3){0, 0, 0};
        cam.up = (Vector3){0, 1, 0};
        cam.fovy = persp ? 30.0f : 1.6f;
        cam.projection = persp ? CAMERA_PERSPECTIVE : CAMERA_ORTHOGRAPHIC;
        t0 = agora();
        BeginTextureMode(alvo);
        ClearBackground(BLANK);
        BeginMode3D(cam);
        DrawModel(modelo, (Vector3){0, 0, 0}, 1.0f, WHITE);
        EndMode3D();
        EndTextureMode();
        Image img = LoadImageFromTexture(alvo.texture);
        ImageFlipVertical(&img);  // a textura do alvo começa de baixo
        const double msRender = agora() - t0;
        const unsigned char* px = (const unsigned char*) img.data;
        printf("%s{\"ms_render\": %.3f, \"marcas\": [", n ? ", " : "", msRender);
        for (int k = 0; k < nc; k++) {
            long cnt = 0;
            double sx = 0, sy = 0;
            for (int y = 0; y < N; y++)
                for (int x = 0; x < N; x++) {
                    const unsigned char* p = px + (y * N + x) * 4;
                    if (p[3] && p[0] == cores[k][0] && p[1] == cores[k][1] && p[2] == cores[k][2]) {
                        cnt++;
                        sx += x + 0.5;
                        sy += y + 0.5;
                    }
                }
            printf("%s[%ld, %.4f, %.4f]", k ? ", " : "", cnt, cnt ? sx / cnt : 0.0, cnt ? sy / cnt : 0.0);
        }
        printf("]}");
        UnloadImage(img);
        n++;
    }
    fclose(fk);
    const long mem3 = memoria();
    UnloadRenderTexture(alvo);
    UnloadModel(modelo);
    CloseWindow();
    printf("], \"memoria\": {\"antes\": %ld, \"depois_de_iniciar\": %ld, \"depois_de_carregar\": %ld, \"depois_dos_casos\": %ld}}\n",
           mem0, mem1, mem2, mem3);
    return 0;
}
