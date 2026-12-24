#include "animacao.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace pngtube {
namespace {

constexpr float volta = 2 * std::numbers::pi_v<float>;

// Ruído que passa suavemente de um valor a outro, de -1 a 1.
float ruido(float t, std::uint32_t semente) noexcept {
    const auto valor = [&](std::uint32_t n) {
        n = (n ^ semente) * 0x9E3779B1U;
        n = (n ^ (n >> 15)) * 0x85EBCA77U;
        n ^= n >> 13;
        return static_cast<float>(n & 0xFFFF) / 32767.5F - 1;
    };
    const float base = std::floor(t);
    const auto n = static_cast<std::uint32_t>(static_cast<std::int64_t>(base));
    const float k = aplicar(Curva::suave, t - base);
    return valor(n) * (1 - k) + valor(n + 1) * k;
}

// Quando a imagem de uma forma não existe, a mais próxima que não engana.
int substituta(const Camada& c, int visema) noexcept {
    const auto tem = [&](int v) { return c.boca[static_cast<std::size_t>(v)]; };
    if (tem(visema) >= 0) return tem(visema);
    if (visema == labial && tem(fechada) >= 0) return tem(fechada);
    if (visema == fechada) return -1; // vale a sequência de silêncio
    return tem(desconhecido);         // e, sem ela, a de fala
}

} // namespace

void Animador::trocar_cena(std::shared_ptr<const Cena> cena) {
    // Editar um personagem troca a cena a cada mudança: o que não mudou de lugar continua.
    const bool parecida = cena_ && cena && cena_->camadas.size() == cena->camadas.size() &&
                          cena_->sequencias.size() == cena->sequencias.size() && cena_->imagens.size() == cena->imagens.size();
    cena_ = std::move(cena);
    expressoes_.trocar_cena(cena_);
    if (!parecida) vidas_.clear();
    quadro_ = {};
    if (!cena_) {
        vidas_.clear();
        return;
    }
    vidas_.resize(cena_->camadas.size());
    for (std::size_t i = 0; i < vidas_.size(); ++i) {
        const auto& c = cena_->camadas[i];
        auto& v = vidas_[i];
        v.movimentos.resize(c.movimentos.size());
        // A que continua valendo não entra de novo a cada mudança.
        if (!parecida || v.dona != expressoes_.dona(static_cast<int>(i))) v.dona = -1;
        if (v.ate_piscar_ms <= 0) v.ate_piscar_ms = c.piscada_de_ms + acaso() * (c.piscada_ate_ms - c.piscada_de_ms);
    }
    boca_.configurar(cena_->boca);
}

float Animador::acaso() {
    semente_ ^= semente_ << 13;
    semente_ ^= semente_ >> 7;
    semente_ ^= semente_ << 17;
    return static_cast<float>(semente_ >> 40) / 16777216.0F;
}

void Animador::receber(const vp_evento& e, std::uint64_t agora) {
    if (e.tipo == VP_QUADRO) {
        boca_.receber(e);
        expressoes_.quadro(e, agora);
    } else if (e.tipo == VP_PALAVRA) {
        expressoes_.palavra(e.palavra, e.confianca, e.silencio != 0, agora);
    }
}

int Animador::escolher(std::size_t i, const vp_voz& voz, float dt) {
    const auto& c = cena_->camadas[i];
    auto& v = vidas_[i];
    const bool falando = voz.falando != 0;

    const int dona = expressoes_.dona(static_cast<int>(i));
    if (dona != v.dona) {
        const auto& e = cena_->expressoes[static_cast<std::size_t>(dona >= 0 ? dona : v.dona)];
        v.efeito = dona >= 0 ? e.entrada : e.saida;
        v.efeito_dura_ms = dona >= 0 ? e.entrada_ms : e.saida_ms;
        v.efeito_ms = 0;
        v.dona = dona;
    }
    if (dona >= 0) {
        const auto& trocas = cena_->expressoes[static_cast<std::size_t>(dona)].trocas;
        const auto t = std::find_if(trocas.begin(), trocas.end(), [&](const Troca& x) { return x.camada == static_cast<int>(i); });
        v.piscando_ms = 0;
        if (falando && t->manter_boca && c.tem_boca) {
            const int s = substituta(c, boca_.visema());
            if (s >= 0) return s;
        }
        return falando && t->fala >= 0 ? t->fala : t->silencio;
    }

    const int piscada = falando ? c.piscada_falando : c.piscada;
    if (v.piscando_ms > 0) {
        v.piscando_ms -= dt;
        if (v.piscando_ms > 0 && piscada >= 0) return piscada;
        v.piscando_ms = 0;
    } else if (c.piscada >= 0 || c.piscada_falando >= 0) {
        v.ate_piscar_ms -= dt;
        if (v.ate_piscar_ms <= 0) {
            v.ate_piscar_ms = c.piscada_de_ms + acaso() * (c.piscada_ate_ms - c.piscada_de_ms);
            // Sem imagem para piscar falando, a boca não some no meio da palavra.
            if (piscada >= 0) {
                const auto& s = cena_->sequencias[static_cast<std::size_t>(piscada)];
                v.piscando_ms = std::max(80.0F, static_cast<float>(s.imagens.size()) * 1000 / s.por_segundo);
                return piscada;
            }
        }
    }
    if (c.tem_boca) {
        const int s = substituta(c, boca_.visema());
        if (s >= 0) return s;
        return boca_.visema() != fechada && c.fala >= 0 ? c.fala : c.silencio;
    }
    return falando && c.fala >= 0 ? c.fala : c.silencio;
}

