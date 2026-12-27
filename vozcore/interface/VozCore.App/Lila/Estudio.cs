using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

/// <summary>O personagem grande, com o que se usa durante uma transmissão ao lado.</summary>
internal sealed class Estudio : Pagina
{
    private readonly Contexto _contexto;
    private readonly Oficina _oficina;
    private readonly MicrofoneDoPersonagem _escuta;
    private readonly Previa _previa;
    private readonly Miniaturas _miniaturas;
    private readonly ComboBox _quem = new() { MinWidth = 200, MinHeight = 38 };
    private readonly Button _microfone, _simular, _parar, _plugin;
    private readonly TextBlock _estado = Letra("", 17), _agora = Nota("", 13), _aviso = Nota("", 13), _ouvida = Nota("", 13), _como = Nota("", 13);
    private readonly StackPanel _reacoes = new();
    private readonly StackPanel _personagens = new();
    private readonly CheckBox _mesmaTela = new() { Content = new TextBlock { Text = "Manter o tamanho no OBS", FontSize = 13, TextWrapping = TextWrapping.Wrap }, Margin = new(0, 2, 0, 12) };
    private readonly CheckBox _fica = new() { Content = new TextBlock { Text = "Ficar até eu apertar de novo", FontSize = 13, TextWrapping = TextWrapping.Wrap }, Margin = new(0, 2, 0, 6) };
    private readonly Dictionary<string, Button> _botoes = [];
    private string? _focar;
    private readonly ColumnDefinition _lado = new() { Width = new(330) };
    private DateTime _ultima;
    private bool _montando;

