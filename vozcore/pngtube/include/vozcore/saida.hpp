// Como o personagem passa do VozCore para o OBS, usado pelos dois lados.
//
// Uma memória com nome guarda o cabeçalho. As imagens vão por três texturas da placa de
// vídeo, que não passam pelo processador, ou por três quadros em outra memória quando os
// programas usam placas diferentes ou não há placa. Quem escreve nunca espera quem lê: usa
// sempre um dos três lugares que ninguém está vendo.
#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <utility>

#if defined(_WIN32)
#  include <windows.h>
#  include <sddl.h>
#else
#  include <fcntl.h>
#  include <sys/mman.h>
#  include <sys/stat.h>
#  include <time.h>
#  include <unistd.h>
#endif

namespace vozcore::saida {

inline constexpr char nome_padrao[] = "VozCorePersonagem";
inline constexpr std::uint32_t marca = 0x54505A56; // "VZPT"
inline constexpr std::uint32_t versao = 1;         // muda quando o cabeçalho muda
inline constexpr std::uint32_t lugares = 3;
inline constexpr std::uint32_t maior_lado = 4096;
inline constexpr std::uint64_t prazo_ms = 2000; // sem sinal por este tempo, o outro lado fechou

enum Meio : std::uint32_t { nenhum = 0, memoria = 1, textura = 2 };

struct Cabecalho {
    std::atomic<std::uint32_t> marca;
    std::uint32_t versao;
    // Quem escreve muda os campos com `geracao` ímpar; par quer dizer que estão prontos.
    std::atomic<std::uint32_t> geracao;
    std::atomic<std::uint32_t> meio;
    std::atomic<std::uint32_t> largura, altura;           // da imagem
    std::atomic<std::uint32_t> tela_largura, tela_altura; // do personagem, que não muda com a qualidade
    std::atomic<std::uint32_t> processo;                  // de quem escreve
    std::atomic<std::uint32_t> por_segundo;
    std::atomic<std::uint32_t> alcas[lugares];            // das texturas
    std::atomic<std::uint32_t> vez;                       // o lugar com a imagem mais nova
    std::atomic<std::uint32_t> lendo;                     // o lugar em uso por quem lê
    std::atomic<std::uint32_t> so_memoria;                // quem lê não conseguiu abrir as texturas
    std::atomic<std::uint64_t> quadro;                    // zero enquanto não há imagem
    std::atomic<std::uint64_t> batida;                    // quando quem escreve deu sinal
    std::atomic<std::uint64_t> leitura;                   // quando quem lê mostrou o personagem
};
static_assert(std::atomic<std::uint64_t>::is_always_lock_free && sizeof(Cabecalho) == 88);

// O mesmo relógio nos dois programas.
inline std::uint64_t agora_ms() {
#if defined(_WIN32)
    return GetTickCount64();
#else
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return static_cast<std::uint64_t>(t.tv_sec) * 1000 + static_cast<std::uint64_t>(t.tv_nsec) / 1000000;
#endif
}

inline bool recente(std::uint64_t quando, std::uint64_t agora) { return quando != 0 && agora < quando + prazo_ms; }

inline std::uint32_t este_processo() {
#if defined(_WIN32)
    return GetCurrentProcessId();
#else
    return static_cast<std::uint32_t>(getpid());
#endif
}

// Memória com nome que só este usuário, nesta sessão, pode abrir.
class Memoria {
public:
    Memoria() = default;
    Memoria(const Memoria&) = delete;
    Memoria& operator=(const Memoria&) = delete;
    Memoria(Memoria&& o) noexcept { trocar(o); }
    Memoria& operator=(Memoria&& o) noexcept {
        Memoria m(std::move(o));
        trocar(m);
        return *this;
    }
    ~Memoria() { fechar(); }

    void* dados() const noexcept { return dados_; }
    explicit operator bool() const noexcept { return dados_ != nullptr; }

    // Cria, ou abre a que já existe com pelo menos este tamanho.
    bool criar(const std::string& nome, std::size_t bytes) {
        fechar();
#if defined(_WIN32)
        PSECURITY_DESCRIPTOR regras = nullptr;
        if (!so_deste_usuario(regras)) return false;
        SECURITY_ATTRIBUTES sa{sizeof sa, regras, FALSE};
        alca_ = CreateFileMappingW(INVALID_HANDLE_VALUE, &sa, PAGE_READWRITE, static_cast<DWORD>(static_cast<std::uint64_t>(bytes) >> 32U), static_cast<DWORD>(bytes), caminho(nome).c_str());
        LocalFree(regras);
#else
        alca_ = shm_open(caminho(nome).c_str(), O_CREAT | O_RDWR | O_CLOEXEC, 0600);
        struct stat s{};
        if (alca_ >= 0 && (fstat(alca_, &s) != 0 || (static_cast<std::size_t>(s.st_size) < bytes && ftruncate(alca_, static_cast<off_t>(bytes)) != 0))) fechar();
#endif
        return mapear(bytes);
    }

