using System.Collections.Immutable;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

/// <summary>Confirma onde entra cada arquivo quando o nome deixa dúvida ou se repete.</summary>
internal sealed class DialogoDoLote : Window
{
    private readonly List<(ArquivoDoLote Lido, ComboBox Lugar)> _linhas = [];
    private readonly TextBlock _aviso = Nota("", 14);

    public DialogoDoLote(Window dono, ImmutableArray<ArquivoDoLote> lidos, ImmutableArray<Visema> formas)
    {
        Title = "Onde entra cada imagem?";
        Owner = dono;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        ShowInTaskbar = false;
        (Width, MinWidth, MinHeight) = (560, 420, 300);
        Height = Math.Min(620, SystemParameters.WorkArea.Height - 40);
        (FontFamily, FontSize, Background) = (new("Segoe UI"), 14, (Brush)Recurso("Fundo"));
        Opcao[] lugares = [new(null, "Não usar"), .. formas.Select(v => new Opcao(v.ToString(), MontagemDaBoca.Nome(v)))];
        var lista = new StackPanel();
        // As duvidosas primeiro: são as que a pessoa precisa olhar.
        foreach (var l in lidos.OrderBy(l => l.Certo))
        {
            var escolha = new ComboBox { Width = 150, ItemsSource = lugares, VerticalAlignment = VerticalAlignment.Center };
            var nome = Path.GetFileName(l.Arquivo);
            AutomationProperties.SetName(escolha, $"Lugar de {nome}");
            // Um nome repetido não escolhe sozinho qual dos dois vale.
            var repetido = !l.Certo && lidos.Count(o => o.Lugar == l.Lugar) > 1;
            escolha.SelectedItem = repetido ? lugares[0] : lugares.FirstOrDefault(o => o.Id == l.Lugar?.ToString()) ?? lugares[0];
            escolha.SelectionChanged += (_, _) => _aviso.Text = "";
            _linhas.Add((l, escolha));
            var porque = l.Certo ? "" : l.Lugar is not { } v ? "O nome não diz qual é a boca." : repetido ? $"Há mais de uma imagem para {MontagemDaBoca.Nome(v)}." : $"Parece ser {MontagemDaBoca.Nome(v)}. Confira.";
            var textos = Pilha(new TextBlock { Text = nome, TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis, ToolTip = nome }, Nota(porque, 12));
            (textos.VerticalAlignment, textos.Margin) = (VerticalAlignment.Center, new(10, 0, 10, 0));
            var d = new DockPanel { Margin = new(0, 0, 0, 8) };
            var figura = new Border { Width = 60, Height = 60, CornerRadius = new(8), Background = Miniaturas.Xadrez, Child = new Image { Source = Miniaturas.Ler(l.Arquivo, 96), Margin = new(2) } };
            DockPanel.SetDock(figura, Dock.Left);
            DockPanel.SetDock(escolha, Dock.Right);
            d.Children.Add(figura);
            d.Children.Add(escolha);
            d.Children.Add(textos);
            lista.Children.Add(d);
        }
        _aviso.Foreground = (Brush)Recurso("Vermelho");
        var usar = Botao("Usar assim", Confirmar, true);
        usar.IsDefault = true;
        var cancelar = Botao("Cancelar", () => { });
        cancelar.IsCancel = true;
        var topo = Pilha(Titulo("Onde entra cada imagem?", 22), Nota("Alguns nomes deixam dúvida. Confira o lugar de cada uma antes de continuar.").Com(0, 4, 0, 12));
        var embaixo = Pilha(_aviso.Com(0, 6, 0, 6), Fila(usar, cancelar));
        var tudo = new DockPanel { Margin = new(20) };
        DockPanel.SetDock(topo, Dock.Top);
        DockPanel.SetDock(embaixo, Dock.Bottom);
        tudo.Children.Add(topo);
        tudo.Children.Add(embaixo);
        tudo.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = lista });
        Content = new Border { Background = Background, Child = tudo };
    }

    public List<ArquivoDoLote> Escolhidos { get; private set; } = [];

    private void Confirmar()
    {
        var escolhidos = _linhas.Where(l => l.Lugar.SelectedItem is Opcao { Id: not null }).Select(l => l.Lido with { Lugar = Enum.Parse<Visema>(((Opcao)l.Lugar.SelectedItem).Id!), Certo = true }).ToList();
        if (escolhidos.GroupBy(l => l.Lugar).FirstOrDefault(g => g.Count() > 1) is { } dois)
        {
            _aviso.Text = $"{MontagemDaBoca.Nome(dois.Key!.Value)} está em duas imagens. Deixe só uma.";
            return;
        }
        Escolhidos = escolhidos;
        DialogResult = true;
    }
}
