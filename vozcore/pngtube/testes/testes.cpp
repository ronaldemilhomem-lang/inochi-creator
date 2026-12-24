#include "conferir.hpp"

void testes_voz();

int main() {
    testes_voz();
    if (falhas == 0) std::puts("Todos os testes passaram.");
    return falhas == 0 ? 0 : 1;
}