    bool abrir(const std::string& nome, std::size_t bytes) {
        fechar();
#if defined(_WIN32)
        alca_ = OpenFileMappingW(FILE_MAP_READ | FILE_MAP_WRITE, FALSE, caminho(nome).c_str());
#else
        alca_ = shm_open(caminho(nome).c_str(), O_RDWR | O_CLOEXEC, 0);
#endif
        return mapear(bytes);
    }

    // No Windows a memória some com o último que a usa; no Linux é preciso apagar o nome.
    static void apagar([[maybe_unused]] const std::string& nome) {
#if !defined(_WIN32)
        shm_unlink(caminho(nome).c_str());
#endif
    }

    void fechar() {
#if defined(_WIN32)
        if (dados_ != nullptr) UnmapViewOfFile(dados_);
        if (alca_ != nullptr) CloseHandle(alca_);
        alca_ = nullptr;
#else
        if (dados_ != nullptr) munmap(dados_, bytes_);
        if (alca_ >= 0) close(alca_);
        alca_ = -1;
#endif
        dados_ = nullptr;
        bytes_ = 0;
    }

private:
    void trocar(Memoria& o) noexcept {
        std::swap(alca_, o.alca_);
        std::swap(dados_, o.dados_);
        std::swap(bytes_, o.bytes_);
    }

    // Falha se a memória é menor do que o esperado: ler além do fim derrubaria o programa.
    bool mapear(std::size_t bytes) {
#if defined(_WIN32)
        if (alca_ == nullptr) return false;
        dados_ = MapViewOfFile(alca_, FILE_MAP_READ | FILE_MAP_WRITE, 0, 0, bytes);
        if (dados_ == nullptr) fechar();
#else
        struct stat s{};
        if (alca_ < 0) return false;
        if (fstat(alca_, &s) != 0 || s.st_uid != geteuid() || static_cast<std::size_t>(s.st_size) < bytes) {
            fechar();
            return false;
        }
        void* p = mmap(nullptr, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, alca_, 0);
        if (p == MAP_FAILED) fechar();
        else dados_ = p;
#endif
        bytes_ = dados_ != nullptr ? bytes : 0;
        return dados_ != nullptr;
    }

#if defined(_WIN32)
    static std::wstring caminho(const std::string& nome) { return L"Local\\" + std::wstring(nome.begin(), nome.end()); }

    static bool so_deste_usuario(PSECURITY_DESCRIPTOR& regras) {
        HANDLE ficha = nullptr;
        if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &ficha)) return false;
        alignas(TOKEN_USER) unsigned char dados[sizeof(TOKEN_USER) + SECURITY_MAX_SID_SIZE];
        DWORD n = 0;
        LPWSTR sid = nullptr;
        const bool certo = GetTokenInformation(ficha, TokenUser, dados, sizeof dados, &n) != 0 && ConvertSidToStringSidW(reinterpret_cast<TOKEN_USER*>(dados)->User.Sid, &sid) != 0;
        CloseHandle(ficha);
        if (!certo) return false;
        // A segunda parte deixa o OBS comum ler um VozCore aberto como administrador.
        const auto texto = L"D:P(A;;GA;;;" + std::wstring(sid) + L")S:(ML;;NW;;;ME)";
        LocalFree(sid);
        return ConvertStringSecurityDescriptorToSecurityDescriptorW(texto.c_str(), SDDL_REVISION_1, &regras, nullptr) != 0;
    }

    HANDLE alca_ = nullptr;
#else
    static std::string caminho(const std::string& nome) { return "/" + nome + "-" + std::to_string(geteuid()); }
    int alca_ = -1;
#endif
    void* dados_ = nullptr;
    std::size_t bytes_ = 0;
};

// Cada tamanho de imagem tem a própria memória, então quem lê nunca vê uma pela metade.
inline std::string nome_dos_pontos(const std::string& nome, std::uint32_t processo, std::uint32_t geracao) {
    return nome + "-" + std::to_string(processo) + "-" + std::to_string(geracao);
}

// --- Quem lê ---

