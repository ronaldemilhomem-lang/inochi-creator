using System.Collections.Immutable;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using Microsoft.Win32;
using VozCore.Nucleo;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>O que todas as abas do editor usam.</summary>
internal sealed class Bancada(Contexto contexto, Oficina oficina, FrameworkElement tela)
{
    public Contexto Contexto { get; } = contexto;
    public Oficina Oficina { get; } = oficina;
    /// <summary>A última cópia do que o motor ouviu.</summary>
    public Painel? Painel { get; set; }
    public Miniaturas Miniaturas { get; } = new(oficina);
    /// <summary>As imagens novas entram no tamanho e no lugar das que o personagem já tem.</summary>
    public bool Encaixar { get; init; }
    private int _importando;
    private bool _fechada;
    private Action? _depois;

    /// <summary>A tela saiu. O que ainda está sendo copiado não entra mais, e <paramref name="depois"/> espera por isso.</summary>
    public void Fechar(Action depois)
    {
        _fechada = true;
        if (_importando == 0) depois();
        else _depois = depois;
    }

    public Window Janela => Window.GetWindow(tela)!;

    /// <summary>Mostra em uma janela o que não deu certo.</summary>
    public void Tentar(Action fazer)
    {
        try
        {
            fazer();
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException or ErroDoBancoException)
        {
            Dialogo.Avisar(Janela, "Não deu certo", erro.Message);
        }
    }

    public static object Recurso(string nome) => Application.Current.FindResource(nome);

    public static string[]? EscolherImagens(bool varias = true)
    {
        var d = new OpenFileDialog { Title = varias ? "Escolher imagens" : "Escolher uma imagem", Filter = "Imagens PNG|*.png", Multiselect = varias, CheckFileExists = true };
        return d.ShowDialog() == true ? d.FileNames : null;
    }

    /// <summary>Confere e copia as imagens em outra thread, põe no personagem e explica o que não entrou.</summary>
    public async Task<ImmutableArray<ImagemPng>> Importar(IEnumerable<string> arquivos, Func<Personagem, ImmutableArray<ImagemPng>, Personagem>? usar = null)
    {
        if (Oficina.Atual is not { } p) return [];
        var lista = arquivos.ToList();
        Mouse.OverrideCursor = Cursors.AppStarting;
        _importando++;
        (ImmutableArray<ImagemPng> Novas, IReadOnlyList<Recusada> Recusadas) r;
        try
        {
            r = await Task.Run(() => Oficina.Estante.Importar(p.Id, lista));
        }
        finally
        {
            Mouse.OverrideCursor = null;
            if (--_importando == 0) _depois?.Invoke();
        }
        if (_fechada) return [];
        // Enquanto isso a pessoa pode ter aberto outro personagem.
        if (Oficina.Atual?.Id != p.Id) return [];
        if (r.Novas.Length > 0)
            Oficina.Mudar(q =>
            {
                if (Encaixar) q = q.Encaixar(r.Novas, out r.Novas);
                return usar is null ? q with { Imagens = q.Imagens.AddRange(r.Novas) } : usar(q, r.Novas);
            });
        if (r.Recusadas.Count > 0)
        {
            var linhas = r.Recusadas.Take(8).Select(x => $"{x.Arquivo}: {x.Motivo}").ToList();
            if (r.Recusadas.Count > linhas.Count) linhas.Add($"E mais {r.Recusadas.Count - linhas.Count}.");
            Dialogo.Avisar(Janela, r.Recusadas.Count == 1 ? "Uma imagem não entrou" : $"{r.Recusadas.Count} imagens não entraram", string.Join("\n", linhas));
        }
        return r.Novas;
    }

    /// <summary>Importa e já monta a animação: uma imagem fica parada, várias viram sequência.</summary>
    public Task ImportarAnimacao(string nome, IEnumerable<string> arquivos, Func<Personagem, string, Personagem> usar) => Importar(arquivos.Order(OrdemDosArquivos.Unica), (p, novas) =>
    {
        var a = new Animacao { Id = Personagem.NovoId(), Nome = NomeLivre(nome, p.Animacoes.Select(x => x.Nome)), Imagens = [.. novas.Select(i => i.Id)] };
        return usar(p with { Imagens = p.Imagens.AddRange(novas), Animacoes = p.Animacoes.Add(a) }, a.Id);
    });