void Animador::tocar(Vida& v, int sequencia, float dt, float transicao_ms, Curva curva) {
    if (v.cruzar_ms > 0) {
        v.cruzando_ms += dt;
        if (v.cruzando_ms >= v.cruzar_ms) {
            v.cruzar_ms = 0;
            v.de = -1;
        }
    }
    const bool nova = sequencia != v.sequencia;
    if (nova) {
        v.sequencia = sequencia;
        v.posicao = 0;
        v.passo = -1;
    }
    int imagem = -1;
    if (sequencia >= 0) {
        const auto& s = cena_->sequencias[static_cast<std::size_t>(sequencia)];
        const auto n = static_cast<std::int64_t>(s.imagens.size());
        if (n > 0) {
            if (!nova) {
                const float voz = 1 - s.voz_na_velocidade + s.voz_na_velocidade * 2 * nivel_;
                v.posicao += static_cast<double>(dt * s.por_segundo * voz) / 1000;
            }
            const auto passo = static_cast<std::int64_t>(v.posicao);
            std::int64_t k = 0;
            switch (s.modo) {
            case Modo::continua: k = passo % n; break;
            case Modo::unica: k = std::min(passo, n - 1); break;
            case Modo::alternada: {
                const auto ciclo = std::max<std::int64_t>(1, 2 * (n - 1));
                k = passo % ciclo;
                if (k >= n) k = ciclo - k;
                break;
            }
            case Modo::aleatoria:
                if (passo != v.passo) {
                    // Nunca a mesma duas vezes seguidas, a não ser que só haja uma.
                    const auto outra = static_cast<std::int64_t>(acaso() * static_cast<float>(v.passo < 0 ? n : n - 1));
                    v.sorteada = static_cast<int>(v.passo >= 0 && outra >= v.sorteada ? std::min(outra + 1, n - 1) : std::min(outra, n - 1));
                }
                k = std::min<std::int64_t>(v.sorteada, n - 1);
                break;
            }
            v.passo = passo;
            imagem = s.imagens[static_cast<std::size_t>(k)];
        }
    }
    if (imagem != v.imagem) {
        if (nova && transicao_ms > 0) {
            // Se outra transição estava no meio, parte da imagem que mais aparecia.
            const bool no_comeco = v.cruzar_ms > 0 && v.cruzando_ms < v.cruzar_ms / 2;
            v.de = no_comeco ? v.de : v.imagem;
            v.cruzando_ms = 0;
            v.cruzar_ms = transicao_ms;
            v.curva = curva;
        }
        v.imagem = imagem;
    }
    if (v.de == v.imagem) v.cruzar_ms = 0;
}

