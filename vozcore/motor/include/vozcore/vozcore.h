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
#define VZ_VERSAO_ABI 8

/* O motor trabalha com áudio mono a 16 kHz, em quadros de 10 ms. */
#define VZ_TAXA_INTERNA 16000
#define VZ_AMOSTRAS_POR_QUADRO 160
#define VZ_FAIXAS 128      /* faixas do espectro, de 62,5 Hz cada */
#define VZ_HARMONICOS 8

typedef struct vz_motor vz_motor;

typedef enum vz_status {
    VZ_OK = 0,
    VZ_ARGUMENTO_INVALIDO = 1,
    VZ_SEM_MEMORIA = 2,
    VZ_SEM_DADOS = 3,       /* ainda não há um quadro completo */
    VZ_FILA_CHEIA = 4,      /* parte do áudio foi descartada e contada */
    VZ_OCUPADO = 5,         /* a operação não combina com a captura ligada */
    VZ_NAO_DISPONIVEL = 6,  /* captura não existe neste sistema */
    VZ_ERRO_DO_SISTEMA = 7,
    VZ_ARQUIVO_INVALIDO = 8
} vz_status;

typedef enum vz_saturacao {
    VZ_SATUROU_NA_ENTRADA = 1,     /* o microfone já entregou o som cortado */
    VZ_SATUROU_NA_SENSIBILIDADE = 2 /* o ganho escolhido passou de 0 dBFS */
} vz_saturacao;

typedef enum vz_som {
    VZ_SOM_SILENCIO = 0,
    VZ_SOM_VOZEADO = 1,    /* com vibração das pregas vocais: vogais, m, z, b... */
    VZ_SOM_NAO_VOZEADO = 2 /* s, f, x, p, t, k... */
} vz_som;

typedef enum vz_entonacao {
    VZ_ENTONACAO_INDEFINIDA = 0, /* menos de 150 ms de som vozeado */
    VZ_ENTONACAO_DESCENDO = 1,
    VZ_ENTONACAO_ESTAVEL = 2,
    VZ_ENTONACAO_SUBINDO = 3
} vz_entonacao;

/* Um quadro de 10 ms. Níveis em dBFS, com piso de -120. */
typedef struct vz_quadro {
    uint64_t numero;          /* a partir de 0 */
    float rms_dbfs;           /* depois da sensibilidade e do corte de graves */
    float pico_dbfs;
    uint32_t saturacao;       /* soma de valores de vz_saturacao */
    uint32_t invalidas;       /* amostras NaN, infinitas ou acima de 100, trocadas por zero */
    uint32_t voz;             /* 1 quando há atividade vocal */
    uint32_t descontinuidade; /* 1 quando faltou áudio antes deste quadro */
    float latencia_ms;        /* da chegada do som ao fim da análise; -1 sem relógio */

    /* Análise acústica. A frequência usa os últimos 42 ms e os formantes, os
     * últimos 50 ms; os dois valem 0 fora de sons vozeados. */
    float onda_min;           /* menor e maior amostra, para desenhar a onda */
    float onda_max;
    float f0_hz;              /* frequência fundamental, de 60 a 600 Hz */
    float periodicidade;      /* de 0 a 1 */
    float hnr_db;             /* harmônicos em relação ao ruído da voz */
    float formante_hz[3];
    float formante_largura_hz[3];
    float harmonico_db[VZ_HARMONICOS];
    float centroide_hz;       /* timbre: centro de gravidade do espectro */
    float corte_85_hz;        /* timbre: abaixo daqui estão 85% da energia */
    float planura;            /* timbre: perto de 0 é tom, perto de 1 é chiado */
    float inclinacao_st_s;    /* semitons por segundo nos últimos 300 ms */
    uint32_t entonacao;       /* vz_entonacao */
    uint32_t som;             /* vz_som */
    uint32_t duracao_ms;      /* há quanto tempo o som atual dura */
    uint32_t em_pausa;        /* 1 depois de 200 ms de silêncio após a fala */
    uint32_t ultima_pausa_ms;
    float espectro_db[VZ_FAIXAS]; /* 0 dB equivale a um seno de amplitude 1 */
    uint32_t fonema;          /* som de 160 ms atrás; 0 em silêncio ou sem modelo */
    uint32_t palpite;         /* som de 70 ms atrás; mais cedo que `fonema`, e erra um pouco mais */
    float confianca_do_palpite; /* de 0 a 1 */
} vz_quadro;

