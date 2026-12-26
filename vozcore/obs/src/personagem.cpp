#include "personagem.hpp"

#include "vozcore/saida.hpp"

#include <algorithm>
#include <memory>
#include <mutex>
#include <string>

namespace {

namespace saida = vozcore::saida;

// Só o Direct3D divide texturas entre programas. No Linux, usado para desenvolver, o
// personagem vem sempre pela memória.
#if defined(_WIN32)
gs_texture_t* abrir_textura(std::uint32_t alca) { return gs_get_device_type() == GS_DEVICE_DIRECT3D_11 && alca != 0 ? gs_texture_open_shared(alca) : nullptr; }
bool pegar(gs_texture_t* t) { return gs_texture_acquire_sync(t, 0, 4) == 0; }
void soltar(gs_texture_t* t) { gs_texture_release_sync(t, 0); }
#else
gs_texture_t* abrir_textura(std::uint32_t) { return nullptr; }
bool pegar(gs_texture_t*) { return true; }
void soltar(gs_texture_t*) {}
#endif

// Todas as fontes, em qualquer cena, dividem a mesma imagem. Os quadros são acompanhados
// na thread de vídeo do OBS, sempre com a placa em uso.
class Recepcao {
public:
    static std::shared_ptr<Recepcao> comum() {
        static std::mutex trava;
        static std::weak_ptr<Recepcao> viva;
        const std::lock_guard guarda(trava);
        auto r = viva.lock();
        if (!r) viva = r = std::make_shared<Recepcao>();
        return r;
    }

    Recepcao() = default;
    ~Recepcao() {
        obs_enter_graphics();
        soltar_texturas();
        obs_leave_graphics();
    }
    Recepcao(const Recepcao&) = delete;
    Recepcao& operator=(const Recepcao&) = delete;

    // Uma vez por quadro de vídeo, por mais fontes que haja.
    void passar(bool mostrando) {
        const std::lock_guard guarda(trava_);
        const auto quadro = obs_get_video_frame_time();
        if (quadro == visto_ && (!mostrando || mostrou_)) return;
        mostrou_ = mostrando || (quadro == visto_ && mostrou_);
        visto_ = quadro;
        conectada_ = leitor_.atualizar(mostrando);
        if (!conectada_) return;
        const auto& r = leitor_.atual();
        largura_ = r.tela_largura;
        altura_ = r.tela_altura;
    }

    bool conectada() const {
        const std::lock_guard guarda(trava_);
        return conectada_;
    }

    // Não muda com a qualidade escolhida, então o lugar na cena também não.
    void tamanho(std::uint32_t& largura, std::uint32_t& altura) const {
        const std::lock_guard guarda(trava_);
        largura = largura_;
        altura = altura_;
    }

    std::string situacao() const {
        const std::lock_guard guarda(trava_);
        if (!conectada_) return "Não estou recebendo o personagem. No VozCore, ligue o PNGTube, abra um personagem e confira se “Enviar o personagem ao OBS” está ligado, na aba Saída.";
        const auto& r = leitor_.atual();
        return "Recebendo " + std::to_string(r.largura) + " × " + std::to_string(r.altura) + " pontos, até " + std::to_string(r.por_segundo) + " por segundo, " +
               (r.meio == saida::textura ? "direto pela placa de vídeo." : "pela memória.") + " A qualidade é escolhida no VozCore, na aba Saída.";
    }

    // Dentro do desenho do OBS. `congelar` mantém a última imagem com o VozCore fechado.
    void mostrar(bool congelar) {
        const std::lock_guard guarda(trava_);
        if (conectada_) receber();
        else if (!congelar) return;
        if (atual_ == nullptr) return;
        // Sem a vez, o VozCore estaria escrevendo nesta mesma textura.
        const bool dividida = atual_ != copiada_;
        if (dividida && !pegar(atual_)) return;
        gs_effect_t* efeito = obs_get_base_effect(OBS_EFFECT_PREMULTIPLIED_ALPHA);
        gs_effect_set_texture(gs_effect_get_param_by_name(efeito, "image"), atual_);
        gs_blend_state_push();
        gs_blend_function(GS_BLEND_ONE, GS_BLEND_INVSRCALPHA); // a cor já vem multiplicada pelo alfa
        while (gs_effect_loop(efeito, "Draw")) gs_draw_sprite(atual_, 0, largura_, altura_);
        gs_blend_state_pop();
        if (dividida) soltar(atual_);
    }

private:
    void receber() {
        const auto& r = leitor_.atual();
        if (r.geracao != geracao_ || r.meio != meio_) {
            // As texturas antigas podem já não existir do outro lado.
            soltar_texturas();
            geracao_ = r.geracao;
            meio_ = r.meio;
            quadro_ = 0;
            if (r.meio == saida::textura && !abrir(r)) leitor_.pedir_memoria();
        }
        const auto q = leitor_.quadro();
        if (q == quadro_) return;
        if (r.meio == saida::textura) {
            if (divididas_[0] == nullptr) return;
            atual_ = divididas_[leitor_.vez()];
        } else {
            const std::uint8_t* p = leitor_.pontos();
            if (p == nullptr) return;
            if (copiada_ == nullptr) copiada_ = gs_texture_create(r.largura, r.altura, GS_BGRA, 1, &p, GS_DYNAMIC);
            else gs_texture_set_image(copiada_, p, r.largura * 4, false);
            atual_ = copiada_;
        }
        quadro_ = q;
    }

