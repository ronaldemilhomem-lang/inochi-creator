using System.Collections.Immutable;
using VozCore.Nucleo;

namespace VozCore.PngTube;

/// <summary>
/// O personagem em uso: guarda cada mudança para desfazer, salva sozinho e leva ao desenho.
/// Os métodos são da thread da janela; carregar imagens e gravar no disco acontece em outra.
/// </summary>
public sealed class Oficina : IDestino, IDisposable
{
    private const int MaximoDeMudancas = 200;
    private static readonly TimeSpan Espera = TimeSpan.FromSeconds(1);

    private readonly List<Personagem> _antes = [], _depois = [];
    private readonly Lock _trava = new(), _disco = new(), _mostrando = new();
    private bool _falhouAoSalvar;
    private OpcoesDoPersonagem _opcoes = new();
    private volatile OpcoesDeDesenho? _desenho; // o que o módulo deve usar, com ou sem carga no meio
    private (int Largura, int Altura)? _tela;
    private bool _noObs;
    private readonly Timer _salvador;
    private Personagem? _porSalvar;
    private string? _junto;
    private long _quando;
    private (Personagem? P, bool Ha) _porCarregar;
    private Task _carregando = Task.CompletedTask;
    private Timer? _simulador;
    private const int VozDeVerdade = 15; // quadros de 10 ms
    private int _simulado, _vozSeguida;

    public Oficina(string pasta, OpcoesDoPersonagem opcoes)
    {
        Estante = new Estante(pasta);
        Modelos = new ModelosDeMovimento(Path.Combine(Estante.Pasta, "movimentos.json"));
        Modulo = new ModuloVisual(opcoes.Valores.PorSegundo);
        _salvador = new Timer(_ => SalvarJa());
        Aplicar(opcoes);
        if (opcoes.Id is { } id && Estante.Existe(id))
        {
            try
            {
                Abrir(id);
            }
            catch (ErroDoPngTubeException erro)
            {
                Aviso = erro.Message;
            }
        }
    }

    private readonly bool _rascunho, _recuperavel;

    // Uma cópia para experimentar: desenha à parte, não aparece no OBS e não grava nada.
    private Oficina(Oficina original, Personagem p, bool recuperavel)
    {
        (_rascunho, _recuperavel) = (true, recuperavel);
        _perfil = original.Perfil;
        (Estante, Modelos) = (original.Estante, original.Modelos);
        var opcoes = new OpcoesDoPersonagem { Qualidade = Qualidade.Personalizada, Lado = 480, PorSegundo = 30, UsarPlaca = false, NoObs = false, ReacaoFica = original._opcoes.ReacaoFica };
        Modulo = new ModuloVisual(opcoes.Valores.PorSegundo);
        _salvador = new Timer(_ => SalvarRascunho());
        Aplicar(opcoes);
        Usar(p);
    }

    /// <summary>Abre uma cópia do personagem para editar sem tocar no que está em uso.</summary>
    /// <param name="recuperavel">Guarda o andamento no disco, para continuar se o programa fechar no meio.</param>
    public Oficina Rascunho(Personagem p, bool recuperavel = false) => new(this, p, recuperavel);

    public ModuloVisual Modulo { get; }
    public Estante Estante { get; }
    public ModelosDeMovimento Modelos { get; }
    public Personagem? Atual { get; private set; }
    public bool PodeDesfazer => _antes.Count > 0;
    public bool PodeRefazer => _depois.Count > 0;
    public bool Simulando => _simulador is not null;
    /// <summary>A expressão que a pessoa pediu para ver; ela fica até <see cref="Testar"/> com nulo.</summary>
    public string? Testando { get; private set; }
    /// <summary>O que deu errado ao abrir, carregar ou salvar; nulo se está tudo bem.</summary>
    public string? Aviso { get; private set; }
    /// <summary>Há mudanças que ainda não chegaram ao disco.</summary>
    public bool Salvando { get { lock (_trava) return _porSalvar is not null; } }
    public Carga? Carga { get; private set; }

    /// <summary>O personagem mudou, foi trocado ou voltou atrás.</summary>
    public event Action? Mudou;

