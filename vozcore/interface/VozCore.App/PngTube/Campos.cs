using System.Collections.Immutable;
using System.Globalization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>Uma escolha em uma lista; o Id nulo é "nenhuma".</summary>
internal sealed record Opcao(string? Id, string Nome)
{
    public override string ToString() => Nome;
}

/// <summary>
/// Um formulário sobre algo somente leitura. Cada campo lê do que está valendo e, ao mudar,
/// pede uma nova versão, então desfazer e salvar funcionam sem que o campo saiba deles.
/// </summary>
internal class Campos<T>(Func<T?> atual, Action<Func<T, T>, string?> mudar) : StackPanel where T : class
{
    private readonly List<Action> _ler = [];
    private bool _lendo;

    /// <summary>Mostra de novo o que está valendo.</summary>
    public void Atualizar()
    {
        if (atual() is null) return;
        _lendo = true;
        foreach (var ler in _ler) ler();
        _lendo = false;
    }

    private void Mudar(string nome, Func<T, T> novo)
    {
        if (!_lendo) mudar(novo, nome);
    }

    /// <summary>Confere um valor digitado, que pode passar do que o controle mostra.</summary>
    protected virtual T Conferir(T novo) => novo;

    public Campos<T> Titulo(string texto)
    {
        Children.Add(new TextBlock { Text = texto, Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, Children.Count == 0 ? 0 : 16, 0, 6) });
        return this;
    }

    public Campos<T> Nota(string texto)
    {
        Children.Add(new TextBlock { Text = texto, Style = Campos.Estilo("Fraco"), Margin = new(0, 0, 0, 6) });
        return this;
    }

    /// <summary>Uma explicação curta, logo abaixo do último campo. O leitor de tela a lê junto dele.</summary>
    public Campos<T> Dica(string texto)
    {
        var chave = Children[^1] is CheckBox;
        var campo = Children[^1] is Grid { Children: [_, var c, ..] } ? c is DockPanel { Children: [_, _, var controle] } ? controle : c : Children[^1];
        AutomationProperties.SetHelpText(campo, texto);
        Children.Add(new TextBlock { Text = texto, Style = Campos.Estilo("Fraco"), FontSize = 12, Margin = new(chave ? 0 : 118, 0, 0, 6) });
        return this;
    }

    /// <summary>Uma nota que muda com o personagem; vazia, some.</summary>
    public Campos<T> Aviso(Func<T, string> ler)
    {
        var t = new TextBlock { Style = Campos.Estilo("Fraco"), Foreground = (Brush)Application.Current.FindResource("Amarelo"), Margin = new(0, 0, 0, 6) };
        _ler.Add(() =>
        {
            t.Text = ler(atual()!);
            t.Visibility = t.Text.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        });
        return Por(t);
    }

    public Campos<T> Por(UIElement e)
    {
        Children.Add(e);
        return this;
    }

    private void Linha(string nome, FrameworkElement campo)
    {
        var g = new Grid { Margin = new(0, 3, 0, 3) };
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new(118) });
        g.ColumnDefinitions.Add(new ColumnDefinition());
        g.Children.Add(new TextBlock { Text = nome, VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 0, 8, 0), FontSize = 13 });
        Grid.SetColumn(campo, 1);
        g.Children.Add(campo);
        if (campo is not Panel) AutomationProperties.SetName(campo, nome);
        Children.Add(g);
    }

    public Campos<T> Texto(string nome, Func<T, string> ler, Func<T, string, T> mudar)
    {
        var t = new TextBox { MaxLength = 100 };
        t.TextChanged += (_, _) => Mudar(nome, p => mudar(p, t.Text));
        _ler.Add(() =>
        {
            var v = ler(atual()!);
            if (t.Text != v) t.Text = v;
        });
        Linha(nome, t);
        return this;
    }

    /// <param name="fator">Quanto vale na tela cada unidade guardada, como 100 para mostrar por cento.</param>
    public Campos<T> Numero(string nome, double de, double ate, string unidade, Func<T, double> ler, Func<T, float, T> mudar, double fator = 1, double passo = 1, string? dica = null)
    {
        var controle = new Slider { Minimum = de, Maximum = ate, SmallChange = passo, LargeChange = passo * 10, VerticalAlignment = VerticalAlignment.Center };
        AutomationProperties.SetName(controle, nome);
        var digitado = new TextBox { Width = 66, Padding = new(4, 4, 4, 4), TextAlignment = TextAlignment.Right, MaxLength = 9, Margin = new(8, 0, 0, 0) };
        AutomationProperties.SetName(digitado, nome + ", valor");
        var medida = new TextBlock { Text = unidade, Style = Campos.Estilo("Fraco"), Width = 26, Margin = new(5, 0, 0, 0), VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.NoWrap };
        var formato = passo < 1 ? "0.0#" : "0";
        controle.ValueChanged += (_, e) =>
        {
            var v = Math.Round(e.NewValue / passo) * passo;
            Mudar(nome, p => mudar(p, (float)(v / fator)));
        };
        // O valor digitado pode passar do que o controle mostra; o personagem tem os próprios limites.
        // Só passar pelo campo não muda nada: o que está escrito pode ser um arredondamento.
        var escrito = "";
        void Digitar()
        {
            if (_lendo || digitado.Text == escrito || !Edicao.LerNumero(digitado.Text, CultureInfo.CurrentCulture, out var v)) return;
            escrito = digitado.Text;
            Mudar(nome, p => Conferir(mudar(p, (float)(v / fator))));
        }
        digitado.LostKeyboardFocus += (_, _) => { Digitar(); Atualizar(); };
        digitado.KeyDown += (_, e) => { if (e.Key == Key.Enter) { Digitar(); Atualizar(); e.Handled = true; } };
        _ler.Add(() =>
        {
            var v = ler(atual()!) * fator;
            controle.Value = v;
            if (!digitado.IsKeyboardFocused) digitado.Text = escrito = v.ToString(formato, CultureInfo.CurrentCulture);
        });
        var d = new DockPanel();
        DockPanel.SetDock(medida, Dock.Right);
        DockPanel.SetDock(digitado, Dock.Right);
        d.Children.Add(medida);
        d.Children.Add(digitado);
        d.Children.Add(controle);
        Linha(nome, d);
        return dica is null ? this : Dica(dica);
    }

    public Campos<T> Chave(string nome, Func<T, bool> ler, Func<T, bool, T> mudar)
    {
        var c = new CheckBox { Content = new TextBlock { Text = nome, FontSize = 13 }, Margin = new(0, 2, 0, 2) };
        AutomationProperties.SetName(c, nome);
        c.Click += (_, _) => Mudar(nome, p => mudar(p, c.IsChecked == true));
        _ler.Add(() => c.IsChecked = ler(atual()!));
        return Por(c);
    }

    /// <summary>Uma escolha entre nomes fixos, na ordem dos valores.</summary>
    public Campos<T> Escolha<V>(string nome, Func<T, V> ler, Func<T, V, T> mudar, params string[] nomes) where V : struct, Enum
    {
        var valores = Enum.GetValues<V>();
        return Escolha(nome, _ => nomes.Select((n, i) => new Opcao(i.ToString(CultureInfo.InvariantCulture), n)),
            p => Array.IndexOf(valores, ler(p)).ToString(CultureInfo.InvariantCulture), (p, id) => mudar(p, valores[int.Parse(id!, CultureInfo.InvariantCulture)]));
    }

    public Campos<T> Escolha(string nome, Func<T, IEnumerable<Opcao>> opcoes, Func<T, string?> ler, Func<T, string?, T> mudar)
    {
        var c = new ComboBox();
        c.SelectionChanged += (_, _) => { if (c.SelectedItem is Opcao o) Mudar(nome, p => mudar(p, o.Id)); };
        _ler.Add(() =>
        {
            var lista = opcoes(atual()!).ToList();
            if (!lista.SequenceEqual(c.Items.Cast<Opcao>())) c.ItemsSource = lista;
            var id = ler(atual()!);
            c.SelectedItem = lista.Find(o => o.Id == id);
        });
        Linha(nome, c);
        return this;
    }

    public Campos<T> Botoes(params (string Nome, Action Fazer)[] botoes)
    {
        var w = new WrapPanel { Margin = new(0, 6, 0, 0) };
        foreach (var (nome, fazer) in botoes)
        {
            var b = new Button { Content = nome, Margin = new(0, 0, 6, 6) };
            b.Click += (_, _) => fazer();
            w.Children.Add(b);
        }
        return Por(w);
    }

    /// <summary>Outro formulário ou controle que também precisa ser avisado.</summary>
    public Campos<T> Junto(UIElement e, Action atualizar)
    {
        _ler.Add(atualizar);
        return Por(e);
    }
}

