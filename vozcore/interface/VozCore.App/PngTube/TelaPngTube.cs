using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using VozCore.Nucleo;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>O editor do personagem: as abas à esquerda e o personagem ao vivo à direita.</summary>
internal sealed class TelaPngTube : UserControl, ITela
{
    private readonly Contexto _contexto;
    private readonly Oficina _oficina;
    private readonly Bancada _b;
    private readonly Dictionary<string, (RadioButton Botao, Func<IAba> Criar)> _abas = [];
    private readonly Dictionary<string, IAba> _abertas = [];
    private readonly Border _conteudo = new() { Style = Campos.Estilo("Quadro"), Padding = new(14, 12, 6, 12) };
    private readonly WrapPanel _botoes = new() { Margin = new(0, 0, 0, 4) };
    private readonly Previa _previa;
    private readonly Button _desfazer, _refazer, _simular, _microfone, _parar, _mais, _plugin;
    private readonly TextBlock _salvo = Fraco(), _agora = Fraco(), _ritmo = Fraco(), _aviso = Fraco(), _ouvindo = Fraco();
    private readonly ColumnDefinition _lado = new() { Width = new(300) };
    private IAba? _aberta;
    private string _nome = "";
    private DateTime _ultima;
    private bool _tentouLigar, _ligando;
    private string _semMicrofone = "";

    public TelaPngTube(Contexto contexto, Action<string> abrirTela)
    {
        _contexto = contexto;
        _oficina = contexto.PngTube.Oficina!;
        _b = new Bancada(contexto, _oficina, this);
        MinHeight = 330;
        Aba("Personagem", () => new AbaPersonagem(_b, Abrir));
        Aba("Palavras", () => new AbaPalavras(_b));
        Aba("Saída", () => new AbaSaida(_b, abrirTela));
        _basicas = _abas.Count;
        Aba("Imagens", () => new AbaImagens(_b));
        Aba("Animações", () => new AbaAnimacoes(_b));
        Aba("Boca", () => new AbaBoca(_b));
        Aba("Expressões", () => new AbaExpressoes(_b));
        Aba("Comandos", () => new AbaComandos(_b, abrirTela));
        Aba("Camadas", () => new AbaCamadas(_b));
        Aba("Desempenho", () => new AbaDesempenho(_b));
        _mais = new Button { Margin = new(0, 0, 4, 6), Padding = new(8, 6, 8, 6), MinHeight = 0, FontSize = 13 };
        _mais.Click += (_, _) => _b.Tentar(() => MostrarTudo(!_tudo, true));
        _botoes.Children.Add(_mais);
        MostrarTudo(contexto.Configuracao.Personagem.Avancado, false);

        _previa = new Previa { Oficina = _oficina };
        AutomationProperties.SetName(_previa, "Personagem ao vivo");
        _desfazer = Bancada.BotaoDeIcone("IconeDesfazer", "Desfazer (Ctrl+Z)", _oficina.Desfazer);
        _refazer = Bancada.BotaoDeIcone("IconeRefazer", "Refazer (Ctrl+Y)", _oficina.Refazer);
        _simular = new Button { Content = "Simular fala", ToolTip = "Uma fala de mentira, para montar o personagem sem o microfone." };
        _simular.Click += (_, _) => _oficina.Simular(!_oficina.Simulando);
        _microfone = new Button { Content = "Ligar o microfone" };
        _microfone.Click += (_, _) =>
        {
            if (_contexto.Sessao.Ligada) _contexto.Parar();
            else Ligar();
        };
        _parar = new Button { Content = "Parar o teste", Visibility = Visibility.Collapsed };
        _parar.Click += (_, _) => _b.Tentar(() => _oficina.Testar(null));
        _plugin = new Button { Content = "Atualizar o plugin do OBS", Visibility = Visibility.Collapsed };
        _plugin.Click += (_, _) => _contexto.InstalarPlugin(_b.Janela);
        IsVisibleChanged += (_, _) =>
        {
            _tentouLigar = false;
            // Um rosto de teste esquecido não pode ficar preso no OBS.
            if (!IsVisible && _oficina.Testando is not null && ReferenceEquals(_contexto.PngTube.Oficina, _oficina)) _b.Tentar(() => _oficina.Testar(null));
        };
        _aviso.Foreground = (Brush)FindResource("Amarelo");

        var topo = new DockPanel { Margin = new(0, 0, 0, 8) };
        DockPanel.SetDock(_desfazer, Dock.Left);
        DockPanel.SetDock(_refazer, Dock.Left);
        _salvo.VerticalAlignment = VerticalAlignment.Center;
        foreach (var e in (UIElement[])[_desfazer, _refazer, _salvo]) topo.Children.Add(e);
        var embaixo = new StackPanel { Margin = new(0, 8, 0, 0), Children = { _ouvindo, _agora, _ritmo, _aviso, new WrapPanel { Margin = new(0, 8, 0, 0), Children = { Campos.Com(_microfone, new(0, 0, 6, 6)), Campos.Com(_simular, new(0, 0, 6, 6)), Campos.Com(_parar, new(0, 0, 6, 6)), Campos.Com(_plugin, new(0, 0, 6, 6)) } } } };
        var lateral = new DockPanel();
        DockPanel.SetDock(topo, Dock.Top);
        DockPanel.SetDock(embaixo, Dock.Bottom);
        lateral.Children.Add(topo);
        lateral.Children.Add(embaixo);
        lateral.Children.Add(new Border { CornerRadius = new(8), ClipToBounds = true, Child = _previa });
        var direita = new Border { Style = Campos.Estilo("Quadro"), Padding = new(12), Child = lateral };

        var esquerda = new DockPanel();
        DockPanel.SetDock(_botoes, Dock.Top);
        esquerda.Children.Add(_botoes);
        esquerda.Children.Add(_conteudo);
        var grade = new Grid();
        grade.ColumnDefinitions.Add(new ColumnDefinition());
        grade.ColumnDefinitions.Add(new ColumnDefinition { Width = new(12) });
        grade.ColumnDefinitions.Add(_lado);
        grade.Children.Add(esquerda);
        Grid.SetColumn(direita, 2);
        grade.Children.Add(direita);
        Content = grade;

        SizeChanged += (_, e) => _lado.Width = new(e.NewSize.Width < 900 ? 210 : 300);
        _oficina.Mudou += AoMudar;
        PreviewKeyDown += AoTeclar;
        Abrir("Personagem");
        AoMudar();
    }