    public static string NomeLivre(string nome, IEnumerable<string> usados)
    {
        var u = usados.ToHashSet(StringComparer.CurrentCultureIgnoreCase);
        if (!u.Contains(nome)) return nome;
        var n = 2;
        while (u.Contains($"{nome} {n}")) n++;
        return $"{nome} {n}";
    }

    /// <summary>Deixa um controle receber arquivos arrastados do Windows.</summary>
    public static void ReceberArquivos(UIElement e, Action<string[]> usar)
    {
        e.AllowDrop = true;
        static bool Serve(DragEventArgs a) => a.Data.GetDataPresent(DataFormats.FileDrop);
        e.DragOver += (_, a) =>
        {
            if (!Serve(a)) return;
            a.Effects = DragDropEffects.Copy;
            a.Handled = true;
        };
        e.Drop += (_, a) =>
        {
            if (!Serve(a) || a.Data.GetData(DataFormats.FileDrop) is not string[] { Length: > 0 } arquivos) return;
            a.Handled = true;
            usar(arquivos);
        };
    }

    public static Button BotaoDeIcone(string icone, string nome, Action fazer)
    {
        var b = new Button { Style = Campos.Estilo("BotaoDeIcone"), ToolTip = nome, Margin = new(0, 0, 6, 0), Content = new Icone { Width = 16, Height = 16, Desenho = Recurso(icone) } };
        AutomationProperties.SetName(b, nome);
        b.Click += (_, _) => fazer();
        return b;
    }
}

/// <summary>
/// Um lugar do personagem que recebe imagens: mostra a que está nele, aceita arquivos
/// arrastados e, com um clique, abre a lista do que já foi importado.
/// </summary>
internal sealed class Espaco : Button
{
    private readonly Bancada _b;
    private readonly string _nome;
    private readonly Func<Personagem, string?> _ler;
    private readonly Func<Personagem, string?, Personagem> _mudar;
    private readonly Image _imagem = new() { Stretch = Stretch.Uniform, Margin = new(3) };
    private readonly Icone _mais = new() { Width = 18, Height = 18, Desenho = Bancada.Recurso("IconeMais") };
    private readonly TextBlock _detalhe = new() { Style = Campos.Estilo("Fraco"), FontSize = 11, TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis };

    public Espaco(Bancada b, string nome, string explicacao, Func<Personagem, string?> ler, Func<Personagem, string?, Personagem> mudar, double lado = 72)
    {
        (_b, _nome, _ler, _mudar) = (b, nome, ler, mudar);
        Style = Campos.Estilo("BotaoComum"); // o estilo dos botões não vale para as classes derivadas
        Padding = new(6);
        Margin = new(0, 0, 8, 8);
        Width = lado + 50;
        HorizontalContentAlignment = HorizontalAlignment.Stretch;
        VerticalContentAlignment = VerticalAlignment.Top;
        BorderBrush = (Brush)Bancada.Recurso("Borda");
        var quadro = new Border { Height = lado, Background = Miniaturas.Xadrez, CornerRadius = new(4), Child = new Grid { Children = { _mais, _imagem } } };
        Content = new StackPanel
        {
            Children =
            {
                quadro,
                new TextBlock { Text = nome, FontSize = 13, Margin = new(0, 4, 0, 0), TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis },
                _detalhe,
            },
        };
        AutomationProperties.SetName(this, nome);
        ToolTip = explicacao;
        Bancada.ReceberArquivos(this, arquivos => _ = _b.ImportarAnimacao(_nome, arquivos, (p, id) => _mudar(p, id)));
        Click += (_, _) => Escolher();
        Atualizar();
    }

