/*
    Copyright © 2026, InochiVTuber contributors
    Distributed under the 2-Clause BSD License, see LICENSE file.
    SPDX-License-Identifier: BSD-2-Clause

    Implementação do módulo piloto da P03. Dentro do módulo, erros usam exceções C++;
    na fronteira, guard() converte toda exceção em ivt_status e guarda a mensagem na
    thread chamadora. Nenhuma função exportada deixa exceção escapar (todas noexcept).
*/
#include "ivt_piloto.h"

#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <exception>
#include <memory>
#include <new>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

static_assert(sizeof(void*) == 8, "a ABI do InochiVTuber é somente 64 bits");
static_assert(sizeof(float) == 4, "float32");
static_assert(sizeof(ivt_piloto_config) == IVT_PILOTO_CONFIG_SIZE_V1, "layout de ivt_piloto_config");
static_assert(offsetof(ivt_piloto_config, struct_size) == 0, "layout de ivt_piloto_config");
static_assert(offsetof(ivt_piloto_config, flags) == 4, "layout de ivt_piloto_config");
static_assert(offsetof(ivt_piloto_config, max_vertices) == 8, "layout de ivt_piloto_config");

namespace {

std::atomic<std::uint64_t> g_live_objects{0};
thread_local std::string t_last_error;

/* Conta objetos entregues ao chamador para os testes de propriedade. */
struct Counted {
    Counted() noexcept { g_live_objects.fetch_add(1, std::memory_order_relaxed); }
    ~Counted() { g_live_objects.fetch_sub(1, std::memory_order_relaxed); }
    Counted(const Counted&) = delete;
    Counted& operator=(const Counted&) = delete;
};

/* Erro esperado: carrega o código que atravessa a fronteira. */
class Failure : public std::exception {
public:
    Failure(ivt_status status, std::string message) : status_(status), message_(std::move(message)) {}
    ivt_status status() const noexcept { return status_; }
    const char* what() const noexcept override { return message_.c_str(); }

private:
    ivt_status status_;
    std::string message_;
};

[[noreturn]] void fail(ivt_status status, const char* message) {
    throw Failure(status, message);
}

/* Q07-ABI-REQ-01: macro, não função. O MSVC /analyze examina cada função isoladamente e
   não sabia que require(p != nullptr, ...) não retorna com p nulo (C6011). Expandido no
   local, o desvio para fail() [[noreturn]] fica visível. Só para uso como instrução. */
#define require(condition, message) \
    if (condition) {                \
    } else                          \
        fail(IVT_ERR_INVALID_ARGUMENT, (message))

/* Nunca lança: se faltar memória para a mensagem, fica só o código. */
void set_error(const char* prefix, const char* detail) noexcept {
    try {
        t_last_error.assign(prefix);
        if (detail != nullptr) t_last_error.append(detail);
    } catch (...) {
        t_last_error.clear();
    }
}

template <class Body>
ivt_status guard(Body&& body) noexcept {
    t_last_error.clear();
    try {
        body();
        // Uma chamada reentrante que falhou dentro de um callback não pode deixar
        // mensagem de erro após o sucesso da operação externa.
        t_last_error.clear();
        return IVT_OK;
    } catch (const Failure& failure) {
        set_error("", failure.what());
        return failure.status();
    } catch (const std::bad_alloc&) {
        set_error("memória insuficiente no módulo", nullptr);
        return IVT_ERR_OUT_OF_MEMORY;
    } catch (const std::exception& exception) {
        set_error("exceção interna contida: ", exception.what());
        return IVT_ERR_INTERNAL;
    } catch (...) {
        set_error("exceção interna de tipo desconhecido contida", nullptr);
        return IVT_ERR_INTERNAL;
    }
}

/* Copia texto para buffer do chamador (padrão de duas chamadas). */
ivt_status copy_out(const std::string& text, char* buffer, std::uint64_t capacity,
                    std::uint64_t* out_needed) noexcept {
    const std::uint64_t needed = static_cast<std::uint64_t>(text.size()) + 1u;
    if (out_needed != nullptr) *out_needed = needed;
    /* Q07-ABI-NULL-01: nulo com capacidade 0 é a consulta de tamanho (BUFFER_TOO_SMALL).
       A decisão não depende mais de needed >= 1; o memcpy nunca recebe nulo. */
    if (buffer == nullptr) return capacity == 0 ? IVT_ERR_BUFFER_TOO_SMALL : IVT_ERR_INVALID_ARGUMENT;
    if (capacity < needed) return IVT_ERR_BUFFER_TOO_SMALL;
    std::memcpy(buffer, text.data(), text.size());
    buffer[text.size()] = '\0';
    return IVT_OK;
}

/* UTF-8 estrito: sem formas longas, sem substitutos, até U+10FFFF, sem NUL. */
bool valid_utf8_without_nul(const unsigned char* bytes, std::uint64_t length) noexcept {
    std::uint64_t i = 0;
    while (i < length) {
        const unsigned char lead = bytes[i];
        if (lead == 0) return false;
        if (lead < 0x80) { ++i; continue; }
        std::uint32_t codepoint;
        unsigned extra;
        if ((lead & 0xE0u) == 0xC0u) { codepoint = lead & 0x1Fu; extra = 1; }
        else if ((lead & 0xF0u) == 0xE0u) { codepoint = lead & 0x0Fu; extra = 2; }
        else if ((lead & 0xF8u) == 0xF0u) { codepoint = lead & 0x07u; extra = 3; }
        else return false;
        if (length - i <= extra) return false;
        for (unsigned k = 1; k <= extra; ++k) {
            const unsigned char next = bytes[i + k];
            if ((next & 0xC0u) != 0x80u) return false;
            codepoint = (codepoint << 6) | (next & 0x3Fu);
        }
        static const std::uint32_t minimum[4] = {0, 0x80u, 0x800u, 0x10000u};
        if (codepoint < minimum[extra]) return false;
        if (codepoint > 0x10FFFFu) return false;
        if (codepoint >= 0xD800u && codepoint <= 0xDFFFu) return false;
        i += extra + 1;
    }
    return true;
}

bool all_finite(const float* values, std::uint64_t n) noexcept {
    for (std::uint64_t i = 0; i < n; ++i) {
        if (!std::isfinite(values[i])) return false;
    }
    return true;
}

}  // namespace

