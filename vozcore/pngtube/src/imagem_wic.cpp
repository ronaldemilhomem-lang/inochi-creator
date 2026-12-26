#include "imagem.hpp"

#include "com.hpp"

#include <windows.h>
#include <wincodec.h>

namespace pngtube {
namespace {

struct Biblioteca {
    // Na janela o COM já está aberto de outro jeito; o WIC serve dos dois.
    bool abriu = SUCCEEDED(CoInitializeEx(nullptr, COINIT_MULTITHREADED));
    Biblioteca() = default;
    ~Biblioteca() { if (abriu) CoUninitialize(); }
    Biblioteca(const Biblioteca&) = delete;
    Biblioteca& operator=(const Biblioteca&) = delete;
};

} // namespace

bool decodificar(std::span<const std::uint8_t> dados, int largura, int altura, Pontos& saida) {
    const Biblioteca biblioteca;
    Com<IWICImagingFactory> fabrica;
    if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, __uuidof(IWICImagingFactory), fabrica.receber_como()))) return false;
    Com<IWICStream> fluxo;
    Com<IWICBitmapDecoder> decodificador;
    Com<IWICBitmapFrameDecode> quadro;
    Com<IWICFormatConverter> conversor;
    UINT w = 0, h = 0;
    // Só o leitor de PNG: outros leitores instalados no Windows ficam de fora.
    if (FAILED(fabrica->CreateStream(fluxo.receber())) ||
        FAILED(fluxo->InitializeFromMemory(const_cast<BYTE*>(dados.data()), static_cast<DWORD>(dados.size()))) ||
        FAILED(fabrica->CreateDecoder(GUID_ContainerFormatPng, &GUID_VendorMicrosoft, decodificador.receber())) ||
        FAILED(decodificador->Initialize(fluxo.get(), WICDecodeMetadataCacheOnDemand)) || FAILED(decodificador->GetFrame(0, quadro.receber())) ||
        FAILED(quadro->GetSize(&w, &h)) || static_cast<int>(w) != largura || static_cast<int>(h) != altura ||
        FAILED(fabrica->CreateFormatConverter(conversor.receber())) ||
        FAILED(conversor->Initialize(quadro.get(), GUID_WICPixelFormat32bppBGRA, WICBitmapDitherTypeNone, nullptr, 0, WICBitmapPaletteTypeCustom)))
        return false;
    saida.largura = largura;
    saida.altura = altura;
    saida.p.resize(static_cast<std::size_t>(largura) * static_cast<std::size_t>(altura));
    return SUCCEEDED(conversor->CopyPixels(nullptr, w * 4, static_cast<UINT>(saida.p.size() * 4), reinterpret_cast<BYTE*>(saida.p.data())));
}

} // namespace pngtube