    public void Atualizar()
    {
        var p = _b.Oficina.Atual;
        var id = p is null ? null : _ler(p);
        var a = p?.Animacoes.Achar(id);
        _imagem.Source = _b.Miniaturas.DaAnimacao(id);
        _mais.Visibility = a is null ? Visibility.Visible : Visibility.Collapsed;
        _detalhe.Text = a is null ? "vazio" : a.Imagens.Length > 1 ? $"{a.Imagens.Length} imagens" : a.Nome;
        AutomationProperties.SetHelpText(this, _detalhe.Text);
    }

    private void Escolher()
    {
        if (_b.Oficina.Atual is not { } p) return;
        if (p.Imagens.IsEmpty)
        {
            if (Bancada.EscolherImagens() is { } novos) _ = _b.ImportarAnimacao(_nome, novos, (q, id) => _mudar(q, id));
            return;
        }
        var escolha = new Escolha(_b, _nome, _ler(p) is not null);
        if (escolha.ShowDialog() != true) return;
        if (escolha.Arquivos is { } arquivos) _ = _b.ImportarAnimacao(_nome, arquivos, (q, id) => _mudar(q, id));
        else if (escolha.Animacao is { } animacao) _b.Oficina.Mudar(q => _mudar(q, animacao));
        else if (escolha.Imagem is { } imagem) _b.Oficina.Mudar(q => _mudar(ComAnimacaoDe(q, imagem, out var id), id));
        else _b.Oficina.Mudar(q => _mudar(q, null));
    }

    /// <summary>A animação parada desta imagem; cria se ainda não há.</summary>
    public static Personagem ComAnimacaoDe(Personagem p, string imagem, out string id)
    {
        if (p.Animacoes.FirstOrDefault(a => a.Imagens.Length == 1 && a.Imagens[0] == imagem) is { } pronta)
        {
            id = pronta.Id;
            return p;
        }
        var nova = new Animacao { Id = Personagem.NovoId(), Nome = Bancada.NomeLivre(p.Imagens.Achar(imagem)!.Nome, p.Animacoes.Select(a => a.Nome)), Imagens = [imagem] };
        id = nova.Id;
        return p with { Animacoes = p.Animacoes.Add(nova) };
    }

    /// <summary>A lista do que já existe, com as imagens à vista.</summary>
    private sealed class Escolha : Window
    {
        public string? Animacao { get; private set; }
        public string? Imagem { get; private set; }
        public string[]? Arquivos { get; private set; }

        public Escolha(Bancada b, string nome, bool cheio)
        {
            var p = b.Oficina.Atual!;
            Title = nome;
            Owner = b.Janela;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;
            ShowInTaskbar = false;
            Width = Math.Min(560, Owner.ActualWidth);
            Height = Math.Min(460, Owner.ActualHeight);
            MinWidth = 380;
            MinHeight = 300;
            FontFamily = new FontFamily("Segoe UI");
            FontSize = 14;
            Background = (Brush)Bancada.Recurso("Fundo");
            var sequencias = p.Animacoes.Where(a => a.Imagens.Length > 1).Select(a => Item(b.Miniaturas.DaAnimacao(a.Id), a.Nome, () => Animacao = a.Id));
            var imagens = p.Imagens.Select(i => Item(b.Miniaturas.De(i), i.Nome, () => Imagem = i.Id));
            var itens = new WrapPanel();
            foreach (var e in sequencias.Concat(imagens)) itens.Children.Add(e);
            var botoes = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right, Margin = new(0, 12, 0, 0) };
            botoes.Children.Add(new Button { Content = "Cancelar", IsCancel = true, Margin = new(0, 0, 8, 0) });
            if (cheio) botoes.Children.Add(Botao("Deixar vazio", "BotaoComum", () => DialogResult = true));
            botoes.Children.Add(Botao("Buscar no computador", "BotaoPrincipal", () =>
            {
                if ((Arquivos = EscolherImagens()) is not null) DialogResult = true;
            }));
            var tudo = new DockPanel { Margin = new(18) };
            var titulo = new TextBlock { Text = nome, Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, 0, 0, 10) };
            DockPanel.SetDock(titulo, Dock.Top);
            DockPanel.SetDock(botoes, Dock.Bottom);
            tudo.Children.Add(titulo);
            tudo.Children.Add(botoes);
            tudo.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = itens, Focusable = false });
            Content = tudo;

            Button Botao(string texto, string estilo, Action fazer)
            {
                var c = new Button { Content = texto, Margin = new(0, 0, 8, 0) };
                if (estilo != "BotaoComum") c.Style = Campos.Estilo(estilo);
                c.Click += (_, _) => fazer();
                return c;
            }

            static string[]? EscolherImagens() => Bancada.EscolherImagens();

            Button Item(ImageSource? imagem, string texto, Action usar)
            {
                var c = new Button
                {
                    Width = 96, Padding = new(5), Margin = new(0, 0, 6, 6), HorizontalContentAlignment = HorizontalAlignment.Stretch,
                    BorderBrush = (Brush)Bancada.Recurso("Borda"),
                    Content = new StackPanel
                    {
                        Children =
                        {
                            new Border { Height = 72, Background = Miniaturas.Xadrez, Child = new Image { Source = imagem, Margin = new(3) } },
                            new TextBlock { Text = texto, FontSize = 12, Margin = new(0, 4, 0, 0), TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis },
                        },
                    },
                };
                AutomationProperties.SetName(c, texto);
                c.ToolTip = texto;
                c.Click += (_, _) =>
                {
                    usar();
                    DialogResult = true;
                };
                return c;
            }
        }
    }
}

