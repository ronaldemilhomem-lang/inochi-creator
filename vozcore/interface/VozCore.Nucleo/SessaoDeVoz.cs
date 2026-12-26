using System.Diagnostics;

namespace VozCore.Nucleo;

/// <summary>O que saiu do motor em uma leitura, na ordem em que aconteceu.</summary>
public sealed record Leitura(
    IReadOnlyList<Quadro> Quadros, IReadOnlyList<FonemaOuvido> Fonemas, IReadOnlyList<(PalavraOuvida Palavra, Item Item)> Palavras)
{
    /// <summary>
    /// Com certeza abaixo da mínima das Configurações, mas acima de <see cref="SessaoDeVoz.MinimaPossivel"/>.
    /// Não valem para o histórico nem para o OBS; o personagem aceita as que cada comando pedir.
    /// </summary>
    public IReadOnlyList<(PalavraOuvida Palavra, Item Item)> Quase { get; init; } = [];
}

/// <summary>
/// Cuida do motor do começo ao fim: liga o microfone, lê os resultados em uma thread
/// própria e os guarda no <see cref="Painel"/>. Pode ser usada de qualquer thread.
/// </summary>
public sealed class SessaoDeVoz : IDisposable
{
    /// <summary>A certeza que basta, no padrão, para uma palavra dita sozinha.</summary>
    public const float MinimaSozinha = 0.5f;
    /// <summary>A menor certeza que a pessoa pode escolher. Abaixo dela é quase tudo engano.</summary>
    public const float MinimaPossivel = 0.1f;
    private const int EsperaMs = 15;
    private const int EsperaSemSomS = 4;

    private readonly MotorVocal _motor = new();
    private readonly Treinamento _treinamento;
    private readonly BancoDeVoz _banco;
    private readonly Lock _trava = new(); // painel, itens e gravação
    private readonly Lock _controle = new(); // iniciar, encerrar e trocar de perfil
    private readonly Painel _painel = new();
    private Dictionary<uint, Item> _itens = [];
    private Gravacao? _gravacao;
    private Thread? _thread;
    private volatile bool _rodando, _pausada;
    private volatile float _minima = 0.7f;

    public SessaoDeVoz(BancoDeVoz banco, string arquivoDoModelo)
    {
        _banco = banco;
        try
        {
            _motor.CarregarModelo(arquivoDoModelo);
            _treinamento = new Treinamento(_motor, banco, arquivoDoModelo);
        }
        catch
        {
            _motor.Dispose();
            throw;
        }
    }

    /// <summary>Chamado na thread de leitura. Quem escuta não pode demorar.</summary>
    public event Action<Leitura>? Leu;
    /// <summary>A leitura parou por um erro inesperado.</summary>
    public event Action<Exception>? Falhou;

    public bool Ligada => _rodando;
    /// <summary>A pessoa pediu uma pausa. O motor leva um instante para obedecer, então não serve perguntar a ele.</summary>
    public bool Pausada => _rodando && _pausada;
    /// <summary>Amostras e quadros que se perderam por falta de tempo, desde o começo.</summary>
    public ulong Perdas => _motor.AmostrasDescartadas + _motor.QuadrosDescartados;
    public Perfil? Perfil => _treinamento.Atual;
    /// <summary>O que não pôde ser usado do perfil atual; vazio se está tudo bem.</summary>
    public string Aviso => _treinamento.Aviso;

    public void Dispose()
    {
        Encerrar();
        _treinamento.Dispose();
        _motor.Dispose();
    }

    public void Aplicar(Configuracao c)
    {
        _motor.DefinirSensibilidade(c.SensibilidadeDb);
        _motor.DefinirFiltro(c.Filtro);
        _motor.DefinirRigorDaVoz(c.RigorDaVoz);
        _motor.DefinirConfiancaMinima(c.ConfiancaDosFonemas);
        // As que ficam abaixo da mínima só servem para dizer à pessoa o que faltou.
        _minima = c.ConfiancaDasPalavras;
        _motor.DefinirConfiancaDasPalavras(Math.Min(_minima, MinimaPossivel));
    }