    string IDestino.Nome => "PNGTube";
    public void Publicar(Leitura leitura)
    {
        if (Simulando)
        {
            // A voz de verdade manda, mas um estalo não é voz. Até lá, o silêncio do microfone
            // não pode se misturar com a fala simulada.
            foreach (var q in leitura.Quadros) _vozSeguida = q.Voz ? _vozSeguida + 1 : 0;
            if (_vozSeguida >= VozDeVerdade) Simular(false);
            else leitura = leitura with { Quadros = [], Fonemas = [] };
        }
        Modulo.Publicar(leitura);
    }

    public void Aplicar(OpcoesDoPersonagem o)
    {
        // Quem preferiu que a reação saia sozinha não teria mais como tirar a que ficou.
        if (_opcoes.ReacaoFica && !o.ReacaoFica) Modulo.Trocar(null);
        _opcoes = o;
        if (o.NoObs != _noObs)
        {
            _noObs = o.NoObs;
            Modulo.DefinirSaida(_noObs ? ModuloVisual.NomeDaSaida : null);
        }
        _tela = !o.MesmaTela ? null : o is { TelaLargura: > 0, TelaAltura: > 0 } ? (o.TelaLargura, o.TelaAltura) : _tela;
        if (EscolherDesenho() is { } desenho) Modulo.DefinirDesenho(desenho);
    }

    // Nulo se nada mudou.
    private OpcoesDeDesenho? EscolherDesenho()
    {
        var (lado, porSegundo, memoria) = _opcoes.Valores;
        var (largura, altura) = Tamanho(Tela, lado);
        var tela = Atual is null ? null : _tela;
        var desenho = new OpcoesDeDesenho(largura, altura, porSegundo, _opcoes.UsarPlaca ? ModoDeDesenho.Automatico : ModoDeDesenho.Processador, memoria, tela?.Largura ?? 0, tela?.Altura ?? 0);
        return desenho == _desenho ? null : _desenho = desenho;
    }

    /// <summary>
    /// A tela que o OBS vê, nas medidas do personagem: a dele ou, depois de trocar por outro de
    /// outro tamanho, a que já estava na cena. Zero sem personagem.
    /// </summary>
    public (int Largura, int Altura) Tela => Atual is not { } p ? (0, 0) : _tela ?? (p.Largura, p.Altura);

    /// <summary>O tamanho da imagem que vai para o OBS.</summary>
    public (int Largura, int Altura) TamanhoDaSaida => Tamanho(Tela, _opcoes.Valores.Lado);

    /// <summary>As opções com o que esta oficina escolheu, para guardar.</summary>
    public OpcoesDoPersonagem Lembrar(OpcoesDoPersonagem o) => o with { Id = Atual?.Id, TelaLargura = o.MesmaTela ? _tela?.Largura ?? 0 : 0, TelaAltura = o.MesmaTela ? _tela?.Altura ?? 0 : 0 };

    /// <summary>O maior lado vira <paramref name="lado"/>, sem aumentar o personagem.</summary>
    public static (int Largura, int Altura) Tamanho(Personagem? p, int lado) => p is null ? (0, 0) : Tamanho((p.Largura, p.Altura), lado);

    private static (int Largura, int Altura) Tamanho((int Largura, int Altura) p, int lado)
    {
        if (p == (0, 0)) return p;
        var escala = lado == 0 ? 1 : Math.Min(1, (double)lado / Math.Max(p.Largura, p.Altura));
        // Pares, porque os codificadores de vídeo dividem a cor por dois.
        int Par(int v) => Math.Max(16, (int)Math.Round(v * escala / 2) * 2);
        return (Par(p.Largura), Par(p.Altura));
    }

    // --- Trocar de personagem ---

    public void Abrir(string id)
    {
        var p = Estante.Abrir(id, out var recuperado);
        SalvarJa();
        Estante.Limpar(p);
        Usar(p);
        if (recuperado) Aviso = "O arquivo do personagem estava danificado. Abri a cópia do salvamento anterior.";
    }

