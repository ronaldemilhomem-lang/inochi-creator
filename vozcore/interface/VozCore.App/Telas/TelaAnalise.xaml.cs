using System.Windows;
using System.Windows.Controls;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaAnalise : UserControl, ITela
{
    private readonly Dictionary<string, TextBlock> _valores = [];
    private int _vez;

    public TelaAnalise() => InitializeComponent();

    public void Atualizar(Painel p)
    {
        Volume.Mostrar(p);
        Tom.Mostrar(p);
        Espectrograma.Mostrar(p);
        // Os números mudam no máximo seis vezes por segundo, para dar tempo de ler.
        if (_vez++ % 5 != 0) return;
        var a = p.Preenchidos > 0 ? p.Ultimo.Analise : null;
        var voz = a?.Som == Som.Vozeado;
        Medida("Som", a?.Som switch { Som.Vozeado => "Vozeado", Som.NaoVozeado => "Sem vibração", Som.Silencio => "Silêncio", _ => null });
        Medida("Duração do som", a is null ? null : $"{a.DuracaoMs} ms");
        Medida("Volume (RMS)", a is null ? null : $"{p.Ultimo.RmsDbfs:0.0} dBFS");
        Medida("Pico", a is null ? null : $"{p.Ultimo.PicoDbfs:0.0} dBFS");
        Medida("Frequência fundamental", a?.F0Hz > 0 ? $"{a.F0Hz:0.0} Hz" : null);
        Medida("Harmônicos sobre ruído", voz ? $"{a!.HnrDb:0.0} dB" : null);
        for (var i = 0; i < 3; i++) Medida($"Formante F{i + 1}", voz && a!.Formantes[i] > 0 ? $"{a.Formantes[i]:0} Hz" : null);
        Medida("Centro do espectro", a?.CentroideHz > 0 ? $"{a.CentroideHz:0} Hz" : null);
        Medida("85% da energia até", a?.Corte85Hz > 0 ? $"{a.Corte85Hz:0} Hz" : null);
        Medida("Planura do espectro", a is null ? null : $"{a.Planura:0.00}");
        Medida("Inclinação do tom", a is null || a.Entonacao == Entonacao.Indefinida ? null : $"{a.InclinacaoStS:+0.0;-0.0} st/s");
        Medida("Última pausa", a?.UltimaPausaMs > 0 ? $"{a.UltimaPausaMs} ms" : null);
    }

    private void Medida(string nome, string? valor)
    {
        if (!_valores.TryGetValue(nome, out var texto))
        {
            var linha = new DockPanel { Margin = new Thickness(0, 0, 0, 9) };
            texto = _valores[nome] = new TextBlock { FontWeight = FontWeights.SemiBold, HorizontalAlignment = HorizontalAlignment.Right };
            DockPanel.SetDock(texto, Dock.Right);
            linha.Children.Add(texto);
            linha.Children.Add(new TextBlock { Text = nome, Style = (Style)FindResource("Fraco"), VerticalAlignment = VerticalAlignment.Center });
            Medidas.Children.Add(linha);
        }
        texto.Text = valor ?? "–";
    }
}
