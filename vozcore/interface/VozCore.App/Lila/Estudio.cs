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
    private readonly TextBlock _estado = Letra("", 17), _agora = Nota("", 13), _aviso = Nota("", 13);
    private readonly WrapPanel _reacoes = new();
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
                _contexto.Mudar(_contexto.Configuracao with { Personagem = _contexto.Configuracao.Personagem with { Id = id } });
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

        var lado = new ScrollViewer
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Padding = new(0, 0, 8, 0),
            Content = Pilha(
                _estado, _agora.Com(0, 2, 0, 8), Fila(_microfone, _simular), _aviso.Com(0, 0, 0, 8), _plugin.Com(0, 0, 0, 10), new BarraDoPerfil(contexto).Com(0, 0, 0, 4),
                Letra("Testar reações", 18).Com(0, 4, 0, 6), _reacoes, _parar.Com(0, 2, 0, 12),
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

    private void Montar()
    {
        _montando = true;
        var opcoes = _oficina.Estante.Listar().Select(r => new Opcao(r.Id, r.Id == _oficina.Atual?.Id ? _oficina.Atual.Nome : r.Nome)).ToList();
        if (!opcoes.SequenceEqual(_quem.Items.Cast<Opcao>())) _quem.ItemsSource = opcoes;
        _quem.SelectedItem = opcoes.Find(o => o.Id == _oficina.Atual?.Id);
        _montando = false;
        _reacoes.Children.Clear();
        if (_oficina.Atual is not { } p) return;
        // Todas as expressões, com ou sem palavra: aqui só interessa ver.
        foreach (var e in p.Expressoes)
        {
            var figura = _miniaturas.DaAnimacao(e.Trocas.FirstOrDefault(t => t.Silencio is not null)?.Silencio);
            var b = Botao(e.Nome, () => Tentar(() => _oficina.Modulo.Ativar(e.Id)));
            b.ToolTip = $"Mostrar {e.Nome} uma vez";
            if (figura is not null) b.Content = new StackPanel { Orientation = Orientation.Horizontal, Children = { new Image { Source = Miniaturas.SemSobra(figura), Width = 24, Height = 24, Margin = new(0, 0, 6, 0) }, new TextBlock { Text = e.Nome, VerticalAlignment = VerticalAlignment.Center, MaxWidth = 150, TextTrimming = TextTrimming.CharacterEllipsis } } };
            _reacoes.Children.Add(b.Com(0, 0, 6, 6));
        }
        if (p.Expressoes.IsEmpty) _reacoes.Children.Add(Nota("Este personagem ainda não tem reações. Crie em “Editar personagem”.").Com(0, 0, 0, 8));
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
        _agora.Text = $"{(_oficina.Simulando ? "Fala simulada" : _contexto.Sessao.Ligada ? "Voz do microfone" : "Sem voz")}. Boca: {Nomes.Bocas[(int)d.Boca].Nome}{(agora is null ? "" : $". Reação: {agora}")}";
        _parar.IsEnabled = agora is not null;
        var velho = _contexto.Configuracao.Personagem.NoObs && _contexto.TemPlugin && _contexto.EstadoDoPlugin() == EstadoDoPlugin.Desatualizado;
        _plugin.Mostrar(velho);
        _aviso.Text = _oficina.Aviso ?? (velho ? "O plugin do OBS é antigo. Feche o OBS e atualize." : _contexto.Sessao.Ligada ? PalavrasDoPerfil.Ouvida(_contexto, painel) : "");
        _aviso.Mostrar(_aviso.Text.Length > 0);
    }
}
