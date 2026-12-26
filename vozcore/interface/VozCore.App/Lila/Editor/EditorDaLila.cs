using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

/// <summary>
/// Criar e editar um personagem: a árvore do lado, só o que foi escolhido no meio e a prévia
/// sempre à vista. Tudo acontece em uma cópia; o personagem em uso só muda ao salvar.
/// </summary>
internal sealed partial class EditorDaLila : Pagina
{
    private readonly Contexto _contexto;
    private readonly EdicaoDoPersonagem _edicao;
    private readonly PalavrasDoPerfil _palavras;
    private readonly Bancada _b;
    private readonly Action<string> _avancado;
    private readonly TreeView _arvore = new() { BorderThickness = new(0), Background = Brushes.Transparent, Padding = new(0) };
    private readonly Dictionary<string, TreeViewItem> _nos = [];
    private readonly ScrollViewer _rolagem = new() { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Padding = new(0, 0, 10, 0) };
    private readonly TextBlock _titulo, _erro = Nota("", 13), _situacao = Nota("", 13);
    private readonly Button _desfazer, _refazer, _salvar;
    private readonly ColumnDefinition _colunaDaArvore = new() { Width = new(232) }, _colunaDaPrevia = new() { Width = new(320) };
    private readonly TeclasDoPersonagem _teclas = new();
    private Folha? _folha;
    private string _aberta = "", _forma = "", _galhos = "";
    private bool _fechada, _ocupada, _navegando, _guardou, _pelaBoca, _bocaVelha;
    private DateTime _ultima;
    private Painel? _painel;

    /// <summary>O que a folha aberta mostra ao vivo.</summary>
    private readonly List<Action> _vivos = [];

    /// <summary>O meio da tela para um item da árvore.</summary>
    /// <param name="Forma">Quando muda, a folha é montada de novo, e não só lida.</param>
    /// <param name="Passar">Algumas vezes por segundo.</param>
    private sealed record Folha(UIElement Conteudo, Action Atualizar, Func<string> Forma, Action? Passar = null);