    bool abrir(const saida::Recebida& r) {
        for (std::uint32_t i = 0; i < saida::lugares; ++i) {
            divididas_[i] = abrir_textura(r.alcas[i]);
            const bool certa = divididas_[i] != nullptr && gs_texture_get_width(divididas_[i]) == r.largura && gs_texture_get_height(divididas_[i]) == r.altura;
            if (certa) continue;
            soltar_texturas();
            // Comum em notebooks com duas placas: o OBS roda na outra.
            blog(LOG_INFO, "[vozcore] este OBS não abre a textura do personagem; vou receber pela memória");
            return false;
        }
        return true;
    }

    void soltar_texturas() {
        atual_ = nullptr;
        gs_texture_destroy(copiada_);
        copiada_ = nullptr;
        for (auto& t : divididas_) {
            gs_texture_destroy(t);
            t = nullptr;
        }
    }

    mutable std::mutex trava_; // as propriedades são lidas na thread da janela
    saida::Leitor leitor_;
    bool conectada_ = false, mostrou_ = false;
    std::uint64_t visto_ = 0;
    std::uint32_t largura_ = 1080, altura_ = 1080;
    std::uint32_t geracao_ = 0;
    saida::Meio meio_ = saida::nenhum;
    std::uint64_t quadro_ = 0;
    gs_texture_t* divididas_[saida::lugares]{};
    gs_texture_t* copiada_ = nullptr;
    gs_texture_t* atual_ = nullptr;
};

struct Fonte {
    std::shared_ptr<Recepcao> recepcao = Recepcao::comum();
    obs_source_t* fonte = nullptr;
    bool esconder = true;
};

obs_properties_t* propriedades(void* dados) {
    obs_properties_t* p = obs_properties_create();
    const auto* f = static_cast<Fonte*>(dados);
    if (f != nullptr) {
        obs_property_t* aviso = obs_properties_add_text(p, "aviso", f->recepcao->situacao().c_str(), OBS_TEXT_INFO);
        obs_property_text_set_info_type(aviso, f->recepcao->conectada() ? OBS_TEXT_INFO_NORMAL : OBS_TEXT_INFO_WARNING);
    }
    obs_properties_add_bool(p, "esconder", "Esconder quando o VozCore estiver fechado");
    return p;
}

} // namespace

obs_source_info fonte_do_personagem() {
    obs_source_info i{};
    i.id = "vozcore_personagem";
    i.type = OBS_SOURCE_TYPE_INPUT;
    i.output_flags = OBS_SOURCE_VIDEO | OBS_SOURCE_CUSTOM_DRAW | OBS_SOURCE_DO_NOT_DUPLICATE;
    i.icon_type = OBS_ICON_TYPE_CUSTOM;
    i.get_name = [](void*) { return "Personagem do VozCore"; };
    i.create = [](obs_data_t* d, obs_source_t* fonte) -> void* {
        auto* f = new Fonte;
        f->fonte = fonte;
        f->esconder = obs_data_get_bool(d, "esconder");
        return f;
    };
    i.destroy = [](void* f) { delete static_cast<Fonte*>(f); };
    i.get_width = [](void* f) {
        std::uint32_t w = 0, h = 0;
        static_cast<Fonte*>(f)->recepcao->tamanho(w, h);
        return w;
    };
    i.get_height = [](void* f) {
        std::uint32_t w = 0, h = 0;
        static_cast<Fonte*>(f)->recepcao->tamanho(w, h);
        return h;
    };
    i.get_defaults = [](obs_data_t* d) { obs_data_set_default_bool(d, "esconder", true); };
    i.get_properties = propriedades;
    i.update = [](void* f, obs_data_t* d) { static_cast<Fonte*>(f)->esconder = obs_data_get_bool(d, "esconder"); };
    // Fora de todas as cenas à vista, o VozCore nem desenha.
    i.video_tick = [](void* f, float) {
        const auto* x = static_cast<Fonte*>(f);
        x->recepcao->passar(obs_source_showing(x->fonte));
    };
    i.video_render = [](void* f, gs_effect_t*) {
        const auto* x = static_cast<Fonte*>(f);
        x->recepcao->mostrar(!x->esconder);
    };
    return i;
}