    /// <summary>Como <see cref="Abrir"/>, durante uma transmissão: se não der certo, o de agora continua e <see cref="Aviso"/> diz por quê.</summary>
    public bool TrocarPara(string id)
    {
        if (id == Atual?.Id) return false;
        try
        {
            Abrir(id);
            return true;
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException)
        {
            Aviso = $"Não consegui trocar de personagem. {erro.Message}";
            Mudou?.Invoke();
            return false;
        }
    }

    /// <summary>O personagem depois deste, na ordem da lista. Pula os que não abrem.</summary>
    public bool TrocarParaOProximo()
    {
        var ids = Estante.Listar().Select(r => r.Id).ToList();
        var i = ids.IndexOf(Atual?.Id ?? "");
        return Enumerable.Range(1, ids.Count).Select(n => ids[(i + n) % ids.Count]).Any(TrocarPara);
    }

    public void Criar(Personagem p)
    {
        SalvarJa();
        Estante.Salvar(p);
        Usar(p);
    }

    public void Fechar()
    {
        SalvarJa();
        Usar(null);
    }

    private void Usar(Personagem? p)
    {
        _antes.Clear();
        _depois.Clear();
        _junto = null;
        (Aviso, Testando) = (null, null);
        // Quem já arrumou a cena do OBS não quer arrumar de novo a cada troca.
        if (_opcoes.MesmaTela && _tela is null && Atual is { } antes && p is not null && (antes.Largura, antes.Altura) != (p.Largura, p.Altura)) _tela = (antes.Largura, antes.Altura);
        Atual = p;
        Carregar();
        Mudou?.Invoke();
    }

    // --- Mudar, desfazer e refazer ---

    /// <param name="junto">Mudanças seguidas com o mesmo nome viram uma só no desfazer, como ao arrastar um controle.</param>
    public void Mudar(Func<Personagem, Personagem> mudar, string? junto = null)
    {
        if (Atual is null) return;
        var novo = mudar(Atual);
        if (ReferenceEquals(novo, Atual)) return;
        novo = novo.EmDia();
        var agora = Environment.TickCount64;
        if (junto is null || junto != _junto || agora - _quando > 1500)
        {
            _antes.Add(Atual);
            if (_antes.Count > MaximoDeMudancas) _antes.RemoveAt(0);
        }
        (_junto, _quando) = (junto, agora);
        _depois.Clear();
        Trocar(novo);
    }

    /// <summary>
    /// Uma mudança de nome fora do personagem, que vale também para o que ainda dá para
    /// desfazer: voltar atrás não pode trazer um nome que não existe mais.
    /// </summary>
    /// <returns>Os outros personagens, que ficam no disco, que não puderam mudar.</returns>
    public IReadOnlyList<string> MudarEmTodos(Func<Personagem, Personagem> mudar)
    {
        foreach (var lista in new[] { _antes, _depois })
            for (var i = 0; i < lista.Count; i++) lista[i] = mudar(lista[i]);
        var novo = Atual is null ? null : mudar(Atual);
        if (novo is not null && !ReferenceEquals(novo, Atual)) Trocar(novo);
        SalvarJa();
        lock (_disco) return Estante.MudarTodos(mudar, Atual?.Id);
    }

    public void Desfazer() => Andar(_antes, _depois);
    public void Refazer() => Andar(_depois, _antes);

    private void Andar(List<Personagem> de, List<Personagem> para)
    {
        if (de.Count == 0 || Atual is null) return;
        para.Add(Atual);
        var p = de[^1];
        de.RemoveAt(de.Count - 1);
        _junto = null;
        Trocar(p);
    }

    /// <summary>
    /// Grava de uma vez o que foi feito no rascunho e passa a usar. Se a gravação falha, o
    /// personagem de antes continua no disco e na tela.
    /// </summary>
    public void Confirmar(Personagem p)
    {
        if (Atual?.Id != p.Id)
        {
            Criar(p);
            return;
        }
        lock (_disco)
        {
            Estante.Salvar(p);
            Mudar(_ => p);
            lock (_trava) _porSalvar = null;
        }
    }

