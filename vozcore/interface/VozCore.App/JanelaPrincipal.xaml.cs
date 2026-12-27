using System.IO;
using System.Runtime.CompilerServices;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using VozCore.App.Lila;
using VozCore.App.Telas;
using VozCore.Nucleo;

namespace VozCore.App;

public partial class JanelaPrincipal : Window
{
    private readonly Contexto _contexto;
    private readonly Painel _painel = new();
    private readonly Medidor _medidor = new();
    private readonly DispatcherTimer _tela, _segundo;
    private readonly Dictionary<string, (RadioButton Botao, Func<UserControl> Criar)> _telas = [];
    private readonly Dictionary<string, UserControl> _abertas = [];
    private ulong _perdidas;
    private int _desenhados;
    private DateTime _ultimaPerda;

    public JanelaPrincipal(Contexto contexto)
    {
        _contexto = contexto;
        InitializeComponent();
        // Em um notebook com a escala do Windows em 150%, a tela inteira tem só 910 por 512.
        var area = SystemParameters.WorkArea;
        (Width, Height) = (Math.Min(Width, area.Width), Math.Min(Height, area.Height));
        SizeChanged += (_, e) => Ajustar(e.NewSize.Width);
        Rolagem.SizeChanged += (_, _) => AjustarAltura();
        PreviewKeyDown += AoTeclar;
        Versao.Text = $"versão {MotorVocal.Versao}{(MotorVocal.Versao.StartsWith("0.", StringComparison.Ordinal) ? " Beta" : "")}";
        Tela("Início", "IconeInicio", () => new TelaInicio(_contexto, Abrir));
        Tela("Análise de voz", "IconeAnalise", () => new TelaAnalise());
        Tela("Treinamento", "IconeTreinamento", () => new TelaTreinamento(_contexto, Abrir));
        Tela("Vocabulário", "IconeVocabulario", () => new TelaVocabulario(_contexto, Abrir));
        Tela("Perfis", "IconePerfis", () => new TelaPerfis(_contexto));
        Tela("Integração OBS", "IconeObs", () => new TelaObs(_contexto));
        Tela("Configurações", "IconeConfiguracoes", () => new TelaConfiguracoes(_contexto));
        Tela("Diagnóstico", "IconeDiagnostico", () => new TelaDiagnostico(_contexto, _medidor));
        Tela("Sobre", "IconeSobre", () => new TelaSobre());

        MostrarPngTube();
        _contexto.ConfiguracaoMudou += MostrarPngTube;
        Closed += (_, _) => _cuidado?.Dispose();

        _tela = new DispatcherTimer(DispatcherPriority.Render);
        _tela.Tick += (_, _) => Desenhar();
        _segundo = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
        _segundo.Tick += (_, _) => MedirConsumo();
        AjustarRitmo();
        _contexto.RitmoMudou += AjustarRitmo;
        _contexto.Sessao.Falhou += erro => Dispatcher.BeginInvoke(() =>
            Dialogo.Avisar(this, "A análise parou", erro.Message + " Ligue o microfone de novo para continuar."));
        // Minimizada, a janela não gasta nada; a análise e o OBS continuam.
        StateChanged += (_, _) =>
        {
            // Sem a borda do Windows, a janela maximizada passaria das beiradas do monitor.
            Raiz.Margin = WindowState == WindowState.Maximized ? new Thickness(7) : default;
            _tela.IsEnabled = _segundo.IsEnabled = WindowState != WindowState.Minimized;
        };
        Closed += (_, _) =>
        {
            _tela.Stop();
            _segundo.Stop();
            (Conteudo.Content as Pagina)?.Fechar();
        };
        _contexto.PerfilMudou += AvisarDoPerfil;
        ContentRendered += (_, _) =>
        {
            if (_contexto.AvisoInicial.Length > 0) Dialogo.Avisar(this, "Abri sem o seu perfil", _contexto.AvisoInicial);
            AvisarDoPerfil();
        };
        Closing += (_, e) => e.Cancel = Conteudo.Content is Pagina p && !p.PodeSair();
        _ir = new Caminhos(MostrarMenu, () => ComPersonagem(MostrarEstudio), () => ComPersonagem(() => MostrarEdicao(false)), MostrarMicrofone, () => ComPersonagem(MostrarPalavras), MostrarObs, Abrir,
            aba => ComPersonagem(() => MostrarEditor(aba)));
        MostrarMenu();
        MedirConsumo();
        _segundo.Start();
        _tela.Start();
    }

