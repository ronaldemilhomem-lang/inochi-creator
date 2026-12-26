using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaConfiguracoes : UserControl, ITela
{
    private readonly Contexto _contexto;
    private readonly DispatcherTimer _espera;
    private bool _pronta;

    public TelaConfiguracoes(Contexto contexto)
    {
        _contexto = contexto;
        // Arrastar um controle muda o valor dezenas de vezes; só o último vai para o disco.
        _espera = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(250) };
        _espera.Tick += (_, _) => Guardar();
        InitializeComponent();
        var c = contexto.Configuracao;
        Sensibilidade.Value = c.SensibilidadeDb;
        Limpeza.SelectedIndex = (int)c.Filtro;
        Rigor.Value = c.RigorDaVoz;
        Fonemas.Value = c.ConfiancaDosFonemas;
        Palavras.Value = c.ConfiancaDasPalavras;
        Ritmo.SelectedIndex = c.ModoAutomatico ? 0 : c.ModoLeve ? 1 : c.AtualizacoesPorSegundo < 45 ? 2 : 3;
        MostrarPngTube();
        Listar();
        _pronta = true;
        Legendar();
        Unloaded += (_, _) => { if (_espera.IsEnabled) Guardar(); };
    }

    public void Atualizar(Painel p)
    {
        if (p.Preenchidos > 0) Nivel.Mostrar(1 + p.Ultimo.RmsDbfs / 60, p.Ultimo.Saturacao != Saturacao.Nenhuma);
    }

    private void Listar()
    {
        var pronta = _pronta;
        _pronta = false;
        Microfones.Items.Clear();
        Microfones.Items.Add(new ComboBoxItem { Content = "O microfone padrão do Windows" });
        try
        {
            foreach (var m in MotorVocal.ListarMicrofones())
                Microfones.Items.Add(new ComboBoxItem { Content = m.Padrao ? m.Nome + " (padrão agora)" : m.Nome, Tag = m.Id });
        }
        catch (ErroDoMotorException)
        {
            Microfones.Items.Add(new ComboBoxItem { Content = "O Windows não informou os microfones", IsEnabled = false });
        }
        var escolhido = _contexto.Configuracao.Microfone;
        var item = Microfones.Items.Cast<ComboBoxItem>().FirstOrDefault(i => Equals(i.Tag, escolhido));
        if (item is null) Microfones.Items.Add(item = new ComboBoxItem { Content = "O microfone escolhido está desconectado", Tag = escolhido });
        Microfones.SelectedItem = item;
        _pronta = pronta;
    }

    private void AoListar(object sender, RoutedEventArgs e) => Listar();

    private void AoEscolherMicrofone(object sender, SelectionChangedEventArgs e)
    {
        if (!_pronta || Microfones.SelectedItem is not ComboBoxItem item) return;
        _contexto.Mudar(_contexto.Configuracao with { Microfone = (string?)item.Tag });
        if (!_contexto.Sessao.Ligada) return;
        _contexto.Sessao.Encerrar();
        try
        {
            _contexto.Iniciar();
        }
        catch (ErroDoMotorException erro)
        {
            Dialogo.Avisar(Window.GetWindow(this), "Não consegui trocar o microfone", erro.Message);
        }
    }

    private void AoLigarPngTube(object sender, RoutedEventArgs e)
    {
        _contexto.Mudar(_contexto.Configuracao with { PngTube = PngTube.IsChecked == true });
        MostrarPngTube();
    }

    private void MostrarPngTube()
    {
        PngTube.IsChecked = _contexto.Configuracao.PngTube;
        TextoDoPngTube.Text = _contexto.PngTube.Falha
            ?? "Um personagem com as suas imagens, que se mexe com a sua voz. Desligado, não gasta nada.";
    }

    private void AoMudar(object sender, RoutedEventArgs e)
    {
        if (!_pronta) return;
        Legendar();
        _espera.Stop();
        _espera.Start();
    }

    private void Legendar()
    {
        TextoDaSensibilidade.Text = $"Sensibilidade: {Sensibilidade.Value:+0;-0;0} dB";
        TextoDoRigor.Text = $"Rigor para considerar voz: {Rigor.Value:0} de 3";
        TextoDosFonemas.Text = $"Confiança mínima dos fonemas: {Fonemas.Value:P0}";
        TextoDasPalavras.Text = $"Confiança mínima das palavras: {Palavras.Value:P0}";
    }

    private void Guardar()
    {
        _espera.Stop();
        _contexto.Mudar(_contexto.Configuracao with
        {
            SensibilidadeDb = (float)Math.Round(Sensibilidade.Value),
            Filtro = (Filtro)Limpeza.SelectedIndex,
            RigorDaVoz = (int)Math.Round(Rigor.Value),
            ConfiancaDosFonemas = (float)Math.Round(Fonemas.Value, 2),
            ConfiancaDasPalavras = (float)Math.Round(Palavras.Value, 2),
            ModoAutomatico = Ritmo.SelectedIndex == 0,
            ModoLeve = Ritmo.SelectedIndex == 1,
            AtualizacoesPorSegundo = int.Parse((string)((ComboBoxItem)Ritmo.SelectedItem).Tag),
        });
    }
}