    /// <summary>As abas, na ordem em que aparecem.</summary>
    public IEnumerable<string> Abas => _abas.Keys;

    /// <summary>A oficina desta tela; outra é criada quando a expansão é ligada de novo.</summary>
    public Oficina Oficina => _oficina;

    public void Exemplo(bool camadas)
    {
        Abrir("Personagem");
        ((AbaPersonagem)_abertas["Personagem"]).CriarExemplo(camadas);
    }

    private static TextBlock Fraco() => new() { Style = Campos.Estilo("Fraco"), FontSize = 12 };

    private void Aba(string nome, Func<IAba> criar)
    {
        var botao = new RadioButton { Content = nome, Style = Campos.Estilo("Aba"), GroupName = "PngTube", Margin = new(0, 0, 4, 6), Padding = new(8, 6, 8, 6), MinHeight = 0, FontSize = 13 };
        AutomationProperties.SetName(botao, nome);
        botao.Checked += (_, _) => Abrir(nome);
        _botoes.Children.Add(botao);
        _abas.Add(nome, (botao, criar));
    }

    public void Abrir(string nome)
    {
        if (_nome == nome) return;
        if (!_tudo && _abas.Keys.ToList().IndexOf(nome) >= _basicas) MostrarTudo(true, false);
        _nome = nome;
        _abas[nome].Botao.IsChecked = true;
        if (!_abertas.TryGetValue(nome, out _aberta)) _abertas[nome] = _aberta = _abas[nome].Criar();
        AoMudar();
    }

    private readonly int _basicas;
    private bool _tudo;

    /// <summary>As primeiras abas bastam para a maioria; as outras só aparecem quando a pessoa pede.</summary>
    private void MostrarTudo(bool tudo, bool guardar)
    {
        _tudo = tudo;
        var n = 0;
        foreach (var (botao, _) in _abas.Values) botao.Visibility = tudo || n++ < _basicas ? Visibility.Visible : Visibility.Collapsed;
        _mais.Content = tudo ? "Menos opções" : "Opções avançadas";
        if (!tudo && _nome.Length > 0 && _abas.Keys.ToList().IndexOf(_nome) >= _basicas) Abrir("Personagem");
        if (guardar) _contexto.Mudar(_contexto.Configuracao with { Personagem = _contexto.Configuracao.Personagem with { Avancado = tudo } });
    }

    private async void Ligar()
    {
        if (_ligando) return;
        _ligando = true;
        try
        {
            await Task.Run(_contexto.Iniciar); // abrir o microfone pode demorar
            _semMicrofone = "";
        }
        catch (ErroDoMotorException erro)
        {
            _semMicrofone = erro.Message;
        }
        finally
        {
            _ligando = false;
        }
    }

