using System.ComponentModel;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.Nucleo;

namespace VozCore.App;

/// <summary>Resumo do OBS na tela inicial. O resto fica em Integração OBS.</summary>
public partial class PainelDoObs : UserControl
{
    private readonly Contexto _contexto;
    private readonly Action<string> _abrir;
    private DateTime _ultima;

    public PainelDoObs(Contexto contexto, Action<string> abrir)
    {
        (_contexto, _abrir) = (contexto, abrir);
        InitializeComponent();
        _contexto.ConfiguracaoMudou += Mostrar;
        Mostrar();
    }

    private void Mostrar()
    {
        var o = _contexto.Configuracao.Obs;
        Enviar.IsChecked = o.EnviarDados;
        Atividade.IsChecked = o.Atividade;
        Volume.IsChecked = o.Volume;
        Frequencia.IsChecked = o.Frequencia;
        Entonacao.IsChecked = o.Entonacao;
        Fonemas.IsChecked = o.Fonemas;
        Palavras.IsChecked = o.Palavras;
        Dados.IsEnabled = o.EnviarDados;
    }

    private void AoMudar(object sender, RoutedEventArgs e) => _contexto.MudarObs(_contexto.Configuracao.Obs with
    {
        EnviarDados = Enviar.IsChecked == true, Atividade = Atividade.IsChecked == true, Volume = Volume.IsChecked == true,
        Frequencia = Frequencia.IsChecked == true, Entonacao = Entonacao.IsChecked == true, Fonemas = Fonemas.IsChecked == true,
        Palavras = Palavras.IsChecked == true,
    });

    public void Atualizar(Painel p)
    {
        var o = _contexto.Configuracao.Obs;
        var ativo = p.Preenchidos > 0 && _contexto.Sessao.Ligada;
        var falando = ativo && o.Atividade && p.Ultimo.Voz;
        Circulo.Background = (Brush)FindResource(falando ? "DestaqueCheio" : "Cartao");
        Fala.Text = !o.Atividade ? "" : falando ? "Falando" : "Silêncio";
        Nivel.Mostrar(ativo && o.Volume ? (p.Ultimo.RmsDbfs + 54) / 48 : 0);
        var recente = o.Palavras && p.Palavras.Count > 0 && DateTime.Now - p.Palavras[^1].Hora < TimeSpan.FromSeconds(2);
        Som.Text = recente ? p.Palavras[^1].Texto : ativo && o.Fonemas && p.Ultimo.FonemaAtual is { } f ? $"/{f.Simbolo}/" : "";
        if (DateTime.Now - _ultima < TimeSpan.FromSeconds(0.5)) return;
        _ultima = DateTime.Now;
        Conexao.Text = "Conexão: " + Textos.NoMeio(Textos.ConexaoLocal(_contexto));
        EstadoDosComandos.Text = "Comandos: " + Textos.NoMeio(Textos.Comandos(_contexto.Obs));
        AbrirObs.IsEnabled = ObsInstalado.Achar() is not null;
    }

    private void AoConfigurar(object sender, RoutedEventArgs e) => _abrir("Integração OBS");

    private void AoAbrirObs(object sender, RoutedEventArgs e)
    {
        try
        {
            ObsInstalado.Achar()?.Abrir();
        }
        catch (Win32Exception erro)
        {
            Dialogo.Avisar(Window.GetWindow(this), "Não consegui abrir o OBS", erro.Message);
        }
    }
}
