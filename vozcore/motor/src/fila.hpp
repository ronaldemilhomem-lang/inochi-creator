#pragma once

#include <algorithm>
#include <atomic>
#include <bit>
#include <cstddef>
#include <span>
#include <vector>

namespace vozcore {

// Fila circular para uma thread que escreve e uma que lê, sem travas.
// Os índices só crescem; a posição real é o índice módulo a capacidade.
template <typename T>
class Fila {
public:
    explicit Fila(std::size_t minimo)
        : dados_(std::bit_ceil(minimo)), mascara_(dados_.size() - 1) {}

    std::size_t escrever(std::span<const T> origem) noexcept {
        const auto fim = escrita_.load(std::memory_order_relaxed);
        const auto livre = dados_.size() - (fim - leitura_.load(std::memory_order_acquire));
        const auto n = std::min(livre, origem.size());
        for (std::size_t i = 0; i < n; ++i) dados_[(fim + i) & mascara_] = origem[i];
        escrita_.store(fim + n, std::memory_order_release);
        return n;
    }

    // Lê o destino inteiro ou não lê nada.
    bool ler(std::span<T> destino) noexcept {
        const auto inicio = leitura_.load(std::memory_order_relaxed);
        if (escrita_.load(std::memory_order_acquire) - inicio < destino.size()) return false;
        for (std::size_t i = 0; i < destino.size(); ++i)
            destino[i] = dados_[(inicio + i) & mascara_];
        leitura_.store(inicio + destino.size(), std::memory_order_release);
        return true;
    }

    // Lê o que houver, até encher o destino.
    std::size_t ler_ate(std::span<T> destino) noexcept {
        const auto prontos = escrita_.load(std::memory_order_acquire) -
                             leitura_.load(std::memory_order_relaxed);
        const auto n = std::min(prontos, destino.size());
        return ler(destino.first(n)) ? n : 0;
    }

    // Mostra o próximo item sem retirá-lo.
    bool espiar(T& item) const noexcept {
        const auto inicio = leitura_.load(std::memory_order_relaxed);
        if (escrita_.load(std::memory_order_acquire) == inicio) return false;
        item = dados_[inicio & mascara_];
        return true;
    }

    std::size_t livre() const noexcept { // para a thread que escreve
        return dados_.size() - (escrita_.load(std::memory_order_relaxed) -
                                leitura_.load(std::memory_order_acquire));
    }

    std::size_t capacidade() const noexcept { return dados_.size(); }

private:
    std::vector<T> dados_;
    std::size_t mascara_;
    alignas(64) std::atomic<std::size_t> escrita_{0};
    alignas(64) std::atomic<std::size_t> leitura_{0};
};

} // namespace vozcore
