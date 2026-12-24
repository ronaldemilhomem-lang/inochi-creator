#pragma once

#include "reconhecedor.hpp"
#include "vozcore/vozcore.h"

#include <cstdint>
#include <memory>
#include <span>
#include <vector>

namespace vozcore {

// Confere uma gravação e extrai a amostra. `media` é a média de MFCC que o motor
// já aprendeu desta pessoa e deste microfone; sem ela, vale a do modelo.
vz_qualidade avaliar_gravacao(std::shared_ptr<const ModeloFonetico> modelo, std::span<const float> audio, bool curta,
                              const std::vector<float>& media, std::uint32_t vistos, Amostra& amostra);

} // namespace vozcore