void Animador::mover(const Movimento& m, Andamento& a, const vp_voz& voz, float dt, bool saindo, std::uint32_t semente, Gesticulado& g) const {
    const bool falando = voz.falando != 0;
    const bool uma_vez = m.quando == Quando::ao_falar;
    bool vale = !saindo;
    if (uma_vez) {
        if (falando && !a.falava) {
            a.disparado = true;
            a.fase = 0;
        }
        vale = vale && a.disparado;
    } else if (m.quando == Quando::falando) {
        vale = vale && falando;
    } else if (m.quando == Quando::calado) {
        vale = vale && !falando;
    }
    a.falava = falando;

    const bool do_chao = m.gesto == Gesto::salto || m.gesto == Gesto::impacto;
    if (vale && a.presenca == 0 && !uma_vez) a.fase = 0;
    if (vale || a.presenca > 0) a.fase += dt / m.periodo_ms * (1 - m.voz_na_velocidade + m.voz_na_velocidade * (0.5F + 1.5F * nivel_));
    if (uma_vez && a.fase >= 1) {
        a.disparado = false;
        vale = false;
        if (do_chao) a.presenca = 0;
    }
    if (do_chao && vale) a.presenca = 1; // o começo do gesto já parte do lugar
    else a.presenca = std::clamp(a.presenca + (vale ? dt : -dt) / 200, 0.0F, 1.0F);
    if (a.presenca <= 0) return;

    const float forca = m.amplitude * aplicar(Curva::suave, a.presenca) * (1 - m.voz_na_amplitude + m.voz_na_amplitude * nivel_);
    const float p = a.fase - std::floor(a.fase); // de 0 a 1 em cada período
    // A curva molda a ida e a volta.
    const float vaivem = p < 0.5F ? aplicar(m.curva, p * 2) : aplicar(m.curva, 2 - p * 2);
    switch (m.gesto) {
    case Gesto::respiracao:
        g.sy *= 1 + forca / 100 * vaivem;
        g.sx *= 1 + forca / 300 * vaivem;
        break;
    case Gesto::balanco: g.rot += forca * std::sin(volta * p); break;
    case Gesto::flutuacao:
        g.dy -= forca * std::sin(volta * p);
        g.dx += forca * 0.4F * std::sin(volta * a.fase / 2);
        break;
    case Gesto::salto: {
        const float x = p < 0.5F ? 1 - p * 2 : p * 2 - 1; // 1 no chão, 0 no alto
        g.dy -= forca * (m.curva == Curva::linear ? 1 - x : m.curva == Curva::suave ? 1 - x * x : 1 - aplicar(m.curva, x));
        break;
    }
    case Gesto::tremor:
        g.dx += forca * ruido(a.fase * 2, semente);
        g.dy += forca * ruido(a.fase * 2 + 0.37F, semente ^ 0x5BD1E995U);
        g.rot += forca * 0.05F * ruido(a.fase * 1.5F, semente ^ 0x1B873593U);
        break;
    case Gesto::impacto: {
        const float x = forca / 100 * (1 - p) * std::exp(-3 * p) * std::cos(volta * 2 * p);
        g.sy *= 1 - x;
        g.sx *= 1 + x * 0.6F;
        break;
    }
    case Gesto::volume:
        g.sy *= 1 + forca / 100 * nivel_;
        g.sx *= 1 + forca / 200 * nivel_;
        break;
    }
}

