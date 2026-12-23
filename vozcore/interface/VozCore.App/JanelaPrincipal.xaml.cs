using System.IO;
using System.Windows;
using System.Windows.Controls;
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
    private DateTime _ultimaPerda;

    public JanelaPrincipal(Contexto contexto)
    {
        _contexto = contexto;
        InitializeComponent();
        Versao.Text = $"versão {MotorVocal.Versao} Beta";
        Tela("Início", "IconeInicio", () => new TelaInicio(_contexto, Abrir));
        Tela("Análise de voz", "IconeAnalise", () => new TelaAnalise());
        Tela("Treinamento", "IconeTreinamento", () => new TelaTreinamento(_contexto, Abrir));
        Tela("Vocabulário", "IconeVocabulario", () => new TelaVocabulario(_contexto, Abrir));
        Tela("Perfis", "IconePerfis", () => new TelaPerfis(_contexto));
        Tela("Integração OBS", "IconeObs", () => new TelaObs(_contexto));
        Tela("Configurações", "IconeConfiguracoes", () => new TelaConfiguracoes(_contexto));
        Tela("Diagnóstico", "IconeDiagnostico", () => new TelaDiagnostico(_contexto, _medidor));
        Tela("Sobre", "IconeSobre", () => new TelaSobre());

        _tela = new DispatcherTimer(DispatcherPriority.Render);
        _tela.Tick += (_, _) => Desenhar();
        _segundo = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
        _segundo.Tick += (_, _) => MedirConsumo();
        AjustarRitmo();
        _contexto.ConfiguracaoMudou += AjustarRitmo;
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
        Desenhar();
    }

    private void Tela(string nome, string icone, Func<UserControl> criar)
    {
        var botao = new RadioButton { Content = nome, Tag = FindResource(icone), Style = (Style)FindResource("ItemDoMenu") };
        botao.Checked += (_, _) => Abrir(nome);
        Menu.Children.Add(botao);
        _telas.Add(nome, (botao, criar));
    }

    private void AjustarRitmo() => _tela.Interval = TimeSpan.FromSeconds(1.0 / _contexto.Configuracao.AtualizacoesPorSegundo);

    private void Desenhar()
    {
        _contexto.Sessao.Copiar(_painel);
        (Conteudo.Content as ITela)?.Atualizar(_painel);
    }

    private void MedirConsumo()
    {
        _medidor.Medir();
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

    public void SalvarImagem(string arquivo)
    {
        var imagem = new RenderTargetBitmap((int)(Raiz.ActualWidth * 1.5), (int)(Raiz.ActualHeight * 1.5), 144, 144, PixelFormats.Pbgra32);
        imagem.Render(Raiz);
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
