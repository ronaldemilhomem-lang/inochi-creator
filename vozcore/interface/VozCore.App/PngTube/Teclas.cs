using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Threading;
using VozCore.Nucleo;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>
/// Avisa quando uma das teclas que o personagem espera é apertada, mesmo com outro programa na
/// frente. Só pergunta ao Windows por essas teclas, não guarda nada, e o outro programa também
/// recebe a tecla.
/// </summary>
internal sealed partial class TeclasDoPersonagem : IDisposable
{
    public const int Ctrl = 256, Shift = 512, Alt = 1024;

    // Fora da janela: enquanto ela lê imagens ou o jogo ocupa o processador, um toque curto se perderia.
    private readonly Thread _vigia;
    private readonly ManualResetEventSlim _ha = new();
    private readonly Dispatcher _janela = Dispatcher.CurrentDispatcher;
    private readonly HashSet<int> _embaixo = [];
    private volatile int[] _teclas = [];
    private int[]? _vistas;
    private Action<int>? _apertou;
    private volatile bool _acabou;

    public TeclasDoPersonagem()
    {
        _vigia = new Thread(Vigiar) { IsBackground = true, Name = "Teclas do personagem", Priority = ThreadPriority.AboveNormal };
        _vigia.Start();
    }

    [LibraryImport("user32.dll")]
    private static partial short GetAsyncKeyState(int tecla);

    /// <summary>Sem nenhuma tecla, não gasta nada. Avisa na thread da janela.</summary>
    public void Olhar(IReadOnlyList<int> teclas, Action<int> apertou)
    {
        _apertou = apertou;
        if (_acabou || teclas.SequenceEqual(_teclas)) return;
        _teclas = [.. teclas];
        if (teclas.Count > 0) _ha.Set();
        else _ha.Reset();
    }

    private void Vigiar()
    {
        while (!_acabou)
        {
            _ha.Wait();
            Conferir(_teclas);
            Thread.Sleep(10);
        }
    }

    private static bool Embaixo(int tecla) => GetAsyncKeyState(tecla) < 0;

    private void Conferir(int[] teclas)
    {
        if (EscolhaDeTecla.Escolhendo)
        {
            _vistas = null;
            return;
        }
        // O Windows lembra de um toque antigo: ele não pode disparar a tecla que acabou de entrar.
        var esquecer = !ReferenceEquals(teclas, _vistas);
        _vistas = teclas;
        var juntas = (Embaixo(0x11) ? Ctrl : 0) + (Embaixo(0x10) ? Shift : 0) + (Embaixo(0x12) ? Alt : 0);
        foreach (var t in teclas)
        {
            // O bit baixo conta um toque rápido, que começou e acabou entre duas perguntas.
            var estado = GetAsyncKeyState(t & 0xFF);
            var agora = (estado < 0 || (estado & 1) != 0) && (t & ~0xFF) == juntas;
            if (!agora) _embaixo.Remove(t);
            else if (_embaixo.Add(t) && !esquecer) _janela.BeginInvoke(DispatcherPriority.Send, () => Avisar(t));
        }
    }

    private void Avisar(int tecla)
    {
        // Quem escreve em um campo daqui não está chamando reação nenhuma.
        if (_acabou || (DoTexto(tecla) && Keyboard.FocusedElement is System.Windows.Controls.Primitives.TextBoxBase or PasswordBox)) return;
        _apertou?.Invoke(tecla);
    }

    public void Dispose()
    {
        _acabou = true;
        _ha.Set(); // e a thread acaba sozinha
    }

