// Captura pelo WASAPI em modo compartilhado, avisada por evento.
#include "canais.hpp"
#include "captura.hpp"

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

// A ordem importa: initguid.h faz os cabeçalhos seguintes criarem as chaves.
#include <audioclient.h>
#include <avrt.h>
#include <mmdeviceapi.h>
#include <wrl/client.h>

#include <initguid.h>
#include <propkeydef.h>

#include <functiondiscoverykeys_devpkey.h>
#include <mmreg.h>
#include <ks.h>
#include <ksmedia.h>

#include <array>
#include <cstring>
#include <optional>
#include <utility>

using Microsoft::WRL::ComPtr;

namespace vozcore {
namespace {

struct Com {
    HRESULT resultado = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    Com() = default;
    ~Com() { if (SUCCEEDED(resultado)) CoUninitialize(); }
    Com(const Com&) = delete;
    Com& operator=(const Com&) = delete;
};

struct Evento {
    HANDLE h = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    Evento() = default;
    ~Evento() { if (h != nullptr) CloseHandle(h); }
    Evento(const Evento&) = delete;
    Evento& operator=(const Evento&) = delete;
};

struct ApagarCom { void operator()(void* p) const noexcept { CoTaskMemFree(p); } };
template <typename T> using MemoriaCom = std::unique_ptr<T, ApagarCom>;

template <std::size_t N>
void copiar_utf8(const wchar_t* origem, char (&destino)[N]) noexcept {
    destino[0] = '\0';
    if (origem == nullptr) return;
    // Corta nomes longos por caractere, para nunca deixar um UTF-8 pela metade.
    int usados = static_cast<int>(wcslen(origem));
    while (usados > 0) {
        const int n = WideCharToMultiByte(CP_UTF8, 0, origem, usados, destino,
                                          static_cast<int>(N) - 1, nullptr, nullptr);
        if (n > 0) {
            destino[n] = '\0';
            return;
        }
        --usados;
    }
}

std::wstring de_utf8(const std::string& texto) {
    const int n = MultiByteToWideChar(CP_UTF8, 0, texto.data(), static_cast<int>(texto.size()), nullptr, 0);
    std::wstring saida(static_cast<std::size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, texto.data(), static_cast<int>(texto.size()), saida.data(), n);
    return saida;
}

HRESULT criar_enumerador(ComPtr<IMMDeviceEnumerator>& e) {
    return CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, IID_PPV_ARGS(&e));
}

std::wstring id_padrao(IMMDeviceEnumerator* e) {
    ComPtr<IMMDevice> d;
    LPWSTR id = nullptr;
    if (FAILED(e->GetDefaultAudioEndpoint(eCapture, eConsole, &d)) || FAILED(d->GetId(&id))) return {};
    const MemoriaCom<wchar_t> dono(id);
    return id;
}

constexpr std::size_t max_canais = 32;

enum class Amostra { f32, i16, i24, i32 };

bool descobrir_amostra(const WAVEFORMATEX& f, Amostra& tipo) {
    bool real = f.wFormatTag == WAVE_FORMAT_IEEE_FLOAT;
    bool inteiro = f.wFormatTag == WAVE_FORMAT_PCM;
    if (f.wFormatTag == WAVE_FORMAT_EXTENSIBLE) {
        const auto& e = reinterpret_cast<const WAVEFORMATEXTENSIBLE&>(f);
        real = e.SubFormat == KSDATAFORMAT_SUBTYPE_IEEE_FLOAT;
        inteiro = e.SubFormat == KSDATAFORMAT_SUBTYPE_PCM;
    }
    if (real && f.wBitsPerSample == 32) tipo = Amostra::f32;
    else if (inteiro && f.wBitsPerSample == 16) tipo = Amostra::i16;
    else if (inteiro && f.wBitsPerSample == 24) tipo = Amostra::i24;
    else if (inteiro && f.wBitsPerSample == 32) tipo = Amostra::i32;
    else return false;
    return true;
}

float ler_amostra(const BYTE* p, Amostra tipo) noexcept {
    switch (tipo) {
    case Amostra::f32: { float v; std::memcpy(&v, p, 4); return v; }
    case Amostra::i16: { std::int16_t v; std::memcpy(&v, p, 2); return v / 32768.0F; }
    case Amostra::i24: {
        const std::int32_t v = static_cast<std::int32_t>(
            (static_cast<std::uint32_t>(p[0]) << 8) | (static_cast<std::uint32_t>(p[1]) << 16) |
            (static_cast<std::uint32_t>(p[2]) << 24));
        return static_cast<float>(v / 2147483648.0);
    }
    default: { std::int32_t v; std::memcpy(&v, p, 4); return static_cast<float>(v / 2147483648.0); }
    }
}

class Microfone final : public FonteDeAudio {
public:
    ~Microfone() override {
        if (cliente_) cliente_->Stop();
    }