    public void Iniciar(string? microfone)
    {
        lock (_controle)
        {
            if (_rodando) return;
            _thread?.Join();
            _motor.IniciarCaptura(microfone);
            Comecar(null);
        }
    }

    /// <summary>
    /// Passa uma gravação de 16 kHz pelo mesmo caminho do microfone, no ritmo real.
    /// Serve para conferir o programa em um computador sem microfone.
    /// </summary>
    public void Reproduzir(float[] audio)
    {
        lock (_controle)
        {
            if (_rodando) return;
            _thread?.Join();
            Comecar(audio);
        }
    }

    private void Comecar(float[]? audio)
    {
        lock (_trava) _painel.Limpar();
        _pausada = false;
        _rodando = true;
        _thread = new Thread(() => Rodar(audio)) { IsBackground = true, Name = "Leitura do motor" };
        _thread.Start();
    }

    public void Pausar(bool pausar)
    {
        lock (_controle)
        {
            if (!_rodando) return;
            _motor.PausarCaptura(pausar);
            _pausada = pausar;
        }
    }

    public void Encerrar()
    {
        lock (_controle)
        {
            _rodando = false;
            _thread?.Join();
            _thread = null;
            _motor.PararCaptura();
            lock (_trava) _painel.Captura = default;
        }
    }

    /// <summary>Atualiza a cópia que pertence a quem chamou.</summary>
    public void Copiar(Painel destino)
    {
        lock (_trava) _painel.CopiarPara(destino);
    }

    // --- Perfis e treinamento ---

    public void UsarPerfil(Perfil? perfil)
    {
        lock (_controle)
        {
            _treinamento.Usar(perfil);
            AtualizarItens();
        }
    }

    /// <summary>Depois de criar, editar, excluir ou mudar as amostras de um item. Pode levar alguns décimos de segundo.</summary>
    public void Atualizar(Item item)
    {
        lock (_controle)
        {
            _treinamento.Atualizar(item);
            AtualizarItens();
        }
    }

    public Avaliacao Adicionar(Item item, ReadOnlySpan<float> audio)
    {
        lock (_controle) return _treinamento.Adicionar(item, audio);
    }

    /// <summary>Usa uma amostra que estava separada, ou o contrário. Depois use <see cref="Atualizar"/>.</summary>
    public void Separar(Item item, long amostra, bool separar) => _treinamento.Separar(item, amostra, separar);

    public IReadOnlyList<VersaoDoTreino> Versoes()
    {
        lock (_controle) return _treinamento.Versoes();
    }

    public IReadOnlyList<ComparacaoDoItem> Comparar(VersaoDoTreino versao)
    {
        lock (_controle) return _treinamento.Comparar(versao);
    }

    public void Restaurar(VersaoDoTreino versao)
    {
        lock (_controle)
        {
            _treinamento.Restaurar(versao);
            AtualizarItens();
        }
    }

    private void AtualizarItens()
    {
        var itens = Perfil is { } p ? _banco.Itens(p.Id).ToDictionary(i => (uint)i.Id) : [];
        lock (_trava) _itens = itens;
    }

    /// <summary>
    /// Grava até a pessoa falar e se calar por 0,6 s, ou até passar de 6 s. O áudio fica
    /// só na memória. Precisa da captura ligada.
    /// </summary>
    public Task<float[]> Gravar(CancellationToken cancelar)
    {
        lock (_trava)
        {
            if (!_rodando) throw new InvalidOperationException("Ligue o microfone antes de gravar.");
            if (Pausada) throw new InvalidOperationException("O microfone está pausado. Continue a captura para gravar.");
            if (_gravacao is not null) throw new InvalidOperationException("Já há uma gravação em andamento.");
            _motor.Gravar(true);
            _gravacao = new Gravacao(cancelar);
            return _gravacao.Fim.Task;
        }
    }