    public static string Nome(int tecla)
    {
        if (tecla == 0) return "nenhuma";
        var k = KeyInterop.KeyFromVirtualKey(tecla & 0xFF);
        var nome = k switch
        {
            >= Key.D0 and <= Key.D9 => ((char)('0' + (k - Key.D0))).ToString(),
            >= Key.NumPad0 and <= Key.NumPad9 => $"{k - Key.NumPad0} do teclado numérico",
            Key.Space => "Espaço", Key.Return => "Enter", Key.Back => "Backspace", Key.Prior => "Page Up", Key.Next => "Page Down", Key.Home => "Home", Key.End => "End",
            Key.Left => "Seta para a esquerda", Key.Right => "Seta para a direita", Key.Up => "Seta para cima", Key.Down => "Seta para baixo",
            Key.Add => "+ do teclado numérico", Key.Subtract => "- do teclado numérico", Key.Multiply => "* do teclado numérico", Key.Divide => "/ do teclado numérico",
            Key.None => $"tecla {tecla & 0xFF}",
            _ => k.ToString(),
        };
        return $"{((tecla & Ctrl) != 0 ? "Ctrl+" : "")}{((tecla & Alt) != 0 ? "Alt+" : "")}{((tecla & Shift) != 0 ? "Shift+" : "")}{nome}";
    }

    /// <summary>Escreve, apaga ou anda dentro de um campo de texto.</summary>
    private static bool DoTexto(int tecla) => (tecla & (Ctrl | Alt)) == 0 && KeyInterop.KeyFromVirtualKey(tecla & 0xFF) is not (>= Key.F1 and <= Key.F24);

    /// <summary>Também escreve em outros programas, então dispararia sem querer.</summary>
    public static bool DeEscrever(int tecla) => (tecla & (Ctrl | Alt)) == 0 && KeyInterop.KeyFromVirtualKey(tecla & 0xFF) is (>= Key.D0 and <= Key.Z) or Key.Space or Key.Return or Key.Back or Key.Tab or (>= Key.OemSemicolon and <= Key.Oem102);
}

internal static class PersonagemEmUso
{
    /// <summary>O programa abre com o mesmo personagem, na mesma tela, da próxima vez.</summary>
    public static void Lembrar(this Contexto c, Oficina oficina) => c.Mudar(c.Configuracao with { Personagem = oficina.Lembrar(c.Configuracao.Personagem) });
}

/// <summary>Leva ao personagem em uso o que não vem da voz: as teclas e o perfil escolhido.</summary>
internal sealed class CuidadoDoPersonagem : IDisposable
{
    private readonly Contexto _contexto;
    private readonly Oficina _oficina;
    private readonly Func<bool> _editando;
    private readonly TeclasDoPersonagem _teclas = new();

    /// <param name="editando">Enquanto vale, as teclas não trocam de personagem.</param>
    public CuidadoDoPersonagem(Contexto contexto, Oficina oficina, Func<bool> editando)
    {
        (_contexto, _oficina, _editando) = (contexto, oficina, editando);
        contexto.PerfilMudou += LevarOPerfil;
        contexto.ConfiguracaoMudou += Olhar;
        oficina.Mudou += Olhar;
        LevarOPerfil();
        Olhar();
    }

    private void LevarOPerfil() => _oficina.Perfil = _contexto.Sessao.Perfil?.Nome;

    private void Olhar() => _teclas.Olhar([.. Oficina.Teclas(_oficina.Atual).Concat(_contexto.Configuracao.Personagem.TeclasDeTroca).Distinct()], Apertar);

    internal void Apertar(int tecla)
    {
        // A expansão pode ter parado entre uma tecla e outra.
        if (!ReferenceEquals(_contexto.PngTube.Oficina, _oficina)) return;
        var o = _contexto.Configuracao.Personagem;
        var alvo = o.Teclas.FirstOrDefault(t => t.Value == tecla && _oficina.Estante.Existe(t.Key)).Key;
        if (alvo is null && o.TeclaDoProximo != tecla)
        {
            _oficina.Apertar(tecla);
            return;
        }
        if (_editando()) return;
        if (!(alvo is null ? _oficina.TrocarParaOProximo() : _oficina.TrocarPara(alvo))) return;
        try
        {
            _contexto.Lembrar(_oficina);
        }
        catch (ErroDoBancoException)
        {
            // Já trocou. Só não vai lembrar na próxima vez, e isso não vale uma janela por cima da transmissão.
        }
    }

    public void Dispose()
    {
        _contexto.PerfilMudou -= LevarOPerfil;
        _contexto.ConfiguracaoMudou -= Olhar;
        _oficina.Mudou -= Olhar;
        _teclas.Dispose();
    }
}

