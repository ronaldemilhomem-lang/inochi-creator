#include "conferir.hpp"

void testes_animacao();
void testes_condicoes();
void testes_desenho();
void testes_imagem();
void testes_saida();
void testes_voz();

int main() {
    testes_voz();
    testes_imagem();
    testes_animacao();
    testes_condicoes();
    testes_desenho();
    testes_saida();
    if (falhas == 0) std::puts("Todos os testes passaram.");
    return falhas == 0 ? 0 : 1;
}
