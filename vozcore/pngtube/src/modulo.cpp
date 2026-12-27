#include "modulo.hpp"

#include <algorithm>
#include <array>
#include <cstring>
#include <exception>
#include <iterator>

namespace pngtube {

Modulo::Modulo(std::uint32_t por_segundo, AbrirPlaca abrir_placa) : manual_(por_segundo == 0), abrir_placa_(abrir_placa), por_segundo_(por_segundo), copia_(voz_.estado()) {
    e_.expressao = e_.ultimo_comando = -1;
    copia_do_estado_ = e_;
    animador_.perguntar([this](int imagem) {
        const auto& f = palco_.figuras[static_cast<std::size_t>(imagem)];
        if (!f) return true; // não abriu: fica sem ela
        // Sem thread própria, as medições precisam se repetir: espera pela leitura.
        if (manual_ && f->pegar()) f->ler();
        return f->esta(Figura::pronta) || f->esta(Figura::falhou);
    });
    if (!manual_) {
        desenho_.por_segundo = por_segundo;
        thread_ = std::thread([this] { rodar(); });
    }
}

Modulo::~Modulo() {
    parar_ = true;
    if (thread_.joinable()) thread_.join();
}

bool Modulo::publicar(std::span<const vp_evento> eventos) noexcept {
    const auto agora = Relogio::now();
    std::uint64_t perdidos = 0;
    for (const auto& e : eventos) {
        const Recebido r{e, agora};
        if (fila_.escrever({&r, 1}) == 0) ++perdidos;
    }
    if (perdidos != 0) descartados_.fetch_add(perdidos, std::memory_order_relaxed);
    return perdidos == 0;
}

bool Modulo::avancar(std::uint32_t ms) {
    if (!manual_) return false;
    manual_ms_ += ms;
    passo(manual_ms_);
    return true;
}

vp_voz Modulo::voz() const {
    const std::lock_guard guarda(trava_);
    return copia_;
}

vp_estado Modulo::estado() const {
    const std::lock_guard guarda(trava_);
    return copia_do_estado_;
}

// --- Pedidos de fora ---

vp_status para_status(Falha f) {
    switch (f) {
    case Falha::nenhuma: return VP_OK;
    case Falha::nao_abre: return VP_NAO_ABRE;
    case Falha::nao_e_png: return VP_NAO_E_PNG;
    case Falha::grande_demais: return VP_GRANDE_DEMAIS;
    case Falha::danificada: return VP_DANIFICADA;
    case Falha::sem_memoria: return VP_SEM_MEMORIA;
    }
    return VP_ERRO_DO_SISTEMA;
}

// O que o OBS vê, nas medidas do personagem.
void Modulo::tela(const Cena& cena, int& largura, int& altura) const {
    const bool pedida = usando_.tela_largura != 0;
    largura = pedida ? static_cast<int>(usando_.tela_largura) : cena.largura;
    altura = pedida ? static_cast<int>(usando_.tela_altura) : cena.altura;
}

void Modulo::tamanho(const Cena& cena, int& largura, int& altura) const {
    const bool pedido = usando_.largura != 0 && usando_.altura != 0;
    tela(cena, largura, altura);
    if (!pedido) return;
    largura = static_cast<int>(usando_.largura);
    altura = static_cast<int>(usando_.altura);
}

vp_status Modulo::carregar(std::string_view json, vp_carga& carga, const vp_desenho* desenho) {
    std::shared_ptr<const Cena> cena;
    if (desenho != nullptr && !serve(*desenho)) return VP_ARGUMENTO_INVALIDO;
    if (!json.empty() && !(cena = Cena::ler(json))) return VP_CENA_INVALIDA;
    const std::lock_guard uma(carga_);
    if (desenho != nullptr) {
        if (!manual_) por_segundo_ = desenho->por_segundo;
        acervo_.definir_limite(static_cast<std::size_t>(desenho->memoria_mb) << 20U);
        return montar(std::move(cena), carga, *desenho);
    }
    // Só quem segura carga_ muda desenho_.
    return montar(std::move(cena), carga, desenho_);
}

// O desenho e o personagem mudam juntos: nenhum quadro mostra um com o tamanho do outro.
vp_status Modulo::montar(std::shared_ptr<const Cena> cena, vp_carga& carga, const vp_desenho& desenho) {
    carga = {};
    Palco palco{cena, {}, {}};
    if (cena) {
        float escala = 1;
        const auto w = desenho.largura != 0 ? desenho.largura : desenho.tela_largura, h = desenho.altura != 0 ? desenho.altura : desenho.tela_altura;
        if (w != 0 && h != 0)
            escala = std::min(static_cast<float>(w) / static_cast<float>(cena->largura), static_cast<float>(h) / static_cast<float>(cena->altura));
        Carga c;
        palco.figuras = acervo_.carregar(*cena, escala, c);
        carga.usadas = c.usadas;
        carga.lidas = c.lidas;
        carga.falhas = static_cast<std::uint32_t>(c.falhas.size());
        carga.adiadas = static_cast<std::uint32_t>(c.adiadas.size());
        carga.bytes = c.bytes;
        palco.adiadas = std::move(c.adiadas);
        if (!c.falhas.empty()) {
            carga.primeira_falha = static_cast<std::uint32_t>(c.falhas.front().first);
            carga.motivo = static_cast<std::uint32_t>(para_status(c.falhas.front().second));
        }
    }
    cena_ = std::move(cena);
    const std::lock_guard guarda(trava_);
    novo_palco_ = std::move(palco);
    if (&desenho != &desenho_) {
        desenho_ = desenho;
        novo_desenho_ = true;
    }
    return VP_OK;
}

bool Modulo::serve(const vp_desenho& d) const {
    const bool com_tamanho = d.largura != 0 || d.altura != 0, com_tela = d.tela_largura != 0 || d.tela_altura != 0;
    return !((com_tela && (d.tela_largura < 16 || d.tela_altura < 16 || d.tela_largura > 4096 || d.tela_altura > 4096)) ||
             (com_tamanho && (d.largura < 16 || d.altura < 16 || d.largura > 4096 || d.altura > 4096)) || d.modo > VP_MODO_GPU_IMITADA ||
             (!manual_ && (d.por_segundo < 1 || d.por_segundo > 240)) || d.memoria_mb > 4096);
}

vp_status Modulo::definir_desenho(const vp_desenho& d) {
    if (!serve(d)) return VP_ARGUMENTO_INVALIDO;
    const std::lock_guard uma(carga_);
    bool mudou_o_tamanho = false;
    {
        const std::lock_guard guarda(trava_);
        mudou_o_tamanho = d.largura != desenho_.largura || d.altura != desenho_.altura || d.tela_largura != desenho_.tela_largura || d.tela_altura != desenho_.tela_altura;
        desenho_ = d;
        novo_desenho_ = true;
    }
    if (!manual_) por_segundo_ = d.por_segundo;
    acervo_.definir_limite(static_cast<std::size_t>(d.memoria_mb) << 20U);
    vp_carga carga;
    return mudou_o_tamanho && cena_ ? montar(cena_, carga, desenho_) : VP_OK;
}

void Modulo::pausar(bool p) {
    const std::lock_guard guarda(trava_);
    pedidos_.push_back({Pedido::pausar, p ? 1 : 0});
}
void Modulo::executar(std::uint32_t comando) {
    const std::lock_guard guarda(trava_);
    pedidos_.push_back({Pedido::executar, static_cast<std::int32_t>(comando)});
}
void Modulo::ativar(std::uint32_t expressao) {
    const std::lock_guard guarda(trava_);
    pedidos_.push_back({Pedido::ativar, static_cast<std::int32_t>(expressao)});
}
void Modulo::segurar(std::int32_t expressao) {
    const std::lock_guard guarda(trava_);
    pedidos_.push_back({Pedido::segurar, expressao});
}
void Modulo::trocar(std::int32_t expressao) {
    const std::lock_guard guarda(trava_);
    pedidos_.push_back({Pedido::trocar, expressao});
}
void Modulo::cancelar(std::int32_t expressao) {
    const std::lock_guard guarda(trava_);
    pedidos_.push_back({Pedido::cancelar, expressao});
}
void Modulo::apertar(std::uint32_t tecla) {
    const std::lock_guard guarda(trava_);
    pedidos_.push_back({Pedido::tecla, static_cast<std::int32_t>(tecla)});
}
void Modulo::piscar() {
    const std::lock_guard guarda(trava_);
    pedidos_.push_back({Pedido::piscar, 0});
}
std::uint32_t Modulo::ler_expressoes(std::span<std::uint32_t> marcas) const {
    const std::lock_guard guarda(trava_);
    std::copy_n(copia_das_marcas_.begin(), std::min(marcas.size(), copia_das_marcas_.size()), marcas.begin());
    return static_cast<std::uint32_t>(copia_das_marcas_.size());
}
void Modulo::pedir_previa(std::uint32_t largura, std::uint32_t altura) {
    const std::lock_guard guarda(trava_);
    pedida_largura_ = largura;
    pedida_altura_ = altura;
}

void Modulo::definir_saida(std::string nome) {
    const std::lock_guard guarda(trava_);
    nova_saida_ = std::move(nome);
}

vp_saida Modulo::saida() const {
    const std::lock_guard guarda(trava_);
    return copia_da_saida_;
}

vp_status Modulo::ler_previa(std::span<std::uint8_t> pontos, std::uint32_t& largura, std::uint32_t& altura, std::uint64_t& numero) const {
    const std::lock_guard guarda(trava_);
    if (numero == numero_da_previa_ || previa_.p.empty()) return VP_SEM_DADOS;
    largura = static_cast<std::uint32_t>(previa_.largura);
    altura = static_cast<std::uint32_t>(previa_.altura);
    if (pontos.size() < previa_.p.size() * 4) return VP_ARGUMENTO_INVALIDO; // quem chama vê o tamanho de que precisa
    std::memcpy(pontos.data(), previa_.p.data(), previa_.p.size() * 4);
    numero = numero_da_previa_;
    return VP_OK;
}

// --- A thread do personagem ---

void Modulo::rodar() {
    Ritmo ritmo;
    const auto comeco = Relogio::now();
    while (!parar_.load(std::memory_order_relaxed)) {
        e_.atrasados += ritmo.esperar(std::chrono::nanoseconds(1'000'000'000 / por_segundo_.load(std::memory_order_relaxed)));
        try {
            passo(static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(Relogio::now() - comeco).count()));
        } catch (const std::exception&) {
            // Faltou memória para este instante; o próximo tenta de novo, mais simples.
            desenhista_.reset();
            refazer_ = true;
        }
    }
    saida_.reset();
    desenhista_.reset(); // na mesma thread em que nasceu
}

void Modulo::atender(std::uint64_t agora) {
    std::optional<Palco> palco;
    std::vector<Pedido> pedidos;
    std::optional<std::string> saida;
    {
        const std::lock_guard guarda(trava_);
        palco.swap(novo_palco_);
        pedidos.swap(pedidos_);
        saida.swap(nova_saida_);
        if (novo_desenho_) {
            if (desenho_.modo != usando_.modo) {
                desenhista_.reset();
                falhas_seguidas_ = 0;
            }
            usando_ = desenho_;
            novo_desenho_ = false;
            refazer_ = true;
        }
        if (pedida_largura_ != previa_largura_ || pedida_altura_ != previa_altura_) {
            previa_largura_ = pedida_largura_;
            previa_altura_ = pedida_altura_;
            refazer_ = true;
        }
    }
    if (saida) {
        saida_.reset(); // antes, para o nome ficar livre
        if (!saida->empty()) saida_ = std::make_unique<Saida>(std::move(*saida));
    }
    if (palco) {
        palco_ = std::move(*palco);
        animador_.trocar_cena(palco_.cena);
        refazer_ = true;
    }
    for (const auto& p : pedidos) {
        auto& x = animador_.expressoes();
        switch (p.tipo) {
        case Pedido::executar: x.executar(static_cast<std::size_t>(p.valor), agora); break;
        case Pedido::ativar: x.ativar(p.valor, agora); break;
        case Pedido::cancelar: p.valor < 0 ? x.cancelar_tudo(agora) : x.cancelar(p.valor, agora); break;
        case Pedido::segurar: x.segurar(p.valor, agora); break;
        case Pedido::trocar: x.trocar(p.valor, agora); break;
        case Pedido::tecla: x.tecla(static_cast<std::uint32_t>(p.valor), agora); break;
        case Pedido::piscar: x.piscar(); break;
        case Pedido::pausar: animador_.pausar(p.valor != 0); break;
        }
    }
}

void Modulo::passo(std::uint64_t agora_ms) {
    atender(agora_ms);
    std::array<Recebido, 64> lote;
    const auto agora = Relogio::now();
    while (const auto n = fila_.ler_ate(lote)) {
        for (const auto& r : std::span(lote).first(n)) {
            const float ms = std::chrono::duration<float, std::milli>(agora - r.quando).count();
            espera_ += (ms - espera_) / 64;
            maior_espera_ = std::max(maior_espera_, ms);
            voz_.receber(r.evento, agora_ms);
            animador_.receber(r.evento, agora_ms);
        }
    }
    voz_.avancar(agora_ms);
    animador_.avancar(voz_.estado(), agora_ms);
    buscar_imagens();
    desenhar();

    ++passos_no_segundo_;
    if (agora_ms - segundo_ >= 1000) {
        e_.por_segundo = static_cast<float>(passos_no_segundo_) * 1000 / static_cast<float>(agora_ms - segundo_);
        passos_no_segundo_ = 0;
        segundo_ = agora_ms;
    }
    auto& v = voz_.estado();
    v.descartados = descartados_.load(std::memory_order_relaxed);
    v.espera_ms = espera_;
    v.maior_espera_ms = maior_espera_;
    auto& x = animador_.expressoes();
    e_.visema = static_cast<std::uint32_t>(animador_.boca().visema());
    e_.trocas_da_boca = animador_.boca().trocas();
    e_.expressao = palco_.cena ? x.principal() : -1;
    e_.ultimo_comando = x.ultimo_comando;
    e_.comandos = x.execucoes;
    e_.sem_confianca = x.sem_confianca;
    e_.no_meio = x.no_meio;
    e_.cedo_demais = x.cedo_demais;
    e_.sem_condicao = x.sem_condicao;
    marcas_.assign(palco_.cena ? palco_.cena->expressoes.size() : 0, 0);
    for (std::size_t i = 0; i < marcas_.size(); ++i) {
        const auto s = x.situacao(static_cast<int>(i));
        marcas_[i] = (s.valendo ? 1U : 0U) | (s.comeca ? 2U : 0U) | (s.termina ? 4U : 0U) | (s.do_botao ? 8U : 0U) | static_cast<std::uint32_t>(s.na_fila) << 8U;
    }
    s_ = {};
    if (saida_) saida_->contar(s_);
    const std::lock_guard guarda(trava_);
    copia_ = v;
    copia_do_estado_ = e_;
    copia_da_saida_ = s_;
    copia_das_marcas_.swap(marcas_);
}

// Um personagem com mais imagens do que o limite de memória lê as próximas antes de elas
// aparecerem e solta as que não aparecem há mais tempo.
void Modulo::buscar_imagens() {
    ++instante_;
    if (palco_.adiadas.empty()) return;
    animador_.proximas(proximas_, 12);
    for (const int i : proximas_) {
        const auto& f = palco_.figuras[static_cast<std::size_t>(i)];
        if (!f) continue;
        f->usada = instante_;
        if (!f->pegar()) continue;
        if (manual_) f->ler();
        else carregador_.pedir(f);
    }
    std::size_t soma = 0;
    for (const auto& f : palco_.adiadas) soma += f->bytes();
    const std::size_t limite = std::max<std::size_t>(static_cast<std::size_t>(usando_.memoria_mb) << 20U, 32U << 20U) / 2;
    while (soma > limite) {
        Figura* velha = nullptr;
        for (const auto& f : palco_.adiadas)
            if (f->bytes() > 0 && f->usada + 2 < instante_ && (velha == nullptr || f->usada < velha->usada)) velha = f.get();
        if (velha == nullptr) break; // todas estão em uso agora
        const auto antes = velha->bytes();
        velha->soltar();
        if (velha->bytes() == antes) break;
        soma -= antes;
    }
}

bool Modulo::garantir_desenhista() {
    if (desenhista_) return true;
    // Uma placa que falha sem parar é deixada de lado, e o processador assume.
    if (usando_.modo != VP_MODO_CPU && falhas_seguidas_ < 3) desenhista_ = abrir_placa_(usando_.modo == VP_MODO_GPU_IMITADA);
    if (!desenhista_) desenhista_ = criar_desenhista_cpu();
    e_.usa_gpu = desenhista_->usa_gpu() ? 1 : 0;
    const auto nome = desenhista_->nome().substr(0, sizeof e_.placa - 1);
    std::fill(std::begin(e_.placa), std::end(e_.placa), '\0');
    std::copy(nome.begin(), nome.end(), e_.placa);
    return true;
}

void Modulo::desenhar() {
    // Sem ninguém olhando, só a animação anda.
    const bool previa = previa_largura_ != 0 && previa_altura_ != 0;
    const bool vigiada = saida_ && saida_->vigiada() && palco_.cena;
    if (saida_ && !palco_.cena) saida_->esvaziar();
    if (!previa && !vigiada) return;
    const bool igual = !refazer_ && animador_.quadro() == ultimo_;
    const bool reenviar = vigiada && (saida_->recomecar() || !igual);
    const bool mandar = reenviar || (vigiada && saida_->falta());
    if (igual && faltam_copias_ == 0 && !mandar) {
        ++e_.repetidos;
        return;
    }
    const auto comeco = Relogio::now();
    garantir_desenhista();
    int largura = 16, altura = 16, tela_largura = 16, tela_altura = 16;
    Matriz lugar;
    if (palco_.cena) {
        tamanho(*palco_.cena, largura, altura);
        tela(*palco_.cena, tela_largura, tela_altura);
        const auto w = static_cast<float>(palco_.cena->largura), h = static_cast<float>(palco_.cena->altura);
        const float e = std::min(static_cast<float>(largura) / w, static_cast<float>(altura) / h);
        // Em uma tela que não é a dele, o personagem fica com os pés no chão.
        const float sobra = static_cast<float>(altura) - h * e;
        lugar = {e, 0, 0, e, (static_cast<float>(largura) - w * e) / 2, usando_.tela_largura != 0 ? sobra : sobra / 2};
    }
    bool certo = igual || desenhista_->desenhar(animador_.quadro(), palco_.figuras, lugar, largura, altura);
    bool pronta = false;
    if (previa && (!igual || faltam_copias_ > 0)) certo = certo && desenhista_->copiar(Destino::previa, static_cast<int>(previa_largura_), static_cast<int>(previa_altura_), manual_, copia_da_previa_, pronta);
    if (mandar) certo = certo && saida_->mandar(*desenhista_, reenviar, largura, altura, tela_largura, tela_altura, static_cast<int>(usando_.por_segundo));
    if (!certo) {
        ++e_.recuperacoes;
        ++falhas_seguidas_;
        desenhista_.reset(); // o próximo instante abre a placa de novo
        refazer_ = true;
        return;
    }
    if (!igual) {
        ++e_.desenhados;
        ultimo_ = animador_.quadro();
        refazer_ = false;
        faltam_copias_ = previa && desenhista_->usa_gpu() && !manual_ ? 1 : 0;
        if (e_.desenhados % 1000 == 0) falhas_seguidas_ = 0;
    } else if (faltam_copias_ > 0) {
        --faltam_copias_;
    }
    e_.bytes = desenhista_->bytes();
    const float ms = std::chrono::duration<float, std::milli>(Relogio::now() - comeco).count();
    e_.desenho_ms += (ms - e_.desenho_ms) / (e_.desenhados < 30 ? static_cast<float>(e_.desenhados + 1) : 30.0F);
    e_.maior_desenho_ms = std::max(e_.maior_desenho_ms, ms);
    if (!pronta) return;
    const std::lock_guard guarda(trava_);
    std::swap(previa_, copia_da_previa_);
    ++numero_da_previa_;
}

} // namespace pngtube