    private void Trocar(Personagem p)
    {
        Atual = p;
        Carregar();
        if (_rascunho)
        {
            if (_recuperavel)
            {
                lock (_trava) _porSalvar = p;
                _salvador.Change(2 * Espera, Timeout.InfiniteTimeSpan);
            }
            Mudou?.Invoke();
            return;
        }
        lock (_trava) _porSalvar = p;
        _salvador.Change(Espera, Timeout.InfiniteTimeSpan);
        Mudou?.Invoke();
    }

    // --- Salvar sozinho ---

    private void SalvarRascunho()
    {
        lock (_disco)
        {
            Personagem? p;
            lock (_trava) (p, _porSalvar) = (_porSalvar, null);
            if (p is not null) Estante.SalvarRascunho(p);
        }
    }

    /// <summary>O que estava no rascunho já foi salvo ou não interessa mais.</summary>
    internal void EsquecerRascunho()
    {
        lock (_disco)
        {
            lock (_trava) _porSalvar = null;
            if (Atual is { } p) Estante.EsquecerRascunho(p.Id);
        }
    }

    public void SalvarJa()
    {
        if (_rascunho) return;
        lock (_disco)
        {
            Personagem? p;
            lock (_trava) p = _porSalvar;
            if (p is null) return;
            try
            {
                Estante.Salvar(p);
                lock (_trava) if (ReferenceEquals(p, _porSalvar)) _porSalvar = null;
                if (_falhouAoSalvar) Aviso = null;
                _falhouAoSalvar = false;
            }
            catch (ErroDoPngTubeException erro)
            {
                // Continua na memória e tenta de novo, enquanto a pessoa abre espaço.
                Aviso = erro.Message;
                _falhouAoSalvar = true;
                try
                {
                    _salvador.Change(5 * Espera, Timeout.InfiniteTimeSpan);
                }
                catch (ObjectDisposedException)
                {
                    // O programa está fechando.
                }
            }
        }
    }
    // --- Levar ao desenho ---

    // O tamanho novo vai com as imagens: até elas chegarem, o que está na tela não muda.
    private void Carregar()
    {
        EscolherDesenho();
        lock (_trava)
        {
            var parado = !_porCarregar.Ha;
            _porCarregar = (Atual, true);
            if (parado) _carregando = _carregando.ContinueWith(_ => CarregarOMaisNovo(), TaskScheduler.Default);
        }
    }

    // Enquanto as imagens de uma mudança são lidas, chegam outras: só a última interessa.
    private void CarregarOMaisNovo()
    {
        Personagem? p;
        lock (_trava)
        {
            p = _porCarregar.P;
            _porCarregar = default;
        }
        try
        {
            Modulo.Perfil = Perfil;
            var desenho = _desenho!;
            var experiencia = _experiencia;
            Carga = Modulo.Carregar(p is null ? null : ComExperiencia(p, experiencia), p is null ? "" : Estante.PastaDasImagens(p.Id), desenho);
            while (_desenho is { } novo && novo != desenho) Modulo.DefinirDesenho(desenho = novo); // as opções mudaram no meio
            lock (_mostrando)
            {
                if (Testando is { } id) Modulo.Segurar(id); // ela pode ter acabado de entrar no personagem
                // Quem parou de ver enquanto as imagens eram lidas não quer que ela comece agora.
                if (experiencia is { } x && ReferenceEquals(x, _experiencia) && !ReferenceEquals(x, _comecada))
                {
                    _comecada = x;
                    Modulo.Segurar(null);
                    if (x.DuracaoMs == 0) Modulo.Segurar(IdDaExperiencia);
                    else Modulo.Ativar(IdDaExperiencia);
                }
            }
            if (Carga.Falhas > 0) Aviso = $"{(Carga.Falhas == 1 ? "Uma imagem não abriu" : $"{Carga.Falhas} imagens não abriram")}. {Carga.Problema}";
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or ObjectDisposedException)
        {
            Aviso = erro.Message;
        }
    }

    /// <summary>Espera o desenho ter a última mudança.</summary>
    public Task Carregado { get { lock (_trava) return _carregando; } }

