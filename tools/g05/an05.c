/* AN05 (G05, incremento 2): o mesmo programa compilado com miniaudio (-DUSAR_MA) ou com dr_libs
 * (-DUSAR_DR: dr_wav, dr_flac, dr_mp3 e stb_vorbis para OGG). Só mede; não vai para o editor.
 *
 *   an05 info   ARQ                        -> JSON: taxa, canais, quadros declarados
 *   an05 ler    ARQ SAIDA [--taxa N] [--parar-em Q]
 *        decodifica em blocos de 4096 quadros, float32 intercalado; --taxa converte (só miniaudio);
 *        --parar-em cancela depois de Q quadros (código 3)
 *   an05 buscar ARQ SAIDA POS QTD          -> vai ao quadro POS e lê QTD quadros
 *   an05 tocar  ARQ SAIDA                  -> só miniaudio: toca no dispositivo nulo e grava o que
 *        o callback entregou, com o tempo do relógio de amostras
 *
 * Códigos: 0 ok, 2 erro ao abrir/ler (mensagem em JSON), 3 cancelado. Nunca deve cair.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define BLOCO 4096

#if defined(USAR_MA)
#define STB_VORBIS_HEADER_ONLY
#include "stb_vorbis.c"
#define MINIAUDIO_IMPLEMENTATION
#define MA_NO_ENCODING
#define MA_NO_GENERATION
#include "miniaudio.h"
#undef STB_VORBIS_HEADER_ONLY
#include "stb_vorbis.c"
#define LIB "miniaudio " MA_VERSION_STRING
#elif defined(USAR_DR)
#define DR_WAV_IMPLEMENTATION
#include "dr_wav.h"
#define DR_FLAC_IMPLEMENTATION
#include "dr_flac.h"
#define DR_MP3_IMPLEMENTATION
#include "dr_mp3.h"
#include "stb_vorbis.c"
#define LIB "dr_libs (dr_wav " DRWAV_VERSION_STRING ", dr_flac " DRFLAC_VERSION_STRING ", dr_mp3 " DRMP3_VERSION_STRING ") + stb_vorbis"
#else
#error defina USAR_MA ou USAR_DR
#endif

static void erro(const char *onde, int codigo) {
    printf("{\"biblioteca\": \"%s\", \"erro\": \"%s\", \"codigo\": %d}\n", LIB, onde, codigo);
}

/* ------------------------------------------------------------------ leitor comum */
typedef struct {
    unsigned taxa, canais;
    unsigned long long quadros; /* 0 = não sabe */
#if defined(USAR_MA)
    ma_decoder dec;
#else
    int tipo; /* 1 wav, 2 flac, 3 mp3, 4 ogg */
    drwav wav;
    drflac *flac;
    drmp3 mp3;
    stb_vorbis *ogg;
#endif
} Leitor;

static int termina(const char *s, const char *ext) {
    size_t a = strlen(s), b = strlen(ext);
    if (a < b) return 0;
    for (size_t i = 0; i < b; i++) {
        char c = s[a - b + i];
        if (c >= 'A' && c <= 'Z') c += 32;
        if (c != ext[i]) return 0;
    }
    return 1;
}

static int abrir(Leitor *l, const char *arq, unsigned taxa_saida) {
    memset(l, 0, sizeof *l);
#if defined(USAR_MA)
    ma_decoder_config cfg = ma_decoder_config_init(ma_format_f32, 0, taxa_saida);
    ma_result r = ma_decoder_init_file(arq, &cfg, &l->dec);
    if (r != MA_SUCCESS) return (int)r;
    l->taxa = l->dec.outputSampleRate;
    l->canais = l->dec.outputChannels;
    ma_uint64 n = 0;
    if (ma_decoder_get_length_in_pcm_frames(&l->dec, &n) == MA_SUCCESS) l->quadros = n;
    return 0;
#else
    if (taxa_saida) return -100; /* dr_libs não converte taxa */
    /* como o editor faria: pela extensão, e cai para os outros se não abrir */
    int ordem[4] = {1, 2, 3, 4};
    if (termina(arq, ".flac")) { ordem[0] = 2; ordem[1] = 1; }
    else if (termina(arq, ".mp3")) { ordem[0] = 3; ordem[2] = 1; }
    else if (termina(arq, ".ogg")) { ordem[0] = 4; ordem[3] = 1; }
    for (int k = 0; k < 4; k++) {
        switch (ordem[k]) {
        case 1:
            if (drwav_init_file(&l->wav, arq, NULL)) {
                l->tipo = 1; l->taxa = l->wav.sampleRate; l->canais = l->wav.channels;
                l->quadros = l->wav.totalPCMFrameCount; return 0;
            }
            break;
        case 2:
            if ((l->flac = drflac_open_file(arq, NULL)) != NULL) {
                l->tipo = 2; l->taxa = l->flac->sampleRate; l->canais = l->flac->channels;
                l->quadros = l->flac->totalPCMFrameCount; return 0;
            }
            break;
        case 3:
            if (drmp3_init_file(&l->mp3, arq, NULL)) {
                l->tipo = 3; l->taxa = l->mp3.sampleRate; l->canais = l->mp3.channels;
                l->quadros = drmp3_get_pcm_frame_count(&l->mp3);
                drmp3_seek_to_pcm_frame(&l->mp3, 0);
                return 0;
            }
            break;
        case 4: {
            int e = 0;
            if ((l->ogg = stb_vorbis_open_filename(arq, &e, NULL)) != NULL) {
                stb_vorbis_info i = stb_vorbis_get_info(l->ogg);
                l->tipo = 4; l->taxa = i.sample_rate; l->canais = (unsigned)i.channels;
                l->quadros = stb_vorbis_stream_length_in_samples(l->ogg); return 0;
            }
            break;
        }
        }
    }
    return -1;
#endif
}

