// Desenho pela placa de vídeo: Direct3D 11 guarda as telas e o Direct2D compõe.
#include "desenho.hpp"

#include "com.hpp"

#include <windows.h>
#include <d2d1_1.h>
#include <d3d11_1.h>
#include <dxgi1_6.h>

#include <algorithm>
#include <array>
#include <unordered_map>

namespace pngtube {
namespace {

constexpr D2D1_PIXEL_FORMAT formato{DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED};

std::string utf8(const wchar_t* s) {
    char b[512]{};
    WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b - 1, nullptr, nullptr);
    return b;
}

D2D1_MATRIX_3X2_F para_d2d(const Matriz& m) { return {{{m.a, m.b, m.c, m.d, m.e, m.f}}}; }

// Uma tela em que se desenha, com o lado do Direct3D e o do Direct2D.
struct Tela {
    Com<ID3D11Texture2D> textura;
    Com<ID2D1Bitmap1> imagem;
    int largura = 0, altura = 0;
};

class DesenhistaGpu final : public Desenhista {
public:
    bool abrir(bool aceitar_imitada) {
        Com<IDXGIFactory1> fabrica;
        if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory1), fabrica.receber_como()))) return false;
        // A placa que gasta menos: em um notebook com duas, a integrada.
        const auto fabrica6 = fabrica.como<IDXGIFactory6>();
        for (UINT i = 0;; ++i) {
            Com<IDXGIAdapter1> a;
            const HRESULT r = fabrica6 ? fabrica6->EnumAdapterByGpuPreference(i, DXGI_GPU_PREFERENCE_MINIMUM_POWER, __uuidof(IDXGIAdapter1), a.receber_como())
                                       : fabrica->EnumAdapters1(i, a.receber());
            if (FAILED(r)) break;
            DXGI_ADAPTER_DESC1 d{};
            if (FAILED(a->GetDesc1(&d))) continue;
            // 0x1414 é a Microsoft: uma placa imitada no processador, mais lenta que o nosso desenho por CPU.
            const bool imitada = (d.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) != 0 || d.VendorId == 0x1414;
            if (imitada && !aceitar_imitada) continue;
            if (abrir_em(a.get())) {
                nome_ = utf8(d.Description);
                return true;
            }
        }
        return false;
    }

    bool desenhar(const Quadro& quadro, const Figuras& figuras, const Matriz& tela, int largura, int altura) override {
        if (!criar(principal_, largura, altura)) return false;
        if (!enviar(quadro, figuras)) return false;
        contexto_->SetTarget(principal_.imagem.get());
        contexto_->BeginDraw();
        contexto_->SetTransform(D2D1::Matrix3x2F::Identity());
        contexto_->Clear(D2D1::ColorF(0, 0, 0, 0));
        for (const auto& item : quadro.itens) {
            if (item.b.imagem < 0 && item.mascara_de == item.mascara_ate) {
                pintar(figuras, item.a, tela, item.opacidade);
                continue;
            }
            // A mistura é feita à parte: some a imagem velha na medida em que surge a nova.
            if (!criar(rascunho_, largura, altura)) return false;
            somar(rascunho_, figuras, {&item.a, 1}, tela);
            contexto_->SetPrimitiveBlend(D2D1_PRIMITIVE_BLEND_ADD);
            pintar(figuras, item.b, tela, 1);
            contexto_->SetPrimitiveBlend(D2D1_PRIMITIVE_BLEND_SOURCE_OVER);
            if (item.mascara_ate > item.mascara_de) {
                if (!criar(mascara_, largura, altura)) return false;
                somar(mascara_, figuras, std::span(quadro.mascaras).subspan(static_cast<std::size_t>(item.mascara_de), static_cast<std::size_t>(item.mascara_ate - item.mascara_de)), tela);
                contexto_->SetTarget(rascunho_.imagem.get());
                contexto_->SetTransform(D2D1::Matrix3x2F::Identity());
                contexto_->DrawImage(mascara_.imagem.get(), D2D1_INTERPOLATION_MODE_NEAREST_NEIGHBOR, D2D1_COMPOSITE_MODE_DESTINATION_IN);
            }
            contexto_->SetTarget(principal_.imagem.get());
            contexto_->SetTransform(D2D1::Matrix3x2F::Identity());
            contexto_->DrawBitmap(rascunho_.imagem.get(), nullptr, item.opacidade, D2D1_INTERPOLATION_MODE_NEAREST_NEIGHBOR, nullptr, nullptr);
        }
        if (quadro.cor_forca > 0) {
            if (!criar(rascunho_, largura, altura)) return false;
            contexto_->SetTarget(rascunho_.imagem.get());
            contexto_->Clear(D2D1::ColorF(quadro.cor[0], quadro.cor[1], quadro.cor[2], quadro.cor_forca));
            contexto_->SetTarget(principal_.imagem.get());
            contexto_->SetTransform(D2D1::Matrix3x2F::Identity());
            contexto_->DrawImage(rascunho_.imagem.get(), D2D1_INTERPOLATION_MODE_NEAREST_NEIGHBOR, D2D1_COMPOSITE_MODE_SOURCE_ATOP);
        }
        const bool certo = SUCCEEDED(contexto_->EndDraw());
        contexto_->SetTarget(nullptr);
        return certo && SUCCEEDED(placa_->GetDeviceRemovedReason());
    }

    bool copiar(Destino destino, int largura, int altura, bool esperar, Pontos& saida, bool& pronta) override {
        pronta = false;
        if (principal_.largura == 0) return true;
        auto& k = copias_[static_cast<std::size_t>(destino)];
        const bool igual = largura == principal_.largura && altura == principal_.altura;
        if (k.largura != largura || k.altura != altura) {
            D3D11_TEXTURE2D_DESC d{};
            principal_.textura->GetDesc(&d);
            d.Width = static_cast<UINT>(largura);
            d.Height = static_cast<UINT>(altura);
            d.Usage = D3D11_USAGE_STAGING;
            d.BindFlags = d.MiscFlags = 0;
            d.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
            k = {};
            for (auto& l : k.leituras)
                if (FAILED(placa_->CreateTexture2D(&d, nullptr, l.receber()))) return false;
            k.largura = largura;
            k.altura = altura;
        }
        ID3D11Texture2D* origem = principal_.textura.get();
        if (!igual) {
            // A placa reduz; só os pontos pedidos passam para a memória.
            if (!criar(k.reduzida, largura, altura)) return false;
            contexto_->SetTarget(k.reduzida.imagem.get());
            contexto_->BeginDraw();
            contexto_->SetTransform(D2D1::Matrix3x2F::Identity());
            contexto_->Clear(D2D1::ColorF(0, 0, 0, 0));
            const D2D1_RECT_F alvo = D2D1::RectF(0, 0, static_cast<float>(largura), static_cast<float>(altura));
            contexto_->DrawBitmap(principal_.imagem.get(), &alvo, 1, D2D1_INTERPOLATION_MODE_HIGH_QUALITY_CUBIC, nullptr, nullptr);
            const bool certo = SUCCEEDED(contexto_->EndDraw());
            contexto_->SetTarget(nullptr);
            if (!certo) return false;
            origem = k.reduzida.textura.get();
        }
        dispositivo_->CopyResource(k.leituras[k.escritas % 2].get(), origem);
        ++k.escritas;
        // Lê a cópia do quadro anterior, que a placa já terminou.
        if (!esperar && k.escritas < 2) return true;
        ID3D11Texture2D* de = k.leituras[(esperar ? k.escritas - 1 : k.escritas) % 2].get();
        D3D11_MAPPED_SUBRESOURCE m{};
        if (FAILED(dispositivo_->Map(de, 0, D3D11_MAP_READ, 0, &m))) return false;
        saida.largura = largura;
        saida.altura = altura;
        saida.p.resize(static_cast<std::size_t>(largura) * static_cast<std::size_t>(altura));
        for (int y = 0; y < altura; ++y)
            std::copy_n(reinterpret_cast<const std::uint32_t*>(static_cast<const std::uint8_t*>(m.pData) + static_cast<std::size_t>(y) * m.RowPitch), largura, saida.linha(y));
        dispositivo_->Unmap(de, 0);
        pronta = true;
        return true;
    }

    bool compartilhar(int largura, int altura, Texturas& t) override {
        t.nova = divididas_largura_ != largura || divididas_altura_ != altura;
        if (t.nova) {
            divididas_ = {};
            divididas_largura_ = divididas_altura_ = 0;
            D3D11_TEXTURE2D_DESC d{};
            d.Width = static_cast<UINT>(largura);
            d.Height = static_cast<UINT>(altura);
            d.MipLevels = d.ArraySize = d.SampleDesc.Count = 1;
            d.Format = formato.format;
            d.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
            d.MiscFlags = D3D11_RESOURCE_MISC_SHARED_KEYEDMUTEX;
            for (auto& x : divididas_) {
                if (FAILED(placa_->CreateTexture2D(&d, nullptr, x.textura.receber()))) return false;
                x.vez = x.textura.template como<IDXGIKeyedMutex>();
                const auto recurso = x.textura.template como<IDXGIResource>();
                HANDLE alca = nullptr;
                if (!x.vez || !recurso || FAILED(recurso->GetSharedHandle(&alca)) || alca == nullptr) return false;
                x.alca = static_cast<std::uint32_t>(reinterpret_cast<std::uintptr_t>(alca)); // o Windows garante que cabe
            }
            divididas_largura_ = largura;
            divididas_altura_ = altura;
        }
        for (std::size_t i = 0; i < divididas_.size(); ++i) t.alcas[i] = divididas_[i].alca;
        return true;
    }

    bool mandar(int lugar, bool& ocupada) override {
        auto& x = divididas_[static_cast<std::size_t>(lugar)];
        const HRESULT r = x.vez->AcquireSync(0, 0);
        ocupada = r == static_cast<HRESULT>(WAIT_TIMEOUT);
        if (ocupada) return true;
        // Abandonada é a de um OBS que fechou no meio; a textura continua boa.
        if (r != S_OK && r != static_cast<HRESULT>(WAIT_ABANDONED)) return false;
        dispositivo_->CopyResource(x.textura.get(), principal_.textura.get());
        const HRESULT s = x.vez->ReleaseSync(0);
        dispositivo_->Flush(); // o outro programa só vê o que já foi para a placa
        return SUCCEEDED(s) && SUCCEEDED(placa_->GetDeviceRemovedReason());
    }

    bool usa_gpu() const noexcept override { return true; }
    const std::string& nome() const noexcept override { return nome_; }
    std::size_t bytes() const noexcept override {
        std::size_t s = 0;
        for (const auto& [f, t] : texturas_) s += t.bytes;
        for (const auto* t : {&principal_, &rascunho_, &mascara_, &copias_[0].reduzida, &copias_[1].reduzida}) s += static_cast<std::size_t>(t->largura) * static_cast<std::size_t>(t->altura) * 4;
        for (const auto& k : copias_) s += k.leituras.size() * static_cast<std::size_t>(k.largura) * static_cast<std::size_t>(k.altura) * 4;
        return s + divididas_.size() * static_cast<std::size_t>(divididas_largura_) * static_cast<std::size_t>(divididas_altura_) * 4;
    }

