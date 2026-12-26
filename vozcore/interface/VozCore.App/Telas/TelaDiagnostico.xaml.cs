using System.Runtime.InteropServices;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaDiagnostico : UserControl, ITela
{
    private readonly Contexto _contexto;
    private readonly Medidor _medidor;
    private readonly Dictionary<(string, string), TextBlock> _valores = [];
    private readonly Dictionary<string, StackPanel> _grupos = [];
    private DateTime _ultima;

    public TelaDiagnostico(Contexto contexto, Medidor medidor)
    {
        (_contexto, _medidor) = (contexto, medidor);
        InitializeComponent();
    }

    public void Atualizar(Painel p)
    {
        if (DateTime.Now - _ultima < TimeSpan.FromSeconds(1)) return;
        _ultima = DateTime.Now;
        var (s, c) = (_contexto.Sessao, p.Captura);
        Linha("Captura", "Estado", Textos.Estado(s, c));
        Linha("Captura", "Taxa do microfone", c.TaxaHz > 0 ? $"{c.TaxaHz} Hz, {c.Canais} canal(is)" : "–");
        Linha("Captura", "Tempo analisado", Textos.Tempo(p.Total));
        Linha("Captura", "Reconexões", c.Reconexoes.ToString());
        Linha("Captura", "Último erro do Windows", c.UltimoErro == 0 ? "nenhum" : $"0x{c.UltimoErro:X8}");
        Linha("Perdas", "Interrupções do microfone", c.Descontinuidades.ToString());
        Linha("Perdas", "Descartados por falta de tempo", s.Perdas.ToString());
        Linha("Perdas", "Quadros marcados com falha", p.Descontinuidades.ToString());
        Linha("Tempo de resposta", "Análise do som", p.LatenciaMs is { } l ? $"{l:0.0} ms" : _contexto.Sessao.Ligada ? "sem medida agora" : "só com microfone");
        Linha("Tempo de resposta", "Espera para decidir um fonema", "160 ms");
        Linha("Tempo de resposta", "Espera para confirmar uma palavra", "240 ms");
        Linha("Consumo", "Processador", $"{_medidor.CpuPorCento:0.0}%");
        Linha("Consumo", "Memória", $"{_medidor.MemoriaMb:0} MB");
        Linha("Consumo", "Computador inteiro", $"{_medidor.ComputadorPorCento:0}%");
        Linha("Consumo", "Desenhos da tela", $"{_contexto.Desenhos} por segundo");
        Linha("Consumo", "Modo", $"{(_contexto.Leve ? "leve" : "completo")}{(_contexto.Configuracao.ModoAutomatico ? ", automático" : "")}");
        Linha("OBS", "Programa", ObsInstalado.Achar() is { } obs ? $"versão {obs.Versao.ToString(3)}" : "não encontrado");
        Linha("OBS", "Conexão local", Textos.ConexaoLocal(_contexto));
        Linha("OBS", "Comandos", Textos.Comandos(_contexto.Obs));
        Linha("OBS", "Comandos feitos", _contexto.Obs.AcoesFeitas.ToString());
        // O texto do erro pode ter o nome de uma cena; o relatório não leva nomes.
        Linha("OBS", "Último comando", _contexto.Obs.UltimoErro.Length > 0 ? "recusado" : "sem erro");
        Linha("Consumo", "Quem desenha", RenderOptions.ProcessRenderMode == RenderMode.SoftwareOnly ? "processador" : "placa de vídeo");
        Linha("Programa", "Versão", MotorVocal.Versao);
        Linha("Programa", "Windows", Environment.OSVersion.Version.ToString());
        Linha("Programa", ".NET", RuntimeInformation.FrameworkDescription);
        Linha("Programa", "Núcleos do processador", Environment.ProcessorCount.ToString());
        Linha("Programa", "Memória do computador", $"{GC.GetGCMemoryInfo().TotalAvailableMemoryBytes / 1073741824.0:0.0} GB");
    }

    private void Linha(string grupo, string nome, string valor)
    {
        if (!_valores.TryGetValue((grupo, nome), out var texto))
        {
            if (!_grupos.TryGetValue(grupo, out var painel))
            {
                painel = _grupos[grupo] = new StackPanel { Width = 330 };
                painel.Children.Add(new TextBlock { Text = grupo, Style = (Style)FindResource("TituloDoCartao"), Margin = new(0, 0, 0, 8) });
                Grupos.Children.Add(new Border { Child = painel, Style = (Style)FindResource("Quadro"), Margin = new(0, 0, 12, 12) });
            }
            texto = _valores[(grupo, nome)] = new TextBlock { FontWeight = FontWeights.SemiBold, TextAlignment = TextAlignment.Right, Margin = new(12, 0, 0, 0) };
            DockPanel.SetDock(texto, Dock.Right);
            var linha = new DockPanel { Margin = new(0, 0, 0, 7) };
            linha.Children.Add(texto);
            linha.Children.Add(new TextBlock { Text = nome, Style = (Style)FindResource("Fraco"), VerticalAlignment = VerticalAlignment.Center });
            painel.Children.Add(linha);
        }
        texto.Text = valor;
    }

    private async void AoCopiar(object sender, RoutedEventArgs e)
    {
        var texto = new StringBuilder("Relatório do VozCore\r\n");
        foreach (var ((grupo, nome), valor) in _valores) texto.Append($"{grupo} | {nome}: {valor.Text}\r\n");
        try
        {
            Clipboard.SetText(texto.ToString());
            Copiar.Content = "Copiado";
        }
        catch (COMException)
        {
            Copiar.Content = "A área de transferência está ocupada";
        }
        await Task.Delay(2000);
        Copiar.Content = "Copiar relatório";
    }
}
