#pragma once

#include <cstdint>
#include <span>

namespace vozcore {

inline constexpr float piso_dbfs = -120.0F;

struct Nivel {
    float rms_dbfs = piso_dbfs;
    float pico_dbfs = piso_dbfs;
    bool saturou = false;
    std::uint32_t invalidas = 0;
};

Nivel medir_nivel(std::span<const float> bloco) noexcept;

} // namespace vozcore
