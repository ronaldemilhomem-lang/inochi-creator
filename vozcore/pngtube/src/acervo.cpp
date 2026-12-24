#include "acervo.hpp"

#include <algorithm>
#include <cstdio>

namespace pngtube {
namespace {

// O maior tamanho em que cada imagem aparece, somando as camadas que a usam.
std::vector<float> maiores_escalas(const Cena& cena) {
    std::vector<float> por_imagem(cena.imagens.size(), 0), por_camada(cena.camadas.size(), 0);
    const auto usar = [&](int sequencia, float escala) {
        if (sequencia < 0) return;
        for (const int i : cena.sequencias[static_cast<std::size_t>(sequencia)].imagens) {
            auto& e = por_imagem[static_cast<std::size_t>(i)];
            e = std::max(e, escala * cena.imagens[static_cast<std::size_t>(i)].lugar.maior_escala());
        }
    };
    for (const int camada : cena.ordem) { // o pai vem antes, mesmo que seja desenhado depois
        const auto k = static_cast<std::size_t>(camada);
        const auto& c = cena.camadas[k];
        por_camada[k] = c.escala * (c.pai >= 0 ? por_camada[static_cast<std::size_t>(c.pai)] : 1);
        for (const int s : {c.silencio, c.fala, c.piscada, c.piscada_falando}) usar(s, por_camada[k]);
        for (const int s : c.boca) usar(s, por_camada[k]);
    }
    for (const auto& e : cena.expressoes)
        for (const auto& t : e.trocas)
            for (const int s : {t.silencio, t.fala}) usar(s, por_camada[static_cast<std::size_t>(t.camada)]);
    return por_imagem;
}

} // namespace

Figuras Acervo::carregar(const Cena& cena, float escala, Carga& carga) {
    const std::lock_guard guarda(trava_);
    Figuras saida(cena.imagens.size());
    const auto escalas = maiores_escalas(cena);
    for (std::size_t n = 0; n < saida.size(); ++n) {
        if (escalas[n] <= 0) continue;
        ++carga.usadas;
        const auto& i = cena.imagens[n];
        // Reduzir só até ficar com pelo menos o tamanho em que será vista.
        int reducao = 1;
        while (reducao < 64 && escalas[n] * escala * static_cast<float>(reducao) * 2 <= 1) reducao *= 2;
        char fim[64];
        std::snprintf(fim, sizeof fim, "|%d|%dx%d|%d,%02x%02x%02x,%.4f", reducao, i.largura, i.altura, i.tirar_cor ? 1 : 0,
                      static_cast<unsigned>(i.cor[0]), static_cast<unsigned>(i.cor[1]), static_cast<unsigned>(i.cor[2]), static_cast<double>(i.tolerancia));
        const auto chave = i.arquivo + fim;
        auto it = std::find_if(guardadas_.begin(), guardadas_.end(), [&](const auto& f) { return f->chave == chave; });
        if (it != guardadas_.end()) {
            guardadas_.splice(guardadas_.begin(), guardadas_, it);
        } else {
            auto f = std::make_shared<Figura>();
            f->chave = chave;
            f->origem = i;
            f->reducao = reducao;
            ++carga.lidas;
            if (const auto falha = preparar(*f); falha != Falha::nenhuma) {
                carga.falhas.emplace_back(static_cast<int>(n), falha);
                continue;
            }
            guardadas_.push_front(std::move(f));
        }
        saida[n] = guardadas_.front();
        carga.bytes += saida[n]->bytes();
    }
    podar();
    return saida;
}

void Acervo::definir_limite(std::size_t bytes) {
    const std::lock_guard guarda(trava_);
    limite_ = bytes;
    podar();
}

void Acervo::podar() {
    std::size_t soma = 0;
    for (auto it = guardadas_.begin(); it != guardadas_.end();) {
        soma += (*it)->bytes();
        // As que estão em uso nunca saem: o personagem inteiro precisa caber.
        if (soma > limite_ && it->use_count() == 1) {
            soma -= (*it)->bytes();
            it = guardadas_.erase(it);
        } else {
            ++it;
        }
    }
}

} // namespace pngtube