/// <summary>
/// Lista à esquerda, detalhes do item escolhido à direita. Serve para imagens, animações,
/// camadas, expressões e comandos.
/// </summary>
internal abstract class EditorDeLista<T> : Grid, IAba where T : class, IComId
{
    protected readonly Bancada B;
    private readonly ListBox _lista = new() { SelectionMode = SelectionMode.Extended };
    private readonly ScrollViewer _detalhes = new() { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Padding = new(0, 0, 10, 0) };
    private readonly TextBlock _vazio = new() { Style = Campos.Estilo("Fraco"), Margin = new(4) };
    private Campos? _campos;
    private string? _forma;
    private bool _montando;
    private Point _pegou;

    protected EditorDeLista(Bancada b, string nome, string vazio, params Button[] botoes)
    {
        B = b;
        ColumnDefinitions.Add(new ColumnDefinition { Width = new(1, GridUnitType.Star), MinWidth = 150, MaxWidth = 230 });
        ColumnDefinitions.Add(new ColumnDefinition { Width = new(12) });
        ColumnDefinitions.Add(new ColumnDefinition { Width = new(2, GridUnitType.Star) });
        AutomationProperties.SetName(_lista, nome);
        _vazio.Text = vazio;
        var acoes = new WrapPanel { Margin = new(3, 0, 0, 0) };
        foreach (var botao in botoes) acoes.Children.Add(Campos.Com(botao, new(0, 0, 6, 6)));
        foreach (var botao in (Button[])[
            Bancada.BotaoDeIcone("IconeSubir", "Mover para cima", () => Andar(-1)), Bancada.BotaoDeIcone("IconeDescer", "Mover para baixo", () => Andar(1)),
            Bancada.BotaoDeIcone("IconeCopiar", "Duplicar", Duplicar), Bancada.BotaoDeIcone("IconeExcluir", "Excluir", Excluir)])
            acoes.Children.Add(Campos.Com(botao, new(0, 0, 6, 6)));
        var esquerda = new DockPanel();
        DockPanel.SetDock(acoes, Dock.Top);
        esquerda.Children.Add(acoes);
        esquerda.Children.Add(new Grid { Children = { _vazio, _lista } });
        Children.Add(esquerda);
        SetColumn(_detalhes, 2);
        Children.Add(_detalhes);

        _lista.SelectionChanged += (_, _) => { if (!_montando) MostrarDetalhes(); };
        _lista.KeyDown += (_, e) =>
        {
            if (e.Key == Key.Delete) Excluir();
            else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.D) Duplicar();
            else return;
            e.Handled = true;
        };
        // Arrastar dentro da lista muda a ordem.
        _lista.PreviewMouseLeftButtonDown += (_, e) => _pegou = e.GetPosition(_lista);
        _lista.PreviewMouseMove += (_, e) =>
        {
            if (e.LeftButton != MouseButtonState.Pressed || Escolhidos.Count != 1 || e.OriginalSource is not DependencyObject o || Linha(o) is null) return;
            var d = e.GetPosition(_lista) - _pegou;
            if (Math.Abs(d.Y) > 2 * SystemParameters.MinimumVerticalDragDistance) DragDrop.DoDragDrop(_lista, new DataObject(typeof(T).Name, Escolhidos[0]), DragDropEffects.Move);
        };
        _lista.AllowDrop = true;
        _lista.Drop += (_, e) =>
        {
            if (e.Data.GetData(typeof(T).Name) is not string id || e.OriginalSource is not DependencyObject o || Linha(o)?.Tag is not string sobre || sobre == id) return;
            var para = Ordem(B.Oficina.Atual!).Select(x => x.Id).ToList().IndexOf(sobre);
            B.Oficina.Mudar(p => Trocar(p, NaOrdem(Ordem(p).Mover(id, para))));
        };
    }

    protected abstract ImmutableArray<T> Ler(Personagem p);
    protected abstract Personagem Trocar(Personagem p, ImmutableArray<T> itens);
    protected abstract (string Nome, string Detalhe, ImageSource? Imagem) Descrever(Personagem p, T item);
    protected abstract void Montar(Campos c, string id);
    protected abstract T Renomear(T item, string id, string nome);
    /// <summary>Quando muda, os campos são montados de novo, e não só lidos.</summary>
    protected virtual string Forma(Personagem p, T item) => "";
    /// <summary>As camadas aparecem da frente para trás, ao contrário de como são guardadas.</summary>
    protected virtual bool AoContrario => false;

    private ImmutableArray<T> NaOrdem(ImmutableArray<T> v) => AoContrario ? [.. v.Reverse()] : v;
    private ImmutableArray<T> Ordem(Personagem p) => NaOrdem(Ler(p));

    protected Personagem Mudar(Personagem p, string id, Func<T, T> mudar) => Trocar(p, Ler(p).Trocar(id, mudar));
    protected List<string> Escolhidos => [.. _lista.SelectedItems.Cast<ListBoxItem>().Select(i => (string)i.Tag)];

    private static ListBoxItem? Linha(DependencyObject? o)
    {
        while (o is not null and not ListBoxItem) o = o is Visual ? VisualTreeHelper.GetParent(o) : LogicalTreeHelper.GetParent(o);
        return (ListBoxItem?)o;
    }

    protected void Escolher(string id)
    {
        foreach (ListBoxItem i in _lista.Items) i.IsSelected = (string)i.Tag == id;
        (_lista.SelectedItem as ListBoxItem)?.BringIntoView();
    }

    /// <summary>Acrescenta e já deixa escolhido.</summary>
    protected void Acrescentar(T item)
    {
        B.Oficina.Mudar(p => Trocar(p, Ler(p).Add(item)));
        Escolher(item.Id);
    }

    public void Atualizar()
    {
        if (B.Oficina.Atual is not { } p) return;
        _montando = true;
        var itens = Ordem(p);
        // Guarda as linhas que já existem, para o foco e a rolagem não pularem.
        for (var i = 0; i < itens.Length; i++)
        {
            var (nome, detalhe, imagem) = Descrever(p, itens[i]);
            var linha = i < _lista.Items.Count ? (ListBoxItem)_lista.Items[i] : null;
            if (linha is null || (string)linha.Tag != itens[i].Id)
            {
                var antiga = _lista.Items.Cast<ListBoxItem>().FirstOrDefault(x => (string)x.Tag == itens[i].Id);
                var escolhida = antiga?.IsSelected == true;
                if (antiga is not null) _lista.Items.Remove(antiga);
                _lista.Items.Insert(i, linha = antiga ?? new ListBoxItem { Tag = itens[i].Id });
                linha.IsSelected = escolhida;
            }
            Preencher(linha, nome, detalhe, imagem);
        }
        while (_lista.Items.Count > itens.Length) _lista.Items.RemoveAt(_lista.Items.Count - 1);
        _vazio.Visibility = itens.IsEmpty ? Visibility.Visible : Visibility.Collapsed;
        _lista.Visibility = itens.IsEmpty ? Visibility.Collapsed : Visibility.Visible;
        if (_lista.SelectedItem is null && _lista.Items.Count > 0) _lista.SelectedIndex = 0;
        _montando = false;
        MostrarDetalhes();
    }

    private static void Preencher(ListBoxItem linha, string nome, string detalhe, ImageSource? imagem)
    {
        AutomationProperties.SetName(linha, nome);
        if (linha.Content is not DockPanel d)
        {
            d = new DockPanel();
            var quadro = new Border { Width = 34, Height = 34, Background = Miniaturas.Xadrez, Margin = new(0, 0, 8, 0), Child = new Image() };
            DockPanel.SetDock(quadro, Dock.Left);
            d.Children.Add(quadro);
            d.Children.Add(new StackPanel
            {
                VerticalAlignment = VerticalAlignment.Center,
                Children =
                {
                    new TextBlock { FontSize = 13, TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis },
                    new TextBlock { Style = Campos.Estilo("Fraco"), FontSize = 11, TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis },
                },
            });
            linha.Content = d;
        }
        var caixa = (Border)d.Children[0];
        ((Image)caixa.Child).Source = imagem;
        caixa.Visibility = imagem is null ? Visibility.Collapsed : Visibility.Visible;
        var textos = (StackPanel)d.Children[1];
        ((TextBlock)textos.Children[0]).Text = nome;
        ((TextBlock)textos.Children[1]).Text = detalhe;
        linha.ToolTip = nome;
    }

    private void MostrarDetalhes()
    {
        var p = B.Oficina.Atual;
        var id = (_lista.SelectedItem as ListBoxItem)?.Tag as string;
        var item = p is null || id is null ? null : Ler(p).Achar(id);
        if (item is null)
        {
            (_detalhes.Content, _campos, _forma) = (null, null, null);
            return;
        }
        var forma = $"{id}|{Forma(p!, item)}";
        if (forma != _forma)
        {
            var rolagem = _forma?.StartsWith(id + "|", StringComparison.Ordinal) == true ? _detalhes.VerticalOffset : 0;
            _forma = forma;
            _campos = new Campos(B.Oficina);
            Montar(_campos, id!);
            _detalhes.Content = _campos;
            _detalhes.ScrollToVerticalOffset(rolagem);
        }
        _campos!.Atualizar();
    }

    private void Andar(int quanto)
    {
        if (Escolhidos is not [var id]) return;
        B.Oficina.Mudar(p =>
        {
            var ordem = Ordem(p);
            var de = ordem.Select(x => x.Id).ToList().IndexOf(id);
            var para = de + quanto;
            return para < 0 || para >= ordem.Length ? p : Trocar(p, NaOrdem(ordem.Mover(id, para)));
        });
    }

    private void Duplicar()
    {
        if (B.Oficina.Atual is not { } p || Escolhidos is not [var id] || Ler(p).Achar(id) is not { } item) return;
        var novo = Personagem.NovoId();
        var nome = Bancada.NomeLivre(Descrever(p, item).Nome, Ler(p).Select(x => Descrever(p, x).Nome));
        B.Oficina.Mudar(q =>
        {
            var itens = Ler(q);
            return Trocar(q, itens.Insert(itens.IndexOf(itens.Achar(id)!) + 1, Renomear(item, novo, nome)));
        });
        Escolher(novo);
    }

    /// <summary>Não pergunta antes: Desfazer traz de volta.</summary>
    private void Excluir()
    {
        var ids = Escolhidos;
        if (ids.Count > 0) B.Oficina.Mudar(p => PodeExcluir(p, ids) ? ids.Aggregate(p, (q, id) => q.Sem(id)) : p);
    }

    protected virtual bool PodeExcluir(Personagem p, List<string> ids) => true;
}

/// <summary>Uma aba do editor.</summary>
internal interface IAba
{
    /// <summary>O personagem mudou, ou a aba acabou de aparecer.</summary>
    void Atualizar();
    /// <summary>Algumas vezes por segundo, enquanto a aba está à vista.</summary>
    void Passar() { }
}