private:
    struct Guardada {
        std::weak_ptr<Figura> dona;
        Com<ID2D1Bitmap1> imagem;
        std::size_t bytes = 0;
    };

    // O caminho da placa até a memória: duas cópias, uma sendo escrita e outra lida.
    struct Copia {
        Tela reduzida;
        std::array<Com<ID3D11Texture2D>, 2> leituras;
        int largura = 0, altura = 0;
        std::uint64_t escritas = 0;
    };

    struct Dividida {
        Com<ID3D11Texture2D> textura;
        Com<IDXGIKeyedMutex> vez;
        std::uint32_t alca = 0;
    };

    bool abrir_em(IDXGIAdapter1* adaptador) {
        const D3D_FEATURE_LEVEL niveis[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1, D3D_FEATURE_LEVEL_10_0};
        if (FAILED(D3D11CreateDevice(adaptador, D3D_DRIVER_TYPE_UNKNOWN, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT | D3D11_CREATE_DEVICE_SINGLETHREADED,
                                     niveis, static_cast<UINT>(std::size(niveis)), D3D11_SDK_VERSION, placa_.receber(), nullptr, dispositivo_.receber()))) return false;
        const auto dxgi = placa_.como<IDXGIDevice1>();
        if (!dxgi) return false;
        dxgi->SetMaximumFrameLatency(1);
        D2D1_FACTORY_OPTIONS opcoes{};
        return SUCCEEDED(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory1), &opcoes, fabrica_.receber_como())) &&
               SUCCEEDED(fabrica_->CreateDevice(dxgi.get(), d2d_.receber())) &&
               SUCCEEDED(d2d_->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE, contexto_.receber()));
    }

    bool criar(Tela& t, int largura, int altura) {
        if (t.largura == largura && t.altura == altura) return true;
        t = {};
        D3D11_TEXTURE2D_DESC d{};
        d.Width = static_cast<UINT>(largura);
        d.Height = static_cast<UINT>(altura);
        d.MipLevels = d.ArraySize = d.SampleDesc.Count = 1;
        d.Format = formato.format;
        d.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
        if (FAILED(placa_->CreateTexture2D(&d, nullptr, t.textura.receber()))) return false;
        const auto superficie = t.textura.template como<IDXGISurface>();
        const auto p = D2D1::BitmapProperties1(D2D1_BITMAP_OPTIONS_TARGET, formato, 96, 96);
        if (FAILED(contexto_->CreateBitmapFromDxgiSurface(superficie.get(), &p, t.imagem.receber()))) return false;
        t.largura = largura;
        t.altura = altura;
        return true;
    }

    // Manda à placa as imagens que ainda não estão lá e solta a cópia da memória.
    bool enviar(const Quadro& quadro, const Figuras& figuras) {
        std::erase_if(texturas_, [](const auto& par) {
            const auto dona = par.second.dona.lock();
            return !dona || !dona->esta(Figura::pronta); // solta para dar lugar a outra
        });
        const auto uma = [&](int i) {
            if (i < 0 || !figuras[static_cast<std::size_t>(i)]) return true;
            const auto& f = figuras[static_cast<std::size_t>(i)];
            if (!f->esta(Figura::pronta)) return true; // ainda está sendo lida
            if (texturas_.contains(f.get())) return true;
            if (f->pontos.p.empty() && preparar(*f) != Falha::nenhuma) return true; // o arquivo sumiu: fica sem ela
            Guardada g;
            const auto p = D2D1::BitmapProperties1(D2D1_BITMAP_OPTIONS_NONE, formato, 96, 96);
            if (FAILED(contexto_->CreateBitmap(D2D1::SizeU(static_cast<UINT32>(f->largura), static_cast<UINT32>(f->altura)), f->pontos.p.data(),
                                               static_cast<UINT32>(f->largura) * 4, &p, g.imagem.receber()))) return false;
            g.dona = f;
            g.bytes = f->bytes();
            texturas_.emplace(f.get(), std::move(g));
            f->pontos = {};
            return true;
        };
        for (const auto& i : quadro.itens)
            if (!uma(i.a.imagem) || !uma(i.b.imagem)) return false;
        return std::all_of(quadro.mascaras.begin(), quadro.mascaras.end(), [&](const Parte& p) { return uma(p.imagem); });
    }

    void pintar(const Figuras& figuras, const Parte& parte, const Matriz& tela, float opacidade) {
        if (parte.imagem < 0) return;
        const auto* f = figuras[static_cast<std::size_t>(parte.imagem)].get();
        const auto it = texturas_.find(f);
        if (it == texturas_.end()) return;
        contexto_->SetTransform(para_d2d(f->ajuste.depois(parte.lugar).depois(tela)));
        contexto_->DrawBitmap(it->second.imagem.get(), nullptr, std::clamp(parte.forca * opacidade, 0.0F, 1.0F), D2D1_INTERPOLATION_MODE_LINEAR, nullptr, nullptr);
    }

    void somar(Tela& t, const Figuras& figuras, std::span<const Parte> partes, const Matriz& tela) {
        contexto_->SetTarget(t.imagem.get());
        contexto_->SetTransform(D2D1::Matrix3x2F::Identity());
        contexto_->Clear(D2D1::ColorF(0, 0, 0, 0));
        contexto_->SetPrimitiveBlend(D2D1_PRIMITIVE_BLEND_ADD);
        for (const auto& p : partes) pintar(figuras, p, tela, 1);
        contexto_->SetPrimitiveBlend(D2D1_PRIMITIVE_BLEND_SOURCE_OVER);
    }

    Com<ID3D11Device> placa_;
    Com<ID3D11DeviceContext> dispositivo_;
    Com<ID2D1Factory1> fabrica_;
    Com<ID2D1Device> d2d_;
    Com<ID2D1DeviceContext> contexto_;
    Tela principal_, rascunho_, mascara_;
    std::array<Copia, 2> copias_;
    std::array<Dividida, 3> divididas_;
    int divididas_largura_ = 0, divididas_altura_ = 0;
    std::unordered_map<const Figura*, Guardada> texturas_;
    std::string nome_;
};

} // namespace

std::unique_ptr<Desenhista> criar_desenhista_gpu(bool aceitar_imitada) {
    auto d = std::make_unique<DesenhistaGpu>();
    if (!d->abrir(aceitar_imitada)) return nullptr;
    return d;
}

} // namespace pngtube