struct ivt_piloto : Counted {
    std::uint64_t max_vertices = IVT_PILOTO_DEFAULT_MAX_VERTICES;
    std::string name;
    std::atomic<bool> busy{false};
    std::atomic<bool> cancel_requested{false};
    std::int32_t fail_next = IVT_PILOTO_FAIL_NONE;
};

struct ivt_piloto_buffer : Counted {
    std::vector<float> xy;
};

namespace {

/* Uma operação por handle; segunda chamada concorrente ou reentrante recebe IVT_ERR_BUSY. */
class BusyScope {
public:
    explicit BusyScope(ivt_piloto* handle) : handle_(handle) {
        if (handle_->busy.exchange(true, std::memory_order_acquire)) {
            fail(IVT_ERR_BUSY, "o handle já executa outra operação (chamada concorrente ou reentrante)");
        }
    }
    ~BusyScope() { handle_->busy.store(false, std::memory_order_release); }
    BusyScope(const BusyScope&) = delete;
    BusyScope& operator=(const BusyScope&) = delete;

private:
    ivt_piloto* handle_;
};

void check_cancel(ivt_piloto* handle) {
    if (handle->cancel_requested.exchange(false, std::memory_order_acq_rel)) {
        fail(IVT_ERR_CANCELLED, "operação cancelada por ivt_piloto_cancel");
    }
}

/* Falha simulada: exercita a contenção de exceções e a limpeza por RAII. */
void consume_fail_next(ivt_piloto* handle) {
    const std::int32_t kind = handle->fail_next;
    handle->fail_next = IVT_PILOTO_FAIL_NONE;
    switch (kind) {
        case IVT_PILOTO_FAIL_STD_EXCEPTION: throw std::runtime_error("falha simulada (std::runtime_error)");
        case IVT_PILOTO_FAIL_BAD_ALLOC: throw std::bad_alloc();
        case IVT_PILOTO_FAIL_UNKNOWN_EXCEPTION: throw 42;
        default: break;
    }
}

}  // namespace

IVT_PILOTO_API std::uint32_t IVT_CALL ivt_piloto_abi_version(void) noexcept {
    return IVT_PILOTO_ABI_VERSION;
}

IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_last_error(char* buffer, std::uint64_t capacity,
                                                         std::uint64_t* out_needed) noexcept {
    return copy_out(t_last_error, buffer, capacity, out_needed);
}

IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_create(const ivt_piloto_config* config,
                                                     ivt_piloto** out_handle) noexcept {
    return guard([&] {
        require(out_handle != nullptr, "out_handle nulo");
        *out_handle = nullptr;
        std::uint64_t max_vertices = IVT_PILOTO_DEFAULT_MAX_VERTICES;
        if (config != nullptr) {
            if (config->struct_size < IVT_PILOTO_CONFIG_SIZE_V1 || config->struct_size > 4096u) {
                fail(IVT_ERR_INVALID_ARGUMENT, "struct_size fora do intervalo aceito");
            }
            const auto* bytes = reinterpret_cast<const unsigned char*>(config);
            for (std::uint32_t i = IVT_PILOTO_CONFIG_SIZE_V1; i < config->struct_size; ++i) {
                if (bytes[i] != 0) fail(IVT_ERR_UNSUPPORTED, "campos de versão futura preenchidos");
            }
            if (config->flags != 0) fail(IVT_ERR_UNSUPPORTED, "flags desconhecidas");
            if (config->max_vertices > IVT_PILOTO_HARD_MAX_VERTICES) {
                fail(IVT_ERR_LIMIT_EXCEEDED, "max_vertices acima do limite rígido (2^28)");
            }
            if (config->max_vertices != 0) max_vertices = config->max_vertices;
        }
        auto handle = std::make_unique<ivt_piloto>();
        handle->max_vertices = max_vertices;
        *out_handle = handle.release();
    });
}

IVT_PILOTO_API void IVT_CALL ivt_piloto_destroy(ivt_piloto* handle) noexcept {
    delete handle;
}

IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_set_name(ivt_piloto* handle, const char* utf8,
                                                       std::uint64_t length) noexcept {
    return guard([&] {
        require(handle != nullptr, "handle nulo");
        require(utf8 != nullptr || length == 0, "texto nulo com comprimento diferente de zero");
        BusyScope busy(handle);
        if (length > IVT_PILOTO_MAX_NAME_BYTES) fail(IVT_ERR_LIMIT_EXCEEDED, "nome acima de 256 bytes");
        const auto* bytes = reinterpret_cast<const unsigned char*>(utf8);
        require(length == 0 || valid_utf8_without_nul(bytes, length), "nome não é UTF-8 válido sem NUL");
        handle->name.assign(utf8 == nullptr ? "" : utf8, static_cast<std::size_t>(length));
    });
}

IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_get_name(ivt_piloto* handle, char* buffer,
                                                       std::uint64_t capacity,
                                                       std::uint64_t* out_needed) noexcept {
    return guard([&] {
        require(handle != nullptr, "handle nulo");
        BusyScope busy(handle);
        const ivt_status status = copy_out(handle->name, buffer, capacity, out_needed);
        if (status == IVT_ERR_BUFFER_TOO_SMALL) fail(status, "buffer menor que o nome; ver out_needed");
        if (status != IVT_OK) fail(status, "buffer nulo com capacidade diferente de zero");
    });
}

IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_transform(ivt_piloto* handle, const float* in_xy,
                                                        std::uint64_t count, const float* matrix6,
                                                        float* out_xy,
                                                        std::uint64_t out_capacity) noexcept {
    return guard([&] {
        require(handle != nullptr, "handle nulo");
        require(matrix6 != nullptr, "matriz nula");
        BusyScope busy(handle);
        if (count == 0) return;
        require(in_xy != nullptr && out_xy != nullptr, "ponteiro de vértices nulo");
        if (count > handle->max_vertices) fail(IVT_ERR_LIMIT_EXCEEDED, "count acima de max_vertices");
        if (out_capacity < count) fail(IVT_ERR_BUFFER_TOO_SMALL, "out_capacity menor que count");
        const std::uintptr_t in_begin = reinterpret_cast<std::uintptr_t>(in_xy);
        const std::uintptr_t out_begin = reinterpret_cast<std::uintptr_t>(out_xy);
        const std::uintptr_t bytes = static_cast<std::uintptr_t>(count) * 2u * sizeof(float);
        if (in_begin != out_begin && in_begin < out_begin + bytes && out_begin < in_begin + bytes) {
            fail(IVT_ERR_INVALID_ARGUMENT, "entrada e saída com sobreposição parcial");
        }
        require(all_finite(matrix6, 6), "matriz com valor não finito");
        require(all_finite(in_xy, count * 2u), "vértice com valor não finito");
        consume_fail_next(handle);
        const float a = matrix6[0], b = matrix6[1], c = matrix6[2];
        const float d = matrix6[3], tx = matrix6[4], ty = matrix6[5];
        // Validate every result before writing, including when input and output alias.
        // Finite inputs can still overflow float32; no partial result may escape.
        for (std::uint64_t i = 0; i < count; ++i) {
            const float x = in_xy[2 * i], y = in_xy[2 * i + 1];
            const float next_x = a * x + c * y + tx;
            const float next_y = b * x + d * y + ty;
            if (!std::isfinite(next_x) || !std::isfinite(next_y)) {
                fail(IVT_ERR_LIMIT_EXCEEDED, "resultado fora do intervalo float32 finito");
            }
        }
        for (std::uint64_t i = 0; i < count; ++i) {
            const float x = in_xy[2 * i];
            const float y = in_xy[2 * i + 1];
            out_xy[2 * i] = a * x + c * y + tx;
            out_xy[2 * i + 1] = b * x + d * y + ty;
        }
    });
}

IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_subdivide(ivt_piloto* handle, const float* in_xy,
                                                        std::uint64_t count, std::uint32_t iterations,
                                                        ivt_progress_fn progress, void* user_data,
                                                        ivt_piloto_buffer** out_buffer) noexcept {
    return guard([&] {
        require(out_buffer != nullptr, "out_buffer nulo");
        *out_buffer = nullptr;
        require(handle != nullptr, "handle nulo");
        BusyScope busy(handle);
        require(in_xy != nullptr, "ponteiro de vértices nulo");
        require(count >= 3, "polígono precisa de ao menos 3 vértices");
        if (iterations > IVT_PILOTO_MAX_ITERATIONS) fail(IVT_ERR_LIMIT_EXCEEDED, "iterations acima de 24");
        if (count > handle->max_vertices || (count << iterations) > handle->max_vertices) {
            fail(IVT_ERR_LIMIT_EXCEEDED, "resultado acima de max_vertices");
        }
        require(all_finite(in_xy, count * 2u), "vértice com valor não finito");
        check_cancel(handle);

        auto result = std::make_unique<ivt_piloto_buffer>();
        result->xy.assign(in_xy, in_xy + count * 2u);
        consume_fail_next(handle);  // a exceção simulada libera result por RAII
        std::vector<float> next;
        for (std::uint32_t iteration = 0; iteration < iterations; ++iteration) {
            check_cancel(handle);
            const std::vector<float>& current = result->xy;
            const std::size_t n = current.size() / 2u;
            next.assign(n * 4u, 0.0f);
            for (std::size_t i = 0; i < n; ++i) {
                const std::size_t j = (i + 1 == n) ? 0 : i + 1;
                const float x0 = current[2 * i], y0 = current[2 * i + 1];
                const float x1 = current[2 * j], y1 = current[2 * j + 1];
                next[4 * i + 0] = 0.75f * x0 + 0.25f * x1;
                next[4 * i + 1] = 0.75f * y0 + 0.25f * y1;
                next[4 * i + 2] = 0.25f * x0 + 0.75f * x1;
                next[4 * i + 3] = 0.25f * y0 + 0.75f * y1;
                if ((i & 0xFFFu) == 0xFFFu) check_cancel(handle);
            }
            result->xy.swap(next);
            if (progress != nullptr &&
                progress(user_data, iteration + 1u, iterations) != IVT_PROGRESS_CONTINUE) {
                fail(IVT_ERR_CANCELLED, "operação cancelada pelo callback de progresso");
            }
        }
        *out_buffer = result.release();
    });
}

#ifndef IVT_PILOTO_OMIT_CANCEL
IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_cancel(ivt_piloto* handle) noexcept {
    return guard([&] {
        require(handle != nullptr, "handle nulo");
        handle->cancel_requested.store(true, std::memory_order_release);
    });
}
#endif

IVT_PILOTO_API const float* IVT_CALL ivt_piloto_buffer_data(const ivt_piloto_buffer* buffer) noexcept {
    return buffer == nullptr ? nullptr : buffer->xy.data();
}

IVT_PILOTO_API std::uint64_t IVT_CALL ivt_piloto_buffer_count(const ivt_piloto_buffer* buffer) noexcept {
    return buffer == nullptr ? 0u : static_cast<std::uint64_t>(buffer->xy.size() / 2u);
}

IVT_PILOTO_API void IVT_CALL ivt_piloto_buffer_free(ivt_piloto_buffer* buffer) noexcept {
    delete buffer;
}

IVT_PILOTO_API std::uint64_t IVT_CALL ivt_piloto_debug_live_objects(void) noexcept {
    return g_live_objects.load(std::memory_order_relaxed);
}

IVT_PILOTO_API ivt_status IVT_CALL ivt_piloto_debug_fail_next(ivt_piloto* handle,
                                                              std::int32_t kind) noexcept {
    return guard([&] {
        require(handle != nullptr, "handle nulo");
        require(kind >= IVT_PILOTO_FAIL_NONE && kind <= IVT_PILOTO_FAIL_UNKNOWN_EXCEPTION,
                "tipo de falha simulada desconhecido");
        BusyScope busy(handle);
        handle->fail_next = kind;
    });
}
