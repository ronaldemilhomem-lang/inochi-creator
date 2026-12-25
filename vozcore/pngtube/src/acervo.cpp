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
    std::vector<char> essencial(cena.imagens.size(), 0);
    for (const auto& s : cena.sequencias) {
        for (std::size_t k = 0; k < std::min(s.imagens.size(), comeco_da_sequencia); ++k) essencial[static_cast<std::size_t>(s.imagens[k])] = 1;
        // Quem sai precisa sair na hora.
        for (int k = 0; k < std::min(s.saida, 2); ++k) essencial[static_cast<std::size_t>(s.imagens[s.imagens.size() - static_cast<std::size_t>(s.saida - k)])] = 1;
    }
    for (const bool agora : {true, false}) {
        for (std::size_t n = 0; n < saida.size(); ++n) {
            if (escalas[n] <= 0 || (essencial[n] != 0) != agora) continue;
            ++carga.usadas;
            const auto& i = cena.imagens[n];
            // Reduzir só até ficar com pelo menos o tamanho em que será vista.
            int reducao = 1;
            while (reducao < 64 && escalas[n] * escala * static_cast<float>(reducao) * 2 <= 1) reducao *= 2;
            char fim[64];
            std::snprintf(fim, sizeof fim, "|%d|%dx%d|%d,%02x%02x%02x,%.4f", reducao, i.largura, i.altura, i.tirar_cor ? 1 : 0,
                          static_cast<unsigned>(i.cor[0]), static_cast<unsigned>(i.cor[1]), static_cast<unsigned>(i.cor[2]), static_cast<double>(i.tolerancia));
            const auto chave = i.arquivo + fim;
            const auto f = por_chave_.find(chave);
            if (f == por_chave_.end()) {
                auto nova = std::make_shared<Figura>();
                nova->chave = chave;
                nova->origem = i;
                nova->reducao = reducao;
                guardadas_.push_front(std::move(nova));
                por_chave_.emplace(chave, guardadas_.begin());
            } else {
                guardadas_.splice(guardadas_.begin(), guardadas_, f->second);
            }
            const auto figura = guardadas_.front();
            int e = Figura::falhou; // o arquivo pode ter voltado
            figura->estado.compare_exchange_strong(e, Figura::ausente);
            if (agora || carga.bytes < limite_) {
                if (figura->pegar()) {
                    ++carga.lidas;
                    if (const auto falha = figura->ler(); falha != Falha::nenhuma) {
                        carga.falhas.emplace_back(static_cast<int>(n), falha);
                        por_chave_.erase(chave);
                        guardadas_.pop_front();
                        continue;
                    }
                }
            } else {
                carga.adiadas.push_back(figura);
            }
            saida[n] = figura;
            carga.bytes += figura->bytes();
        }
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
            por_chave_.erase((*it)->chave);
            it = guardadas_.erase(it);
        } else {
            ++it;
        }
    }
}

Carregador::~Carregador() {
    {
        const std::lock_guard guarda(trava_);
        parar_ = true;
    }
    chegou_.notify_all();
    if (thread_.joinable()) thread_.join();
}

void Carregador::pedir(std::shared_ptr<Figura> figura) {
    {
        const std::lock_guard guarda(trava_);
        if (!thread_.joinable()) thread_ = std::thread([this] { rodar(); });
        fila_.push_back(std::move(figura));
    }
    chegou_.notify_one();
}

void Carregador::rodar() {
    std::unique_lock guarda(trava_);
    for (;;) {
        chegou_.wait(guarda, [this] { return parar_ || !fila_.empty(); });
        if (parar_) return;
        const auto f = std::move(fila_.front());
        fila_.pop_front();
        guarda.unlock();
        f->ler();
        guarda.lock();
    }
}

} // namespace pngtube
