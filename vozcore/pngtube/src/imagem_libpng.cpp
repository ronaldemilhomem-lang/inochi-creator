// Só para desenvolver e testar fora do Windows. O programa entregue usa o WIC.
#include "imagem.hpp"

#include <png.h>

namespace pngtube {

bool decodificar(std::span<const std::uint8_t> dados, int largura, int altura, Pontos& saida) {
    png_image i{};
    i.version = PNG_IMAGE_VERSION;
    if (png_image_begin_read_from_memory(&i, dados.data(), dados.size()) == 0) return false;
    if (static_cast<int>(i.width) != largura || static_cast<int>(i.height) != altura) {
        png_image_free(&i);
        return false;
    }
    i.format = PNG_FORMAT_BGRA;
    saida.largura = largura;
    saida.altura = altura;
    saida.p.resize(static_cast<std::size_t>(largura) * static_cast<std::size_t>(altura));
    return png_image_finish_read(&i, nullptr, saida.p.data(), 0, nullptr) != 0;
}

} // namespace pngtube
