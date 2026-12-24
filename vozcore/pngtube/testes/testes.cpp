#include "conferir.hpp"

void testes_animacao();
void testes_desenho();
void testes_imagem();
void testes_voz();

int main() {
    testes_voz();
    testes_imagem();
    testes_animacao();
    testes_desenho();
    if (falhas == 0) std::puts("Todos os testes passaram.");
    return falhas == 0 ? 0 : 1;
}
