using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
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
        };
        _contexto.PerfilMudou += AvisarDoPerfil;
        ContentRendered += (_, _) =>
        {
            if (_contexto.AvisoInicial.Length > 0) Dialogo.Avisar(this, "Abri sem o seu perfil", _contexto.AvisoInicial);
            AvisarDoPerfil();
        };
        Abrir("Início");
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
            return;
        }
        if (_telas.Remove(Nome, out var tela)) Menu.Children.Remove(tela.Botao);
        if (_abertas.Remove(Nome, out var aberta) && ReferenceEquals(Conteudo.Content, aberta)) Abrir("Início");
    }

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
        var (botao, criar) = _telas[nome];
        botao.IsChecked = true;
        if (!_abertas.TryGetValue(nome, out var tela)) _abertas[nome] = tela = criar();
        Conteudo.Content = tela;
        AjustarAltura();
        Rolagem.ScrollToTop();
        Desenhar();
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
        var inicio = (TelaInicio)_abertas["Início"];
        if (e.Key == Key.F5) inicio.LigarOuEncerrar();
        else if (e.Key == Key.F6) inicio.PausarOuContinuar();
        else if (e.Key == Key.F1) Abrir("Sobre");
        else if (Keyboard.Modifiers == ModifierKeys.Control && Numero(e.Key) is { } n && n <= _telas.Count) Abrir(_telas.Keys.ElementAt(n - 1));
        else return;
        e.Handled = true;
    }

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