    private void MostrarMicrofone(Painel painel, bool tem)
    {
        var ligado = _contexto.Sessao.Ligada;
        if (tem && !ligado && !_tentouLigar && !_contexto.MicrofoneDispensado && _contexto.Configuracao.Personagem.LigarMicrofone)
        {
            _tentouLigar = true;
            Ligar();
        }
        _microfone.Content = ligado ? "Desligar o microfone" : "Ligar o microfone";
        _microfone.IsEnabled = !_ligando;
        _ouvindo.Text = ligado ? painel.Captura.Estado == EstadoDaCaptura.Pausada ? "Microfone pausado" : painel.Ultimo.Voz ? "Ouvindo a sua voz" : "Microfone ligado"
            : _ligando ? "Ligando o microfone" : _semMicrofone.Length > 0 ? _semMicrofone : "Microfone desligado";
    }

    private void AoMudar()
    {
        // Sem personagem, só as abas que não dependem dele têm o que mostrar.
        var tem = _oficina.Atual is not null;
        foreach (var (nome, aba) in _abas) aba.Botao.IsEnabled = tem || nome is "Personagem" or "Saída" or "Desempenho";
        if (!_abas[_nome].Botao.IsEnabled)
        {
            Abrir("Personagem");
            return;
        }
        _conteudo.Child = (UIElement)_aberta!;
        _aberta!.Atualizar();
        (_desfazer.IsEnabled, _refazer.IsEnabled, _simular.IsEnabled) = (_oficina.PodeDesfazer, _oficina.PodeRefazer, tem);
    }

    private void AoTeclar(object sender, KeyEventArgs e)
    {
        // Dentro de um texto, Ctrl+Z desfaz o texto.
        if (Keyboard.Modifiers is not (ModifierKeys.Control or (ModifierKeys.Control | ModifierKeys.Shift)) || Keyboard.FocusedElement is TextBox { CanUndo: true }) return;
        if (e.Key == Key.Y || (e.Key == Key.Z && Keyboard.Modifiers != ModifierKeys.Control)) _oficina.Refazer();
        else if (e.Key == Key.Z) _oficina.Desfazer();
        else if (e.Key == Key.S) _oficina.SalvarJa();
        else return;
        e.Handled = true;
    }

    public void Atualizar(Painel painel)
    {
        if (!ReferenceEquals(_contexto.PngTube.Oficina, _oficina))
        {
            if (Content is not TextBlock)
                Content = new TextBlock { Text = $"O PNGTube parou: {_contexto.PngTube.Falha ?? "ele foi desligado"}. A análise de voz continua. Desligue e ligue a expansão nas Configurações.", Style = Campos.Estilo("Fraco") };
            return;
        }
        _previa.Atualizar();
        if (DateTime.Now - _ultima < TimeSpan.FromMilliseconds(200)) return;
        _ultima = DateTime.Now;
        _b.Painel = painel;
        _aberta?.Passar();
        MostrarMicrofone(painel, _oficina.Atual is not null);
        var d = _oficina.Modulo.Desenho();
        var tem = _oficina.Atual is not null;
        _salvo.Text = !tem ? "" : _oficina.Salvando ? "Salvando…" : "Tudo salvo";
        var expressao = _oficina.Atual?.Expressoes.Achar(d.Expressao)?.Nome;
        _agora.Text = !tem ? "" : $"Boca: {Nomes.Bocas[(int)d.Boca].Nome}" + (expressao is null ? "" : $", {expressao}");
        _ritmo.Text = !tem ? "" : $"{d.PorSegundo:0} por segundo, {d.DesenhoMs:0.0} ms cada" + (d.UsaPlaca ? "" : ", sem placa");
        _parar.Visibility = _oficina.Testando is null ? Visibility.Collapsed : Visibility.Visible;
        _simular.Content = _oficina.Simulando ? "Parar a simulação" : "Simular fala";
        var velho = _contexto.Configuracao.Personagem.NoObs && _contexto.TemPlugin && _contexto.EstadoDoPlugin() == EstadoDoPlugin.Desatualizado;
        _plugin.Visibility = velho ? Visibility.Visible : Visibility.Collapsed;
        _aviso.Text = _oficina.Aviso ?? (_oficina.Simulando ? "Fala simulada" : velho ? "O plugin do OBS é antigo. Feche o OBS e atualize." : "");
        _aviso.Visibility = _aviso.Text.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
    }
}