static long long ler(Leitor *l, float *buf, unsigned long long n) {
#if defined(USAR_MA)
    ma_uint64 lidos = 0;
    ma_result r = ma_decoder_read_pcm_frames(&l->dec, buf, n, &lidos);
    if (r != MA_SUCCESS && r != MA_AT_END) return -(long long)(r < 0 ? -r : r) - 1;
    return (long long)lidos;
#else
    switch (l->tipo) {
    case 1: return (long long)drwav_read_pcm_frames_f32(&l->wav, n, buf);
    case 2: return (long long)drflac_read_pcm_frames_f32(l->flac, n, buf);
    case 3: return (long long)drmp3_read_pcm_frames_f32(&l->mp3, n, buf);
    case 4: return (long long)stb_vorbis_get_samples_float_interleaved(l->ogg, (int)l->canais, buf, (int)(n * l->canais));
    }
    return -1;
#endif
}

static int buscar(Leitor *l, unsigned long long pos) {
#if defined(USAR_MA)
    return ma_decoder_seek_to_pcm_frame(&l->dec, pos) == MA_SUCCESS ? 0 : -1;
#else
    switch (l->tipo) {
    case 1: return drwav_seek_to_pcm_frame(&l->wav, pos) ? 0 : -1;
    case 2: return drflac_seek_to_pcm_frame(l->flac, pos) ? 0 : -1;
    case 3: return drmp3_seek_to_pcm_frame(&l->mp3, pos) ? 0 : -1;
    case 4: return stb_vorbis_seek(l->ogg, (unsigned)pos) ? 0 : -1;
    }
    return -1;
#endif
}

static void fechar(Leitor *l) {
#if defined(USAR_MA)
    ma_decoder_uninit(&l->dec);
#else
    if (l->tipo == 1) drwav_uninit(&l->wav);
    if (l->tipo == 2) drflac_close(l->flac);
    if (l->tipo == 3) drmp3_uninit(&l->mp3);
    if (l->tipo == 4) stb_vorbis_close(l->ogg);
#endif
}

static double agora(void) {
    struct timespec t;
    timespec_get(&t, TIME_UTC);
    return (double)t.tv_sec + t.tv_nsec * 1e-9;
}

/* ------------------------------------------------------------------ tocar (miniaudio) */
#if defined(USAR_MA)
typedef struct {
    ma_decoder *dec;
    FILE *saida;
    unsigned long long entregues, callbacks;
    volatile int fim;
} Toque;

static void callback(ma_device *d, void *out, const void *in, ma_uint32 n) {
    Toque *t = (Toque *)d->pUserData;
    ma_uint64 lidos = 0;
    (void)in;
    ma_decoder_read_pcm_frames(t->dec, out, n, &lidos);
    fwrite(out, sizeof(float) * d->playback.channels, (size_t)lidos, t->saida);
    t->entregues += lidos;
    t->callbacks++;
    if (lidos < n) t->fim = 1;
}