    /// <param name="editar">Nulo começa um personagem novo.</param>
    /// <param name="recuperado">Uma edição que não chegou a ser salva.</param>
    /// <param name="avancado">Abre o editor avançado na aba pedida.</param>
    public EditorDaLila(Contexto contexto, Personagem? editar, Rascunho? recuperado, Action sair, Action<string> avancado)
    {
        (_contexto, _avancado) = (contexto, avancado);
        _palavras = new(contexto);
        var emUso = contexto.PngTube.Oficina!;
        editar ??= recuperado is not null ? null : Personagem.Novo(Bancada.NomeLivre("Meu personagem", emUso.Estante.Listar().Select(r => r.Nome)));
        _edicao = new EdicaoDoPersonagem(emUso, editar, recuperado, novo: recuperado is null && !emUso.Estante.Existe(editar!.Id));
        _b = new Bancada(contexto, Oficina, this) { Encaixar = true };
        MinHeight = 380;
        _palavras.Ler();

        _erro.Foreground = (Brush)Recurso("Vermelho");
        AutomationProperties.SetLiveSetting(_erro, AutomationLiveSetting.Polite);
        _titulo = Titulo("", 22);
        (_titulo.TextWrapping, _titulo.TextTrimming, _titulo.VerticalAlignment) = (TextWrapping.NoWrap, TextTrimming.CharacterEllipsis, VerticalAlignment.Center);
        _situacao.VerticalAlignment = VerticalAlignment.Center;
        _desfazer = Icone("IconeDesfazer", "Desfazer (Ctrl+Z)", () => Andar(true));
        _refazer = Icone("IconeRefazer", "Refazer (Ctrl+Y)", () => Andar(false));
        _salvar = Botao("Salvar", () => Salvar(), true);
        _salvar.ToolTip = "Salva e passa a usar no estúdio e no OBS (Ctrl+S)";
        var acoes = new StackPanel { Orientation = Orientation.Horizontal, Children = { _situacao.Com(0, 0, 12, 0), _desfazer, _refazer.Com(6, 0, 10, 0), _salvar.Com(0, 0, 8, 0), Botao("Ir para o estúdio", sair) } };
        var topo = new DockPanel { Margin = new(4, 0, 4, 8) };
        DockPanel.SetDock(acoes, Dock.Right);
        topo.Children.Add(acoes);
        topo.Children.Add(_titulo);

        _arvore.ItemContainerStyle = (Style)Recurso("ItemDaArvore");
        AutomationProperties.SetName(_arvore, "Partes do personagem");
        ScrollViewer.SetHorizontalScrollBarVisibility(_arvore, ScrollBarVisibility.Disabled);
        Plantar();
        _arvore.SelectedItemChanged += (_, _) =>
        {
            if (!_navegando && _arvore.SelectedItem is TreeViewItem { Tag: string chave }) Mostrar(chave);
        };

        var grade = new Grid();
        foreach (var coluna in new[] { _colunaDaArvore, new() { Width = new(10) }, new(), new() { Width = new(10) }, _colunaDaPrevia }) grade.ColumnDefinitions.Add(coluna);
        var meio = new DockPanel();
        DockPanel.SetDock(_erro, Dock.Top);
        meio.Children.Add(_erro);
        meio.Children.Add(_rolagem);
        foreach (var (e, coluna) in new (UIElement, int)[] { (Quadro("#F7ECFE", _arvore, 8), 0), (Quadro(Branco, meio, 14), 2), (Quadro(Pessego, MontarPrevia(), 12), 4) })
        {
            Grid.SetColumn(e, coluna);
            grade.Children.Add(e);
        }
        var tudo = new DockPanel();
        DockPanel.SetDock(topo, Dock.Top);
        tudo.Children.Add(topo);
        tudo.Children.Add(grade);
        Content = tudo;
        Background = Brushes.Transparent;
        SizeChanged += (_, e) =>
        {
            var estreita = e.NewSize.Width < 1000;
            (_colunaDaArvore.Width, _colunaDaPrevia.Width) = (new(estreita ? 212 : 236), new(estreita ? 240 : 330));
        };
        PreviewKeyDown += AoTeclar;
        Oficina.Mudou += AoMudar;
        _contexto.PerfilMudou += AoMudarOPerfil;
        Bancada.ReceberArquivos(this, ReceberSoltos);
        Navegar(_edicao.Novo && !_edicao.Recuperado ? "bocas" : "personagem");
        MostrarSituacao();
    }

    private Oficina Oficina => _edicao.Oficina;
    private Personagem P => _edicao.Atual;

    private static Button Icone(string icone, string nome, Action fazer, double lado = 16)
    {
        var b = Botao(nome, fazer);
        (b.Content, b.ToolTip, b.Padding, b.MinHeight, b.MinWidth) = (new Icone { Width = lado, Height = lado, Desenho = Recurso(icone) }, nome, new(8), 34, 34);
        return b;
    }

    private static Button Pequeno(string texto, string ajuda, Action fazer, string? cor = null)
    {
        var b = Botao(texto, fazer, cor: cor);
        (b.FontSize, b.Padding, b.MinHeight, b.Margin, b.ToolTip) = (13, new(10, 4, 10, 4), 30, new(0, 0, 6, 6), ajuda);
        AutomationProperties.SetName(b, ajuda);
        return b;
    }

    // --- A árvore ---

    // Fica como a pessoa deixou enquanto o programa estiver aberto.
    private static readonly HashSet<string> Abertos = ["personagem", "imagens", "animacoes", "comandos"];

    private sealed record Galho(string Chave, string Nome, string Icone, string Cor, params Galho[] Filhos);

