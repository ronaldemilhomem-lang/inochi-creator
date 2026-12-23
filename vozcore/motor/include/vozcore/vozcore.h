/* Interface C do motor VozCore. É o único ponto de contato com outros
 * programas; nenhum tipo ou exceção de C++ atravessa esta fronteira. */
#ifndef VOZCORE_H
#define VOZCORE_H

#include <stdint.h>

#if defined(_WIN32)
#  if defined(VOZCORE_EXPORTAR)
#    define VZ_API __declspec(dllexport)
#  else
#    define VZ_API __declspec(dllimport)
#  endif
#else
#  define VZ_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* Aumenta sempre que uma função ou estrutura existente muda. */
#define VZ_VERSAO_ABI 2

/* O motor trabalha com áudio mono a 16 kHz, em quadros de 10 ms. */
#define VZ_TAXA_INTERNA 16000
#define VZ_AMOSTRAS_POR_QUADRO 160

typedef struct vz_motor vz_motor;

typedef enum vz_status {
    VZ_OK = 0,
    VZ_ARGUMENTO_INVALIDO = 1,
    VZ_SEM_MEMORIA = 2,
    VZ_SEM_DADOS = 3,       /* ainda não há um quadro completo */
    VZ_FILA_CHEIA = 4,      /* parte do áudio foi descartada e contada */
    VZ_OCUPADO = 5,         /* a operação não combina com a captura ligada */
    VZ_NAO_DISPONIVEL = 6,  /* captura não existe neste sistema */
    VZ_ERRO_DO_SISTEMA = 7
} vz_status;

typedef enum vz_saturacao {
    VZ_SATUROU_NA_ENTRADA = 1,     /* o microfone já entregou o som cortado */
    VZ_SATUROU_NA_SENSIBILIDADE = 2 /* o ganho escolhido passou de 0 dBFS */
} vz_saturacao;

/* Um quadro de 10 ms. Níveis em dBFS, com piso de -120. */
typedef struct vz_quadro {
    uint64_t numero;          /* a partir de 0 */
    float rms_dbfs;           /* depois da sensibilidade e do corte de graves */
    float pico_dbfs;
    uint32_t saturacao;       /* soma de valores de vz_saturacao */
    uint32_t invalidas;       /* amostras NaN ou infinitas, trocadas por zero */
    uint32_t voz;             /* 1 quando há atividade vocal */
    uint32_t descontinuidade; /* 1 quando faltou áudio antes deste quadro */
    float latencia_ms;        /* da chegada do som ao fim da análise; -1 sem relógio */
    uint32_t reservado;
} vz_quadro;

typedef enum vz_filtro {
    VZ_FILTRO_DESLIGADO = 0,
    VZ_FILTRO_GRAVES = 1, /* corta abaixo de 60 Hz; não muda a voz */
    VZ_FILTRO_RUIDO = 2   /* também reduz ruído constante, em até 12 dB */
} vz_filtro;

typedef enum vz_estado_captura {
    VZ_CAPTURA_PARADA = 0,
    VZ_CAPTURA_ABRINDO = 1,
    VZ_CAPTURA_ATIVA = 2,
    VZ_CAPTURA_PAUSADA = 3,
    VZ_CAPTURA_RECONECTANDO = 4
} vz_estado_captura;

typedef struct vz_microfone {
    char id[256];   /* UTF-8 */
    char nome[256]; /* UTF-8 */
    uint32_t padrao; /* 1 para o microfone padrão do Windows */
} vz_microfone;

typedef struct vz_captura {
    uint32_t estado; /* vz_estado_captura */
    uint32_t taxa_hz;
    uint32_t canais;
    uint32_t reconexoes;
    int32_t ultimo_erro; /* HRESULT da última falha, 0 se não houve */
    uint32_t reservado;
    uint64_t descontinuidades; /* falhas de continuidade avisadas pelo Windows */
} vz_captura;

VZ_API uint32_t vz_versao_abi(void);
VZ_API const char* vz_versao(void); /* texto UTF-8, memória do motor */

/* taxa_hz é a taxa do áudio entregue a vz_alimentar, de 8000 a 192000. A
 * captura usa a taxa do microfone e ignora este valor. */
VZ_API vz_status vz_criar(uint32_t taxa_hz, vz_motor** saida);
VZ_API void vz_destruir(vz_motor* motor); /* encerra a captura; aceita nulo */

/* Ajustes, de qualquer thread, com efeito no próximo quadro. */
VZ_API vz_status vz_definir_sensibilidade(vz_motor* motor, float ganho_db); /* -20 a 40 */
VZ_API vz_status vz_definir_filtro(vz_motor* motor, uint32_t filtro); /* vz_filtro */
/* 0 aceita mais sons como voz; 3 é o mais rigoroso. */
VZ_API vz_status vz_definir_rigor_da_voz(vz_motor* motor, uint32_t rigor);

/* --- Áudio entregue pelo programa (arquivos e testes) --- */

/* Áudio mono, float de -1 a 1. Não trava nem aloca memória. Pode rodar em uma
 * thread enquanto outra chama vz_processar. */
VZ_API vz_status vz_alimentar(vz_motor* motor, const float* amostras, uint32_t quantidade);
VZ_API vz_status vz_processar(vz_motor* motor, uint32_t* quadros);

/* --- Captura do microfone --- */

/* Escreve até `maximo` microfones e informa em `total` quantos existem. */
VZ_API vz_status vz_listar_microfones(vz_microfone* saida, uint32_t maximo, uint32_t* total);
/* id nulo ou vazio segue o microfone padrão, mesmo quando ele muda. O motor
 * processa o áudio sozinho e se reconecta quando o microfone volta. */
VZ_API vz_status vz_iniciar_captura(vz_motor* motor, const char* id);
VZ_API vz_status vz_pausar_captura(vz_motor* motor, uint32_t pausar); /* solta o microfone */
VZ_API vz_status vz_parar_captura(vz_motor* motor);
VZ_API vz_status vz_estado_da_captura(const vz_motor* motor, vz_captura* saida);

/* --- Resultados, sempre lidos por uma única thread --- */

/* Retira os quadros prontos, do mais antigo ao mais novo. A fila guarda cerca
 * de 10 s; quando enche, os quadros novos são descartados e contados. */
VZ_API vz_status vz_ler_quadros(vz_motor* motor, vz_quadro* saida, uint32_t maximo,
                                uint32_t* lidos);
VZ_API uint64_t vz_amostras_descartadas(const vz_motor* motor); /* a 16 kHz */
VZ_API uint64_t vz_quadros_descartados(const vz_motor* motor);

#ifdef __cplusplus
}
#endif
#endif