/* Um fonema que terminou. É um som, não uma letra: veja vz_pronunciar. */
typedef struct vz_fonema {
    uint64_t inicio;          /* número do quadro em que começou */
    uint32_t duracao_ms;
    uint32_t codigo;          /* de 1 a vz_total_de_fonemas() - 1 */
    uint32_t anterior;        /* de qual som veio a transição; 0 é silêncio */
    uint32_t alternativa;     /* segundo som mais provável */
    float confianca;          /* chance estimada de estar certo, de 0 a 1 */
    uint32_t rejeitado;       /* 1 quando a confiança ficou abaixo do mínimo */
} vz_fonema;

/* Uma palavra ou sílaba cadastrada que foi ouvida. */
typedef struct vz_palavra {
    uint64_t inicio;     /* número do quadro */
    uint32_t id;         /* o que foi dado em vz_cadastrar_palavra */
    uint32_t duracao_ms;
    float confianca;     /* de 0 a 1 */
    uint32_t segunda;    /* outra palavra parecida que disputou o trecho; 0 se não houve */
    uint32_t isolada;    /* 1 quando dita sozinha, entre dois silêncios */
    uint32_t reservado;
} vz_palavra;

typedef enum vz_problema {
    VZ_GRAVACAO_SEM_VOZ = 1,
    VZ_GRAVACAO_CURTA = 2,
    VZ_GRAVACAO_LONGA = 4,
    VZ_GRAVACAO_COM_RUIDO = 8,   /* voz a menos de 15 dB do fundo */
    VZ_GRAVACAO_SATURADA = 16,
    VZ_GRAVACAO_CORTADA = 32     /* a voz encosta no começo ou no fim */
} vz_problema;

typedef struct vz_qualidade {
    uint32_t problemas;    /* soma de valores de vz_problema; 0 quando serve */
    uint32_t inicio_ms;    /* trecho com voz */
    uint32_t duracao_ms;
    float voz_dbfs;
    float acima_do_ruido_db;
} vz_qualidade;

/* O quanto uma amostra soa como a pronúncia pedida. Zero é o melhor. */
typedef struct vz_conferencia {
    float nota;    /* média dos sons, de -8 a 0 */
    float pior;    /* o som menos parecido, de -8 a 0 */
    uint32_t sons; /* fonemas da forma escolhida */
} vz_conferencia;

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

/* --- Reconhecimento de fonemas --- */

/* Caminho em UTF-8. Só com a captura desligada. Sem modelo, o resto funciona. */
VZ_API vz_status vz_carregar_modelo(vz_motor* motor, const char* caminho);
/* Abaixo dela o som sai marcado como rejeitado. O padrão é 0,5. */
VZ_API vz_status vz_definir_confianca_minima(vz_motor* motor, float minima);
VZ_API uint32_t vz_total_de_fonemas(void);
VZ_API const char* vz_simbolo_do_fonema(uint32_t codigo); /* alfabeto fonético, UTF-8 */
VZ_API const char* vz_classe_do_fonema(uint32_t codigo);  /* em português, UTF-8 */
/* Escreve como uma palavra em português costuma soar: "chá" vira "ʃ a". */
VZ_API vz_status vz_pronunciar(const char* palavra, char* saida, uint32_t tamanho);

/* --- Palavras e sílabas cadastradas ---
 *
 * Uma pronúncia é escrita em português comum; formas diferentes são separadas
 * por vírgula ("você, ocê"). Um fonema direto vai entre barras ("/ʃ/").
 *
 * Uma amostra é o resultado de vz_avaliar_gravacao: números que descrevem o som,
 * de tamanho variável, dos quais não dá para reconstruir a voz com fidelidade. */