    private sealed class Gravacao(CancellationToken cancelar)
    {
        public readonly TaskCompletionSource<float[]> Fim = new(TaskCreationOptions.RunContinuationsAsynchronously);
        private readonly List<float> _audio = [];
        private readonly Stopwatch _espera = Stopwatch.StartNew(); // desde o último som recebido
        private int _comVoz, _calado;

        /// <returns>Verdadeiro quando terminou.</returns>
        public bool Receber(float[] audio, List<Quadro> quadros)
        {
            _audio.AddRange(audio);
            if (audio.Length > 0) _espera.Restart();
            foreach (var q in quadros)
            {
                _comVoz += q.Voz ? 1 : 0;
                _calado = q.Voz ? 0 : _calado + 1;
            }
            if (cancelar.IsCancellationRequested) return Fim.TrySetCanceled(cancelar) || true;
            if (_espera.Elapsed.TotalSeconds > EsperaSemSomS)
                return Fim.TrySetException(new InvalidOperationException("O microfone não está mandando som. Veja se ele está ligado e se o VozCore não está pausado.")) || true;
            if ((_comVoz < 5 || _calado < 60) && _audio.Count < 6 * 16000) return false;
            Fim.TrySetResult([.. _audio]);
            return true;
        }
    }

    // --- Leitura ---

    private void Rodar(float[]? audio)
    {
        Exception? erro = null;
        try
        {
            var quadros = new List<Quadro>();
            var relogio = Stopwatch.StartNew();
            var enviados = 0;
            while (_rodando)
            {
                Thread.Sleep(EsperaMs);
                if (audio is not null)
                {
                    var ate = (int)Math.Min(audio.Length, relogio.ElapsedMilliseconds * 16);
                    while (enviados < ate)
                    {
                        var n = Math.Min(ate - enviados, 16000);
                        _motor.Alimentar(audio.AsSpan(enviados, n));
                        _motor.Processar();
                        enviados += n;
                    }
                }
                Ler(quadros);
                if (audio is not null && enviados == audio.Length) break;
            }
        }
        catch (Exception e)
        {
            erro = e;
        }
        _rodando = false;
        Gravacao? aberta;
        lock (_trava) (aberta, _gravacao) = (_gravacao, null);
        aberta?.Fim.TrySetCanceled();
        if (erro is null) return;
        try
        {
            _motor.PararCaptura(); // solta o microfone, para dar para ligar de novo
        }
        catch (ErroDoMotorException)
        {
            // O erro que importa é o primeiro.
        }
        Falhou?.Invoke(erro);
    }

    private void Ler(List<Quadro> quadros)
    {
        quadros.Clear();
        _motor.LerQuadros(quadros);
        var fonemas = _motor.LerFonemas();
        var ouvidas = _motor.LerPalavras();
        var captura = _motor.EstadoDaCaptura();
        List<(PalavraOuvida, Item)> palavras = [], quase = [];
        lock (_trava)
        {
            _painel.Captura = captura;
            foreach (var q in quadros) _painel.Acrescentar(q);
            foreach (var f in fonemas) _painel.Acrescentar(f);
            foreach (var p in ouvidas)
            {
                if (!_itens.TryGetValue(p.Id, out var item)) continue; // acabou de ser excluída
                var aceita = p.Confianca >= _minima;
                if (aceita) palavras.Add((p, item));
                else if (p.Confianca >= MinimaPossivel) quase.Add((p, item));
                _painel.Acrescentar(new PalavraNoHistorico(DateTime.Now, item.Texto, item.Tipo, p.Confianca, p.DuracaoMs,
                    p.Segunda is { } s && _itens.TryGetValue(s, out var outra) ? outra.Texto : null), aceita, p.Isolada);
            }
            if (_gravacao is not null && _gravacao.Receber(_motor.LerGravacao(), quadros))
            {
                _motor.Gravar(false);
                _gravacao = null;
            }
        }
        if (quadros.Count + fonemas.Count + palavras.Count + quase.Count > 0) Leu?.Invoke(new Leitura(quadros, fonemas, palavras) { Quase = quase });
    }
}
