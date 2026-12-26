#include "motor.hpp"

#include "nivel.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <utility>

namespace vozcore {

std::int64_t agora_ns() noexcept {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(
               std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

Motor::Motor() = default;

std::uint32_t Motor::processar() {
    // O limite impede que um produtor rápido prenda esta chamada para sempre.
    const auto limite = audio.capacidade() / amostras_por_quadro;
    std::uint32_t feitos = 0;
    while (feitos < limite && audio.ler(bruto_)) {
        consumidas_ += amostras_por_quadro;
        vz_quadro q{};
        q.numero = numero_++;
        q.latencia_ms = -1;
        std::int64_t chegada = 0;
        bool recomecou = false;
        // Junta as marcas dos pedaços que tocam este quadro. A que termina depois
        // dele continua na fila, porque também pertence ao próximo.
        Marca m;
        while (marcas.espiar(m)) {
            if (m.tempo_ns != 0) // horário do fim deste quadro, não do fim do pedaço
                chegada = m.tempo_ns - (static_cast<std::int64_t>(m.fim) - static_cast<std::int64_t>(consumidas_)) * 62'500;
            if (m.saturou != 0) q.saturacao |= VZ_SATUROU_NA_ENTRADA;
            if (m.fim > consumidas_) break;
            q.invalidas += m.invalidas;
            if (m.descontinuidade != 0) q.descontinuidade = 1;
            recomecou = recomecou || m.recomeco != 0;
            marcas.ler({&m, 1});
            if (m.fim == consumidas_) break;
        }
        tratar(q, recomecou || q.descontinuidade != 0);
        if (chegada != 0) q.latencia_ms = static_cast<float>(agora_ns() - chegada) * 1e-6F;
        if (quadros.escrever({&q, 1}) == 0) quadros_descartados.fetch_add(1, std::memory_order_relaxed);
        ++feitos;
    }
    return feitos;
}

void Motor::tratar(vz_quadro& q, bool recomecar) noexcept {
    const auto filtro_pedido = filtro.load(std::memory_order_relaxed);
    if (recomecar || filtro_pedido != filtro_atual_) {
        graves_.reiniciar();
        redutor_.reiniciar();
        filtro_atual_ = filtro_pedido;
    }
    if (recomecar) {
        voz_.reiniciar();
        analisador_.reiniciar();
        const std::lock_guard guarda(trava_);
        if (reconhecedor_) {
            entregar(reconhecedor_->encerrar());
            vocabulario_->reiniciar();
            inicio_do_reconhecedor_ = q.numero;
        }
    }

    const float ganho = std::pow(10.0F, ganho_db.load(std::memory_order_relaxed) / 20);
    for (float& a : bruto_) a *= ganho;
    if (gravando.load(std::memory_order_relaxed)) gravacao.escrever(bruto_);
    if (medir_nivel(bruto_).saturou && (q.saturacao & VZ_SATUROU_NA_ENTRADA) == 0)
        q.saturacao |= VZ_SATUROU_NA_SENSIBILIDADE;
    // O nível vem depois do corte de graves: muitos microfones têm um desvio
    // constante que, sem isso, esconde a voz (visto em gravações reais).
    tratado_ = bruto_;
    if (filtro_atual_ != VZ_FILTRO_DESLIGADO) graves_.processar(tratado_);
    const auto nivel = medir_nivel(tratado_);
    q.rms_dbfs = nivel.rms_dbfs;
    q.pico_dbfs = nivel.pico_dbfs;
    voz_.definir_rigor(static_cast<int>(rigor.load(std::memory_order_relaxed)));
    const bool ha_voz = voz_.processar(tratado_, nivel.rms_dbfs);
    q.voz = ha_voz ? 1 : 0;
    if (filtro_atual_ == VZ_FILTRO_RUIDO) redutor_.processar(tratado_, ha_voz);
    analisador_.processar(tratado_, q);
    const std::lock_guard guarda(trava_);
    if (!reconhecedor_) return;
    entregar(reconhecedor_->processar(mfcc_.extrair(analisador_.potencia()), ha_voz));
    q.fonema = reconhecedor_->atual();
    const auto cedo = reconhecedor_->palpite();
    q.palpite = cedo.fonema;
    q.confianca_do_palpite = cedo.confianca;
    if (!reconhecedor_->pontuou()) return;
    const auto p = vocabulario_->processar(reconhecedor_->logs(), reconhecedor_->ganho(), reconhecedor_->em_silencio(),
                                           reconhecedor_->projetado(), q.rms_dbfs);
    if (!p || p->confianca < confianca_das_palavras.load(std::memory_order_relaxed)) return;
    const vz_palavra v{inicio_do_reconhecedor_ + p->inicio, p->id, p->duracao * 10, p->confianca, p->segunda, p->isolada ? 1U : 0U, 0};
    if (palavras.escrever({&v, 1}) == 0) quadros_descartados.fetch_add(1, std::memory_order_relaxed);
}

void Motor::usar_modelo(std::shared_ptr<const ModeloFonetico> modelo) {
    Reconhecedor r(modelo);
    Vocabulario v(modelo);
    const std::lock_guard guarda(trava_);
    original_ = em_uso_ = std::move(modelo);
    reconhecedor_.emplace(std::move(r));
    vocabulario_.emplace(std::move(v));
    inicio_do_reconhecedor_ = numero_;
    som_anterior_ = 0;
}

bool Motor::adaptar(std::span<const Exemplo> exemplos) {
    const auto base = modelo();
    if (!base) return false;
    auto novo = exemplos.empty() ? base : base->adaptar(exemplos); // a parte demorada, sem a trava
    return novo && trocar(base, std::move(novo));
}

std::vector<float> Motor::adaptacao() const {
    const std::lock_guard guarda(trava_);
    return em_uso_ ? em_uso_->media : std::vector<float>{};
}

bool Motor::usar_adaptacao(std::span<const float> medias) {
    const auto base = modelo();
    if (!base || medias.size() != base->media.size()) return false;
    auto novo = std::make_shared<ModeloFonetico>(*base);
    novo->media.assign(medias.begin(), medias.end());
    return trocar(base, std::move(novo));
}

bool Motor::trocar(const std::shared_ptr<const ModeloFonetico>& base, std::shared_ptr<const ModeloFonetico> novo) {
    const std::lock_guard guarda(trava_);
    if (original_ != base) return false;
    em_uso_ = novo;
    reconhecedor_->trocar_modelo(novo);
    vocabulario_->trocar_modelo(std::move(novo));
    return true;
}

std::shared_ptr<const ModeloFonetico> Motor::modelo() const {
    const std::lock_guard guarda(trava_);
    return original_;
}

bool Motor::cadastrar(std::uint32_t id, const std::string& pronuncia, const std::vector<Amostra>& amostras) {
    const std::lock_guard guarda(trava_);
    return vocabulario_ && vocabulario_->cadastrar(id, pronuncia, amostras);
}

void Motor::remover(std::uint32_t id) {
    const std::lock_guard guarda(trava_);
    if (vocabulario_) vocabulario_->remover(id);
}

void Motor::media_atual(std::vector<float>& media, std::uint32_t& vistos) const {
    const std::lock_guard guarda(trava_);
    if (!reconhecedor_) return;
    media = reconhecedor_->media();
    vistos = reconhecedor_->vistos();
}

void Motor::entregar(const std::optional<FonemaOuvido>& ouvido) noexcept {
    if (!ouvido) return;
    if (ouvido->fonema != 0) {
        vz_fonema f{};
        f.inicio = inicio_do_reconhecedor_ + ouvido->inicio;
        f.duracao_ms = ouvido->duracao * 10;
        f.codigo = ouvido->fonema;
        f.anterior = som_anterior_;
        f.alternativa = ouvido->alternativa;
        f.confianca = ouvido->confianca;
        f.rejeitado = f.confianca < confianca_minima.load(std::memory_order_relaxed) ? 1 : 0;
        if (sons.escrever({&f, 1}) == 0) quadros_descartados.fetch_add(1, std::memory_order_relaxed);
    }
    som_anterior_ = ouvido->fonema;
}

Entrada::Entrada(Motor& motor, std::uint32_t taxa_hz)
    : motor_(motor), reamostrador_(taxa_hz, taxa_interna), taxa_hz_(taxa_hz) {
    pedaco_ = std::max<std::size_t>(1, taxa_hz / 100);
    limpo_.resize(pedaco_);
    convertido_.resize(reamostrador_.maximo_de_saida(pedaco_));
}

void Entrada::trocar_taxa(std::uint32_t taxa_hz) {
    if (taxa_hz == taxa_hz_) {
        reamostrador_.reiniciar();
        return;
    }
    Entrada nova(motor_, taxa_hz);
    reamostrador_ = std::move(nova.reamostrador_);
    limpo_ = std::move(nova.limpo_);
    convertido_ = std::move(nova.convertido_);
    pedaco_ = nova.pedaco_;
    taxa_hz_ = taxa_hz;
}

bool Entrada::escrever(std::span<const float> amostras, std::int64_t tempo_ns) noexcept {
    bool coube = true;
    const std::size_t total = amostras.size();
    for (std::size_t inicio = 0; inicio < total; inicio += pedaco_) {
        const auto parte = amostras.subspan(inicio, std::min(pedaco_, total - inicio));
        for (std::size_t i = 0; i < parte.size(); ++i) {
            const float a = parte[i];
            // O máximo é 1. Um valor absurdo de um driver com defeito ficaria preso nos filtros.
            const bool valida = std::abs(a) <= 100.0F; // falso também para NaN
            limpo_[i] = valida ? a : 0.0F;
            if (!valida) ++invalidas_;
            // PCM de 16 bits no máximo positivo vale 0,99997.
            else if (std::abs(a) >= 0.9999F) saturou_ = true;
        }
        const auto n = reamostrador_.processar({limpo_.data(), parte.size()}, convertido_);
        if (n == 0) continue;
        Marca m;
        m.fim = motor_.escritas + n;
        // tempo_ns é o da primeira amostra recebida; aqui interessa o fim do pedaço.
        if (tempo_ns != 0)
            m.tempo_ns = tempo_ns + static_cast<std::int64_t>(1e9 * static_cast<double>(inicio + parte.size()) / taxa_hz_) -
                         static_cast<std::int64_t>(reamostrador_.atraso_ms() * 1e6);
        m.invalidas = invalidas_;
        m.saturou = saturou_ ? 1 : 0;
        m.descontinuidade = descontinuidade_ ? 1 : 0;
        m.recomeco = recomeco_ ? 1 : 0;
        // O pedaço entra inteiro ou é contado como perda; nunca pela metade.
        if (motor_.audio.livre() < n || motor_.marcas.livre() == 0) {
            motor_.amostras_descartadas.fetch_add(n, std::memory_order_relaxed);
            descontinuidade_ = true;
            coube = false;
            continue;
        }
        motor_.marcas.escrever({&m, 1});
        motor_.audio.escrever({convertido_.data(), n});
        motor_.escritas = m.fim;
        invalidas_ = 0;
        saturou_ = descontinuidade_ = recomeco_ = false;
    }
    motor_.aviso.fetch_add(1, std::memory_order_release);
    motor_.aviso.notify_one();
    return coube;
}

} // namespace vozcore
