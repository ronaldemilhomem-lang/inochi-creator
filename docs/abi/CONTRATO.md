# Contrato da ABI C do InochiVTuber — versão 1

Este contrato vale para todo módulo C ou C++ chamado em processo pelo núcleo em D. Ele
foi definido na P03, com um módulo piloto e testes de ida e volta em
`pilotos/p03-abi/`. O cabeçalho comum é `native/include/ivt/abi.h`
(`IVT_ABI_CONTRACT_VERSION 1`).

Processos auxiliares (Rust, Python, rastreamento fora do processo) ficam fora deste
contrato. Eles terão protocolo, limites, timeout e recuperação próprios, definidos na
P11 (auditoria C04).

Cada regra indica o teste que a verifica: `T..` e `L..` são casos da suíte D, e `M..` é
a mutação que prova que o teste consegue falhar (`tools/abi_pilot_mutations.py`).

## 1. Tipos

- Na fronteira só entram tipos de largura fixa (`int32_t`, `uint32_t`, `uint64_t`,
  `float`, `double`), `char` em UTF-8 e ponteiros. Não entram `bool`, `size_t`, `long`,
  `enum` C como tipo, classes, STL, referências C++ nem exceções.
- Enumerações são `int32_t` com `#define`. Tamanhos e contagens são `uint64_t`.
- A ABI é somente 64 bits (`static_assert(sizeof(void*) == 8)`).
- Toda `struct` pública tem `sizeof` e `offsetof` conferidos em C11, C++ e D
  (`static_assert` nos três), sem preenchimento implícito.
- O cabeçalho público compila como C11 puro (alvo `ivt_piloto_cabecalho_c`).

## 2. Nomes e exportação

- Prefixo `ivt_<modulo>_`, com ligação C (`extern "C"`), convenção `IVT_CALL`
  (`__cdecl`) e declaração `noexcept` em C++.
- A tabela de exports contém **somente** as funções do cabeçalho:
  - Windows: `__declspec(dllexport)`.
  - Linux: visibilidade oculta **e** version script.

  Só a visibilidade não basta. O piloto vazava
  `std::vector<float>::_M_fill_assign`, porque o `namespace std` da libstdc++ tem
  visibilidade padrão.
- `tools/abi_pilot.py` compara os exports com o cabeçalho, sem extras e sem faltas.
- Constantes e lista de funções do lado D são comparadas com os cabeçalhos C (coerência
  C/D no relatório).

## 3. Versão

- `uint32_t ivt_<m>_abi_version(void)` tem assinatura congelada para sempre. Os 16 bits
  altos são a versão maior (mudança incompatível) e os 16 baixos a menor (só acréscimos).
- O carregador chama essa função **antes** de resolver qualquer outro símbolo:
  - Maior diferente: o módulo é recusado e nada é ligado (L02, M15).
  - Menor abaixo do exigido: o módulo é recusado.
  - Algum símbolo faltando: tudo é desligado e os nomes faltantes são informados (L03).
- Estruturas de entrada começam com `uint32_t struct_size`:
  - Tamanho abaixo do mínimo da versão: `IVT_ERR_INVALID_ARGUMENT`.
  - Tamanho maior (chamador mais novo): aceito só se os bytes desconhecidos forem zero;
    caso contrário, `IVT_ERR_UNSUPPORTED` (T03, M12).
- Flags desconhecidas: `IVT_ERR_UNSUPPORTED`.

## 4. Handles opacos

- `ivt_<m>_create(config, &out)`:
  - `config` NULL significa padrões.
  - Em falha, `*out = NULL` (T03).
- `ivt_<m>_destroy(handle)` aceita NULL. Não pode ser chamado enquanto outra thread usa
  o handle.
- O conteúdo do handle nunca é conhecido pelo chamador.

## 5. Erros

| Código | Nome | Uso |
|---:|---|---|
| 0 | `IVT_OK` | sucesso |
| 1 | `IVT_ERR_INVALID_ARGUMENT` | ponteiro nulo, domínio, UTF-8 inválido, sobreposição |
| 2 | `IVT_ERR_BUFFER_TOO_SMALL` | capacidade insuficiente; tamanho necessário informado |
| 3 | `IVT_ERR_OUT_OF_MEMORY` | alocação falhou no módulo |
| 4 | `IVT_ERR_CANCELLED` | cancelamento atendido |
| 5 | `IVT_ERR_LIMIT_EXCEEDED` | acima de limite documentado |
| 6 | `IVT_ERR_UNSUPPORTED` | flag, campo futuro ou recurso não atendido |
| 7 | `IVT_ERR_BUSY` | handle já em uso (concorrente ou reentrante) |
| 8 | `IVT_ERR_INTERNAL` | exceção contida ou invariante violada |

- Os códigos 1–63 são comuns; de 64 em diante, cada módulo define os seus.
- A mensagem é guardada **por thread** e lida com `ivt_<m>_last_error(buf, cap, &needed)`
  (T08, M05):
  - É diagnóstico em UTF-8; a interface traduz o **código**, não a mensagem.
  - Ler a mensagem não a altera.
  - Toda função que retorna `ivt_status` limpa a mensagem ao começar e ao terminar com
    sucesso. Uma falha reentrante dentro de um callback não sobrevive ao sucesso da
    operação externa (T09, M06).

## 6. Memória e propriedade

- **Entradas** são emprestadas só durante a chamada. O módulo não guarda ponteiros do
  chamador; memória do GC D nunca fica retida no lado C/C++.
- **Saída no buffer do chamador**:
  - A capacidade é explícita e a unidade vem documentada: vértices, floats ou bytes.
  - Funciona em duas chamadas: com capacidade insuficiente, a função retorna
    `IVT_ERR_BUFFER_TOO_SMALL`, informa o tamanho e **não escreve nada** (T04, T05, M02).
  - Texto de saída termina em NUL, e o tamanho informado inclui o NUL.
