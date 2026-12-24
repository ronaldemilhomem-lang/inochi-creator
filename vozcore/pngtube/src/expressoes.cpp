#include "expressoes.hpp"

#include <algorithm>

namespace pngtube {

void Expressoes::trocar_cena(std::shared_ptr<const Cena> cena) {
    // Com outro tamanho, as posições das listas mudaram de sentido: nada do que valia continua.
    const bool parecida = cena_ && cena && cena_->expressoes.size() == cena->expressoes.size() && cena_->camadas.size() == cena->camadas.size();
    cena_ = std::move(cena);
    if (!parecida) ativas_.clear();
    for (auto& a : ativas_) a.movimentos.resize(cena_->expressoes[static_cast<std::size_t>(a.expressao)].movimentos.size());
    vigias_.assign(cena_ ? cena_->comandos.size() : 0, {});
    ultimo_comando = -1;
}

void Expressoes::palavra(std::uint32_t numero, float confianca, bool sozinha, std::uint64_t agora) {
    if (!cena_ || numero == 0) return;
    for (std::size_t i = 0; i < vigias_.size(); ++i) {
        const auto& c = cena_->comandos[i];
        auto& v = vigias_[i];
        if (c.gatilho != Gatilho::palavra) continue;
        if (v.passo > 0 && static_cast<float>(agora - v.ultima) > c.janela_ms) v.passo = 0;
        if (c.palavras[v.passo] != numero) {
            // Outra palavra no meio desfaz a combinação, mas pode ser o começo dela.
            v.passo = 0;
            if (c.palavras[0] != numero) continue;
        }
        if (confianca < c.confianca) {
            ++sem_confianca;
            v.passo = 0;
            continue;
        }
        if (c.sozinha && !sozinha) {
            ++no_meio;
            v.passo = 0;
            continue;
        }
        v.ultima = agora;
        if (++v.passo < c.palavras.size()) continue;
        v.passo = 0;
        tentar(i, agora);
    }
}

void Expressoes::quadro(const vp_evento& q, std::uint64_t agora) {
    if (!cena_) return;
    for (std::size_t i = 0; i < vigias_.size(); ++i) {
        const auto& c = cena_->comandos[i];
        auto& v = vigias_[i];
        if (c.gatilho == Gatilho::palavra) continue;
        // Só vale enquanto a pessoa fala: barulho alto ou silêncio não são voz.
        const bool ha = q.voz != 0 && (c.gatilho != Gatilho::frequencia || q.frequencia_hz > 0);
        float x = 0, folga = 0;
        switch (c.gatilho) {
        case Gatilho::volume: x = q.volume_dbfs; folga = 3; break;
        case Gatilho::frequencia: x = q.frequencia_hz; folga = c.limite * 0.05F; break;
        default: break;
        }
        bool vale = false, longe = true;
        if (c.gatilho == Gatilho::entonacao) {
            vale = ha && static_cast<float>(q.entonacao) == c.limite;
            longe = !vale;
        } else {
            vale = ha && (c.acima ? x > c.limite : x < c.limite);
            longe = !ha || (c.acima ? x < c.limite - folga : x > c.limite + folga);
        }
        // Consoantes mudas deixam o tom sem valor por alguns quadros: descontam, não zeram.
        v.valendo_ms = vale ? std::min(v.valendo_ms + 10, std::max(c.durante_ms, 10.0F)) : std::max(0.0F, v.valendo_ms - 5);
        if (longe && v.valendo_ms == 0) v.armado = true;
        if (vale && v.armado && v.valendo_ms >= c.durante_ms) {
            v.armado = false;
            tentar(i, agora);
        }
    }
}

void Expressoes::tentar(std::size_t i, std::uint64_t agora) {
    auto& v = vigias_[i];
    if (v.ja_executou && static_cast<float>(agora - v.executado) < cena_->comandos[i].intervalo_ms) {
        ++cedo_demais;
        return;
    }
    v.ja_executou = true;
    v.executado = agora;
    executar(i, agora);
}

void Expressoes::executar(std::size_t comando, std::uint64_t agora) {
    if (!cena_ || comando >= cena_->comandos.size()) return;
    const auto& c = cena_->comandos[comando];
    ++execucoes;
    ultimo_comando = static_cast<int>(comando);
    if (c.acao == Acao::cancelar && c.expressoes.empty()) cancelar_tudo(agora);
    for (const int e : c.expressoes) {
        const bool valendo = std::any_of(ativas_.begin(), ativas_.end(), [&](const Ativa& a) { return a.expressao == e && a.saindo == 0; });
        if (c.acao == Acao::cancelar || (c.acao == Acao::alternar && valendo)) cancelar(e, agora);
        else ativar(e, agora);
    }
}

void Expressoes::ativar(int expressao, std::uint64_t agora) {
    if (!cena_ || expressao < 0 || expressao >= static_cast<int>(cena_->expressoes.size())) return;
    const auto& e = cena_->expressoes[static_cast<std::size_t>(expressao)];
    const std::uint64_t ate = e.duracao_ms > 0 ? agora + static_cast<std::uint64_t>(e.duracao_ms) : 0;
    for (auto& a : ativas_) {
        if (a.expressao != expressao || a.saindo != 0) continue;
        if (a.segurada) return;
        a.ate = ate; // repetir renova o tempo, sem recomeçar a entrada
        a.ordem = ++ordem_;
        return;
    }
    if (ativas_.size() >= 32) ativas_.erase(ativas_.begin());
    ativas_.push_back({expressao, agora, ate, 0, ++ordem_, false, std::vector<Andamento>(e.movimentos.size())});
}

void Expressoes::segurar(int expressao, std::uint64_t agora) {
    for (auto& a : ativas_) {
        if (!a.segurada || a.expressao == expressao) continue;
        a.segurada = false;
        if (a.saindo == 0) a.saindo = std::max<std::uint64_t>(agora, 1);
    }
    ativar(expressao, agora);
    for (auto& a : ativas_) {
        if (a.expressao != expressao || a.saindo != 0) continue;
        a.segurada = true;
        a.ate = 0;
    }
}

void Expressoes::cancelar(int expressao, std::uint64_t agora) {
    for (auto& a : ativas_)
        if (a.expressao == expressao && a.saindo == 0) a.saindo = std::max<std::uint64_t>(agora, 1);
}

void Expressoes::cancelar_tudo(std::uint64_t agora) {
    for (auto& a : ativas_)
        if (a.saindo == 0) a.saindo = std::max<std::uint64_t>(agora, 1);
}

void Expressoes::avancar(std::uint64_t agora) {
    for (auto& a : ativas_)
        if (a.saindo == 0 && a.ate != 0 && agora >= a.ate) a.saindo = std::max<std::uint64_t>(agora, 1);
    std::erase_if(ativas_, [&](const Ativa& a) {
        return a.saindo != 0 &&
               static_cast<float>(agora - a.saindo) >= cena_->expressoes[static_cast<std::size_t>(a.expressao)].saida_ms;
    });
}

bool Expressoes::na_frente(const Ativa& a, const Ativa& b) const noexcept {
    if (a.segurada != b.segurada) return a.segurada;
    const int p = cena_->expressoes[static_cast<std::size_t>(a.expressao)].prioridade;
    const int outra = cena_->expressoes[static_cast<std::size_t>(b.expressao)].prioridade;
    return p != outra ? p > outra : a.ordem > b.ordem;
}

int Expressoes::dona(int camada) const noexcept {
    const Ativa* melhor = nullptr;
    for (const auto& a : ativas_) {
        if (a.saindo != 0) continue;
        const auto& trocas = cena_->expressoes[static_cast<std::size_t>(a.expressao)].trocas;
        if (std::none_of(trocas.begin(), trocas.end(), [&](const Troca& t) { return t.camada == camada; })) continue;
        if (melhor == nullptr || na_frente(a, *melhor)) melhor = &a;
    }
    return melhor != nullptr ? melhor->expressao : -1;
}

int Expressoes::principal() const noexcept {
    const Ativa* melhor = nullptr;
    for (const auto& a : ativas_)
        if (a.saindo == 0 && (melhor == nullptr || na_frente(a, *melhor))) melhor = &a;
    return melhor != nullptr ? melhor->expressao : -1;
}

} // namespace pngtube
