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
#define VP_VERSAO_ABI 5

typedef struct vp_modulo vp_modulo;

typedef enum vp_status {
    VP_OK = 0,
    VP_ARGUMENTO_INVALIDO = 1,
    VP_SEM_MEMORIA = 2,
    VP_FILA_CHEIA = 3,  /* parte dos eventos foi descartada e contada */
    VP_ERRO_DO_SISTEMA = 4,
    VP_SEM_DADOS = 5,       /* nada novo para ler */
    VP_CENA_INVALIDA = 6,   /* o JSON não descreve um personagem */
    VP_NAO_ABRE = 7,        /* o arquivo não existe ou não pode ser lido */
    VP_NAO_E_PNG = 8,
    VP_GRANDE_DEMAIS = 9,   /* passa de 8192 por lado, 40 milhões de pontos ou 64 MB */
    VP_DANIFICADA = 10      /* o PNG está cortado ou estragado */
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
    uint32_t silencio;      /* QUADRO: 1 na pausa depois da fala.
                             * PALAVRA: 1 quando dita sozinha, entre dois silêncios */
    float confianca;        /* de 0 a 1; em QUADRO, a de `som` */
    uint32_t rejeitado;     /* FONEMA: 1 quando o motor não confia no som.
                             * PALAVRA: 1 quando dita no meio da fala, abaixo da certeza geral;
                             * só serve a comandos que pedem menos de 0,5 */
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

/* --- Imagens --- */

typedef struct vp_imagem {
    uint32_t largura, altura;
    uint32_t transparente; /* 1 quando algum ponto não é opaco */
    uint32_t vazia;        /* 1 quando não há nada para ver */
    uint32_t x, y, w, h;   /* a parte que aparece */
} vp_imagem;

/* Confere um PNG por inteiro, sem guardar nada. Caminho em UTF-8. Não precisa de um
 * módulo e pode rodar em qualquer thread. */
VP_API vp_status vp_examinar_imagem(const char* caminho, vp_imagem* saida);

/* --- Personagem --- */

typedef struct vp_carga {
    uint32_t usadas;     /* imagens que o personagem mostra em algum momento */
    uint32_t lidas;      /* as que precisaram ser lidas do disco agora */
    uint32_t falhas;     /* as que não abriram; o resto do personagem funciona */
    uint32_t primeira_falha; /* posição na lista de imagens */
    uint32_t motivo;     /* vp_status da primeira falha */
    uint32_t adiadas;    /* passam do limite de memória: são lidas pouco antes de aparecer */
    uint64_t bytes;      /* memória das imagens em uso */
} vp_carga;

/* Troca o personagem. O JSON, em UTF-8, está descrito em docs/pngtube.md. As imagens
 * são lidas na thread de quem chama; o personagem anterior continua até lá. Texto nulo
 * tira o personagem. `carga` pode ser nula. */
VP_API vp_status vp_carregar(vp_modulo* modulo, const char* json, uint32_t bytes, vp_carga* carga);

typedef enum vp_modo {
    VP_MODO_AUTOMATICO = 0, /* placa de vídeo, ou processador quando não há */
    VP_MODO_CPU = 1,
    VP_MODO_GPU_IMITADA = 2 /* aceita a placa que o Windows imita; só para testes */
} vp_modo;

typedef struct vp_desenho {
    uint32_t largura, altura;  /* da imagem final; 0 usa o tamanho do personagem */
    uint32_t por_segundo;      /* 15, 30, 60... Sem efeito em um módulo sem thread */
    uint32_t modo;             /* vp_modo */
    uint32_t memoria_mb;       /* imagens guardadas além das que estão em uso */
    /* A tela em que o personagem é posto, nas medidas dele: inteiro, no meio e no chão. É o
     * tamanho que o OBS vê, então a mesma tela mantém o lugar na cena com outro personagem.
     * 0 usa a do personagem. */
    uint32_t tela_largura, tela_altura;
} vp_desenho;

VP_API vp_status vp_definir_desenho(vp_modulo* modulo, const vp_desenho* desenho);
/* vp_carregar e vp_definir_desenho de uma vez: o personagem anterior continua como estava, no
 * tamanho dele, até o novo estar pronto. */
VP_API vp_status vp_carregar_com_desenho(vp_modulo* modulo, const char* json, uint32_t bytes, const vp_desenho* desenho, vp_carga* carga);
/* Congela as animações; a voz continua sendo ouvida. */
VP_API vp_status vp_pausar(vp_modulo* modulo, uint32_t pausar);

/* Posições nas listas do JSON. Executar um comando à mão não confere a confiança nem
 * o intervalo. */
VP_API vp_status vp_executar_comando(vp_modulo* modulo, uint32_t comando);
VP_API vp_status vp_ativar_expressao(vp_modulo* modulo, uint32_t expressao);
VP_API vp_status vp_cancelar_expressao(vp_modulo* modulo, int32_t expressao); /* -1 cancela todas */

/* Mostra esta expressão até ser trocada por outra ou solta com -1, na frente das demais e sem
 * contar a duração. Serve para a pessoa ver com calma enquanto monta o personagem. */
VP_API vp_status vp_segurar_expressao(vp_modulo* modulo, int32_t expressao);

/* O botão de uma expressão: ela fica, sem contar a duração, até o botão dela ou o de outra ser
 * apertado. O que a voz chama ainda aparece por cima, e no fim esta volta. -1 só solta. */
VP_API vp_status vp_trocar_expressao(vp_modulo* modulo, int32_t expressao);

/* Avisa que uma tecla foi apertada, com o número usado nas condições do JSON. */
VP_API vp_status vp_apertar_tecla(vp_modulo* modulo, uint32_t tecla);
/* Pisca uma vez, mesmo onde a piscada automática está desligada. */
VP_API vp_status vp_piscar(vp_modulo* modulo);

/* O andamento das expressões, na ordem do JSON. Em cada marca: bit 0, está valendo; bit 1, a
 * condição de começar vale; bit 2, a de terminar vale; bit 3, ficou pelo botão; bits 8 a 15, quantas esperam na fila.
 * `quantidade` entra com o espaço em `marcas` e sai com quantas expressões há. */
VP_API vp_status vp_ler_expressoes(vp_modulo* modulo, uint32_t* marcas, uint32_t* quantidade);

/* --- Prévia --- */

/* Pede uma cópia do que é desenhado, deste tamanho. Zero para de copiar. */
VP_API vp_status vp_pedir_previa(vp_modulo* modulo, uint32_t largura, uint32_t altura);
/* Pontos BGRA, com a cor já multiplicada pelo alfa. `numero` entra com o da última
 * prévia lida; se não há outra mais nova, devolve VP_SEM_DADOS. */
VP_API vp_status vp_ler_previa(vp_modulo* modulo, uint8_t* pontos, uint32_t bytes, uint32_t* largura,
                               uint32_t* altura, uint64_t* numero);

/* --- Andamento --- */

typedef struct vp_estado {
    uint64_t desenhados;    /* instantes desenhados */
    uint64_t repetidos;     /* nada mudou, então não foi preciso desenhar */
    uint64_t atrasados;     /* instantes pulados por falta de tempo */
    uint64_t bytes;         /* imagens e telas em uso */
    float por_segundo;      /* atualizações no último segundo */
    float desenho_ms;       /* tempo de processador por desenho, média recente */
    float maior_desenho_ms;
    uint32_t usa_gpu;
    uint32_t recuperacoes;  /* vezes em que a placa falhou e o desenho recomeçou */
    uint32_t visema;        /* a forma da boca agora */
    int32_t expressao;      /* a que manda agora; -1 se nenhuma */
    int32_t ultimo_comando; /* -1 se nenhum */
    uint64_t comandos;      /* executados */
    uint64_t sem_confianca; /* palavras de comandos ouvidas com pouca confiança */
    uint64_t cedo_demais;   /* repetidas antes do intervalo mínimo */
    uint64_t no_meio;       /* no meio da fala, para um comando que só vale sozinho */
    uint64_t sem_condicao;  /* palavra certa, mas a condição do comando não valia */
    uint64_t trocas_da_boca;
    char placa[128];        /* o que desenha, em UTF-8 */
} vp_estado;

VP_API vp_status vp_ler_estado(vp_modulo* modulo, vp_estado* saida);

/* --- Saída para o OBS --- */

typedef struct vp_saida {
    uint32_t ligada;       /* 0 quando não foi pedida ou o Windows não deixou criar */
    uint32_t ocupada;      /* 1 quando outro VozCore já está enviando */
    uint32_t recebendo;    /* 1 com alguma fonte mostrando o personagem */
    uint32_t meio;         /* 0 nenhum, 1 pela memória, 2 direto pela placa de vídeo */
    uint32_t largura, altura;
    uint64_t enviados;
} vp_saida;

/* Entrega o personagem ao plugin do OBS por uma memória com este nome, de até 60 letras
 * sem acento, números ou hífens. Nulo desliga. O protocolo está em vozcore/saida.hpp.
 * Sem ninguém mostrando o personagem e sem prévia, nada é desenhado. */
VP_API vp_status vp_definir_saida(vp_modulo* modulo, const char* nome);
VP_API vp_status vp_ler_saida(vp_modulo* modulo, vp_saida* saida);

#ifdef __cplusplus
}
#endif
#endif