/// <summary>Um botão que espera a próxima tecla.</summary>
internal sealed class EscolhaDeTecla : Button
{
    private readonly Action<int> _escolher;
    private readonly bool _curto;
    private int _tecla;
    private bool _esperando;

    /// <summary>Enquanto a pessoa escolhe, as teclas não fazem mais nada no programa.</summary>
    public static bool Escolhendo { get => _escolhendo; private set => _escolhendo = value; }
    private static volatile bool _escolhendo;

    /// <param name="curto">Para um lugar estreito.</param>
    public EscolhaDeTecla(string nome, Action<int> escolher, bool curto = false)
    {
        (_escolher, _curto) = (escolher, curto);
        Style = Campos.Estilo("BotaoComum");
        (HorizontalContentAlignment, VerticalContentAlignment) = (HorizontalAlignment.Center, VerticalAlignment.Center);
        AutomationProperties.SetHelpText(this, "Aperte para escolher outra tecla");
        AutomationProperties.SetName(this, nome);
        Click += (_, _) => Esperar(true);
        LostKeyboardFocus += (_, _) => Esperar(false);
        IsVisibleChanged += (_, _) => Esperar(false);
    }

    public void Mostrar(int tecla)
    {
        _tecla = tecla;
        if (!_esperando) Escrever(tecla == 0 ? _curto ? "Tecla" : "Escolher a tecla" : TeclasDoPersonagem.Nome(tecla));
    }

    private void Escrever(string texto)
    {
        Content = _curto ? new TextBlock { Text = texto, FontSize = 13, TextTrimming = TextTrimming.CharacterEllipsis } : texto;
        if (_curto) ToolTip = _tecla == 0 ? "Escolher uma tecla" : $"{TeclasDoPersonagem.Nome(_tecla)}. Toque para trocar.";
        AutomationProperties.SetItemStatus(this, texto);
    }

    private void Esperar(bool sim)
    {
        if (sim == _esperando) return;
        _esperando = Escolhendo = sim;
        if (sim) Escrever(_curto ? "Aperte…" : "Aperte a tecla. Esc desiste.");
        else Mostrar(_tecla);
    }

    protected override void OnPreviewKeyDown(KeyEventArgs e)
    {
        base.OnPreviewKeyDown(e);
        if (!_esperando) return;
        e.Handled = true;
        if (e.IsRepeat) return; // o Enter que abriu a escolha ainda está embaixo
        var k = Qual(e);
        if (k is Key.LeftCtrl or Key.RightCtrl or Key.LeftShift or Key.RightShift or Key.LeftAlt or Key.RightAlt or Key.LWin or Key.RWin) return;
        Esperar(false);
        if (k != Key.Escape && Numero(e) is > 0 and var n) _escolher(n);
    }

    private static Key Qual(KeyEventArgs e) => e.Key == Key.System ? e.SystemKey : e.Key;

    /// <summary>A tecla com Ctrl, Shift e Alt, como fica no personagem; zero se ela não serve.</summary>
    public static int Numero(KeyEventArgs e)
    {
        var m = Keyboard.Modifiers;
        var v = KeyInterop.VirtualKeyFromKey(Qual(e));
        return v is <= 0 or >= 256 ? 0 : v + (m.HasFlag(ModifierKeys.Control) ? TeclasDoPersonagem.Ctrl : 0) + (m.HasFlag(ModifierKeys.Shift) ? TeclasDoPersonagem.Shift : 0) + (m.HasFlag(ModifierKeys.Alt) ? TeclasDoPersonagem.Alt : 0);
    }
}

/// <summary>A tecla do botão de uma reação, e o × que a tira.</summary>
internal sealed class TeclaDaReacao : DockPanel
{
    private readonly EscolhaDeTecla _escolha;
    private readonly Button _tirar;

    public TeclaDaReacao(string nome, Action<int> escolher, bool curto = false)
    {
        _escolha = new("Tecla de " + nome, escolher, curto);
        _tirar = new Button { Content = "×", Style = Campos.Estilo("BotaoComum"), Padding = new(curto ? 7 : 10, 4, curto ? 7 : 10, 4), Margin = new(4, 0, 0, 0), HorizontalContentAlignment = HorizontalAlignment.Center, VerticalContentAlignment = VerticalAlignment.Center, ToolTip = "Tirar a tecla" };
        if (curto) _escolha.Padding = new(8, 4, 8, 4);
        AutomationProperties.SetName(_tirar, "Tirar a tecla de " + nome);
        _tirar.Click += (_, _) => escolher(0);
        SetDock(_tirar, Dock.Right);
        Children.Add(_tirar);
        Children.Add(_escolha);
    }