    private static readonly Galho Raiz = new("personagem", "Personagem", "IconePngTube", "#FFC48F",
        new("identificacao", "Identificação", "IconeCartao", Azul),
        new("imagens", "Imagens PNG", "IconeImagem", "#E3C4FA", new("corpo", "Corpo", "IconePngTube", Lilas), new("bocas", "Bocas", "IconeBoca", Lilas), new("olhos", "Olhos", "IconeOlho", Lilas), new("partes", "Partes adicionais", "IconePartes", Lilas)),
        new("animacoes", "Animações", "IconeFilme", "#A9E8B8", new("fala", "Fala", "IconeFala", Menta), new("piscadas", "Piscadas", "IconeOlho", Menta), new("expressoes", "Expressões", "IconeRosto", Menta), new("personalizadas", "Animações personalizadas", "IconeEstrela", Menta)),
        new("comandos", "Comandos de voz", "IconeMicrofone", "#FFDF86", new("palavras", "Palavras-chave", "IconeVocabulario", Amarelo), new("treinamento", "Treinamento", "IconeTreinamento", Amarelo), new("acoes", "Ações", "IconeTocar", Amarelo), new("condicoes", "Condições", "IconeRamo", Amarelo)),
        new("suavizacao", "Suavização", "IconeOnda", "#A8DDF7", new("transicoes", "Transições", "IconeOnda", Azul), new("entrada", "Entrada", "IconeEntrada", Azul), new("saida", "Saída", "IconeSaida", Azul)),
        new("configuracoes", "Configurações", "IconeConfiguracoes", "#FFC9C2", new("prioridades", "Prioridades", "IconeOrdem", "#FFE3DE"), new("desempenho", "Desempenho", "IconeProcessador", "#FFE3DE")));

    private static readonly Dictionary<string, Galho> Galhos = Achatar(Raiz).ToDictionary(g => g.Chave);
    private static IEnumerable<Galho> Achatar(Galho g) => g.Filhos.SelectMany(Achatar).Prepend(g);

    private static DockPanel Rosto(string nome, string icone, string cor, ImageSource? figura = null, double tamanho = 14)
    {
        var selo = new Border { Width = 25, Height = 25, CornerRadius = new(9), Background = Tinta(cor), Margin = new(1, 0, 6, 0), Child = figura is null ? new Icone { Width = 15, Height = 15, Desenho = Recurso(icone) } : new Image { Source = figura, Margin = new(1) } };
        DockPanel.SetDock(selo, Dock.Left);
        var texto = Letra(nome, tamanho);
        (texto.TextWrapping, texto.TextTrimming, texto.VerticalAlignment) = (TextWrapping.NoWrap, TextTrimming.CharacterEllipsis, VerticalAlignment.Center);
        return new DockPanel { Children = { selo, texto } };
    }

    private TreeViewItem No(string chave, string nome, string icone, string cor, ImageSource? figura = null)
    {
        var no = new TreeViewItem { Header = Rosto(nome, icone, cor, figura, chave.Contains(':') ? 13 : 14), Tag = chave, IsExpanded = Abertos.Contains(chave), ToolTip = nome, Style = (Style)Recurso("ItemDaArvore") };
        AutomationProperties.SetName(no, nome);
        no.Expanded += (_, e) => { if (ReferenceEquals(e.OriginalSource, no)) Abertos.Add(chave); };
        no.Collapsed += (_, e) => { if (ReferenceEquals(e.OriginalSource, no)) Abertos.Remove(chave); };
        no.RequestBringIntoView += (_, e) =>
        {
            // Sem isto, escolher um nome comprido puxaria a árvore para o lado.
            if (e.TargetRect.IsEmpty) return;
            e.Handled = true;
        };
        return _nos[chave] = no;
    }

    private void Plantar()
    {
        TreeViewItem Fazer(Galho g)
        {
            var no = No(g.Chave, g.Nome, g.Icone, g.Cor);
            foreach (var f in g.Filhos) no.Items.Add(Fazer(f));
            return no;
        }
        _arvore.Items.Add(Fazer(Raiz));
        Brotar();
    }