    HRESULT abrir(const std::string& id) {
        if (FAILED(com_.resultado)) return com_.resultado;
        if (evento_.h == nullptr) return HRESULT_FROM_WIN32(GetLastError());
        HRESULT hr = criar_enumerador(enumerador_);
        if (FAILED(hr)) return hr;
        segue_padrao_ = id.empty();
        ComPtr<IMMDevice> dispositivo;
        if (segue_padrao_) {
            hr = enumerador_->GetDefaultAudioEndpoint(eCapture, eConsole, &dispositivo);
            id_atual_ = id_padrao(enumerador_.Get());
        } else {
            hr = enumerador_->GetDevice(de_utf8(id).c_str(), &dispositivo);
        }
        if (FAILED(hr)) return hr;
        hr = dispositivo->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, &cliente_);
        if (FAILED(hr)) return hr;
        WAVEFORMATEX* bruto = nullptr;
        hr = cliente_->GetMixFormat(&bruto);
        if (FAILED(hr)) return hr;
        const MemoriaCom<WAVEFORMATEX> f(bruto);
        DWORD opcoes = AUDCLNT_STREAMFLAGS_EVENTCALLBACK;
        if (!descobrir_amostra(*f, tipo_) || f->nChannels == 0 || f->nChannels > max_canais ||
            f->nSamplesPerSec < 8000 || f->nSamplesPerSec > 192000) {
            // Um aparelho fora do comum (384 kHz, por exemplo): o Windows converte.
            f->wFormatTag = WAVE_FORMAT_IEEE_FLOAT;
            f->nChannels = 1;
            f->nSamplesPerSec = 48000;
            f->wBitsPerSample = 32;
            f->nBlockAlign = 4;
            f->nAvgBytesPerSec = 48000 * 4;
            f->cbSize = 0;
            tipo_ = Amostra::f32;
            opcoes |= AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY;
        }
        canais_ = f->nChannels;
        passo_ = f->nBlockAlign;
        formato_ = {f->nSamplesPerSec, f->nChannels};
        juntador_.emplace(canais_, f->nSamplesPerSec);
        // 100 ms de folga no Windows; os avisos chegam a cada período (10 ms, em geral).
        hr = cliente_->Initialize(AUDCLNT_SHAREMODE_SHARED, opcoes,
                                  1'000'000, 0, f.get(), nullptr);
        if (FAILED(hr)) return hr;
        if (FAILED(hr = cliente_->SetEventHandle(evento_.h))) return hr;
        if (FAILED(hr = cliente_->GetService(IID_PPV_ARGS(&captura_)))) return hr;
        ultima_conferencia_ = GetTickCount64();
        return cliente_->Start();
    }

    Formato formato() const override { return formato_; }

    Leitura ler(std::vector<float>& mono, std::int64_t& tempo_ns, bool& descontinuidade,
                std::uint32_t espera_ms) override {
        mono.clear();
        if (padrao_mudou()) return Leitura::perdida;
        UINT32 quadros = 0;
        HRESULT hr = captura_->GetNextPacketSize(&quadros);
        if (SUCCEEDED(hr) && quadros == 0) {
            if (WaitForSingleObject(evento_.h, espera_ms) == WAIT_TIMEOUT) return Leitura::nada;
            hr = captura_->GetNextPacketSize(&quadros);
        }
        if (FAILED(hr)) return Leitura::perdida;
        // Um aviso pode chegar sem pacote pronto. Quem chama percebe se isso continuar.
        if (quadros == 0) return Leitura::audio;

        BYTE* dados = nullptr;
        DWORD avisos = 0;
        UINT64 relogio = 0;
        hr = captura_->GetBuffer(&dados, &quadros, &avisos, nullptr, &relogio);
        if (FAILED(hr)) return Leitura::perdida;
        if (hr == AUDCLNT_S_BUFFER_EMPTY) return Leitura::audio;
        mono.resize(quadros);
        if ((avisos & AUDCLNT_BUFFERFLAGS_SILENT) == 0) {
            const std::size_t largura = passo_ / canais_;
            for (UINT32 i = 0; i < quadros; ++i) {
                std::array<float, max_canais> quadro;
                for (std::uint32_t c = 0; c < canais_; ++c)
                    quadro[c] = ler_amostra(dados + static_cast<std::size_t>(i) * passo_ + c * largura, tipo_);
                mono[i] = juntador_->juntar(quadro.data());
            }
        }
        // O primeiro pacote sempre vem com o aviso de descontinuidade.
        descontinuidade = !primeiro_ && (avisos & AUDCLNT_BUFFERFLAGS_DATA_DISCONTINUITY) != 0;
        primeiro_ = false;
        const bool relogio_valido = (avisos & AUDCLNT_BUFFERFLAGS_TIMESTAMP_ERROR) == 0;
        tempo_ns = relogio_valido ? static_cast<std::int64_t>(relogio) * 100 : 0;
        return FAILED(captura_->ReleaseBuffer(quadros)) ? Leitura::perdida : Leitura::audio;
    }

private:
    bool padrao_mudou() {
        const auto agora = GetTickCount64();
        if (!segue_padrao_ || agora - ultima_conferencia_ < 1000) return false;
        ultima_conferencia_ = agora;
        const auto novo = id_padrao(enumerador_.Get());
        return !novo.empty() && novo != id_atual_;
    }

