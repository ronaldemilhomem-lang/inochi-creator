#include "expressoes.hpp"

#include <algorithm>
#include <string_view>
#include <utility>

namespace pngtube {
namespace {

// A vogal de um som do motor, também nasal; -1 para os outros.
int vogal_de(std::string_view som) noexcept {
    constexpr std::pair<std::string_view, int> vogais[] = {
        {"a", som_a}, {"ɐ̃", som_a}, {"ɛ", som_e}, {"e", som_e}, {"ẽ", som_e}, {"i", som_i}, {"ĩ", som_i},
        {"ɔ", som_o}, {"o", som_o}, {"õ", som_o}, {"u", som_u}, {"ũ", som_u},
    };
    for (const auto& [s, v] : vogais)
        if (s == som) return v;
    return -1;
}

} // namespace

void Expressoes::trocar_cena(std::shared_ptr<const Cena> cena) {
    // Sem nomes, só listas do mesmo tamanho dizem que nada mudou de lugar.
    const bool mesmo = cena_ && cena && cena_->id == cena->id;
    const bool parecida = mesmo && cena_->expressoes.size() == cena->expressoes.size() && cena_->camadas.size() == cena->camadas.size();
    mudanca_.assign(cena_ ? cena_->expressoes.size() : 0, -1);
    for (std::size_t i = 0; mesmo && i < mudanca_.size(); ++i) {
        const auto& id = cena_->expressoes[i].id;
        const auto& novas = cena->expressoes;
        if (id.empty()) mudanca_[i] = parecida ? static_cast<int>(i) : -1;
        else if (i < novas.size() && novas[i].id == id) mudanca_[i] = static_cast<int>(i); // quase sempre
        else if (const auto e = std::find_if(novas.begin(), novas.end(), [&](const Expressao& x) { return x.id == id; }); e != novas.end())
            mudanca_[i] = static_cast<int>(e - novas.begin());
    }
    cena_ = std::move(cena);
    for (auto& a : ativas_) a.expressao = agora_em(a.expressao);
    std::erase_if(ativas_, [](const Ativa& a) { return a.expressao < 0; });
    for (auto& a : ativas_) {
        const auto& e = cena_->expressoes[static_cast<std::size_t>(a.expressao)];
        a.movimentos.resize(e.movimentos.size());
        a.prioridade = e.prioridade;
    }
    vigias_.assign(cena_ ? cena_->comandos.size() : 0, {});
    ultimo_comando = -1;
    comecaram_.clear();
    terminaram_.clear();
    // Uma condição que não mudou de forma continua de onde estava: editar não a dispara de novo.
    auto antigas = std::exchange(vigilias_, std::vector<Vigilia>(cena_ ? cena_->expressoes.size() : 0));
    for (std::size_t i = 0; i < antigas.size(); ++i)
        if (const int n = agora_em(static_cast<int>(i)); n >= 0) vigilias_[static_cast<std::size_t>(n)] = std::move(antigas[i]);
    for (std::size_t i = 0; i < vigilias_.size(); ++i) {
        const auto& e = cena_->expressoes[i];
        auto& v = vigilias_[i];
        if (v.comecar.size() != e.comecar.nos() || v.terminar.size() != e.terminar.nos()) {
            v = {};
            v.comecar.resize(e.comecar.nos());
            v.terminar.resize(e.terminar.nos());
        }
    }
    exigencias_.assign(vigias_.size(), {});
    exigencia_vale_.assign(vigias_.size(), 0);
    for (std::size_t i = 0; i < exigencias_.size(); ++i) exigencias_[i].resize(cena_->comandos[i].condicao.nos());
}

template <typename F>
void Expressoes::avisar(F interessa, std::uint64_t agora) {
    const auto descer = [&](const auto& eu, const Condicao& c, std::vector<Marca>& marcas, std::size_t& i) -> void {
        auto& m = marcas[i++];
        if (interessa(c)) {
            m.ultimo = agora;
            m.aconteceu = m.agora = true;
        }
        for (const auto& f : c.filhas) eu(eu, f, marcas, i);
    };
    const auto arvore = [&](const Condicao& c, std::vector<Marca>& marcas) {
        std::size_t i = 0;
        descer(descer, c, marcas, i);
    };
    for (std::size_t e = 0; e < vigilias_.size(); ++e) {
        arvore(cena_->expressoes[e].comecar, vigilias_[e].comecar);
        arvore(cena_->expressoes[e].terminar, vigilias_[e].terminar);
    }
    for (std::size_t k = 0; k < exigencias_.size(); ++k) arvore(cena_->comandos[k].condicao, exigencias_[k]);
}

float Expressoes::acaso() noexcept {
    semente_ ^= semente_ << 13;
    semente_ ^= semente_ >> 7;
    semente_ ^= semente_ << 17;
    return static_cast<float>(semente_ >> 40) / 16777216.0F;
}

void Expressoes::tecla(std::uint32_t numero, std::uint64_t agora) {
    if (!cena_ || numero == 0) return;
    avisar([&](const Condicao& c) { return c.tipo == Condicao::tecla && c.numero == static_cast<int>(numero); }, agora);
}

Expressoes::Resposta Expressoes::avaliar(const Condicao& c, std::vector<Marca>& marcas, std::size_t& i, std::uint64_t agora, const vp_voz& voz) {
    auto& m = marcas[i++];
    Resposta r;
    const bool falando = voz.falando != 0;
    // Uma medida vale depois de se manter pelo tempo pedido.
    const auto mantida = [&](bool vale, float ms) {
        if (!vale) m.aconteceu = false;
        else if (!m.aconteceu) {
            m.aconteceu = true;
            m.ultimo = agora;
        }
        return vale && static_cast<float>(agora - m.ultimo) >= ms;
    };
    switch (c.tipo) {
    case Condicao::todas:
    case Condicao::qualquer: {
        r.vale = c.tipo == Condicao::todas && !c.filhas.empty();
        for (const auto& f : c.filhas) { // todas são avaliadas, para nenhuma perder o andamento
            const auto x = avaliar(f, marcas, i, agora, voz);
            r.vale = c.tipo == Condicao::todas ? r.vale && x.vale : r.vale || x.vale;
            r.pulso = r.pulso || (x.pulso && x.vale);
        }
        break;
    }
    case Condicao::silencio: r.vale = !falando && static_cast<float>(voz.calado_ms) >= c.a; break;
    case Condicao::fala: r.vale = falando && static_cast<float>(voz.fala_ms) >= c.a; break;
    case Condicao::vogal: r.vale = falando && vogal_de(voz.som) == c.numero; break;
    case Condicao::volume: r.vale = mantida(falando && (c.opcao ? voz.volume_dbfs > c.a : voz.volume_dbfs < c.a), c.b); break;
    case Condicao::valendo:
        r.vale = std::any_of(ativas_.begin(), ativas_.end(), [&](const Ativa& a) { return a.expressao == c.numero && a.saindo == 0; });
        break;
    case Condicao::intervalo:
    case Condicao::aleatorio: {
        const auto espera = [&] { return static_cast<std::uint64_t>(c.tipo == Condicao::intervalo ? c.a : c.a + acaso() * (c.b - c.a)); };
        // Um intervalo que ficou menor vale já, sem esperar o antigo acabar.
        const auto maior = static_cast<std::uint64_t>(c.tipo == Condicao::intervalo ? c.a : c.b);
        if (m.proximo == 0 || m.proximo > agora + maior) m.proximo = agora + espera();
        if (agora >= m.proximo) {
            m.proximo = agora + espera();
            m.ultimo = agora;
            m.aconteceu = m.agora = true;
        }
        [[fallthrough]];
    }
    default: // um acontecimento
        r.pulso = std::exchange(m.agora, false);
        r.vale = r.pulso || (m.aconteceu && static_cast<float>(agora - m.ultimo) <= c.memoria_ms);
        if (!r.vale) m.aconteceu = false;
        break;
    }
    if (c.negar) r = {!r.vale, false};
    // Dentro de um OU, cada parte que passa a valer conta, mesmo que outra já valesse.
    r.pulso = r.pulso || (r.vale && !m.valia);
    m.valia = r.vale;
    return r;
}

void Expressoes::palavra(std::uint32_t numero, float confianca, bool sozinha, bool fraca, std::uint64_t agora) {
    if (!cena_ || numero == 0) return;
    // Quem pede menos de 50% escolheu correr o risco: vale o número pedido, em qualquer lugar.
    const auto basta = [&](float pedida) { return confianca >= pedida && !(fraca && pedida >= 0.5F); };
    avisar([&](const Condicao& c) {
        return c.tipo == Condicao::palavra && c.numero == static_cast<int>(numero) && basta(c.a) && (sozinha || !c.opcao);
    }, agora);
    for (std::size_t i = 0; i < vigias_.size(); ++i) {
        const auto& c = cena_->comandos[i];
        auto& v = vigias_[i];
        if (c.gatilho != Gatilho::palavra) continue;
        if (v.passo > 0 && static_cast<float>(agora - v.ultima) > c.janela_ms) v.passo = 0;
        // Um palpite que nem este comando aceita não desfaz uma combinação começada.
        if ((fraca || confianca < 0.5F) && !basta(c.confianca)) {
            if (c.palavras[v.passo] == numero) ++sem_confianca;
            continue;
        }
        if (c.palavras[v.passo] != numero) {
            // Outra palavra no meio desfaz a combinação, mas pode ser o começo dela.
            v.passo = 0;
            if (c.palavras[0] != numero) continue;
        }
        if (!basta(c.confianca)) {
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
    if (cena_->comandos[i].condicao.existe() && exigencia_vale_[i] == 0) {
        ++sem_condicao;
        return;
    }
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
    if (c.acao == Acao::piscar) piscar_ = true;
    if (c.acao == Acao::cancelar && c.expressoes.empty()) cancelar_tudo(agora);
    for (const int e : c.expressoes) {
        const bool valendo = std::any_of(ativas_.begin(), ativas_.end(), [&](const Ativa& a) { return a.expressao == e && a.saindo == 0; });
        if (c.acao == Acao::cancelar || (c.acao == Acao::alternar && valendo)) cancelar(e, agora);
        else chamar(e, agora, false, c.duracao_ms >= 0 ? c.duracao_ms : cena_->expressoes[static_cast<std::size_t>(e)].duracao_ms,
                    c.tem_prioridade ? c.prioridade : cena_->expressoes[static_cast<std::size_t>(e)].prioridade);
    }
}

void Expressoes::ativar(int expressao, std::uint64_t agora) {
    if (!cena_ || expressao < 0 || expressao >= static_cast<int>(cena_->expressoes.size())) return;
    const auto& e = cena_->expressoes[static_cast<std::size_t>(expressao)];
    chamar(expressao, agora, false, e.duracao_ms, e.prioridade);
}

void Expressoes::recomecar(Ativa& a, std::uint64_t agora) {
    a.desde = agora;
    a.ate = a.duracao_ms > 0 ? agora + static_cast<std::uint64_t>(a.duracao_ms) : 0;
    a.ordem = ++ordem_;
    ++a.volta;
    std::fill(a.movimentos.begin(), a.movimentos.end(), Andamento{});
    comecaram_.push_back(a.expressao);
}

void Expressoes::chamar(int expressao, std::uint64_t agora, bool pela_condicao, float duracao_ms, int prioridade) {
    const auto& e = cena_->expressoes[static_cast<std::size_t>(expressao)];
    for (auto& a : ativas_) {
        if (a.expressao != expressao || a.saindo != 0) continue;
        if (a.segurada || a.do_botao || e.se_ja == SeJa::ignorar) return;
        if (e.se_ja == SeJa::enfileirar) {
            // Sem duração ela nunca daria a vez para a próxima.
            if (a.ate != 0) a.na_fila = std::min(a.na_fila + 1, 8);
            return;
        }
        a.duracao_ms = duracao_ms;
        a.prioridade = prioridade;
        a.pela_condicao = pela_condicao; // quem chamou por último diz quando acaba
        if (e.se_ja == SeJa::reiniciar) {
            recomecar(a, agora);
            return;
        }
        a.ate = duracao_ms > 0 ? agora + static_cast<std::uint64_t>(duracao_ms) : 0; // sem recomeçar a entrada
        a.ordem = ++ordem_;
        return;
    }
    if (ativas_.size() >= 32) ativas_.erase(ativas_.begin());
    Ativa a;
    a.expressao = expressao;
    a.pela_condicao = pela_condicao;
    a.duracao_ms = duracao_ms;
    a.prioridade = prioridade;
    a.volta = static_cast<std::uint32_t>(ordem_ + 1) << 8U; // diferente da vez anterior
    a.movimentos.resize(e.movimentos.size());
    ativas_.push_back(std::move(a));
    recomecar(ativas_.back(), agora);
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

void Expressoes::trocar(int expressao, std::uint64_t agora) {
    bool estava = false;
    for (auto& a : ativas_) {
        if (!a.do_botao || a.saindo != 0) continue;
        estava = estava || a.expressao == expressao;
        a.saindo = std::max<std::uint64_t>(agora, 1);
    }
    if (estava) return;
    ativar(expressao, agora);
    for (auto& a : ativas_) {
        if (a.expressao != expressao || a.saindo != 0) continue;
        a.do_botao = true;
        a.pela_condicao = false;
        a.ate = 0;
        a.duracao_ms = 0;
        a.na_fila = 0;
        a.ordem = ++ordem_; // a voz podia ter chamado outra depois dela
    }
}

void Expressoes::cancelar(int expressao, std::uint64_t agora) {
    for (auto& a : ativas_)
        if (a.expressao == expressao && a.saindo == 0) {
            a.saindo = std::max<std::uint64_t>(agora, 1);
            a.na_fila = 0;
        }
}

void Expressoes::cancelar_tudo(std::uint64_t agora) {
    for (auto& a : ativas_)
        if (a.saindo == 0) {
            a.saindo = std::max<std::uint64_t>(agora, 1);
            a.na_fila = 0;
        }
}

void Expressoes::avancar(std::uint64_t agora, const vp_voz& voz) {
    if (!cena_) return;
    // O que começou ou terminou até aqui é visto agora; o que isto causar, só no próximo
    // instante. Assim duas animações que se chamam não prendem o programa.
    const auto comecaram = std::exchange(comecaram_, {});
    const auto terminaram = std::exchange(terminaram_, {});
    const auto esta = [](const std::vector<int>& v, int x) { return std::find(v.begin(), v.end(), x) != v.end(); };
    if (!comecaram.empty() || !terminaram.empty())
        avisar([&](const Condicao& c) {
            return (c.tipo == Condicao::comecou && esta(comecaram, c.numero)) || (c.tipo == Condicao::terminou && esta(terminaram, c.numero));
        }, agora);

    for (std::size_t k = 0; k < exigencias_.size(); ++k) {
        const auto& c = cena_->comandos[k].condicao;
        if (!c.existe()) continue;
        std::size_t i = 0;
        exigencia_vale_[k] = avaliar(c, exigencias_[k], i, agora, voz).vale ? 1 : 0;
    }
    for (std::size_t n = 0; n < vigilias_.size(); ++n) {
        const auto& e = cena_->expressoes[n];
        auto& v = vigilias_[n];
        if (e.comecar.existe()) {
            std::size_t i = 0;
            const auto r = avaliar(e.comecar, v.comecar, i, agora, voz);
            if (!r.vale) v.adiada = false;
            if (r.vale && (!v.comecou || r.pulso || v.adiada)) {
                // O mínimo de 100 ms protege de duas que se chamam sem parar.
                if (v.ja && static_cast<float>(agora - v.ultima) < std::max(e.intervalo_ms, 100.0F)) {
                    if (!v.adiada) ++cedo_demais;
                    v.adiada = e.enquanto_valer; // começa quando o descanso acabar, se ainda valer
                } else {
                    v.adiada = false;
                    v.ja = true;
                    v.ultima = agora;
                    chamar(static_cast<int>(n), agora, true, e.enquanto_valer ? 0 : e.duracao_ms, e.prioridade);
                }
            }
            if (e.enquanto_valer && !r.vale)
                for (auto& a : ativas_)
                    if (a.expressao == static_cast<int>(n) && a.pela_condicao && !a.segurada && a.saindo == 0) a.saindo = std::max<std::uint64_t>(agora, 1);
            v.comecou = r.vale;
        }
        if (e.terminar.existe()) {
            std::size_t i = 0;
            const auto r = avaliar(e.terminar, v.terminar, i, agora, voz);
            if (r.vale && (!v.terminou || r.pulso))
                for (auto& a : ativas_)
                    if (a.expressao == static_cast<int>(n) && !a.segurada && !a.do_botao && a.saindo == 0) {
                        a.saindo = std::max<std::uint64_t>(agora, 1);
                        a.na_fila = 0;
                    }
            v.terminou = r.vale;
        }
    }

    for (auto& a : ativas_) {
        if (a.saindo != 0 || a.ate == 0 || agora < a.ate) continue;
        if (a.na_fila > 0) {
            --a.na_fila;
            recomecar(a, agora);
        } else {
            a.saindo = std::max<std::uint64_t>(agora, 1);
        }
    }
    std::erase_if(ativas_, [&](const Ativa& a) {
        const bool acabou = a.saindo != 0 && static_cast<float>(agora - a.saindo) >= cena_->expressoes[static_cast<std::size_t>(a.expressao)].saida_ms;
        if (acabou) terminaram_.push_back(a.expressao);
        return acabou;
    });
}

Expressoes::Situacao Expressoes::situacao(int expressao) const noexcept {
    Situacao s;
    if (expressao < 0 || expressao >= static_cast<int>(vigilias_.size())) return s;
    s.comeca = vigilias_[static_cast<std::size_t>(expressao)].comecou;
    s.termina = vigilias_[static_cast<std::size_t>(expressao)].terminou;
    for (const auto& a : ativas_) {
        if (a.expressao != expressao || a.saindo != 0) continue;
        s.valendo = true;
        s.na_fila = a.na_fila;
        s.do_botao = a.do_botao;
    }
    return s;
}

std::uint32_t Expressoes::volta(int expressao) const noexcept {
    for (const auto& a : ativas_)
        if (a.expressao == expressao && a.saindo == 0) return a.volta;
    return 0;
}

bool Expressoes::na_frente(const Ativa& a, const Ativa& b) const noexcept {
    if (a.segurada != b.segurada) return a.segurada;
    return a.prioridade != b.prioridade ? a.prioridade > b.prioridade : a.ordem > b.ordem;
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