    /// <summary>Os itens que a pessoa criou, cada um embaixo do grupo dele.</summary>
    private IEnumerable<(string Pai, string Chave, string Nome, string Icone, string Cor, string? Animacao)> Criados()
    {
        foreach (var c in Partes.Todas(P).Reverse()) yield return ("partes", "parte:" + c.Id, c.Nome, "IconePartes", Lilas, c.Silencio ?? c.Fala);
        foreach (var e in P.Expressoes.Where(e => e.Parte is null)) yield return (e.Personalizada ? "personalizadas" : "expressoes", "expressao:" + e.Id, e.Nome, e.Personalizada ? "IconeEstrela" : "IconeRosto", Menta, e.Trocas.Select(t => t.Silencio ?? t.Fala).FirstOrDefault(t => t is not null));
        foreach (var c in ComandosDaLista()) yield return ("palavras", "comando:" + c.Id, c.Nome, "IconeMicrofone", Amarelo, null);
    }

    private void Brotar()
    {
        var itens = Criados().ToList();
        var retrato = string.Join('\n', itens.Select(i => $"{i.Chave}|{i.Nome}|{i.Pai}|{P.Animacoes.Achar(i.Animacao)?.Imagens.FirstOrDefault()}"));
        if (retrato == _galhos) return;
        _galhos = retrato;
        _navegando = true;
        foreach (var pai in new[] { "partes", "expressoes", "personalizadas", "palavras" })
        {
            foreach (TreeViewItem antigo in _nos[pai].Items) _nos.Remove((string)antigo.Tag);
            _nos[pai].Items.Clear();
        }
        // Centenas de itens deixariam a árvore lenta; a folha do grupo mostra todos.
        foreach (var grupo in itens.GroupBy(i => i.Pai))
            foreach (var i in grupo.Take(100)) _nos[i.Pai].Items.Add(No(i.Chave, i.Nome, i.Icone, i.Cor, Miniaturas.SemSobra(_b.Miniaturas.DaAnimacao(i.Animacao))));
        if (_nos.TryGetValue(_aberta, out var no)) no.IsSelected = true;
        _navegando = false;
    }

    /// <summary>Abre um item da árvore e tudo o que está em volta dele.</summary>
    private void Navegar(string chave)
    {
        // A ativação de uma parte se edita na página da parte.
        if (chave.StartsWith("expressao:", StringComparison.Ordinal) && P.Expressoes.Achar(chave[10..])?.Parte is { } parte) chave = "parte:" + parte;
        if (_nos.TryGetValue(chave, out var no))
        {
            for (var pai = no.Parent as TreeViewItem; pai is not null; pai = pai.Parent as TreeViewItem) pai.IsExpanded = true;
            if (!no.IsSelected)
            {
                no.IsSelected = true; // chama Mostrar
                no.BringIntoView();
                return;
            }
        }
        Mostrar(chave);
    }

    private void Mostrar(string chave)
    {
        if (chave == _aberta && _folha is not null)
        {
            _folha.Atualizar();
            return;
        }
        _erro.Text = "";
        PararTestes();
        _aberta = chave;
        Montar(0);
    }

