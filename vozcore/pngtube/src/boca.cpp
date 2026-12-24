#include "boca.hpp"

#include <algorithm>
#include <string_view>

namespace pngtube {

void Boca::configurar(const OpcoesDaBoca& opcoes) { opcoes_ = opcoes; }

int Boca::alvo(const vp_evento& q) const noexcept {
    if (q.voz == 0 || !(q.volume_dbfs > opcoes_.volume_minimo)) return fechada;
    const std::string_view som(q.som);
    // Sem os sons, a boca bate com as sílabas: fecha nas quedas do volume.
    if (!opcoes_.fonemas || sem_som_ms_ > 500) return q.volume_dbfs < pico_ - 12 ? fechada : desconhecido;
    if (som.empty() || q.confianca < opcoes_.confianca) return desconhecido;
    const auto it = std::find_if(opcoes_.sons.begin(), opcoes_.sons.end(), [&](const SomParaVisema& s) { return s.som == som; });
    return it == opcoes_.sons.end() ? desconhecido : it->visema;
}

void Boca::receber(const vp_evento& q) noexcept {
    constexpr float quadro_ms = 10;
    pico_ = std::max(q.volume_dbfs, pico_ - 0.2F);
    sem_som_ms_ = q.voz != 0 && q.som[0] == 0 ? sem_som_ms_ + quadro_ms : 0;
    const int novo = alvo(q);
    candidato_ms_ = novo == candidato_ ? candidato_ms_ + quadro_ms : quadro_ms;
    candidato_ = novo;
    atual_ms_ += quadro_ms;
    // Abrir a boca ao começar a falar não espera: é o atraso que mais se nota.
    const bool abriu = atual_ == fechada && novo != fechada;
    // A dúvida costuma durar só a passagem de um som para outro: espera mais antes de
    // largar a forma que está na tela.
    // Já p, b e m são curtos, e lábios que não fecham são o erro que mais se vê.
    const float firme = novo == labial ? 0 : novo == desconhecido ? 3 * opcoes_.estabilidade_ms : opcoes_.estabilidade_ms;
    if (novo == atual_ || (!abriu && candidato_ms_ < firme) || atual_ms_ < opcoes_.duracao_minima_ms) return;
    atual_ = novo;
    atual_ms_ = 0;
    ++trocas_;
}

} // namespace pngtube