/// <summary>Um formulário sobre o personagem aberto.</summary>
internal sealed class Campos(Oficina oficina) : Campos<Personagem>(() => oficina.Atual, oficina.Mudar)
{
    protected override Personagem Conferir(Personagem novo) => novo.Corrigido();

    public static T Com<T>(T e, Thickness margem) where T : FrameworkElement
    {
        e.Margin = margem;
        return e;
    }

    /// <summary>Usa o número que ainda está sendo digitado, para salvar pelo teclado não o deixar para trás.</summary>
    public static void AcabarDeDigitar()
    {
        if (Keyboard.FocusedElement is not TextBox t) return;
        Keyboard.ClearFocus();
        t.Focus();
    }

    public static Style Estilo(string nome) => (Style)Application.Current.FindResource(nome);
}

/// <summary>Nomes na tela.</summary>
internal static class Nomes
{
    public static readonly string[] Curvas = ["Constante", "Suave", "Acelera", "Desacelera", "Elástica", "Quica"];
    public static readonly string[] Repeticoes = ["Repete sempre", "Uma vez e para", "Vai e volta", "Sorteia"];
    public static readonly string[] Gestos = ["Respirar", "Balançar", "Flutuar", "Pular", "Tremer", "Impacto", "Crescer com o volume"];
    public static readonly string[] Quando = ["Sempre", "Falando", "Calado", "Ao começar a falar"];
    public static readonly string[] Efeitos = ["Trocar na hora", "Dissolver", "Crescer", "Deslizar", "Pular"];
    public static readonly string[] Gatilhos = ["Palavra ou frase", "Volume da voz", "Tom da voz", "Entonação"];
    public static readonly string[] Acoes = ["Ligar a expressão", "Ligar ou desligar", "Desligar a expressão", "Piscar os olhos"];
    public static readonly string[] Suavizacoes = ["Dissolver", "Trocar na hora", "Quadros da própria sequência", "Outras animações"];
    public static readonly string[] SeJa = ["Contar o tempo de novo", "Não fazer nada", "Começar do primeiro quadro", "Esperar na fila"];
    public static readonly string[] Camadas = ["Personagem inteiro", "Grupo", "Corpo", "Cabeça", "Cabelo", "Olhos", "Sobrancelhas", "Boca", "Braços", "Roupas", "Acessórios", "Efeitos"];

    /// <summary>O nome de cada forma da boca e os sons que ela mostra.</summary>
    public static readonly (string Nome, string Sons)[] Bocas =
    [
        ("Fechada", "silêncio"), ("A", "pato"), ("E", "pé, você"), ("I", "vida, pai"), ("O", "avó, avô"), ("U", "uva, pau"), ("Nasal", "mãe, som, vento"),
        ("Lábios juntos", "p, b, m"), ("Dente no lábio", "f, v"), ("Língua nos dentes", "t, d, n, l, s"), ("Bico", "ch, j, nh, lh"), ("Fundo da boca", "c, g, rr"), ("Aberta comum", "em dúvida"),
    ];

    public static string Unidade(Gesto g) => g switch
    {
        Gesto.Respiracao or Gesto.Impacto or Gesto.Volume => "%",
        Gesto.Balanco => "°",
        _ => "px",
    };

    public static IEnumerable<Opcao> Lista<T>(ImmutableArray<T> itens, Func<T, string> nome, string? nenhuma) where T : IComId =>
        (nenhuma is null ? Enumerable.Empty<Opcao>() : [new Opcao(null, nenhuma)]).Concat(itens.Select(i => new Opcao(i.Id, nome(i))));
}