    private void Montar(double rolagem)
    {
        var (grupo, id) = _aberta.IndexOf(':') is > 0 and var i ? (_aberta[..i], _aberta[(i + 1)..]) : (_aberta, "");
        _palavras.Ler();
        _vivos.Clear();
        _folha = grupo switch
        {
            "personagem" => FolhaDoPersonagem(),
            "identificacao" => FolhaDaIdentificacao(),
            "imagens" => FolhaDasImagens(),
            "corpo" => FolhaDoCorpo(),
            "bocas" => FolhaDasBocas(),
            "olhos" => FolhaDosOlhos(),
            "partes" => FolhaDasPartes(),
            "parte" => P.Camadas.Achar(id) is null ? null : FolhaDaParte(id),
            "animacoes" => FolhaDoGrupo("animacoes", "Tudo o que se mexe no personagem. Cada animação é uma imagem parada ou uma sequência de imagens, sem limite pequeno de quadros."),
            "fala" => FolhaDaFala(),
            "piscadas" => FolhaDasPiscadas(),
            "expressoes" => FolhaDasAparicoes(false),
            "personalizadas" => FolhaDasAparicoes(true),
            "expressao" => P.Expressoes.Achar(id) is null ? null : FolhaDaAparicao(id),
            "comandos" => FolhaDosComandos(),
            "palavras" => FolhaDasPalavras(),
            "treinamento" => FolhaDoTreinamento(),
            "acoes" => FolhaDasAcoes(),
            "condicoes" => FolhaDasCondicoes(),
            "comando" => P.Comandos.Achar(id) is null ? null : FolhaDoComando(id),
            "suavizacao" => FolhaDoGrupo("suavizacao", "Como uma imagem dá lugar à outra. Se você desenhou quadros intermediários, eles valem primeiro; o programa nunca inventa imagens."),
            "transicoes" => FolhaDasTransicoes(),
            "entrada" => FolhaDaPassagem(true),
            "saida" => FolhaDaPassagem(false),
            "configuracoes" => FolhaDoGrupo("configuracoes", "O que vale para o personagem inteiro."),
            "prioridades" => FolhaDasPrioridades(),
            "desempenho" => FolhaDoDesempenho(),
            _ => null,
        };
        if (_folha is null)
        {
            // O item saiu, por excluir ou desfazer.
            Navegar(grupo switch { "parte" => "partes", "comando" => "palavras", _ => "expressoes" });
            return;
        }
        _forma = _folha.Forma();
        _rolagem.Content = _folha.Conteudo;
        _folha.Atualizar();
        _rolagem.ScrollToVerticalOffset(rolagem);
    }

    /// <summary>Uma folha feita de um formulário.</summary>
    private Folha Fazer(string titulo, string explicacao, Action<Campos> montar, Func<Personagem, string>? forma = null, Action? passar = null)
    {
        var c = new Campos(Oficina);
        c.Por(Letra(titulo, 21));
        if (explicacao.Length > 0) c.Por(Nota(explicacao, 13).Com(0, 2, 0, 10));
        montar(c);
        return new(c, c.Atualizar, () => forma?.Invoke(P) ?? "", passar);
    }

    /// <summary>O que há dentro de um grupo, com um botão para cada item.</summary>
    private Folha FolhaDoGrupo(string chave, string explicacao) => Fazer(Galhos[chave].Nome, explicacao, c =>
    {
        foreach (var g in Galhos[chave].Filhos) c.Por(Atalho(g.Chave, g.Nome, Resumir(g.Chave), g.Icone, g.Cor));
    });

    private Button Atalho(string chave, string nome, string detalhe, string icone, string cor, ImageSource? figura = null)
    {
        var b = Botao(nome, () => Navegar(chave));
        var textos = Pilha(Letra(nome, 15), Nota(detalhe, 12));
        textos.VerticalAlignment = VerticalAlignment.Center;
        ((TextBlock)textos.Children[1]).FontWeight = FontWeights.Normal;
        ((TextBlock)textos.Children[1]).Mostrar(detalhe.Length > 0);
        var selo = new Border { Width = 40, Height = 40, CornerRadius = new(12), Background = Tinta(cor), Margin = new(0, 0, 12, 0), Child = figura is null ? new Icone { Width = 22, Height = 22, Desenho = Recurso(icone) } : new Image { Source = figura, Margin = new(2) } };
        DockPanel.SetDock(selo, Dock.Left);
        (b.Content, b.HorizontalContentAlignment, b.Margin, b.Padding) = (new DockPanel { Children = { selo, textos } }, HorizontalAlignment.Left, new(0, 0, 0, 8), new(10, 6, 10, 6));
        AutomationProperties.SetHelpText(b, detalhe);
        return b;
    }