    public void Mostrar(int tecla)
    {
        _escolha.Mostrar(tecla);
        _tirar.Visibility = tecla > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    /// <summary>Para o teclado não perder o lugar quando a lista é refeita.</summary>
    public void Focar() => _escolha.Focus();

    /// <summary>Uma tecla é de uma reação só: se outra a usa, pergunta antes de tirar dela.</summary>
    public static bool PodeUsar(Window? janela, Contexto contexto, Personagem p, string idDaExpressao, int tecla)
    {
        if (tecla > 0 && contexto.Configuracao.Personagem.TeclasDeTroca.Contains(tecla))
        {
            Dialogo.Avisar(janela, "Esta tecla troca de personagem", $"Escolha outra, ou tire {TeclasDoPersonagem.Nome(tecla)} do personagem no Estúdio, em “Trocar de personagem”.");
            return false;
        }
        return tecla == 0 || p.Expressoes.FirstOrDefault(e => e.Id != idDaExpressao && e.Tecla == tecla) is not { } outra
        || Dialogo.Confirmar(janela, "Esta tecla já está em uso", $"{TeclasDoPersonagem.Nome(tecla)} já troca para “{outra.Nome}”. Se usar aqui, “{outra.Nome}” fica sem tecla.", "Usar aqui");
    }

    /// <summary>Uma tecla que troca de personagem não serve também a uma reação: se alguém a usa, pergunta.</summary>
    /// <param name="id">O personagem; nulo é a tecla do próximo.</param>
    public static bool PodeTrocar(Window? janela, Contexto contexto, Oficina oficina, string? id, int tecla)
    {
        if (tecla == 0) return true;
        var o = contexto.Configuracao.Personagem;
        var nome = TeclasDoPersonagem.Nome(tecla);
        var dono = o.TeclaDoProximo == tecla ? id is null ? null : "“Próximo personagem”"
            : o.Teclas.FirstOrDefault(t => t.Value == tecla && t.Key != id).Key is { } outro && oficina.Estante.Listar().FirstOrDefault(r => r.Id == outro) is { } r ? $"“{r.Nome}”" : null;
        if (dono is not null) return Dialogo.Confirmar(janela, "Esta tecla já está em uso", $"{nome} já é de {dono}. Se usar aqui, {dono} fica sem tecla.", "Usar aqui");
        return oficina.Estante.QuemUsa(tecla, oficina.Atual) is not var (personagem, reacao)
            || Dialogo.Confirmar(janela, "Esta tecla já está em uso", $"{nome} já é de {(reacao.Length > 0 ? $"“{reacao}”" : "uma condição")}, em “{personagem}”. Se usar aqui, ela só troca de personagem.", "Usar aqui");
    }

    /// <summary>O que pode surpreender nesta tecla; vazio se nada.</summary>
    public static string Aviso(Contexto contexto, Personagem p, int tecla)
    {
        if (tecla == 0) return "";
        var nome = TeclasDoPersonagem.Nome(tecla);
        if (contexto.Configuracao.Personagem.TeclasDeTroca.Contains(tecla)) return $"{nome} troca de personagem, então não chama esta reação. Escolha outra.";
        if (TeclasDoPersonagem.DeEscrever(tecla)) return $"{nome} também escreve: a reação vai trocar enquanto você digita. Prefira F1 a F12, ou junte Ctrl ou Alt.";
        var outra = p.Expressoes.FirstOrDefault(e => new[] { e.Comecar, e.Terminar }.OfType<Condicao>().SelectMany(c => c.Partes).Any(c => c.Tipo == TipoDeCondicao.Tecla && c.Tecla == tecla));
        return outra is null ? "" : $"{nome} também está nas condições de “{outra.Nome}”. As duas coisas vão acontecer.";
    }
}