    /// <summary>O editor de personagens só aparece, e só é carregado, com a expansão ligada.</summary>
    private void MostrarPngTube()
    {
        const string Nome = "PNGTube";
        if (_contexto.PngTube.Ligada == _telas.ContainsKey(Nome)) return;
        if (_contexto.PngTube.Ligada)
        {
            Tela(Nome, "IconePngTube", () => new PngTube.TelaPngTube(_contexto, Abrir));
            CuidarDoPersonagem();
            return;
        }
        _cuidado?.Dispose();
        _cuidado = null;
        if (_telas.Remove(Nome, out var tela)) Menu.Children.Remove(tela.Botao);
        if (_abertas.Remove(Nome, out var aberta) && ReferenceEquals(Conteudo.Content, aberta)) Abrir("Início");
    }

    private IDisposable? _cuidado;

    [MethodImpl(MethodImplOptions.NoInlining)]
    private void CuidarDoPersonagem()
    {
        _cuidado?.Dispose();
        _cuidado = new PngTube.CuidadoDoPersonagem(_contexto, _contexto.PngTube.Oficina!, Editando);
    }

    /// <summary>Trocar o personagem agora atrapalharia uma edição ou uma janela aberta por cima.</summary>
    [MethodImpl(MethodImplOptions.NoInlining)]
    private bool Editando() => Conteudo.Content is EditorDaLila || (IsActive && Conteudo.Content is PngTube.TelaPngTube) || System.Windows.Interop.ComponentDispatcher.IsThreadModal;

    /// <summary>Como se a tecla tivesse sido apertada, para a conferência das telas.</summary>
    [MethodImpl(MethodImplOptions.NoInlining)]
    internal void Apertar(int tecla) => ((PngTube.CuidadoDoPersonagem)_cuidado!).Apertar(tecla);

    private string _avisado = "";

    private void AvisarDoPerfil()
    {
        var aviso = _contexto.Sessao.Aviso;
        if (aviso.Length > 0 && aviso != _avisado) Dialogo.Avisar(this, "Parte do perfil não pôde ser usada", aviso);
        _avisado = aviso;
    }

    public IEnumerable<string> Telas => _telas.Keys;

    public void Abrir(string nome)
    {
        var tela = Criada(nome);
        if (ReferenceEquals(Conteudo.Content, tela)) return;
        if (!Trocar(tela)) return;
        _telas[nome].Botao.IsChecked = true;
    }

    private UserControl Criada(string nome) => _abertas.TryGetValue(nome, out var tela) ? tela : _abertas[nome] = _telas[nome].Criar();

    /// <summary>Falso se a tela de agora tem algo por salvar e a pessoa escolheu ficar.</summary>
    private bool Trocar(UserControl nova)
    {
        var antiga = Conteudo.Content as Pagina;
        if (antiga?.PodeSair() == false) return false;
        Conteudo.Content = nova;
        antiga?.Fechar();
        // As telas da Lila usam a janela inteira; as completas têm o menu do lado.
        var lila = nova is Pagina;
        Lateral.Visibility = Rodape.Visibility = lila ? Visibility.Collapsed : Visibility.Visible;
        VoltarAoMenu.Visibility = nova is MenuInicial ? Visibility.Collapsed : Visibility.Visible;
        if (lila) foreach (var (botao, _) in _telas.Values) botao.IsChecked = false;
        AjustarAltura();
        Rolagem.ScrollToTop();
        Desenhar();
        return true;
    }

    // --- As telas da Lila ---

    private readonly Caminhos _ir;

    public void MostrarMenu() => Trocar(new MenuInicial(_contexto, _ir, _contexto.PngTube.Ligada ? NomeDoPersonagem() : null));
    private void MostrarMicrofone() => Trocar(new PaginaDoMicrofone(_contexto, _ir, () => Inicio.LigarOuEncerrar()));
    private void MostrarAjuda() => Trocar(new PaginaDeAjuda(_ir));
    private void MostrarObs() => Trocar(new PaginaDoObs(_contexto, _ir));

    private TelaInicio Inicio => (TelaInicio)Criada("Início");

    /// <summary>Estas telas precisam da expansão; quem toca nelas quer usá-la, então ela é ligada.</summary>
    private void ComPersonagem(Action mostrar)
    {
        try
        {
            if (!_contexto.PngTube.Ligada) _contexto.Mudar(_contexto.Configuracao with { PngTube = true });
            if (_contexto.PngTube.Ligada) mostrar();
            else Dialogo.Avisar(this, "O personagem não abriu", _contexto.PngTube.Falha ?? "Desligue e ligue a expansão nas Configurações.");
        }
        catch (Exception erro) when (erro is ErroDoBancoException or IOException or UnauthorizedAccessException)
        {
            Dialogo.Avisar(this, "Não deu certo", erro.Message);
        }
    }

