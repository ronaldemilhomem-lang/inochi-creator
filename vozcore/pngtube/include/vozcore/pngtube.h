/* Interface C do VozCore PNGTube, o módulo que dá vida a personagens PNG.
 *
 * O módulo não ouve o microfone e não conhece o motor de voz: quem usa os dois
 * entrega aqui o que o motor já reconheceu. Nenhum tipo ou exceção de C++
 * atravessa esta fronteira. */
#ifndef VOZCORE_PNGTUBE_H
#define VOZCORE_PNGTUBE_H

#include <stdint.h>

#if defined(_WIN32)
#  if defined(PNGTUBE_EXPORTAR)
#    define VP_API __declspec(dllexport)
#  else
#    define VP_API __declspec(dllimport)
#  endif
#else
#  define VP_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* Aumenta sempre que uma função ou estrutura existente muda. */
#define VP_VERSAO_ABI 1

typedef struct vp_modulo vp_modulo;

typedef enum vp_status {
    VP_OK = 0,
    VP_ARGUMENTO_INVALIDO = 1,
    VP_SEM_MEMORIA = 2,
    VP_FILA_CHEIA = 3,  /* parte dos eventos foi descartada e contada */
    VP_ERRO_DO_SISTEMA = 4
} vp_status;

typedef enum vp_tipo {
    VP_QUADRO = 1,  /* medidas de 10 ms de voz */
    VP_FONEMA = 2,  /* um som que terminou */
    VP_PALAVRA = 3  /* uma palavra ou frase cadastrada */
} vp_tipo;

typedef enum vp_entonacao {
    VP_ENTONACAO_INDEFINIDA = 0,
    VP_ENTONACAO_DESCENDO = 1,
    VP_ENTONACAO_ESTAVEL = 2,
    VP_ENTONACAO_SUBINDO = 3
} vp_entonacao;

/* Um acontecimento da voz. Cada tipo usa só os campos marcados. */
typedef struct vp_evento {
    uint32_t tipo;          /* vp_tipo */
    uint32_t palavra;       /* PALAVRA: número escolhido por quem usa o módulo */
    float volume_dbfs;      /* QUADRO */
    float frequencia_hz;    /* QUADRO: 0 sem tom */
    float inclinacao_st_s;  /* QUADRO: semitons por segundo */
    uint32_t entonacao;     /* QUADRO: vp_entonacao */
    uint32_t voz;           /* QUADRO: 1 com atividade vocal */
    uint32_t silencio;      /* QUADRO: 1 na pausa depois da fala */
    float confianca;        /* FONEMA e PALAVRA: de 0 a 1 */
    uint32_t rejeitado;     /* FONEMA: 1 quando o motor não confia no som */
    uint32_t duracao_ms;    /* FONEMA e PALAVRA */
    char som[12];           /* QUADRO e FONEMA: alfabeto fonético em UTF-8, com
                             * zero no fim; vazio quando não há */
} vp_evento;

/* O que o módulo entendeu da voz até agora. */
typedef struct vp_voz {
    uint64_t quadros;       /* recebidos desde o começo */
    uint64_t fonemas;
    uint64_t palavras;
    uint64_t descartados;   /* eventos que não couberam na fila */
    uint32_t ativa;         /* 0 depois de 500 ms sem quadros: o microfone parou */
    uint32_t falando;
    uint32_t silencio;      /* 1 na pausa depois da fala */
    uint32_t fala_ms;       /* há quanto tempo fala; 0 calado */
    uint32_t calado_ms;     /* há quanto tempo está calado; 0 falando */
    float volume_dbfs;      /* -120 com o microfone parado */
    float frequencia_hz;
    float inclinacao_st_s;
    uint32_t entonacao;
    char som[12];           /* o som de agora; vazio quando não há */
    char som_confirmado[12]; /* o último que o motor aceitou */
    float confianca_do_som;
    uint32_t palavra;       /* a última; 0 se não houve */
    float confianca_da_palavra;
    float espera_ms;        /* da entrega do evento até o uso, média recente */
    float maior_espera_ms;
} vp_voz;

VP_API uint32_t vp_versao_abi(void);
VP_API const char* vp_versao(void);

/* Atualizações por segundo, de 1 a 240. Zero cria o módulo sem thread própria:
 * ele só anda com vp_avancar, o que serve para testes e medições repetíveis. */
VP_API vp_status vp_criar(uint32_t por_segundo, vp_modulo** saida);
VP_API void vp_destruir(vp_modulo* modulo); /* aceita nulo */

/* Copia os eventos para uma fila e volta na hora: não espera pelo desenho, não
 * trava e não aloca memória. Use uma única thread. */
VP_API vp_status vp_publicar(vp_modulo* modulo, const vp_evento* eventos, uint32_t quantidade);
/* Só para o módulo criado com zero atualizações por segundo. */
VP_API vp_status vp_avancar(vp_modulo* modulo, uint32_t ms);
VP_API vp_status vp_ler_voz(vp_modulo* modulo, vp_voz* saida);

#ifdef __cplusplus
}
#endif
#endif
