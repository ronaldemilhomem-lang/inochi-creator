#include "desenho.hpp"

// Fora do Windows só existe o desenho pelo processador.
namespace pngtube {
std::unique_ptr<Desenhista> criar_desenhista_gpu(bool) { return nullptr; }
} // namespace pngtube
