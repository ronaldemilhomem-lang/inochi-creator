// Adapter for the generated P17 RGB8 fixtures.
#include "Psd.h"
#include "PsdChannel.h"
#include "PsdColorMode.h"
#include "PsdDocument.h"
#include "PsdLayer.h"
#include "PsdLayerMaskSection.h"
#include "PsdMallocAllocator.h"
#include "PsdMemoryFile.h"
#include "PsdParseDocument.h"
#include "PsdParseLayerMaskSection.h"

#include <codecvt>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <locale>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
std::string name_of(const psd::Layer& layer) {
    if (!layer.utf16Name) return layer.name.c_str();
    std::u16string name;
    for (auto p = layer.utf16Name; *p; ++p) name += static_cast<char16_t>(*p);
    return std::wstring_convert<std::codecvt_utf8_utf16<char16_t>, char16_t>().to_bytes(name);
}

void write_json_string(std::ostream& out, const std::string& value) {
    out << '"';
    for (unsigned char ch : value) {
        if (ch == '"' || ch == '\\') out << '\\' << ch;
        else if (ch < 32) out << "\\u00" << std::hex << std::setfill('0')
                             << std::setw(2) << static_cast<int>(ch) << std::dec;
        else out << ch;
    }
    out << '"';
}

const unsigned char* channel(const psd::Layer& layer, int type) {
    for (unsigned i = 0; i < layer.channelCount; ++i) {
        if (layer.channels[i].type == type)
            return static_cast<const unsigned char*>(layer.channels[i].data);
    }
    return nullptr;
}

void write_layer(std::ostream& out, const psd::Layer& layer) {
    const auto width = layer.right - layer.left;
    const auto height = layer.bottom - layer.top;
    if (width <= 0 || height <= 0 || width > 4096 || height > 4096)
        throw std::runtime_error("Expected a bounded raster layer");
    const auto red = channel(layer, 0);
    const auto green = channel(layer, 1);
    const auto blue = channel(layer, 2);
    const auto alpha = channel(layer, -1);
    if (!red || !green || !blue) throw std::runtime_error("Missing RGB channels");
    out << "{\"name\":";
    write_json_string(out, name_of(layer));
    out << ",\"left\":" << layer.left << ",\"top\":" << layer.top
        << ",\"width\":" << width << ",\"height\":" << height
        << ",\"opacity\":" << static_cast<unsigned>(layer.opacity)
        << ",\"visible\":" << std::boolalpha << layer.isVisible << ",\"rgba\":\"";
    constexpr char hex[] = "0123456789abcdef";
    for (int i = 0; i < width * height; ++i) {
        const int pixel[] = {red[i], green[i], blue[i], alpha ? alpha[i] : 255};
        for (const auto value : pixel) out << hex[value >> 4] << hex[value & 15];
    }
    out << "\"}";
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 4 || std::string(argv[1]) != "read") {
        std::cerr << "Usage: sdk_adapter read source.psd target.json\n";
        return 2;
    }
    try {
        std::ifstream input(argv[2], std::ios::binary | std::ios::ate);
        if (!input || input.tellg() < 26 || input.tellg() > 8 * 1024 * 1024)
            throw std::runtime_error("Invalid fixture size");
        const auto size = input.tellg();
        input.seekg(0);
        std::vector<char> bytes(static_cast<std::size_t>(size));
        if (!input.read(bytes.data(), size)) throw std::runtime_error("Could not read fixture");

        psd::MallocAllocator allocator;
        psd::MemoryFile file(&allocator);
        if (!file.Open(bytes.data(), bytes.size())) throw std::runtime_error("Could not open PSD");
        auto* doc = psd::CreateDocument(&file, &allocator);
        if (!doc || doc->bitsPerChannel != 8 || doc->colorMode != psd::colorMode::RGB)
            throw std::runtime_error("Expected an RGB8 PSD");
        auto* layers = psd::ParseLayerMaskSection(doc, &file, &allocator);
        if (!layers) throw std::runtime_error("No layer section");
        std::ofstream out(argv[3], std::ios::binary);
        out << "{\"width\":" << doc->width << ",\"height\":" << doc->height << ",\"layers\":[";
        for (unsigned i = 0; i < layers->layerCount; ++i) {
            auto& layer = layers->layers[layers->layerCount - 1 - i];
            psd::ExtractLayer(doc, &file, &allocator, &layer);
            if (i) out << ',';
            write_layer(out, layer);
        }
        out << "]}\n";
        psd::DestroyLayerMaskSection(layers, &allocator);
        psd::DestroyDocument(doc, &allocator);
        file.Close();
        if (!out) throw std::runtime_error("Could not write result");
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