    private string Resumir(string chave)
    {
        static string N(int n, string um, string varios) => n == 0 ? "Nenhuma ainda" : n == 1 ? $"1 {um}" : $"{n} {varios}";
        return chave switch
        {
            "identificacao" => "Nome, descrição e miniatura",
            "imagens" => N(P.Imagens.Length, "imagem", "imagens"),
            "corpo" => Corpo.CamadaDe(P) is null ? "Junto com a boca, em imagens inteiras" : "Separado da boca",
            "bocas" => Boca.EmVogais ? $"{MontagemDaBoca.Vogais.Length - Boca.Faltam.Length} de {MontagemDaBoca.Vogais.Length} posições" : "Modo Simples: fechada e aberta",
            "olhos" => Olhos.CamadaDe(P) is null ? "Sem olhos separados" : "Piscada em camada própria",
            "partes" => N(Partes.Todas(P).Length, "parte", "partes"),
            "animacoes" => N(P.Animacoes.Count(a => a.Imagens.Length > 1), "sequência de imagens", "sequências de imagens"),
            "fala" => "A imagem de cada som, parada ou animada",
            "piscadas" => P.Camadas.Any(c => c.Piscada is not null) ? "Ritmo, duração e quadros" : "Ainda sem imagem de piscar",
            "expressoes" => N(P.Expressoes.Count(e => e is { Personalizada: false, Parte: null }), "expressão", "expressões"),
            "personalizadas" => N(P.Expressoes.Count(e => e.Personalizada), "animação", "animações"),
            "comandos" => ComandosDaLista().Count() is var n && n == 0 ? "Nenhum ainda" : n == 1 ? "1 comando" : $"{n} comandos",
            "suavizacao" => "Passagens, entradas e saídas",
            "configuracoes" => "Prioridades e desempenho",
            "transicoes" => "Dissolver, trocar na hora ou usar quadros seus",
            "entrada" => "O que toca antes da animação",
            "saida" => "O que toca antes de ela ir embora",
            "prioridades" => "Quem aparece quando duas brigam",
            "desempenho" => "Memória e imagens carregadas",
            _ => "",
        };
    }

    // --- Mudanças ---

    private void AoMudar()
    {
        if (_fechada) return;
        if (!_pelaBoca) _bocaVelha = true;
        Brotar();
        if (!_oQue.IsDropDownOpen) ListarTestes();
        if (_folha is not null)
        {
            if (_folha.Forma() != _forma) Montar(_rolagem.VerticalOffset);
            else _folha.Atualizar();
        }
        MostrarSituacao();
    }

    private void AoMudarOPerfil()
    {
        if (_fechada) return;
        Oficina.Perfil = _contexto.Sessao.Perfil?.Nome;
        _palavras.Ler();
        // Montar de novo apagaria o resultado da gravação que está na tela.
        if (_gravando is not null || _aberta.StartsWith("expressao:", StringComparison.Ordinal) || _aberta.StartsWith("parte:", StringComparison.Ordinal)) _folha?.Atualizar();
        else if (_folha is not null && Keyboard.FocusedElement is not TextBox) Montar(_rolagem.VerticalOffset);
    }

    private void MostrarSituacao()
    {
        _titulo.Text = P.Nome;
        _titulo.ToolTip = P.Nome;
        _desfazer.IsEnabled = Oficina.PodeDesfazer && !_ocupada;
        _refazer.IsEnabled = Oficina.PodeRefazer && !_ocupada;
        _situacao.Text = _edicao.PorSalvar ? "Por salvar" : _guardou ? "Salvo" : "";
        _salvar.IsEnabled = !_ocupada;
    }

    private void Andar(bool desfazer)
    {
        if (_ocupada) return;
        if (desfazer) Oficina.Desfazer();
        else Oficina.Refazer();
        _edicao.RefazerBoca();
        _bocaVelha = false;
        _folha?.Atualizar();
        MostrarSituacao();
    }