- **Saída alocada pelo módulo**:
  - Vem como handle opaco de buffer, com acesso por função e liberação pela função
    `ivt_<m>_buffer_free` **do próprio módulo**. Nunca se usa `free`/`delete` do chamador.
  - O buffer pertence ao chamador e sobrevive ao handle que o produziu (T06).
  - Em falha, o ponteiro de saída recebe NULL (T06, M03).
- **Nenhum objeto vaza**, nem em caminho de exceção. O piloto conta handles e buffers
  vivos (T02–T12, M04), e o LeakSanitizer confirma no Linux.
- **CRT no Windows**:
  - Biblioteca estática ligada no executável usa o mesmo CRT do executável. Hoje é o
    dinâmico (`/MD`), porque o LDC compila com `-mscrtlib=msvcrt`.
  - DLL pode usar CRT próprio (`/MT`), porque nenhuma memória troca de dono pela
    fronteira. O piloto usa `/MT` na DLL justamente para provar isso.
  - O editor atual viola a primeira regra: o cimgui `static_staticCRT` (`/MT`) é ligado
    num `.exe` `/MD`, com aviso `LNK4098` no build da A05. Ver ADR-005.
- O GC do D pode coletar durante um callback sem afetar a operação em curso (T12).
  Orçamento de pausas e uso de `@nogc` ficam para A05/Q12 da auditoria.

## 7. Exceções e unwind

- No módulo C++, toda função exportada é `noexcept`, e seu corpo passa por `guard()`.
  Ele converte `Failure` (erro esperado com código), `std::bad_alloc`,
  `std::exception` e `...` em `ivt_status` (T07, M09).
- Recursos internos usam RAII, então uma exceção no meio da operação libera tudo (T07).
- Callbacks do D para o C são `extern(C) nothrow`. O trampolim captura `Throwable`,
  devolve "cancelar" ao módulo e relança a exceção **do lado D**, depois do retorno
  (T10, M14).
- Nenhuma exceção C++ ou D atravessa a fronteira.

## 8. Threads, reentrância e callbacks

- Cada função documenta sua segurança entre threads. O padrão é:
  - Funções globais (`abi_version`, `last_error`, contadores) são seguras.
  - Cada handle atende uma operação por vez. Uma segunda chamada, de outra thread ou
    reentrante a partir de um callback, recebe `IVT_ERR_BUSY` em vez de comportamento
    indefinido (T09, T11, M01).
  - `ivt_<m>_cancel` é a única função de handle segura durante uma operação em curso.
- Callbacks são síncronos e rodam na thread que chamou o módulo. Por isso nunca exigem
  registrar threads no runtime D.
- Um módulo que crie threads próprias não pode chamar código D a partir delas sem
  decisão documentada.

## 9. Cancelamento

- É cooperativo. O pedido de `cancel` fica pendente e é consumido pela próxima operação
  cancelável, mesmo que chegue antes do início, então nenhum pedido se perde.
- O callback de progresso pode devolver `IVT_PROGRESS_CANCEL`.
- Operação cancelada não entrega resultado parcial (T09, M07).

## 10. Limites e valores

- Todos os limites ficam no cabeçalho.
- Excesso é recusado com `IVT_ERR_LIMIT_EXCEEDED` **antes** de alocar, com
  verificação de overflow do tamanho do resultado (T03, T06, M13).
- Geometria recusa NaN e infinito (T05, M11) e recusa sobreposição parcial entre
  entrada e saída. Saída idêntica à entrada (operação no lugar) é permitida quando
  documentada (T05, M10).
- A transformação afim recusa também o resultado que ultrapassa `float32` finito,
  mesmo com entradas finitas: `IVT_ERR_LIMIT_EXCEEDED`, sem escrita parcial e sem
  alterar a entrada na operação no lugar (T05, IN14/IN15, M16/M17). Valores extremos
  com resultado finito continuam aceitos, sem clamp (IN16). A validação ocorre em
  uma passagem anterior à escrita, sem buffer adicional; seu custo fica para P19.
- Texto: UTF-8 estrito com comprimento explícito, sem NUL interno e com limite de bytes
  (T04, M08).

## 11. Carregamento

- **Estático**: para módulos do núcleo, como o cimgui. O módulo fica no `.exe` e não há
  como faltar.
- **Dinâmico**: para módulos opcionais (PSD, rastreamento local, exportadores). Se o
  módulo estiver ausente ou incompatível, o editor continua sem a função e mostra o
  motivo (L01–L03).
- Nomes de arquivo são resolvidos **na pasta do executável**, sem busca no diretório
  atual nem no `PATH`.
- Caminhos são Unicode: o usuário pode ter acentos no nome da pasta (L04, L05).
- A escolha entre o carregador próprio e o `bindbc-loader` está no ADR-005, com os
  resultados do Windows.

## 12. Verificação exigida de todo módulo novo

1. Cabeçalho C11 compilando sem avisos; C++ com `/W4 /WX` e `-Wall -Wextra -Werror`.
2. Coerência C/D e exports exatos (`tools/abi_pilot.py` ou equivalente do módulo).
3. Testes de versão, buffers, propriedade, erros, exceções, cancelamento, concorrência
   e callback, nos dois modos de ligação que o módulo usar, em Windows x64 e Linux.
4. ASan, UBSan e LSan no Linux, com supressões justificadas uma a uma.
5. Mutações das regras acima, todas detectadas.

Mudanças neste contrato aumentam `IVT_ABI_CONTRACT_VERSION` e exigem novo ADR.