    /// <summary>Mostra a expressão enquanto a pessoa fala, simula ou edita; nulo volta ao normal.</summary>
    public void Testar(string? idDaExpressao)
    {
        lock (_mostrando)
        {
            _experiencia = null;
            Testando = idDaExpressao;
            Modulo.Segurar(idDaExpressao);
        }
    }

    // --- Ver uma animação sozinha ---

    internal const string IdDaExperiencia = "experiencia";
    private sealed record Experiencia(string Animacao, string Camada, float DuracaoMs);
    private Experiencia? _experiencia, _comecada;

    /// <summary>
    /// Mostra uma animação em uma camada, sem criar nada no personagem. Se ela é da boca ou dos
    /// olhos, as outras camadas continuam vivas.
    /// </summary>
    /// <param name="duracaoMs">Zero fica até <see cref="PararExperiencia"/>; com um tempo, dá para ver a entrada e a saída.</param>
    public void Experimentar(string animacao, string camada, float duracaoMs = 0)
    {
        lock (_mostrando)
        {
            Testando = null;
            _experiencia = new(animacao, camada, duracaoMs);
        }
        Carregar();
    }

    public void PararExperiencia()
    {
        lock (_mostrando)
        {
            if (_experiencia is null) return;
            _experiencia = null;
            Modulo.Segurar(null);
            Modulo.Cancelar(IdDaExperiencia);
        }
    }

    /// <summary>A animação que <see cref="Experimentar"/> está mostrando.</summary>
    public string? Experimentando => _experiencia?.Animacao;

    private static Personagem ComExperiencia(Personagem p, Experiencia? x) => x is null || p.Camadas.Achar(x.Camada) is null || p.Animacoes.Achar(x.Animacao) is null ? p
        : p with { Expressoes = p.Expressoes.Add(new Expressao { Id = IdDaExperiencia, Prioridade = 100, DuracaoMs = x.DuracaoMs, EntradaMs = 0, SaidaMs = 0, SeJa = SeJaEstiver.Reiniciar, Trocas = [new(x.Camada, x.Animacao, x.Animacao)] }) };

    // --- O que vem de fora da voz ---

    private string? _perfil;

    /// <summary>O perfil de voz em uso, para os comandos que só valem com um deles.</summary>
    public string? Perfil
    {
        get => _perfil;
        set
        {
            if (_perfil == value) return;
            _perfil = value;
            if (Atual?.Comandos.Any(c => c.Perfil.Length > 0) == true) Carregar();
        }
    }

    /// <summary>O botão de uma reação: fica até ser apertado de novo, ou some sozinha, como a pessoa preferiu.</summary>
    public void Acionar(string idDaExpressao)
    {
        // Um teste esquecido cobriria a reação, e o botão pareceria quebrado.
        if (Testando is not null) Testar(null);
        var e = Atual?.Expressoes.Achar(idDaExpressao);
        // Partes e animações personalizadas se somam ao rosto e entre si, e cada uma tem a própria duração.
        var soma = e is { Personalizada: true } or { Parte: not null };
        if (_opcoes.ReacaoFica && !soma) Modulo.Trocar(idDaExpressao);
        // Sem duração ela não some sozinha: o segundo toque é o jeito de tirar.
        else if ((soma || e is { DuracaoMs: 0, DuracaoPelaAnimacao: false }) && Modulo.Andamentos().TryGetValue(idDaExpressao, out var a) && a.Valendo) Modulo.Cancelar(idDaExpressao);
        else Modulo.Ativar(idDaExpressao);
    }

    /// <summary>Uma das <see cref="Teclas"/> foi apertada.</summary>
    public void Apertar(int tecla)
    {
        if (tecla > 0 && Atual?.Expressoes.FirstOrDefault(e => e.Tecla == tecla) is { } e) Acionar(e.Id);
        Modulo.Apertar(tecla);
    }