    Com com_; // primeiro membro: sai por último
    Evento evento_;
    ComPtr<IMMDeviceEnumerator> enumerador_;
    ComPtr<IAudioClient> cliente_;
    ComPtr<IAudioCaptureClient> captura_;
    std::wstring id_atual_;
    Formato formato_;
    Amostra tipo_ = Amostra::f32;
    std::uint32_t canais_ = 0;
    std::uint32_t passo_ = 0;
    std::optional<Canais> juntador_;
    ULONGLONG ultima_conferencia_ = 0;
    bool segue_padrao_ = false;
    bool primeiro_ = true;
};

} // namespace

bool captura_disponivel() noexcept { return true; }

vz_status listar_microfones(std::vector<vz_microfone>& saida) {
    saida.clear();
    const Com com;
    // RPC_E_CHANGED_MODE: a thread já usa COM de outro modo (a janela WPF), e serve.
    if (FAILED(com.resultado) && com.resultado != RPC_E_CHANGED_MODE) return VZ_ERRO_DO_SISTEMA;
    ComPtr<IMMDeviceEnumerator> e;
    ComPtr<IMMDeviceCollection> lista;
    UINT total = 0;
    if (FAILED(criar_enumerador(e)) ||
        FAILED(e->EnumAudioEndpoints(eCapture, DEVICE_STATE_ACTIVE, &lista)) ||
        FAILED(lista->GetCount(&total)))
        return VZ_ERRO_DO_SISTEMA;
    const auto padrao = id_padrao(e.Get());
    for (UINT i = 0; i < total; ++i) {
        ComPtr<IMMDevice> d;
        LPWSTR id = nullptr;
        if (FAILED(lista->Item(i, &d)) || FAILED(d->GetId(&id))) continue;
        const MemoriaCom<wchar_t> dono(id);
        vz_microfone m{};
        copiar_utf8(id, m.id);
        m.padrao = padrao == id ? 1 : 0;
        ComPtr<IPropertyStore> propriedades;
        PROPVARIANT nome;
        PropVariantInit(&nome);
        if (SUCCEEDED(d->OpenPropertyStore(STGM_READ, &propriedades)) &&
            SUCCEEDED(propriedades->GetValue(PKEY_Device_FriendlyName, &nome)) && nome.vt == VT_LPWSTR)
            copiar_utf8(nome.pwszVal, m.nome);
        PropVariantClear(&nome);
        if (m.nome[0] == '\0') strcpy_s(m.nome, "Microfone sem nome");
        saida.push_back(m);
    }
    return VZ_OK;
}

AbrirFonte abrir_microfone(std::string id) {
    return [id = std::move(id)] {
        Abertura a;
        auto microfone = std::make_unique<Microfone>();
        a.erro = microfone->abrir(id);
        if (SUCCEEDED(a.erro)) a.fonte = std::move(microfone);
        return a;
    };
}

PrioridadeDeAudio::PrioridadeDeAudio() noexcept {
    DWORD tarefa = 0;
    identificador_ = AvSetMmThreadCharacteristicsW(L"Audio", &tarefa);
}

PrioridadeDeAudio::~PrioridadeDeAudio() {
    if (identificador_ != nullptr) AvRevertMmThreadCharacteristics(identificador_);
}

} // namespace vozcore