    // Separados para que a biblioteca do PNGTube só seja procurada com a expansão ligada.
    [MethodImpl(MethodImplOptions.NoInlining)]
    private string? NomeDoPersonagem() => _contexto.PngTube.Oficina!.Atual?.Nome;

    [MethodImpl(MethodImplOptions.NoInlining)]
    private void MostrarEstudio()
    {
        GarantirPersonagem();
        Trocar(new Estudio(_contexto, _ir, () => MostrarEdicao(true)));
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private void MostrarEdicao(bool editar)
    {
        var atual = editar ? _contexto.PngTube.Oficina!.Atual : null;
        // A tela antiga sai antes, para o personagem em uso não mudar por baixo da edição.
        if (!Sair()) return;
        var recuperado = Recuperar(atual);
        Trocar(new EditorDaLila(_contexto, atual, recuperado, MostrarEstudio, aba =>
        {
            if (Conteudo.Content is Pagina p && !p.PodeSair()) return;
            Sair(true);
            MostrarEditor(aba);
        }));
    }

    /// <summary>O programa pode ter fechado no meio de uma edição. Só pergunta se ainda há o que recuperar.</summary>
    [MethodImpl(MethodImplOptions.NoInlining)]
    private VozCore.PngTube.Rascunho? Recuperar(VozCore.PngTube.Personagem? atual)
    {
        var estante = _contexto.PngTube.Oficina!.Estante;
        foreach (var r in estante.Rascunhos().Where(r => atual is null ? r.Novo : r.Personagem.Id == atual.Id))
        {
            if (Dialogo.Confirmar(this, "Continuar de onde parou?", $"Encontrei mudanças em “{r.Personagem.Nome}” que não foram salvas, de {r.Quando:dd/MM} às {r.Quando:HH:mm}.", "Continuar", "Descartar")) return r;
            estante.EsquecerRascunho(r.Personagem.Id);
        }
        return null;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private void MostrarPalavras()
    {
        GarantirPersonagem();
        Trocar(new PaginaDasPalavras(_contexto, _ir));
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private void MostrarEditor(string aba)
    {
        Abrir("PNGTube");
        if (Conteudo.Content is PngTube.TelaPngTube tela) tela.Abrir(aba);
    }

    private bool Sair(bool jaPerguntei = false)
    {
        if (Conteudo.Content is not Pagina p) return true;
        if (!jaPerguntei && !p.PodeSair()) return false;
        p.Fechar();
        return true;
    }

    /// <summary>Quem ainda não tem personagem começa com a Lila.</summary>
    [MethodImpl(MethodImplOptions.NoInlining)]
    private void GarantirPersonagem()
    {
        var oficina = _contexto.PngTube.Oficina!;
        if (oficina.Atual is not null) return;
        try
        {
            if (oficina.Estante.Listar() is [var primeiro, ..]) oficina.Abrir(primeiro.Id);
            else oficina.Criar(PersonagemLila.Criar(oficina, "Lila"));
            PngTube.PersonagemEmUso.Lembrar(_contexto, oficina);
        }
        catch (VozCore.PngTube.ErroDoPngTubeException erro)
        {
            Dialogo.Avisar(this, "O personagem não abriu", erro.Message);
        }
    }

    private void AoMenu(object sender, RoutedEventArgs e) => MostrarMenu();
    private void AoAjuda(object sender, RoutedEventArgs e) => MostrarAjuda();
    private void AoAjustes(object sender, RoutedEventArgs e) => Abrir("Configurações");

    /// <summary>As telas da Lila, para a conferência automática.</summary>
    internal IEnumerable<(string Nome, Action Mostrar)> Simples
    {
        get
        {
            yield return ("Menu inicial", MostrarMenu);
            yield return ("Testar microfone", MostrarMicrofone);
            yield return ("Ajuda", MostrarAjuda);
            yield return ("Configurar OBS", MostrarObs);
            if (!_contexto.PngTube.Ligada) yield break;
            yield return ("Criar personagem", _ir.Criar);
            yield return ("Estúdio", _ir.Estudio);
            yield return ("Palavras e voz", _ir.Palavras);
            yield return ("Editar personagem", () => MostrarEdicao(true));
        }
    }

    /// <summary>Em uma janela estreita, o menu fica só com os ícones.</summary>
    private void Ajustar(double largura)
    {
        var estreito = largura < 1000;
        Lateral.Width = estreito ? 66 : 196;
        Menu.Tag = estreito ? "Estreito" : null;
        Menu.Margin = estreito ? new(8, 6, 8, 6) : new(10, 14, 10, 14);
    }

    /// <summary>A tela ocupa a janela toda; se não couber na altura mínima dela, rola.</summary>
    private void AjustarAltura() => Conteudo.Height = Math.Max((Conteudo.Content as FrameworkElement)?.MinHeight ?? 0,
        Math.Max(0, Rolagem.ActualHeight - Conteudo.Margin.Top - Conteudo.Margin.Bottom));

    private void AoTeclar(object sender, KeyEventArgs e)
    {
        if (_contexto.PngTube.Ligada && (EscolhendoTecla() || DoPersonagem(e))) return;
        var inicio = Inicio;
        if (e.Key == Key.F5) inicio.LigarOuEncerrar();
        else if (e.Key == Key.F6) inicio.PausarOuContinuar();
        else if (e.Key == Key.F1) Abrir("Sobre");
        else if (Keyboard.Modifiers == ModifierKeys.Control && Numero(e.Key) is { } n && n <= _telas.Count) Abrir(_telas.Keys.ElementAt(n - 1));
        else return;
        e.Handled = true;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static bool EscolhendoTecla() => PngTube.EscolhaDeTecla.Escolhendo;

    // F5 trocando a reação não pode também desligar o microfone.
    [MethodImpl(MethodImplOptions.NoInlining)]
    private bool DoPersonagem(KeyEventArgs e) => VozCore.PngTube.Oficina.Teclas(_contexto.PngTube.Oficina?.Atual).Concat(_contexto.Configuracao.Personagem.TeclasDeTroca).Contains(PngTube.EscolhaDeTecla.Numero(e));

    private static int? Numero(Key k) => k switch
    {
        Key.D0 or Key.NumPad0 => 10,
        >= Key.D1 and <= Key.D9 => k - Key.D0,
        >= Key.NumPad1 and <= Key.NumPad9 => k - Key.NumPad0,
        _ => null,
    };

    private void Tela(string nome, string icone, Func<UserControl> criar)
    {
        var botao = new RadioButton { Content = nome, Tag = FindResource(icone), Style = (Style)FindResource("ItemDoMenu") };
        botao.Checked += (_, _) => Abrir(nome);
        botao.ToolTip = $"{nome} (Ctrl+{(_telas.Count + 1) % 10})";
        AutomationProperties.SetName(botao, nome);
        AutomationProperties.SetAcceleratorKey(botao, $"Ctrl+{(_telas.Count + 1) % 10}");
        Menu.Children.Add(botao);
        _telas.Add(nome, (botao, criar));
    }

    private void AjustarRitmo() => _tela.Interval = TimeSpan.FromSeconds(1.0 / _contexto.Desenhos);

    private void Desenhar()
    {
        _desenhados++;
        _contexto.Sessao.Copiar(_painel);
        (Conteudo.Content as ITela)?.Atualizar(_painel);
    }

    private void MedirConsumo()
    {
        _medidor.Medir();
        if (_segundo.IsEnabled) _contexto.MedirFolga(_medidor, _desenhados);
        _desenhados = 0;
        Cpu.Text = $"{_medidor.CpuPorCento:0.0}%";
        BarraDaCpu.Mostrar(_medidor.CpuPorCento / 100);
        Ram.Text = $"{_medidor.MemoriaMb:0} MB";
        BarraDaRam.Mostrar(_medidor.MemoriaMb / 1024);
        var perdidas = _contexto.Sessao.Perdas;
        if (perdidas != _perdidas) (_perdidas, _ultimaPerda) = (perdidas, DateTime.Now);
        var (texto, cor) = (DateTime.Now - _ultimaPerda).TotalSeconds < 10 ? ("Parte do som foi perdida", "Amarelo")
            : _contexto.Sessao.Ligada && _painel.Captura.Estado == EstadoDaCaptura.Reconectando ? ("Microfone não encontrado", "Amarelo")
            : ("Sistema estável", "Verde");
        Saude.Text = texto;
        IconeDaSaude.Traco = (Brush)FindResource(cor);
        IconeDaSaude.Desenho = FindResource(cor == "Verde" ? "IconeCerto" : "IconeAlerta");
    }

    public void SalvarImagem(string arquivo) => SalvarImagem(Raiz, arquivo);

    public static void SalvarImagem(FrameworkElement alvo, string arquivo)
    {
        var imagem = new RenderTargetBitmap((int)(alvo.ActualWidth * 1.5), (int)(alvo.ActualHeight * 1.5), 144, 144, PixelFormats.Pbgra32);
        imagem.Render(alvo);
        var png = new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(imagem));
        using var saida = File.Create(arquivo);
        png.Save(saida);
    }

    private void AoMinimizar(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;
    private void AoMaximizar(object sender, RoutedEventArgs e) =>
        WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
    private void AoFechar(object sender, RoutedEventArgs e) => Close();
}