struct Recebida {
    Meio meio = nenhum;
    std::uint32_t geracao = 0;
    std::uint32_t largura = 0, altura = 0, tela_largura = 0, tela_altura = 0, por_segundo = 0;
    std::uint32_t alcas[lugares]{};
};

// Encontra o VozCore, acompanha as mudanças dele e se reconecta sozinho. Uma thread só.
class Leitor {
public:
    explicit Leitor(std::string nome = nome_padrao) : nome_(std::move(nome)) {}

    // Chame a cada quadro. Falso com o VozCore fechado, o envio desligado ou sem personagem.
    bool atualizar(bool mostrando) {
        const auto agora = agora_ms();
        if (!cabecalho_) {
            if (agora < tentar_) return false;
            tentar_ = agora + 500;
            if (!cabecalho_.abrir(nome_, sizeof(Cabecalho))) return false;
        }
        auto& c = ver();
        if (c.marca.load(std::memory_order_acquire) != marca || c.versao != versao || !recente(c.batida.load(std::memory_order_acquire), agora)) {
            soltar();
            tentar_ = agora + 500;
            return false;
        }
        if (mostrando) c.leitura.store(agora, std::memory_order_release);
        const auto g = c.geracao.load(std::memory_order_acquire);
        if (g != atual_.geracao && (g & 1U) == 0 && !receber(c, g)) return false;
        return atual_.meio != nenhum && c.quadro.load(std::memory_order_acquire) != 0;
    }

    const Recebida& atual() const { return atual_; }
    std::uint64_t quadro() const { return cabecalho_ ? ver().quadro.load(std::memory_order_acquire) : 0; }
    std::uint32_t vez() const { return ver().vez.load(std::memory_order_acquire) % lugares; }

    // As texturas não abrem neste programa: pede para receber pela memória.
    void pedir_memoria() {
        if (cabecalho_) ver().so_memoria.store(1, std::memory_order_release);
    }

    // Os pontos mais novos, em BGRA com a cor multiplicada pelo alfa. Valem até a próxima chamada.
    const std::uint8_t* pontos() {
        if (!pontos_ || atual_.meio != memoria) return nullptr;
        auto& c = ver();
        // Marca antes de ler e confere depois: quem escreve pode ter acabado de passar para outro.
        std::uint32_t v = 0;
        do {
            v = vez();
            c.lendo.store(v, std::memory_order_seq_cst);
        } while (v != vez());
        return static_cast<const std::uint8_t*>(pontos_.dados()) + v * tamanho(atual_.largura, atual_.altura);
    }

    void soltar() {
        pontos_.fechar();
        cabecalho_.fechar();
        atual_ = {};
    }

    static std::size_t tamanho(std::uint32_t largura, std::uint32_t altura) { return static_cast<std::size_t>(largura) * altura * 4; }

private:
    Cabecalho& ver() const { return *static_cast<Cabecalho*>(cabecalho_.dados()); }

    // Os números vêm de outro programa: só valem depois de conferidos.
    bool receber(const Cabecalho& c, std::uint32_t g) {
        Recebida r;
        r.geracao = g;
        // Em ordem, para que a última conferência aconteça mesmo depois destas leituras.
        r.meio = static_cast<Meio>(c.meio.load(std::memory_order_acquire));
        r.largura = c.largura.load(std::memory_order_acquire);
        r.altura = c.altura.load(std::memory_order_acquire);
        r.tela_largura = c.tela_largura.load(std::memory_order_acquire);
        r.tela_altura = c.tela_altura.load(std::memory_order_acquire);
        r.por_segundo = c.por_segundo.load(std::memory_order_acquire);
        const auto processo = c.processo.load(std::memory_order_acquire);
        for (std::uint32_t i = 0; i < lugares; ++i) r.alcas[i] = c.alcas[i].load(std::memory_order_acquire);
        if (c.geracao.load(std::memory_order_relaxed) != g) return false; // mudou no meio
        const auto cabe = [](std::uint32_t v) { return v >= 1 && v <= maior_lado; };
        if (r.meio > textura || (r.meio != nenhum && !(cabe(r.largura) && cabe(r.altura) && cabe(r.tela_largura) && cabe(r.tela_altura)))) r.meio = nenhum;
        pontos_.fechar();
        if (r.meio == memoria && !pontos_.abrir(nome_dos_pontos(nome_, processo, g), lugares * tamanho(r.largura, r.altura))) r.meio = nenhum;
        atual_ = r;
        return true;
    }

    std::string nome_;
    Memoria cabecalho_, pontos_;
    Recebida atual_;
    std::uint64_t tentar_ = 0;
};

} // namespace vozcore::saida