    /// <summary>Dá a tecla a uma expressão; zero tira. Uma tecla é de um botão só, então a outra expressão a perde.</summary>
    public static Personagem ComTecla(Personagem p, string idDaExpressao, int tecla) => p with
    {
        Expressoes = [.. p.Expressoes.Select(e => e.Id == idDaExpressao ? e with { Tecla = tecla } : tecla > 0 && e.Tecla == tecla ? e with { Tecla = 0 } : e)],
    };

    /// <summary>As teclas dos botões e das condições do personagem.</summary>
    public static ImmutableArray<int> Teclas(Personagem? p) => p is null ? [] :
        [.. p.Expressoes.SelectMany(e => new[] { e.Comecar, e.Terminar }).Concat(p.Comandos.Where(c => c.Ligado).Select(c => c.Condicao)).OfType<Condicao>()
            .SelectMany(c => c.Partes).Where(c => c.Tipo == TipoDeCondicao.Tecla).Select(c => c.Tecla).Concat(p.Expressoes.Select(e => e.Tecla)).Where(t => t > 0).Distinct()];

    // --- Fala simulada, para montar o personagem sem o microfone ---

    // "A mamãe fala com você": sons de verdade do português, com a duração comum de cada um.
    private static readonly (string Som, int Quadros)[] Frase =
    [
        ("a", 9), ("m", 6), ("a", 12), ("m", 6), ("ɐ̃", 14), ("i", 6), ("f", 8), ("a", 12), ("l", 6), ("a", 9), ("k", 7), ("õ", 10), ("v", 6), ("o", 9), ("s", 9), ("e", 16), ("", 60),
    ];

    /// <summary>Faz de conta que há alguém falando. Para sozinha quando chega voz do microfone.</summary>
    public void Simular(bool ligar)
    {
        _parada = null;
        if (ligar == Simulando) return;
        _simulador?.Dispose();
        _simulador = null;
        if (!ligar) return;
        (_simulado, _vozSeguida) = (0, 0);
        _simulador = new Timer(_ => Falar(), null, 0, 50);
    }

    private Visema? _parada;

    /// <summary>Segura uma posição da boca, passando pelo mesmo caminho da voz. <see cref="Simular"/> com falso solta.</summary>
    public void SimularBoca(Visema v)
    {
        Simular(true);
        _parada = v;
    }

    /// <summary>A posição que <see cref="SimularBoca"/> está segurando.</summary>
    public Visema? BocaParada => Simulando ? _parada : null;

    private static string SomDe(Visema v) => v switch { Visema.A => "a", Visema.E => "e", Visema.I => "i", Visema.O => "o", Visema.U => "u", _ => "?" };

    private void Falar()
    {
        var quadros = new Quadro[5];
        for (var i = 0; i < quadros.Length; i++, _simulado++)
        {
            var t = _simulado % Frase.Sum(f => f.Quadros);
            var (som, dentro) = ("", 0);
            foreach (var (s, n) in Frase)
            {
                (som, dentro) = (s, t);
                if (t < n) break;
                t -= n;
            }
            if (_parada is { } parada) (som, dentro) = (parada == Visema.Fechada ? "" : SomDe(parada), 0);
            var voz = som.Length > 0;
            var volume = voz ? -20f - (som is "m" or "f" or "k" or "s" or "v" ? 8 : 0) : -80f;
            quadros[i] = new Quadro(0, volume, volume + 6, Saturacao.Nenhuma, 0, voz, false, null,
                new Analise(0, 0, voz ? 170 : 0, 0, 0, [], [], 0, 0, 0, 0, Entonacao.Indefinida, voz ? Som.Vozeado : Som.Silencio, 0, !voz && dentro > 20, 0, []), null)
            {
                Palpite = Fonema.Todos.FirstOrDefault(f => voz && f.Simbolo == som), ConfiancaDoPalpite = voz ? 0.9f : 0,
            };
        }
        Modulo.Publicar(new Leitura(quadros, [], []));
    }

    public void Dispose()
    {
        Simular(false);
        _salvador.Dispose();
        lock (_disco) SalvarJa(); // e espera um rascunho que ainda esteja sendo gravado
        // O módulo não pode sumir no meio de uma carga.
        Carregado.Wait(TimeSpan.FromSeconds(30));
        Modulo.Dispose();
    }
}
