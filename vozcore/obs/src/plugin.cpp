// Fonte "Indicador do VozCore": mostra no OBS se a pessoa está falando, o volume,
// o som atual e a última palavra reconhecida.
#include "desenho.hpp"
#include "leitor.hpp"
#include "personagem.hpp"

#include <obs-module.h>

#include <algorithm>
#include <cmath>

OBS_DECLARE_MODULE()

MODULE_EXPORT const char* obs_module_name(void) { return "VozCore"; }
MODULE_EXPORT const char* obs_module_description(void) { return "Mostra os dados de voz do VozCore."; }

namespace {

constexpr auto duracao_da_palavra = std::chrono::seconds(2);

// Texto desenhado pela fonte de texto que já vem no OBS.
class Texto {
public:
    Texto(const char* nome, int tamanho) {
#if defined(_WIN32)
        const char* tipo = "text_gdiplus";
        const char* letra = "Segoe UI";
#else
        const char* tipo = "text_ft2_source_v2";
        const char* letra = "DejaVu Sans";
#endif
        obs_data_t* d = obs_data_create();
        obs_data_t* fonte = obs_data_create();
        obs_data_set_string(fonte, "face", letra);
        obs_data_set_int(fonte, "size", tamanho);
        obs_data_set_int(fonte, "flags", OBS_FONT_BOLD);
        obs_data_set_obj(d, "font", fonte);
        obs_data_set_string(d, "text", " ");
        fonte_ = obs_source_create_private(tipo, nome, d);
        obs_data_release(fonte);
        obs_data_release(d);
        if (fonte_ == nullptr) blog(LOG_WARNING, "[vozcore] este OBS não tem a fonte de texto %s", tipo);
    }
    ~Texto() { obs_source_release(fonte_); }
    Texto(const Texto&) = delete;
    Texto& operator=(const Texto&) = delete;

    void escrever(const std::string& t) {
        if (t == atual_) return;
        atual_ = t;
        if (fonte_ == nullptr || t.empty()) return;
        obs_data_t* d = obs_data_create();
        obs_data_set_string(d, "text", t.c_str());
        obs_source_update(fonte_, d);
        obs_data_release(d);
    }

    // `x` é a esquerda, ou o centro. Encolhe se passar de `maximo`.
    void mostrar(float x, float y, float maximo, bool centro) const {
        if (fonte_ == nullptr || atual_.empty()) return;
        const auto w = static_cast<float>(obs_source_get_width(fonte_));
        const auto h = static_cast<float>(obs_source_get_height(fonte_));
        if (w <= 0) return;
        const float escala = std::min(1.0F, maximo / w);
        gs_matrix_push();
        gs_matrix_translate3f(centro ? x - w * escala / 2 : x, y - h * escala / 2, 0);
        gs_matrix_scale3f(escala, escala, 1);
        obs_source_video_render(fonte_);
        gs_matrix_pop();
    }

private:
    obs_source_t* fonte_ = nullptr;
    std::string atual_;
};

struct Indicador {
    std::shared_ptr<Leitor> leitor = Leitor::comum();
    Texto estado{"VozCore estado", 30};
    Texto som{"VozCore som", 46};
    Aparencia aparencia;
    bool fonema = true;
    bool palavra = true;
    bool esconder = true;
    bool visivel = false;
    gs_texture_t* textura = nullptr;
    std::vector<std::uint8_t> pixels;
    bool falando = false;
    int acesos = -1;
    float nivel = -100;
    bool pendente = true;

    ~Indicador() {
        obs_enter_graphics();
        gs_texture_destroy(textura);
        obs_leave_graphics();
    }

    void configurar(obs_data_t* d) {
        aparencia.fundo = obs_data_get_bool(d, "fundo");
        aparencia.transparencia = static_cast<int>(obs_data_get_int(d, "transparencia"));
        aparencia.microfone = obs_data_get_bool(d, "microfone");
        aparencia.estado = obs_data_get_bool(d, "estado");
        aparencia.volume = obs_data_get_bool(d, "volume");
        fonema = obs_data_get_bool(d, "fonema");
        palavra = obs_data_get_bool(d, "palavra");
        esconder = obs_data_get_bool(d, "esconder");
        acesos = -1;
    }

