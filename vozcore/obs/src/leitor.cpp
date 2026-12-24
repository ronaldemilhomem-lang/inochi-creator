#include "leitor.hpp"

#include <obs-module.h>

#include <algorithm>
#include <exception>

#if defined(_WIN32)
#include <windows.h>
#else
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#include <cstring>
#endif

namespace {
constexpr std::size_t maior_linha = 16384;
constexpr int espera_ms = 1000; // entre tentativas

// Junta pedaços em linhas e passa cada uma adiante. Devolve false se a outra
// ponta não respeita o formato.
template <typename F>
bool separar(std::string& resto, const char* dados, std::size_t n, F linha) {
    resto.append(dados, n);
    std::size_t de = 0;
    for (std::size_t fim; (fim = resto.find('\n', de)) != std::string::npos; de = fim + 1)
        linha(std::string_view(resto).substr(de, fim - de));
    resto.erase(0, de);
    return resto.size() <= maior_linha;
}
} // namespace

std::shared_ptr<Leitor> Leitor::comum() {
    static std::mutex trava;
    static std::weak_ptr<Leitor> atual;
    const std::lock_guard guarda(trava);
    auto l = atual.lock();
    if (!l) atual = l = std::make_shared<Leitor>();
    return l;
}

Estado Leitor::estado() const {
    const std::lock_guard guarda(trava_);
    auto e = estado_;
    if (Relogio::now() - e.ultima_voz > std::chrono::milliseconds(500)) {
        e.falando = false;
        e.volume = -100;
        e.fonema.clear();
        e.entonacao.clear();
    }
    return e;
}

void Leitor::receber(std::string_view linha) {
    obs_data_t* d = obs_data_create_from_json(std::string(linha).c_str());
    if (d == nullptr) return;
    const std::string_view tipo = obs_data_get_string(d, "tipo");
    {
        const std::lock_guard guarda(trava_);
        if (tipo == "voz") {
            estado_.falando = obs_data_get_bool(d, "falando");
            // Campo desligado no VozCore não vem na mensagem.
            estado_.volume = obs_data_has_user_value(d, "volume") ? static_cast<float>(std::clamp(obs_data_get_double(d, "volume"), -100.0, 0.0)) : -100.0F;
            estado_.fonema = obs_data_get_string(d, "fonema");
            estado_.entonacao = obs_data_get_string(d, "entonacao");
            estado_.ultima_voz = Relogio::now();
        } else if (tipo == "palavra") {
            estado_.palavra = obs_data_get_string(d, "palavra");
            estado_.ultima_palavra = Relogio::now();
        }
    }
    obs_data_release(d);
}

#if defined(_WIN32)

Leitor::Leitor() : aviso_(CreateEventW(nullptr, TRUE, FALSE, nullptr)), thread_([this] { rodar(); }) {}

Leitor::~Leitor() {
    parar_ = true;
    SetEvent(aviso_);
    thread_.join();
    CloseHandle(aviso_);
}

void Leitor::rodar() {
    while (!parar_) {
        try {
            ler_conexao();
        } catch (const std::exception&) { // falta de memória não pode derrubar o OBS
            blog(LOG_WARNING, "[vozcore] a leitura falhou e vai recomeçar");
        }
        {
            const std::lock_guard guarda(trava_);
            estado_ = {};
        }
        WaitForSingleObject(aviso_, espera_ms);
    }
}

void Leitor::ler_conexao() {
    // SECURITY_IDENTIFICATION: quem abriu a conexão não pode agir em nome do OBS.
    HANDLE tubo = CreateFileW(L"\\\\.\\pipe\\VozCore", GENERIC_READ, 0, nullptr, OPEN_EXISTING,
                              FILE_FLAG_OVERLAPPED | SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION, nullptr);
    if (tubo == INVALID_HANDLE_VALUE) return;
    {
        const std::lock_guard guarda(trava_);
        estado_.conectado = true;
    }
    OVERLAPPED o{};
    o.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    char lote[4096];
    std::string resto;
    while (!parar_) {
        DWORD lidos = 0;
        if (!ReadFile(tubo, lote, sizeof lote, nullptr, &o)) {
            if (GetLastError() != ERROR_IO_PENDING) break;
            const HANDLE esperas[] = {o.hEvent, aviso_};
            // O VozCore manda algo a cada segundo; cinco calado é uma conexão morta.
            if (WaitForMultipleObjects(2, esperas, FALSE, 5000) != WAIT_OBJECT_0) {
                CancelIoEx(tubo, &o);
                GetOverlappedResult(tubo, &o, &lidos, TRUE);
                break;
            }
        }
        if (!GetOverlappedResult(tubo, &o, &lidos, FALSE) || lidos == 0) break;
        ResetEvent(o.hEvent);
        if (!separar(resto, lote, lidos, [this](std::string_view l) { receber(l); })) break;
    }
    CloseHandle(o.hEvent);
    CloseHandle(tubo);
}

#else // usado só para testar o plugin no Linux, onde o .NET troca o pipe por um socket

Leitor::Leitor() {
    if (pipe(aviso_) != 0) aviso_[0] = aviso_[1] = -1;
    thread_ = std::thread([this] { rodar(); });
}

Leitor::~Leitor() {
    parar_ = true;
    if (write(aviso_[1], "x", 1) < 0) blog(LOG_WARNING, "[vozcore] falha ao encerrar");
    thread_.join();
    close(aviso_[0]);
    close(aviso_[1]);
}

void Leitor::rodar() {
    while (!parar_) {
        try {
            ler_conexao();
        } catch (const std::exception&) { // falta de memória não pode derrubar o OBS
            blog(LOG_WARNING, "[vozcore] a leitura falhou e vai recomeçar");
        }
        {
            const std::lock_guard guarda(trava_);
            estado_ = {};
        }
        pollfd p{aviso_[0], POLLIN, 0};
        poll(&p, 1, espera_ms);
    }
}

void Leitor::ler_conexao() {
    const int s = socket(AF_UNIX, SOCK_STREAM, 0);
    sockaddr_un e{};
    e.sun_family = AF_UNIX;
    std::strncpy(e.sun_path, "/tmp/CoreFxPipe_VozCore", sizeof e.sun_path - 1);
    if (s >= 0 && connect(s, reinterpret_cast<sockaddr*>(&e), sizeof e) == 0) {
        {
            const std::lock_guard guarda(trava_);
            estado_.conectado = true;
        }
        char lote[4096];
        std::string resto;
        while (!parar_) {
            pollfd p[] = {{s, POLLIN, 0}, {aviso_[0], POLLIN, 0}};
            if (poll(p, 2, 5000) <= 0 || p[1].revents != 0) break;
            const auto n = read(s, lote, sizeof lote);
            if (n <= 0 || !separar(resto, lote, static_cast<std::size_t>(n), [this](std::string_view l) { receber(l); })) break;
        }
    }
    if (s >= 0) close(s);
}

#endif
