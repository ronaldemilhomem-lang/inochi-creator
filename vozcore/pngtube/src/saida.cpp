#include "saida.hpp"

namespace pngtube {

using namespace vozcore::saida;

Saida::~Saida() {
    if (!cabecalho_) return;
    esvaziar();
    ver().batida.store(0, std::memory_order_release);
    Memoria::apagar(nome_);
}

bool Saida::ligar(std::uint64_t agora) {
    if (agora < tentar_) return false;
    tentar_ = agora + 1000;
    if (!cabecalho_.criar(nome_, sizeof(Cabecalho))) return false;
    auto& c = ver();
    // A memória pode ser de outro VozCore, aberto ou que caiu com o OBS lendo.
    const bool usada = c.marca.load(std::memory_order_acquire) == marca;
    ocupada_ = usada && c.processo.load() != este_processo() && recente(c.batida.load(), agora);
    if (ocupada_) {
        cabecalho_.fechar();
        return false;
    }
    c.versao = versao;
    c.processo.store(este_processo());
    c.so_memoria.store(0);
    c.leitura.store(0);
    meio_ = memoria; // para anunciar mesmo que já esteja vazio
    c.batida.store(agora);
    c.marca.store(marca, std::memory_order_release);
    esvaziar();
    return true;
}

bool Saida::vigiada() {
    const auto agora = agora_ms();
    if (!cabecalho_ && !ligar(agora)) return false;
    auto& c = ver();
    c.batida.store(agora, std::memory_order_release);
    const bool ha = recente(c.leitura.load(std::memory_order_acquire), agora);
    if (ha != havia_leitor_) {
        // O próximo OBS pode ser outro, na placa certa.
        if (!ha) {
            c.so_memoria.store(0, std::memory_order_relaxed);
            texturas_falharam_ = false;
        }
        recomecar_ = ha;
        havia_leitor_ = ha;
    }
    if (ha && meio_ == textura && c.so_memoria.load(std::memory_order_acquire) != 0) recomecar_ = true;
    return ha;
}

void Saida::anunciar(Meio meio, int largura, int altura, int tela_largura, int tela_altura, int por_segundo, const Texturas* t) {
    auto& c = ver();
    // Uma queda pode ter deixado o número ímpar.
    const auto g = c.geracao.load(std::memory_order_relaxed) | 1U;
    c.geracao.store(g, std::memory_order_seq_cst);
    c.quadro.store(0);
    if (!dos_pontos_.empty()) Memoria::apagar(dos_pontos_);
    dos_pontos_.clear();
    pontos_.fechar();
    if (meio == memoria) {
        dos_pontos_ = nome_dos_pontos(nome_, este_processo(), g + 1);
        if (!pontos_.criar(dos_pontos_, lugares * Leitor::tamanho(static_cast<std::uint32_t>(largura), static_cast<std::uint32_t>(altura)))) meio = nenhum;
    }
    c.meio.store(meio);
    c.largura.store(static_cast<std::uint32_t>(largura));
    c.altura.store(static_cast<std::uint32_t>(altura));
    c.tela_largura.store(static_cast<std::uint32_t>(tela_largura));
    c.tela_altura.store(static_cast<std::uint32_t>(tela_altura));
    c.por_segundo.store(static_cast<std::uint32_t>(por_segundo));
    for (std::uint32_t i = 0; i < lugares; ++i) c.alcas[i].store(t != nullptr ? t->alcas[i] : 0);
    c.vez.store(0);
    c.lendo.store(0);
    c.geracao.store(g + 1, std::memory_order_release);
    meio_ = meio;
    largura_ = largura;
    altura_ = altura;
    tela_largura_ = tela_largura;
    tela_altura_ = tela_altura;
    por_segundo_ = por_segundo;
}

void Saida::esvaziar() {
    falta_ = false;
    if (cabecalho_ && meio_ != nenhum) anunciar(nenhum, 0, 0, 0, 0, 0, nullptr);
}

bool Saida::mandar(Desenhista& d, bool novo, int largura, int altura, int tela_largura, int tela_altura, int por_segundo) {
    auto& c = ver();
    const bool pela_placa = !texturas_falharam_ && c.so_memoria.load(std::memory_order_acquire) == 0;
    const bool mesma = largura == largura_ && altura == altura_ && tela_largura == tela_largura_ && tela_altura == tela_altura_ && por_segundo == por_segundo_;
    const auto n = c.vez.load(std::memory_order_relaxed);
    if (pela_placa && d.usa_gpu()) {
        Texturas t;
        // Sem as texturas, continua pela memória.
        texturas_falharam_ = !d.compartilhar(largura, altura, t);
        if (!texturas_falharam_) {
            if (!mesma || meio_ != textura || t.nova) anunciar(textura, largura, altura, tela_largura, tela_altura, por_segundo, &t);
            falta_ = false;
            // O OBS pode estar mostrando uma das outras duas; a que está livre muda sozinha.
            for (std::uint32_t k = 1; k < lugares; ++k) {
                const auto v = (n + k) % lugares;
                bool ocupada = false;
                if (!d.mandar(static_cast<int>(v), ocupada)) return false;
                if (ocupada) continue;
                c.vez.store(v, std::memory_order_release);
                c.quadro.store(++enviados_, std::memory_order_release);
                break;
            }
            return true;
        }
    }
    if (!mesma || meio_ != memoria) anunciar(memoria, largura, altura, tela_largura, tela_altura, por_segundo, nullptr);
    if (meio_ != memoria) return true; // faltou memória; tenta de novo no próximo
    bool pronta = false;
    if (!d.copiar(Destino::saida, largura, altura, false, copia_, pronta)) return false;
    falta_ = novo && d.usa_gpu();
    if (!pronta) return true;
    std::uint32_t v = 0;
    while (v == c.vez.load(std::memory_order_relaxed) || v == c.lendo.load(std::memory_order_seq_cst)) ++v;
    std::memcpy(static_cast<std::uint8_t*>(pontos_.dados()) + v * Leitor::tamanho(static_cast<std::uint32_t>(largura), static_cast<std::uint32_t>(altura)), copia_.p.data(), copia_.p.size() * 4);
    c.vez.store(v, std::memory_order_seq_cst);
    c.quadro.store(++enviados_, std::memory_order_release);
    return true;
}

void Saida::contar(vp_saida& e) const {
    e.ligada = cabecalho_ ? 1 : 0;
    e.ocupada = ocupada_ ? 1 : 0;
    e.recebendo = havia_leitor_ ? 1 : 0;
    e.meio = meio_;
    e.largura = static_cast<std::uint32_t>(largura_);
    e.altura = static_cast<std::uint32_t>(altura_);
    e.enviados = enviados_;
}

} // namespace pngtube