    void passar(float segundos) {
        const auto e = leitor->estado();
        visivel = e.conectado || !esconder;
        if (!visivel) return;
        // Sobe na hora e desce 60 dB por segundo, como um medidor de som.
        nivel = std::max(e.volume, nivel - 60 * segundos);
        const int novos = std::clamp(static_cast<int>(std::lround((nivel + 54) / 48 * segmentos)), 0, segmentos);
        if (novos != acesos || e.falando != falando) {
            acesos = novos;
            falando = e.falando;
            desenhar(pixels, aparencia, falando, acesos);
            pendente = true;
        }
        estado.escrever(!aparencia.estado ? "" : !e.conectado ? "VozCore fechado" : falando ? "Falando" : "Silêncio");
        const bool recente = palavra && !e.palavra.empty() && Relogio::now() - e.ultima_palavra < duracao_da_palavra;
        som.escrever(recente ? e.palavra : fonema && !e.fonema.empty() ? "/" + e.fonema + "/" : "");
    }

    void mostrar() {
        if (!visivel || pixels.empty()) return;
        const std::uint8_t* dados = pixels.data();
        if (textura == nullptr) {
            textura = gs_texture_create(largura, altura, GS_BGRA, 1, &dados, GS_DYNAMIC);
        } else if (pendente) {
            gs_texture_set_image(textura, dados, largura * 4, false);
        }
        pendente = false;
        if (textura == nullptr) return;
        gs_effect_t* efeito = obs_get_base_effect(OBS_EFFECT_PREMULTIPLIED_ALPHA);
        gs_effect_set_texture(gs_effect_get_param_by_name(efeito, "image"), textura);
        gs_blend_state_push();
        gs_blend_function(GS_BLEND_ONE, GS_BLEND_INVSRCALPHA);
        while (gs_effect_loop(efeito, "Draw")) gs_draw_sprite(textura, 0, largura, altura);
        gs_blend_state_pop();
        estado.mostrar(148, 37, 210, false);
        som.mostrar(440, altura / 2.0F, 130, true);
    }
};

obs_properties_t* propriedades(void* dados) {
    obs_properties_t* p = obs_properties_create();
    const auto* i = static_cast<Indicador*>(dados);
    obs_properties_add_text(p, "aviso", i != nullptr && i->leitor->estado().conectado
        ? "Conectado ao VozCore."
        : "O VozCore está fechado, ou o envio de dados está desligado em Integração OBS.", OBS_TEXT_INFO);
    obs_properties_add_bool(p, "microfone", "Microfone");
    obs_properties_add_bool(p, "estado", "Falando ou em silêncio");
    obs_properties_add_bool(p, "volume", "Volume");
    obs_properties_add_bool(p, "fonema", "Som atual");
    obs_properties_add_bool(p, "palavra", "Última palavra reconhecida");
    obs_properties_add_bool(p, "fundo", "Fundo");
    obs_properties_add_int_slider(p, "transparencia", "Transparência do fundo (%)", 0, 100, 5);
    obs_properties_add_bool(p, "esconder", "Esconder quando o VozCore estiver fechado");
    return p;
}

void padroes(obs_data_t* d) {
    for (const char* nome : {"microfone", "estado", "volume", "fonema", "palavra", "fundo", "esconder"})
        obs_data_set_default_bool(d, nome, true);
    obs_data_set_default_int(d, "transparencia", 15);
}

} // namespace

bool obs_module_load(void) {
    obs_source_info i{};
    i.id = "vozcore_indicador";
    i.type = OBS_SOURCE_TYPE_INPUT;
    i.output_flags = OBS_SOURCE_VIDEO | OBS_SOURCE_CUSTOM_DRAW | OBS_SOURCE_DO_NOT_DUPLICATE;
    i.icon_type = OBS_ICON_TYPE_AUDIO_INPUT;
    i.get_name = [](void*) { return "Indicador do VozCore"; };
    i.create = [](obs_data_t* d, obs_source_t*) -> void* {
        auto* n = new Indicador;
        n->configurar(d);
        return n;
    };
    i.destroy = [](void* n) { delete static_cast<Indicador*>(n); };
    i.get_width = [](void*) -> std::uint32_t { return largura; };
    i.get_height = [](void*) -> std::uint32_t { return altura; };
    i.get_defaults = padroes;
    i.get_properties = propriedades;
    i.update = [](void* n, obs_data_t* d) { static_cast<Indicador*>(n)->configurar(d); };
    i.video_tick = [](void* n, float s) { static_cast<Indicador*>(n)->passar(s); };
    i.video_render = [](void* n, gs_effect_t*) { static_cast<Indicador*>(n)->mostrar(); };
    obs_register_source(&i);
    const auto personagem = fonte_do_personagem();
    obs_register_source(&personagem);
    return true;
}