/* `amostras` traz todas em sequência; `tamanhos`, quantos números há em cada. Pode ser
 * chamada com a captura ligada. Repetir o id substitui a palavra. */
VZ_API vz_status vz_cadastrar_palavra(vz_motor* motor, uint32_t id, const char* pronuncia,
                                      const float* amostras, const uint32_t* tamanhos,
                                      uint32_t quantidade);
VZ_API vz_status vz_remover_palavra(vz_motor* motor, uint32_t id);
/* Abaixo dela a palavra não é informada. O padrão é 0,7. */
VZ_API vz_status vz_definir_confianca_das_palavras(vz_motor* motor, float minima);

/* --- Treinamento com a voz da pessoa --- */

/* Liga ou desliga uma cópia do áudio a 16 kHz, só em memória, para gravar uma
 * amostra. Começa desligada; ligar de novo descarta o que sobrou. */
VZ_API vz_status vz_gravar(vz_motor* motor, uint32_t ligar);
VZ_API vz_status vz_ler_gravacao(vz_motor* motor, float* saida, uint32_t maximo, uint32_t* lidos);
/* Confere uma gravação a 16 kHz e extrai a amostra. `curta` é 1 para um som ou uma
 * sílaba. Quando há problema, devolve VZ_OK e `total` igual a 0. */
VZ_API vz_status vz_avaliar_gravacao(vz_motor* motor, const float* audio, uint32_t quantidade,
                                     uint32_t curta, vz_qualidade* qualidade, float* amostra,
                                     uint32_t maximo, uint32_t* total);
/* Refaz a adaptação do modelo com todos os exemplos dados, sempre a partir do
 * modelo original. Leva frações de segundo. Quantidade 0 volta ao original. */
VZ_API vz_status vz_adaptar(vz_motor* motor, const char* const* pronuncias, const float* amostras,
                            const uint32_t* tamanhos, uint32_t quantidade);
/* O modelo adaptado, para guardar e usar de novo sem repetir a conta. Só vale com o
 * mesmo arquivo de modelo. Com `saida` nula, só informa o tamanho em `total`. */
VZ_API vz_status vz_ler_adaptacao(vz_motor* motor, float* saida, uint32_t maximo, uint32_t* total);
VZ_API vz_status vz_usar_adaptacao(vz_motor* motor, const float* dados, uint32_t quantidade);
/* Confere uma amostra com o modelo original (`medias` nula) ou com uma adaptação
 * guardada, sem mexer no que está em uso. VZ_SEM_DADOS quando o som não cabe na
 * pronúncia. */
VZ_API vz_status vz_conferir_amostra(vz_motor* motor, const float* medias, uint32_t quantas, const char* pronuncia,
                                     const float* amostra, uint32_t tamanho, vz_conferencia* saida);
/* Diferença entre duas amostras. Repetições da mesma palavra pela mesma pessoa ficam
 * perto de 1; infinito quando uma dura mais que o dobro da outra. */
VZ_API vz_status vz_comparar_amostras(vz_motor* motor, const float* a, uint32_t tamanho_a, const float* b,
                                      uint32_t tamanho_b, float* distancia);

/* --- Resultados, sempre lidos por uma única thread --- */

/* Retira os quadros prontos, do mais antigo ao mais novo. A fila guarda cerca
 * de 10 s; quando enche, os quadros novos são descartados e contados. */
VZ_API vz_status vz_ler_quadros(vz_motor* motor, vz_quadro* saida, uint32_t maximo,
                                uint32_t* lidos);
VZ_API vz_status vz_ler_fonemas(vz_motor* motor, vz_fonema* saida, uint32_t maximo,
                                uint32_t* lidos);
VZ_API vz_status vz_ler_palavras(vz_motor* motor, vz_palavra* saida, uint32_t maximo,
                                 uint32_t* lidos);
VZ_API uint64_t vz_amostras_descartadas(const vz_motor* motor); /* a 16 kHz */
/* Quadros, fonemas e palavras que não couberam porque ninguém os retirou a tempo. */
VZ_API uint64_t vz_quadros_descartados(const vz_motor* motor);

#ifdef __cplusplus
}
#endif
#endif