    public Estudio(Contexto contexto, Caminhos ir, Action editar)
    {
        (_contexto, _oficina, _escuta) = (contexto, contexto.PngTube.Oficina!, new(contexto));
        _miniaturas = new(_oficina);
        MinHeight = 330;
        _previa = new Previa { Oficina = _oficina };
        AutomationProperties.SetName(_previa, "Personagem ao vivo");
        AutomationProperties.SetName(_quem, "Personagem em uso");
        _quem.SelectionChanged += (_, _) =>
        {
            if (_montando || _quem.SelectedItem is not Opcao { Id: { } id } || id == _oficina.Atual?.Id) return;
            Tentar(() =>
            {
                _oficina.Abrir(id);
                _contexto.Lembrar(_oficina);
            });
        };
        _microfone = Botao("Ligar microfone", _escuta.Alternar, true);
        _simular = Botao("Simular fala", () => _oficina.Simular(!_oficina.Simulando), cor: Pessego);
        _parar = Botao("Parar reação", () => Tentar(() =>
        {
            _oficina.Testar(null);
            _oficina.Modulo.Cancelar();
        }), cor: Pessego);
        _plugin = Botao("Atualizar o plugin do OBS", () => contexto.InstalarPlugin(Window.GetWindow(this)), cor: Azul);
        _aviso.Foreground = (Brush)Recurso("Amarelo");

        AutomationProperties.SetName(_fica, "Ficar até eu apertar de novo");
        _fica.ToolTip = "Desligado, a reação some sozinha depois do tempo dela.";
        _fica.IsChecked = contexto.Configuracao.Personagem.ReacaoFica;
        _fica.Click += (_, _) => Tentar(() =>
        {
            Explicar();
            _contexto.Mudar(_contexto.Configuracao with { Personagem = _contexto.Configuracao.Personagem with { ReacaoFica = _fica.IsChecked == true } });
        });
        Explicar();
        AutomationProperties.SetName(_mesmaTela, "Manter o tamanho no OBS");
        _mesmaTela.ToolTip = "Ao trocar, o outro personagem ocupa o mesmo lugar na cena. Desligado, cada um usa o tamanho dele.";
        // Ligar de novo recomeça do tamanho do personagem de agora.
        _mesmaTela.Click += (_, _) => Tentar(() => Escolher(o => o with { MesmaTela = _mesmaTela.IsChecked == true, TelaLargura = 0, TelaAltura = 0 }));
        // Uma linha só, e o que ele ouviu fica embaixo: um texto que cresce empurraria os botões na hora do toque.
        (_agora.TextWrapping, _agora.TextTrimming) = (TextWrapping.NoWrap, TextTrimming.CharacterEllipsis);

        var lado = new ScrollViewer
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Padding = new(4, 0, 8, 0),
            Content = Pilha(
                _estado, _agora.Com(0, 2, 0, 8), Fila(_microfone, _simular), _aviso.Com(0, 0, 0, 8), _plugin.Com(0, 0, 0, 10),
                Letra("Trocar reação", 18).Com(0, 4, 0, 2), _como.Com(0, 0, 0, 8), _reacoes, _fica, _parar.Com(0, 2, 0, 12), _personagens, _mesmaTela,
                Letra("Sua voz", 18).Com(0, 0, 0, 2), _ouvida.Com(0, 0, 0, 8), new BarraDoPerfil(contexto).Com(0, 0, 0, 8),
                Letra("Mudar", 18).Com(0, 0, 0, 6),
                Fila(Botao("Editar personagem", editar, cor: Lilas), Botao("Palavras e voz", ir.Palavras, cor: Amarelo), Botao("Configurar OBS", ir.Obs, cor: Azul), Botao("Editor avançado", () => ir.Editor("Personagem")))),
        };
        var topo = new DockPanel { Margin = new(0, 0, 0, 10) };
        DockPanel.SetDock(_quem, Dock.Right);
        topo.Children.Add(_quem);
        topo.Children.Add(Titulo("Estúdio"));
        var palco = new DockPanel();
        DockPanel.SetDock(topo, Dock.Top);
        palco.Children.Add(topo);
        palco.Children.Add(new Border { CornerRadius = new(14), ClipToBounds = true, Child = _previa });
        var grade = new Grid();
        grade.ColumnDefinitions.Add(new ColumnDefinition());
        grade.ColumnDefinitions.Add(new ColumnDefinition { Width = new(12) });
        grade.ColumnDefinitions.Add(_lado);
        grade.Children.Add(Quadro(Pessego, palco, 16));
        var direita = Quadro(Branco, lado, 16);
        Grid.SetColumn(direita, 2);
        grade.Children.Add(direita);
        Content = grade;
        SizeChanged += (_, e) => _lado.Width = new(e.NewSize.Width < 1000 ? 280 : 330);
        _oficina.Mudou += Montar;
        Montar();
    }

    public override void Fechar()
    {
        _oficina.Mudou -= Montar;
        if (!ReferenceEquals(_contexto.PngTube.Oficina, _oficina)) return;
        _oficina.Simular(false);
        _oficina.Testar(null);
    }

    private void Tentar(Action fazer)
    {
        try
        {
            fazer();
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or ErroDoBancoException or System.IO.IOException or ObjectDisposedException)
        {
            Dialogo.Avisar(Window.GetWindow(this), "Não deu certo", erro.Message);
        }
    }

    private void Explicar() => _como.Text = (_fica.IsChecked == true ? "Aperte o botão ou a tecla. De novo, volta ao normal." : "Aperte o botão ou a tecla. A reação some sozinha depois do tempo dela.")
        + " A tecla vale mesmo com o jogo ou o OBS na frente.";

    private void Montar()
    {
        _montando = true;
        var opcoes = _oficina.Estante.Listar().Select(r => new Opcao(r.Id, r.Id == _oficina.Atual?.Id ? _oficina.Atual.Nome : r.Nome)).ToList();
        if (!opcoes.SequenceEqual(_quem.Items.Cast<Opcao>())) _quem.ItemsSource = opcoes;
        _quem.SelectedItem = opcoes.Find(o => o.Id == _oficina.Atual?.Id);
        _montando = false;
        _reacoes.Children.Clear();
        _botoes.Clear();
        var focar = _focar;
        _focar = null;
        MontarATroca(opcoes, focar);
        if (_oficina.Atual is not { } p) return;
        // Todas as expressões, com ou sem palavra: o botão não precisa dela.
        foreach (var e in p.Expressoes)
        {
            var figura = _miniaturas.DaAnimacao(e.Trocas.FirstOrDefault(t => t.Silencio is not null)?.Silencio);
            var b = Botao(e.Nome, () => Tentar(() => _oficina.Acionar(e.Id)));
            b.ToolTip = $"Trocar para {e.Nome}";
            (b.HorizontalContentAlignment, b.Padding) = (HorizontalAlignment.Left, new(10, 6, 10, 6));
            var dentro = new DockPanel();
            if (figura is not null) dentro.Children.Add(new Image { Source = Miniaturas.SemSobra(figura), Width = 24, Height = 24, Margin = new(0, 0, 6, 0) });
            dentro.Children.Add(new TextBlock { Text = e.Nome, VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis });
            b.Content = dentro;
            _botoes[e.Id] = b;
            var tecla = new TeclaDaReacao(e.Nome, t =>
            {
                if (!TeclaDaReacao.PodeUsar(Window.GetWindow(this), _contexto, p, e.Id, t)) return;
                _focar = e.Id;
                Tentar(() => _oficina.Mudar(q => Oficina.ComTecla(q, e.Id, t)));
            }, true) { Width = 104, Margin = new(6, 0, 0, 0) };
            tecla.Mostrar(e.Tecla);
            var linha = new DockPanel { Margin = new(0, 0, 0, 6) };
            DockPanel.SetDock(tecla, Dock.Right);
            linha.Children.Add(tecla);
            linha.Children.Add(b);
            _reacoes.Children.Add(linha);
            if (TeclaDaReacao.Aviso(_contexto, p, e.Tecla) is { Length: > 0 } aviso) _reacoes.Children.Add(Nota(aviso, 12).Com(0, 0, 0, 8));
            if (e.Id == focar) Dispatcher.BeginInvoke(tecla.Focar);
        }
        _fica.Mostrar(!p.Expressoes.IsEmpty);
        if (p.Expressoes.IsEmpty) _reacoes.Children.Add(Nota("Este personagem ainda não tem reações. Crie em “Editar personagem”.").Com(0, 0, 0, 8));
    }

    private void Escolher(Func<OpcoesDoPersonagem, OpcoesDoPersonagem> mudar) => _contexto.Mudar(_contexto.Configuracao with { Personagem = mudar(_contexto.Configuracao.Personagem) });

    // Com um personagem só não há o que trocar.
    private void MontarATroca(List<Opcao> personagens, string? focar)
    {
        var o = _contexto.Configuracao.Personagem;
        _personagens.Children.Clear();
        _mesmaTela.IsChecked = o.MesmaTela;
        _personagens.Mostrar(personagens.Count > 1);
        _mesmaTela.Mostrar(personagens.Count > 1 || o.TelaLargura > 0);
        if (personagens.Count < 2) return;
        _personagens.Children.Add(Letra("Trocar de personagem", 18).Com(0, 4, 0, 2));
        _personagens.Children.Add(Nota("Aperte o botão ou a tecla, também com o jogo ou o OBS na frente. No editor, estas teclas ficam desligadas.", 13).Com(0, 0, 0, 8));
        foreach (var (id, nome) in personagens)
            Linha(id!, nome, () => _oficina.Abrir(id!), o.Teclas.GetValueOrDefault(id!), id == _oficina.Atual?.Id);
        Linha(null, "Próximo personagem", () => _oficina.TrocarParaOProximo(), o.TeclaDoProximo, false);

        void Linha(string? id, string nome, Action trocar, int tecla, bool emUso)
        {
            var b = Botao(nome, () => Tentar(() =>
            {
                if (emUso) return;
                trocar();
                _contexto.Lembrar(_oficina);
            }));
            b.Content = new TextBlock { Text = nome, TextTrimming = TextTrimming.CharacterEllipsis };
            b.ToolTip = emUso ? $"{nome} está em uso" : id is null ? "Passa por todos, na ordem da lista" : $"Trocar para {nome}";
            (b.HorizontalContentAlignment, b.Padding) = (HorizontalAlignment.Left, new(10, 6, 10, 6));
            if (emUso) b.Background = Tinta("#A9E8B8");
            AutomationProperties.SetItemStatus(b, emUso ? "em uso" : "");
            var campo = new TeclaDaReacao(nome, t =>
            {
                if (!TeclaDaReacao.PodeTrocar(Window.GetWindow(this), _contexto, _oficina, id, t)) return;
                _focar = id ?? "";
                Tentar(() => Escolher(x => x.ComTecla(id, t)));
                Montar();
            }, true) { Width = 104, Margin = new(6, 0, 0, 0) };
            campo.Mostrar(tecla);
            var linha = new DockPanel { Margin = new(0, 0, 0, 6) };
            DockPanel.SetDock(campo, Dock.Right);
            linha.Children.Add(campo);
            linha.Children.Add(b);
            _personagens.Children.Add(linha);
            if (tecla > 0 && TeclasDoPersonagem.DeEscrever(tecla)) _personagens.Children.Add(Nota($"{TeclasDoPersonagem.Nome(tecla)} também escreve: o personagem vai trocar enquanto você digita. Prefira F1 a F12, ou junte Ctrl ou Alt.", 12).Com(0, 0, 0, 8));
            if (focar == (id ?? "")) Dispatcher.BeginInvoke(campo.Focar);
        }
    }

    public override void Atualizar(Painel painel)
    {
        if (!ReferenceEquals(_contexto.PngTube.Oficina, _oficina))
        {
            if (Content is not TextBlock) Content = Letra($"O personagem parou: {_contexto.PngTube.Falha ?? "ele foi desligado"}. A análise de voz continua.", 18);
            return;
        }
        _previa.Atualizar();
        if (DateTime.Now - _ultima < TimeSpan.FromMilliseconds(200)) return;
        _ultima = DateTime.Now;
        _estado.Text = _escuta.Passar(painel, _oficina.Atual is not null);
        Rotular(_microfone, _contexto.Sessao.Ligada ? "Desligar microfone" : "Ligar microfone");
        _microfone.IsEnabled = !_escuta.Ligando;
        Rotular(_simular, _oficina.Simulando ? "Parar a simulação" : "Simular fala");
        var d = _oficina.Modulo.Desenho();
        var agora = _oficina.Atual?.Expressoes.Achar(d.Expressao)?.Nome;
        _agora.ToolTip = _agora.Text = $"{(agora is null ? "" : $"Reação: {agora}. ")}{(_oficina.Simulando ? "Fala simulada" : _contexto.Sessao.Ligada ? "Voz do microfone" : "Sem voz")}. Boca: {Nomes.Bocas[(int)d.Boca].Nome}";
        _parar.IsEnabled = agora is not null;
        var andamentos = _oficina.Modulo.Andamentos();
        foreach (var (id, b) in _botoes)
        {
            var valendo = andamentos.TryGetValue(id, out var a) && a.Valendo;
            b.Background = Tinta(valendo ? a.DoBotao ? "#A9E8B8" : Amarelo : Branco);
            AutomationProperties.SetItemStatus(b, valendo ? "na tela" : "");
        }
        var velho = _contexto.Configuracao.Personagem.NoObs && _contexto.TemPlugin && _contexto.EstadoDoPlugin() == EstadoDoPlugin.Desatualizado;
        _plugin.Mostrar(velho);
        _aviso.Text = _oficina.Aviso ?? (velho ? "O plugin do OBS é antigo. Feche o OBS e atualize." : "");
        _ouvida.Text = PalavrasDoPerfil.Ouvida(_contexto, painel);
        _aviso.Mostrar(_aviso.Text.Length > 0);
    }
}
