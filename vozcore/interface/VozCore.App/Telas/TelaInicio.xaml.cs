using System.Diagnostics;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaInicio : UserControl, ITela
{
    private readonly Contexto _contexto;
    private readonly Action<string> _abrir;
    private readonly PainelDoObs _obs;
    private long _palavrasMostradas = -1;
    private long _ultimosTextos;
    private bool _pausado;

    public TelaInicio(Contexto contexto, Action<string> abrir)
    {
        (_contexto, _abrir) = (contexto, abrir);
        InitializeComponent();
        LugarDoObs.Content = _obs = new PainelDoObs(contexto, abrir);
        // Em uma janela estreita, o OBS fica só na tela dele.
        SizeChanged += (_, e) => LugarDoObs.Visibility = e.NewSize.Width >= 1000 ? Visibility.Visible : Visibility.Collapsed;
        _contexto.RitmoMudou += AjustarModo;
        AjustarModo();
        _contexto.PerfilMudou += () => _palavrasMostradas = -1;
    }

    private void AjustarModo()
    {
        var leve = _contexto.Leve;
        Espectros.Visibility = leve ? Visibility.Collapsed : Visibility.Visible;
        AvisoDoModoLeve.Visibility = leve ? Visibility.Visible : Visibility.Collapsed;
    }

    public void Atualizar(Painel p)
    {
        Onda.Mostrar(p);
        LinhaDoTom.Mostrar(p);
        if (!_contexto.Leve)
        {
            Espectrograma.Mostrar(p);
            Espectro.Mostrar(p);
        }
        // Ninguém lê um número que muda 30 vezes por segundo, e cada troca de texto refaz a tela.
        if (_ultimosTextos != 0 && Stopwatch.GetElapsedTime(_ultimosTextos).TotalMilliseconds < 95) return;
        _ultimosTextos = Stopwatch.GetTimestamp();
        var ligada = _contexto.Sessao.Ligada;
        var estado = p.Captura.Estado;
        _pausado = ligada && estado == EstadoDaCaptura.Pausada;
        Estado.Text = Textos.Estado(_contexto.Sessao, p.Captura);
        Luz.Fill = (Brush)FindResource(!ligada ? "TextoFraco" : estado is EstadoDaCaptura.Ativa or EstadoDaCaptura.Parada ? "Verde" : "Amarelo");
        // Silêncio digital: nem o chiado da sala chega. Com fala normal nunca acontece.
        if (!ligada || p.Preenchidos == 0 || p.Ultimo.RmsDbfs > -95) _ultimoSom = Stopwatch.GetTimestamp();
        var ajuda = Textos.Ajuda(_contexto.Sessao, p.Captura, Stopwatch.GetElapsedTime(_ultimoSom).TotalSeconds > 5);
        Convite.Text = ajuda.Length > 0 ? ajuda : ligada || p.Preenchidos > 0 ? "" : "Clique no microfone para começar, ou aperte F5.";
        FundoDoConvite.Visibility = Convite.Text.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        Tempo.Text = Textos.Tempo(p.Total);
        Pausar.IsEnabled = ligada && estado != EstadoDaCaptura.Parada;
        Parar.IsEnabled = ligada;
        Rotular(Pausar, _pausado ? "Continuar (F6)" : "Pausar (F6)");
        IconeDePausa.Desenho = FindResource(_pausado ? "IconeTocar" : "IconePausar");
        Rotular(Ligar, ligada ? "Encerrar a captura (F5)" : "Ligar o microfone (F5)");
        if (p.Preenchidos == 0) MostrarVazio();
        else MostrarMedidas(p, ligada);
        MostrarPalavras(p);
        if (LugarDoObs.IsVisible) _obs.Atualizar(p);
    }

    internal bool MostraOObs => LugarDoObs.IsVisible;

    private void MostrarVazio()
    {
        foreach (var t in new[] { Volume, Tom, Entonacao, Timbre, Atividade, FonemaAtual, Confianca, Latencia }) t.Text = "–";
        foreach (var t in new[] { DetalheDaEntonacao, DetalheDoTimbre, DetalheDaAtividade, DetalheDaLatencia, Sequencia }) t.Text = "";
        BarraDeVolume.Mostrar(0);
        BarraDaConfianca.Mostrar(0);
    }

    private void MostrarMedidas(Painel p, bool ligada)
    {
        var u = p.Ultimo;
        var a = u.Analise;
        // Média de 100 ms: um número que muda a cada 10 ms não dá para ler.
        var (nivel, n) = (0f, Math.Min(10, p.Preenchidos));
        for (var i = 0; i < n; i++) nivel += p.RmsDbfs[p.Posicao(i)] / n;
        Volume.Text = $"{nivel:0.0} dBFS";
        BarraDeVolume.Mostrar(1 + nivel / 60, u.Saturacao != Saturacao.Nenhuma);
        Tom.Text = a.F0Hz > 0 ? $"{a.F0Hz:0} Hz" : "–";
        Entonacao.Text = a.Entonacao switch
        {
            Nucleo.Entonacao.Subindo => "Subindo",
            Nucleo.Entonacao.Descendo => "Descendo",
            Nucleo.Entonacao.Estavel => "Estável",
            _ => "–",
        };
        DetalheDaEntonacao.Text = a.Entonacao == Nucleo.Entonacao.Indefinida ? "" : $"{a.InclinacaoStS:+0.0;-0.0} semitons/s";
        // Limites: 10% e 90% das 35 pessoas do corpus LapsBM, na média de cada uma.
        Timbre.Text = p.CentroideDaVoz switch { 0 => "–", < 390 => "Voz escura", < 520 => "Voz média", _ => "Voz brilhante" };
        DetalheDoTimbre.Text = p.CentroideDaVoz == 0 ? "" : $"centro em {p.CentroideDaVoz:0} Hz";
        Atividade.Text = u.Voz ? "Falando" : "Silêncio";
        Atividade.Foreground = (Brush)FindResource(u.Voz ? "Verde" : "Texto");
        DetalheDaAtividade.Text = a.EmPausa ? "em pausa" : a.UltimaPausaMs > 0 ? $"última pausa: {a.UltimaPausaMs / 1000.0:0.0} s" : "";
        FonemaAtual.Text = ligada && u.FonemaAtual is { } f ? $"/{f.Simbolo}/" : "–";
        Sequencia.Text = string.Join("  ", p.Fonemas.TakeLast(Math.Clamp((int)(((FrameworkElement)Sequencia.Parent).ActualWidth / 28), 2, 8)).Select(x => x.Fonema.Simbolo));
        var ultimo = p.Fonemas.Count > 0 ? p.Fonemas[^1].Confianca : 0;
        Confianca.Text = p.Fonemas.Count > 0 ? $"{ultimo:P0}" : "–";
        BarraDaConfianca.Mostrar(ultimo);
        Latencia.Text = p.LatenciaMs is { } l && ligada ? $"{l + 160:0} ms" : "–";
        DetalheDaLatencia.Text = p.LatenciaMs is { } m && ligada ? $"motor: {m:0} ms" : ligada ? "medindo" : "só com microfone";
    }

    private long _ultimoSom = Stopwatch.GetTimestamp();

    private void MostrarPalavras(Painel p)
    {
        if (AbaFonemas.IsChecked == true || _palavrasMostradas == p.TotalDePalavras) return;
        _palavrasMostradas = p.TotalDePalavras;
        var historico = AbaHistorico.IsChecked == true;
        var tipo = AbaSilabas.IsChecked == true ? TipoDeItem.Silaba : TipoDeItem.Palavra;
        var lista = p.Palavras.Where(x => historico || x.Tipo == tipo).TakeLast(historico ? 200 : 12).Reverse()
            .Select(x => historico ? $"{x.Hora:HH:mm:ss}  {x.Texto}  {x.Confianca:P0}" : $"{x.Texto}  {x.Confianca:P0}").ToList();
        Palavras.ItemsSource = lista;
        SemPalavras.Text = lista.Count > 0 ? "" : _contexto.Sessao.Perfil is null
            ? "Crie um perfil em Perfis e cadastre o que você quer reconhecer em Vocabulário."
            : "Nada reconhecido ainda. Só aparece aqui o que está no seu vocabulário.";
    }

    private void AoTrocarAba(object sender, RoutedEventArgs e)
    {
        if (PainelDasPalavras is null) return; // ainda montando a tela
        _palavrasMostradas = -1;
        var fonemas = AbaFonemas.IsChecked == true;
        PainelDosFonemas.Visibility = fonemas ? Visibility.Visible : Visibility.Collapsed;
        PainelDasPalavras.Visibility = fonemas ? Visibility.Collapsed : Visibility.Visible;
    }

    private static void Rotular(Button b, string texto)
    {
        if (Equals(b.ToolTip, texto)) return;
        b.ToolTip = texto;
        AutomationProperties.SetName(b, texto);
    }

    private void AoLigar(object sender, RoutedEventArgs e) => LigarOuEncerrar();

    public void LigarOuEncerrar()
    {
        if (_contexto.Sessao.Ligada)
        {
            _contexto.Parar();
            return;
        }
        try
        {
            _contexto.Iniciar();
        }
        catch (ErroDoMotorException erro)
        {
            Dialogo.Avisar(Window.GetWindow(this), "Não consegui ligar o microfone", erro.Message);
        }
    }

    private void AoPausar(object sender, RoutedEventArgs e) => PausarOuContinuar();

    public void PausarOuContinuar()
    {
        if (_contexto.Sessao.Ligada) _contexto.Sessao.Pausar(!_pausado);
    }

    private void AoParar(object sender, RoutedEventArgs e) => _contexto.Parar();
    private void AoAjustar(object sender, RoutedEventArgs e) => _abrir("Configurações");
}