static int tocar(const char *arq, const char *saida) {
    ma_decoder dec;
    ma_decoder_config dc = ma_decoder_config_init(ma_format_f32, 0, 0);
    if (ma_decoder_init_file(arq, &dc, &dec) != MA_SUCCESS) { erro("abrir", -1); return 2; }
    ma_backend nulo[1] = {ma_backend_null};
    ma_context ctx;
    if (ma_context_init(nulo, 1, NULL, &ctx) != MA_SUCCESS) { erro("contexto nulo", -1); return 2; }
    Toque t = {&dec, fopen(saida, "wb"), 0, 0, 0};
    ma_device_config cfg = ma_device_config_init(ma_device_type_playback);
    cfg.playback.format = ma_format_f32;
    cfg.playback.channels = dec.outputChannels;
    cfg.sampleRate = dec.outputSampleRate;
    cfg.dataCallback = callback;
    cfg.pUserData = &t;
    ma_device dev;
    if (ma_device_init(&ctx, &cfg, &dev) != MA_SUCCESS) { erro("dispositivo nulo", -1); return 2; }
    double t0 = agora();
    ma_device_start(&dev);
    double pior = 0;
    unsigned long long amostras = 0;
    while (!t.fim && agora() - t0 < 120) {
        ma_sleep(5);
        double real = agora() - t0, audio = (double)t.entregues / dec.outputSampleRate;
        double d = audio - real;
        if (d < 0) d = -d;
        if (real > 0.5 && d > pior) pior = d;
        amostras++;
    }
    double total = agora() - t0;
    ma_device_uninit(&dev);
    ma_context_uninit(&ctx);
    fclose(t.saida);
    printf("{\"biblioteca\": \"%s\", \"backend\": \"null\", \"taxa\": %u, \"canais\": %u, \"entregues\": %llu, "
           "\"callbacks\": %llu, \"segundos\": %.3f, \"pior_desvio_relogio_s\": %.4f}\n",
           LIB, dec.outputSampleRate, dec.outputChannels, t.entregues, t.callbacks, total, pior);
    ma_decoder_uninit(&dec);
    return 0;
}
#endif

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "uso: an05 info|ler|buscar|tocar ARQ ...\n"); return 1; }
    const char *cmd = argv[1], *arq = argv[2];
    if (!strcmp(cmd, "tocar")) {
#if defined(USAR_MA)
        return argc > 3 ? tocar(arq, argv[3]) : 1;
#else
        erro("dr_libs não toca: o editor usaria o SDL", -1);
        return 2;
#endif
    }
    unsigned taxa = 0;
    unsigned long long parar = 0;
    for (int i = 3; i + 1 < argc; i++) {
        if (!strcmp(argv[i], "--taxa")) taxa = (unsigned)strtoul(argv[i + 1], NULL, 10);
        if (!strcmp(argv[i], "--parar-em")) parar = strtoull(argv[i + 1], NULL, 10);
    }
    Leitor l;
    double t0 = agora();
    int r = abrir(&l, arq, taxa);
    if (r) { erro(r == -100 ? "sem conversão de taxa" : "abrir", r); return 2; }
    if (!strcmp(cmd, "info")) {
        printf("{\"biblioteca\": \"%s\", \"taxa\": %u, \"canais\": %u, \"quadros\": %llu, \"abrir_s\": %.4f}\n",
               LIB, l.taxa, l.canais, l.quadros, agora() - t0);
        fechar(&l);
        return 0;
    }
    if (argc < 4) return 1;
    FILE *f = fopen(argv[3], "wb");
    if (!f) { erro("saida", -1); fechar(&l); return 2; }
    float *buf = (float *)malloc(sizeof(float) * BLOCO * (l.canais ? l.canais : 1));
    unsigned long long total = 0, falta = ~0ULL;
    int codigo = 0;
    if (!strcmp(cmd, "buscar")) {
        if (argc < 6) return 1;
        if (buscar(&l, strtoull(argv[4], NULL, 10))) { erro("buscar", -1); codigo = 2; }
        falta = strtoull(argv[5], NULL, 10);
    }
    while (!codigo && falta) {
        unsigned long long n = falta < BLOCO ? falta : BLOCO;
        long long k = ler(&l, buf, n);
        if (k < 0) { erro("ler", (int)k); codigo = 2; break; }
        if (k == 0) break;
        fwrite(buf, sizeof(float) * l.canais, (size_t)k, f);
        total += (unsigned long long)k;
        if (falta != ~0ULL) falta -= (unsigned long long)k;
        if (parar && total >= parar) { codigo = 3; break; }
    }
    fclose(f);
    free(buf);
    if (codigo != 2)
        printf("{\"biblioteca\": \"%s\", \"taxa\": %u, \"canais\": %u, \"quadros_declarados\": %llu, "
               "\"quadros_lidos\": %llu, \"segundos\": %.4f, \"cancelado\": %s}\n",
               LIB, l.taxa, l.canais, l.quadros, total, agora() - t0, codigo == 3 ? "true" : "false");
    fechar(&l);
    return codigo;
}