    private void AoTeclar(object sender, KeyEventArgs e)
    {
        if (EscolhaDeTecla.Escolhendo || Keyboard.Modifiers != ModifierKeys.Control) return;
        // Dentro de um texto, desfazer é do texto.
        if (e.Key is Key.Z or Key.Y && Keyboard.FocusedElement is TextBox { CanUndo: true }) return;
        if (e.Key == Key.Z) Andar(true);
        else if (e.Key == Key.Y) Andar(false);
        else if (e.Key == Key.S) Salvar();
        else return;
        e.Handled = true;
    }

    private void Tentar(Action fazer)
    {
        try
        {
            fazer();
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException or ErroDoBancoException or ObjectDisposedException)
        {
            _erro.Text = erro.Message;
        }
    }

    /// <summary>Exclui depois de perguntar, porque o item pode ser usado em outros lugares. Desfazer traz de volta.</summary>
    private void Excluir(string nome, string explicacao, Func<Personagem, Personagem> tirar, string depois)
    {
        if (!Dialogo.Confirmar(Window.GetWindow(this), $"Excluir “{nome}”?", explicacao, "Excluir")) return;
        PararTestes();
        Oficina.Mudar(tirar);
        Navegar(depois);
    }

    // --- Salvar e sair ---

    private bool Salvar()
    {
        if (_ocupada) return false;
        _erro.Text = "";
        Campos.AcabarDeDigitar();
        if (!BocaPronta()) return false;
        var certo = false;
        Tentar(() =>
        {
            _pelaBoca = true;
            try
            {
                _edicao.Guardar(P.Nome);
            }
            finally
            {
                _pelaBoca = false;
            }
            _contexto.Mudar(_contexto.Configuracao with { Personagem = _contexto.Configuracao.Personagem with { Id = P.Id } });
            _guardou = certo = true;
        });
        _folha?.Atualizar();
        MostrarSituacao();
        return certo;
    }

    public override bool PodeSair() => _fechada || !_edicao.PorSalvar || Dialogo.Confirmar(Window.GetWindow(this), "Sair sem salvar?",
        _edicao is { Novo: true, Salvo: false } ? "Este personagem ainda não foi salvo." : "O que mudou depois da última vez em que você salvou será descartado. O personagem salvo continua como estava.", "Sair sem salvar", "Continuar editando");

    public override void Fechar()
    {
        if (_fechada) return;
        Ouvir(false);
        _gravando?.Cancel();
        _teclas.Dispose();
        Oficina.Mudou -= AoMudar;
        _contexto.PerfilMudou -= AoMudarOPerfil;
        _previa.Parar();
        _fechada = true;
        if (!_ocupada) _b.Fechar(_edicao.Dispose);
    }

    public override void Atualizar(Painel painel)
    {
        if (_fechada) return;
        _painel = _b.Painel = painel;
        _previa.Atualizar();
        if (DateTime.Now - _ultima < TimeSpan.FromMilliseconds(100)) return;
        _ultima = DateTime.Now;
        PassarPrevia(painel);
        _folha?.Passar?.Invoke();
        foreach (var vivo in _vivos) vivo();
        if (Oficina.Aviso is { } aviso && _erro.Text.Length == 0) _erro.Text = aviso;
        _erro.Mostrar(_erro.Text.Length > 0);
    }

    // --- Para a conferência automática das telas ---

    internal EdicaoDoPersonagem Edicao => _edicao;
    internal PalavrasDoPerfil Palavras => _palavras;
    internal Task Preencher(params (Visema, string)[] imagens) => PorBocas(imagens);
    internal void Abrir(string chave) => Navegar(chave);
    internal static IEnumerable<string> Folhas => Galhos.Keys;
    internal static string NomeDaFolha(string chave) => Galhos[chave].Nome;
    internal bool SalvarAgora() => Salvar();
}
