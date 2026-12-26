using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using VozCore.Nucleo;

namespace VozCore.App.Lila;

/// <summary>Os pedaços que as telas da Lila repetem.</summary>
internal static class Visual
{
    public const string Laranja = "#C54700", Pessego = "#FFD8B8", Creme = "#FFF0DE", Menta = "#D3F7D9", Lilas = "#F0DDFD", Amarelo = "#FFF0C0", Azul = "#D0EFFF", Branco = "#FFFFFF";

    private static readonly Dictionary<string, SolidColorBrush> Tintas = [];

    public static SolidColorBrush Tinta(string cor)
    {
        if (Tintas.TryGetValue(cor, out var b)) return b;
        b = new SolidColorBrush((Color)ColorConverter.ConvertFromString(cor));
        b.Freeze();
        return Tintas[cor] = b;
    }

    public static object Recurso(string nome) => Application.Current.FindResource(nome);

    public static BitmapImage Arte(string nome) => new(new Uri($"pack://application:,,,/Arte/{nome}.png"));

    /// <summary>Um título ou rótulo na letra redonda.</summary>
    public static TextBlock Letra(string texto, double tamanho, string cor = "Texto") => new()
    {
        Text = texto, FontSize = tamanho, FontFamily = (FontFamily)Recurso("Redonda"), FontWeight = FontWeights.Bold, Foreground = (Brush)Recurso(cor), TextWrapping = TextWrapping.Wrap,
    };

    public static TextBlock Titulo(string texto, double tamanho = 28)
    {
        var t = Letra(texto, tamanho);
        AutomationProperties.SetHeadingLevel(t, AutomationHeadingLevel.Level1);
        return t;
    }

    public static TextBlock Nota(string texto, double tamanho = 14) => new() { Text = texto, FontSize = tamanho, Foreground = (Brush)Recurso("TextoFraco"), TextWrapping = TextWrapping.Wrap };

    public static Button Botao(string nome, Action fazer, bool forte = false, string? cor = null)
    {
        var b = new Button { Content = nome, Style = (Style)Recurso(forte ? "BotaoForteDaLila" : "BotaoDaLila") };
        if (cor is not null) b.Background = Tinta(cor);
        AutomationProperties.SetName(b, nome);
        b.Click += (_, _) => fazer();
        return b;
    }

    public static T Com<T>(this T e, double esquerda = 0, double cima = 0, double direita = 0, double baixo = 0) where T : FrameworkElement
    {
        e.Margin = new(esquerda, cima, direita, baixo);
        return e;
    }

    public static Border Quadro(string cor, UIElement conteudo, double borda = 18) => new() { CornerRadius = new(22), Background = Tinta(cor), Padding = new(borda), Child = conteudo };

    public static WrapPanel Fila(params UIElement[] itens)
    {
        var w = new WrapPanel();
        foreach (var i in itens)
        {
            if (i is FrameworkElement { Margin: { Left: 0, Top: 0, Right: 0, Bottom: 0 } } e) e.Margin = new(0, 0, 8, 8);
            w.Children.Add(i);
        }
        return w;
    }

    public static StackPanel Pilha(params UIElement[] itens)
    {
        var p = new StackPanel();
        foreach (var i in itens) p.Children.Add(i);
        return p;
    }

    /// <summary>Muda o nome do botão também para o leitor de tela.</summary>
    public static void Rotular(Button b, string nome)
    {
        if (Equals(b.Content, nome)) return;
        b.Content = nome;
        AutomationProperties.SetName(b, nome);
    }

    /// <summary>Refaz o que há no painel sem o teclado perder o lugar.</summary>
    /// <param name="senao">Nomes que servem se o controle de antes não existe mais.</param>
    public static void Refazer(Panel painel, Action refazer, params string[] senao)
    {
        var nome = painel.IsKeyboardFocusWithin && Keyboard.FocusedElement is DependencyObject antes ? AutomationProperties.GetName(antes) : "";
        refazer();
        if (nome.Length == 0) return;
        painel.Dispatcher.BeginInvoke(System.Windows.Threading.DispatcherPriority.Loaded, () =>
        {
            if (Keyboard.FocusedElement is not (null or Window)) return; // a pessoa já foi para outro lugar
            foreach (var n in senao.Prepend(nome))
                if (Achar(painel, n) is { } e && e.Focus()) return;
        });
    }

    private static UIElement? Achar(DependencyObject de, string nome)
    {
        if (de is UIElement { Focusable: true } e && AutomationProperties.GetName(e) == nome) return e;
        for (var i = 0; i < VisualTreeHelper.GetChildrenCount(de); i++)
            if (Achar(VisualTreeHelper.GetChild(de, i), nome) is { } achado) return achado;
        return null;
    }

    public static void Mostrar(this UIElement e, bool sim) => e.Visibility = sim ? Visibility.Visible : Visibility.Collapsed;
}

/// <summary>Uma tela cheia, sem o menu do lado.</summary>
internal abstract class Pagina : UserControl, ITela
{
    public virtual void Atualizar(Painel painel) { }

    /// <summary>Falso se há algo por salvar e a pessoa escolheu ficar.</summary>
    public virtual bool PodeSair() => true;

    /// <summary>A pessoa foi para outra tela.</summary>
    public virtual void Fechar() { }
}
