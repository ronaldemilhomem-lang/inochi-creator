// Fora do Windows o motor compila só para testes: não há captura.
#include "captura.hpp"

namespace vozcore {

vz_status listar_microfones(std::vector<vz_microfone>& saida) {
    saida.clear();
    return VZ_NAO_DISPONIVEL;
}
bool captura_disponivel() noexcept { return false; }
AbrirFonte abrir_microfone(std::string) { return {}; }
PrioridadeDeAudio::PrioridadeDeAudio() noexcept = default;
PrioridadeDeAudio::~PrioridadeDeAudio() = default;

} // namespace vozcore