void Animador::avancar(const vp_voz& voz, std::uint64_t agora) {
    const auto passou = static_cast<float>(std::min<std::uint64_t>(agora - antes_, 250));
    antes_ = agora;
    if (!cena_) return;
    if (voz.ativa == 0) boca_.parar();
    expressoes_.avancar(agora);
    const float dt = pausado_ ? 0 : passou;

    // -50 dBFS é quase nada; -10 dBFS é voz alta. Sobe rápido e desce devagar.
    const float alvo = voz.falando != 0 ? std::clamp((voz.volume_dbfs + 50) / 40, 0.0F, 1.0F) : 0;
    nivel_ += (alvo - nivel_) * (1 - std::exp(-dt / (alvo > nivel_ ? 40.0F : 160.0F)));

    const auto n = vidas_.size();
    for (std::size_t i = 0; i < n; ++i) {
        const auto& c = cena_->camadas[i];
        auto& v = vidas_[i];
        const bool tinha = v.dona >= 0;
        const int s = escolher(i, voz, dt);
        float transicao = s >= 0 ? cena_->sequencias[static_cast<std::size_t>(s)].transicao_ms : 0;
        const Curva curva = s >= 0 ? cena_->sequencias[static_cast<std::size_t>(s)].curva : Curva::suave;
        if (tinha != (v.dona >= 0) || (v.efeito_ms == 0 && v.efeito_dura_ms > 0)) {
            if (v.efeito == Efeito::dissolver) transicao = v.efeito_dura_ms;
        } else if (c.tem_boca && v.dona < 0 && v.piscando_ms <= 0 && transicao == 0) {
            transicao = cena_->boca.transicao_ms;
        }
        tocar(v, s, dt, transicao, curva);

        v.proprio = {};
        for (std::size_t k = 0; k < c.movimentos.size(); ++k)
            mover(c.movimentos[k], v.movimentos[k], voz, dt, false, static_cast<std::uint32_t>(i * 31 + k), v.proprio);
        if (v.efeito_dura_ms > 0) {
            v.efeito_ms += dt;
            const float p = v.efeito_ms / v.efeito_dura_ms;
            if (p >= 1) {
                v.efeito_dura_ms = 0;
            } else if (v.efeito == Efeito::crescer) {
                const float e = 0.7F + 0.3F * aplicar(Curva::elastica, p);
                v.proprio.sx *= e;
                v.proprio.sy *= e;
            } else if (v.efeito == Efeito::deslizar) {
                v.proprio.dy += (1 - aplicar(Curva::desacelera, p)) * 0.08F * static_cast<float>(cena_->altura);
            } else if (v.efeito == Efeito::pular) {
                v.proprio.dy -= 4 * p * (1 - p) * 0.08F * static_cast<float>(cena_->altura);
            }
        }
    }

    quadro_.cor_forca = 0;
    const int principal = expressoes_.principal();
    for (auto& a : expressoes_.ativas()) {
        const auto& e = cena_->expressoes[static_cast<std::size_t>(a.expressao)];
        for (std::size_t k = 0; k < e.movimentos.size(); ++k) {
            const auto& m = e.movimentos[k];
            mover(m.movimento, a.movimentos[k], voz, dt, a.saindo != 0, static_cast<std::uint32_t>(k + 977),
                  vidas_[static_cast<std::size_t>(m.camada)].proprio);
        }
        if (e.cor_forca > 0 && (a.expressao == principal || (principal < 0 && a.saindo != 0))) {
            float f = e.entrada_ms > 0 ? std::min(1.0F, static_cast<float>(agora - a.desde) / e.entrada_ms) : 1;
            if (a.saindo != 0) f *= e.saida_ms > 0 ? std::max(0.0F, 1 - static_cast<float>(agora - a.saindo) / e.saida_ms) : 0;
            quadro_.cor = e.cor;
            quadro_.cor_forca = e.cor_forca * f;
        }
    }

    quadro_.itens.clear();
    quadro_.mascaras.clear();
    for (auto& v : vidas_) v.total = v.proprio;
    for (const int camada : cena_->ordem) {
        const auto i = static_cast<std::size_t>(camada);
        const auto& c = cena_->camadas[i];
        auto& v = vidas_[i];
        if (c.vinculo >= 0) {
            const auto& outro = vidas_[static_cast<std::size_t>(c.vinculo)].total;
            const float k = c.vinculo_atraso_ms > 0 ? 1 - std::exp(-dt / c.vinculo_atraso_ms) : 1;
            v.vinculo.dx += (outro.dx - v.vinculo.dx) * k;
            v.vinculo.dy += (outro.dy - v.vinculo.dy) * k;
            v.vinculo.rot += (outro.rot - v.vinculo.rot) * k;
            v.total.dx += v.vinculo.dx * c.vinculo_forca;
            v.total.dy += v.vinculo.dy * c.vinculo_forca;
            v.total.rot += v.vinculo.rot * c.vinculo_forca;
        }
        const Matriz propria = Matriz::em_volta(c.origem, c.escala * v.total.sx, c.escala * v.total.sy,
                                                c.rotacao + v.total.rot, c.x + v.total.dx, c.y + v.total.dy);
        v.mundo = propria;
        v.opacidade = c.opacidade;
        v.visivel = c.visivel;
        if (c.pai >= 0) {
            const auto& pai = vidas_[static_cast<std::size_t>(c.pai)];
            v.mundo = propria.depois(pai.mundo);
            v.opacidade *= pai.opacidade;
            v.visivel = v.visivel && pai.visivel;
        }
    }
    const auto partes = [&](const Vida& v, Parte& a, Parte& b) {
        const float t = v.cruzar_ms > 0 ? aplicar(v.curva == Curva::elastica || v.curva == Curva::quica ? Curva::suave : v.curva, v.cruzando_ms / v.cruzar_ms) : 1;
        a = b = {};
        if (v.imagem >= 0) a = {v.imagem, cena_->imagens[static_cast<std::size_t>(v.imagem)].lugar.depois(v.mundo), t};
        if (v.cruzar_ms > 0 && v.de >= 0) b = {v.de, cena_->imagens[static_cast<std::size_t>(v.de)].lugar.depois(v.mundo), 1 - t};
    };
    for (std::size_t i = 0; i < n; ++i) {
        const auto& v = vidas_[i];
        if (!v.visivel || v.opacidade <= 0) continue;
        Item item;
        partes(v, item.a, item.b);
        if (item.a.imagem < 0 && item.b.imagem < 0) continue;
        item.opacidade = v.opacidade;
        if (cena_->camadas[i].mascara >= 0) {
            Parte a, b;
            partes(vidas_[static_cast<std::size_t>(cena_->camadas[i].mascara)], a, b);
            item.mascara_de = static_cast<int>(quadro_.mascaras.size());
            if (a.imagem >= 0) quadro_.mascaras.push_back(a);
            if (b.imagem >= 0) quadro_.mascaras.push_back(b);
            item.mascara_ate = static_cast<int>(quadro_.mascaras.size());
            if (item.mascara_ate == item.mascara_de) continue; // a máscara está vazia: nada aparece
        }
        quadro_.itens.push_back(item);
    }
}

} // namespace pngtube
