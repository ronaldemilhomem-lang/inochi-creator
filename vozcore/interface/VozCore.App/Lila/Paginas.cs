using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using VozCore.Nucleo;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

/// <summary>Os lugares para onde as telas da Lila levam.</summary>
internal sealed record Caminhos(Action Menu, Action Estudio, Action Criar, Action Microfone, Action Palavras, Action Obs, Action<string> Tela, Action<string> Editor);

/// <summary>A primeira tela: continuar com o personagem ou escolher uma das quatro tarefas.</summary>
internal sealed class MenuInicial : Pagina
{
    private readonly Contexto _contexto;
    private readonly TextBlock _estado = Letra("", 24);

    /// <param name="personagem">O nome do que está em uso; nulo se nenhum.</param>
    public MenuInicial(Contexto contexto, Caminhos ir, string? personagem)
    {
        _contexto = contexto;
        var frase = personagem is null ? "Vamos começar!" : $"Continuar com {(personagem == "Lila" ? "a Lila" : personagem)}";
        var titulo = Titulo(frase, Math.Clamp(48 * 23.0 / frase.Length, 30, 48)); // um nome comprido cabe com letra menor
        (titulo.TextWrapping, titulo.TextTrimming, titulo.ToolTip) = (TextWrapping.NoWrap, TextTrimming.CharacterEllipsis, titulo.Text);
        var estudio = Botao("Abrir estúdio", ir.Estudio, true);
        (estudio.Padding, estudio.HorizontalAlignment, estudio.Width) = (new(30, 12, 30, 12), HorizontalAlignment.Left, 480);
        var rotulo = Letra("Abrir estúdio", 36);
        rotulo.Foreground = Brushes.White;
        estudio.Content = new StackPanel
        {
            Orientation = Orientation.Horizontal,
            Children = { new System.Windows.Shapes.Path { Data = Geometry.Parse("M0,0 L26,17 0,34 Z"), Fill = Brushes.White, VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 0, 18, 0) }, rotulo },
        };
        _estado.VerticalAlignment = VerticalAlignment.Center;
        var esquerda = Pilha(titulo, new StackPanel
        {
            Orientation = Orientation.Horizontal, Margin = new(0, 10, 0, 18),
            Children = { new Icone { Desenho = Recurso("IconeMicrofone"), Traco = (Brush)Recurso("Texto"), Width = 32, Height = 32, Margin = new(0, 0, 10, 0) }, _estado },
        }, estudio);
        (esquerda.VerticalAlignment, esquerda.Margin) = (VerticalAlignment.Center, new(44, 0, 0, 0));

        var topo = new Grid();
        topo.ColumnDefinitions.Add(new ColumnDefinition { Width = new(700) });
        topo.ColumnDefinitions.Add(new ColumnDefinition());
        topo.Children.Add(esquerda);
        var enfeites = new Canvas { IsHitTestVisible = false };
        foreach (var (texto, x, y) in new[] { ("♪", 26, 20), ("✦", 440, 34), ("♫", 455, 180) })
        {
            var t = new TextBlock { Text = texto, FontSize = 42, FontFamily = new("Segoe UI Symbol"), Foreground = Tinta("#CF5300") };
            Canvas.SetLeft(t, x);
            Canvas.SetTop(t, y);
            enfeites.Children.Add(t);
        }
        var lila = new Image { Source = Desenho, VerticalAlignment = VerticalAlignment.Bottom, Margin = new(20, 6, 40, 0) };
        AutomationProperties.SetName(lila, "Lila, a mascote do VozCore, acenando");
        Grid.SetColumn(enfeites, 1);
        Grid.SetColumn(lila, 1);
        topo.Children.Add(enfeites);
        topo.Children.Add(lila);

        var tarefas = new UniformGrid { Rows = 2, Columns = 2 };
        foreach (var (nome, fazer, cor, arte) in new[]
        {
            ("Testar microfone", ir.Microfone, "#D3F7D9", "microfone"), ("Criar personagem", ir.Criar, "#EFD5FD", "personagem"),
            ("Palavras e voz", ir.Palavras, "#FFECB0", "palavra"), ("Configurar OBS", ir.Obs, "#BEEBFF", "obs"),
        }) tarefas.Children.Add(Tarefa(nome, fazer, cor, arte));

        var tudo = new Grid { Width = 1200, Height = 628 };
        foreach (var altura in new[] { 302, 74, 252 }) tudo.RowDefinitions.Add(new RowDefinition { Height = new(altura) });
        var pergunta = Letra("O que você quer fazer?", 34);
        (pergunta.VerticalAlignment, pergunta.Margin) = (VerticalAlignment.Center, new(16, 0, 0, 0));
        var faixa = new Border { CornerRadius = new(28), Margin = new(4, 0, 4, 0), Background = Tinta(Pessego), Child = topo };
        foreach (var (e, linha) in new (UIElement, int)[] { (faixa, 0), (pergunta, 1), (tarefas, 2) })
        {
            Grid.SetRow(e, linha);
            tudo.Children.Add(e);
        }
        MinHeight = 352;
        Content = new Viewbox { Child = tudo };
    }

    private static ImageSource? _desenho;
    private static ImageSource Desenho => _desenho ??= DesenhoDaLila.Falando;

    private static Button Tarefa(string nome, Action fazer, string cor, string arte)
    {
        var b = Botao(nome, fazer, cor: cor);
        (b.Padding, b.Margin, b.BorderThickness, b.HorizontalContentAlignment) = (new(12, 2, 20, 2), new(4), new(0), HorizontalAlignment.Stretch);
        var d = new DockPanel();
        var figura = new Image { Source = Arte(arte), Width = 148, Height = 104 };
        var seta = Letra("›", 48);
        DockPanel.SetDock(figura, Dock.Left);
        DockPanel.SetDock(seta, Dock.Right);
        var texto = Letra(nome, 32);
        texto.VerticalAlignment = VerticalAlignment.Center;
        texto.Margin = new(14, 0, 8, 0);
        d.Children.Add(figura);
        d.Children.Add(seta);
        d.Children.Add(texto);
        b.Content = d;
        return b;
    }

    public override void Atualizar(Painel p) => _estado.Text = Textos.Estado(_contexto.Sessao, p.Captura);
}

/// <summary>Um assunto só, em um quadro no meio.</summary>
internal abstract class PaginaDeQuadro : Pagina
{
    protected StackPanel Itens { get; }

    protected PaginaDeQuadro(string cor, string titulo, string dica)
    {
        Itens = Pilha(Titulo(titulo), Nota(dica, 15).Com(0, 4, 0, 16));
        MinHeight = 300;
        var q = Quadro(cor, new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = Itens }, 26);
        q.MaxWidth = 920;
        Content = q;
    }

    protected void Por(params UIElement[] itens)
    {
        foreach (var i in itens) Itens.Children.Add(i);
    }
}

internal sealed class PaginaDoMicrofone : PaginaDeQuadro
{
    private readonly Contexto _contexto;
    private readonly TextBlock _estado = Letra("", 20), _dica = Nota("", 16);
    private readonly Barra _medidor = new() { Height = 18, Margin = new(0, 14, 0, 14) };
    private readonly Button _ligar;

    public PaginaDoMicrofone(Contexto contexto, Caminhos ir, Action alternar) : base(Menta, "Testar microfone", "Ligue o microfone e fale uma frase. A barra acompanha o volume da sua voz.")
    {
        _contexto = contexto;
        _ligar = Botao("Ligar microfone", alternar, true);
        Por(_estado, _medidor, _dica, Fila(_ligar, Botao("Escolher microfone", () => ir.Tela("Configurações")), Botao("Análise detalhada", () => ir.Tela("Início")), Botao("Abrir estúdio", ir.Estudio)).Com(0, 16));
    }

    public override void Atualizar(Painel p)
    {
        var ligada = _contexto.Sessao.Ligada;
        var medindo = ligada && p.Preenchidos > 0 && p.Captura.Estado == EstadoDaCaptura.Ativa;
        var alto = medindo && p.Ultimo.Saturacao != Saturacao.Nenhuma;
        _estado.Text = Textos.Estado(_contexto.Sessao, p.Captura);
        Rotular(_ligar, ligada ? "Desligar microfone" : "Ligar microfone");
        _medidor.Mostrar(medindo ? 1 + p.Ultimo.RmsDbfs / 60 : 0, alto);
        var ajuda = Textos.Ajuda(_contexto.Sessao, p.Captura, calado: false);
        _dica.Text = !ligada ? "Você também pode usar F5 para ligar ou desligar." : ajuda.Length > 0 ? ajuda : alto ? "O som está estourando. Afaste um pouco o microfone." : medindo && p.Ultimo.Voz ? "Estou ouvindo a sua voz!" : "Aguardando a sua voz…";
    }
}

internal sealed class PaginaDeAjuda : PaginaDeQuadro
{
    public PaginaDeAjuda(Caminhos ir) : base(Creme, "Primeiros passos", "Comece por aqui, na ordem. O botão Menu inicial, no alto, sempre volta.")
    {
        foreach (var (nome, fazer, cor) in new[]
        {
            ("1. Testar meu microfone", ir.Microfone, "#D3F7D9"), ("2. Abrir o estúdio e simular a fala", ir.Estudio, Pessego), ("3. Usar minhas imagens PNG", ir.Criar, "#EFD5FD"),
            ("4. Ensinar palavras com a sua voz", ir.Palavras, "#FFECB0"), ("5. Mostrar o personagem no OBS", ir.Obs, "#BEEBFF"),
        })
        {
            var b = Botao(nome, fazer, cor: cor);
            b.HorizontalContentAlignment = HorizontalAlignment.Left;
            Por(b.Com(0, 0, 0, 8));
        }
        Por(Nota("F5 liga e desliga o microfone. F6 pausa e continua. F1 abre Sobre. Ctrl+1 a Ctrl+9 abrem as telas completas.").Com(0, 8, 0, 12),
            Fila(Botao("Todas as telas", () => ir.Tela("Início")), Botao("Sobre o VozCore", () => ir.Tela("Sobre"))));
    }
}

internal sealed class PaginaDoObs : PaginaDeQuadro
{
    private readonly Contexto _contexto;
    private readonly TextBlock _plugin = Letra("", 16);
    private readonly Button _instalar;
    private DateTime _visto;

    public PaginaDoObs(Contexto contexto, Caminhos ir) : base(Azul, "Configurar OBS", "Escolha o que quer mostrar. O estúdio também funciona sem o OBS.")
    {
        _contexto = contexto;
        _instalar = Botao("Instalar o plugin do OBS", () =>
        {
            contexto.InstalarPlugin(Window.GetWindow(this));
            _visto = default;
        }, true);
        Por(Letra("Mostrar o personagem", 20).Com(0, 0, 0, 6),
            Nota("1. Feche o OBS e instale o plugin aqui.\n2. No estúdio, escolha o personagem.\n3. Abra o OBS. Em Fontes, clique em + e escolha “Personagem do VozCore”.", 15),
            _plugin.Com(0, 10, 0, 10), Fila(_instalar, Botao("Tamanho e qualidade", () => ir.Editor("Saída")), Botao("Abrir estúdio", ir.Estudio)),
            Letra("Mostrar o volume ou controlar cenas", 20).Com(0, 14, 0, 6),
            Nota("Para mostrar o volume, use a fonte “Indicador do VozCore”. Para trocar cenas com a voz, ligue o WebSocket do OBS e copie a senha para a integração.", 15).Com(0, 0, 0, 10),
            Fila(Botao("Abrir integração OBS", () => ir.Tela("Integração OBS"))));
    }

    public override void Atualizar(Painel p)
    {
        if (DateTime.Now - _visto < TimeSpan.FromSeconds(1)) return;
        _visto = DateTime.Now;
        var estado = _contexto.EstadoDoPlugin();
        _instalar.Mostrar(_contexto.TemPlugin && estado is EstadoDoPlugin.Desatualizado or EstadoDoPlugin.NaoInstalado && ObsInstalado.Achar() is not null);
        Rotular(_instalar, estado == EstadoDoPlugin.Desatualizado ? "Atualizar o plugin do OBS" : "Instalar o plugin do OBS");
        _plugin.Text = ObsInstalado.Achar() is null ? "Não encontrei o OBS neste computador." : !_contexto.TemPlugin ? "Esta cópia do VozCore veio sem o plugin."
            : estado switch { EstadoDoPlugin.Instalado => "O plugin está instalado.", EstadoDoPlugin.Desatualizado => "O plugin é de outra versão. Feche o OBS e atualize.", _ => "O plugin ainda não está instalado." };
    }
}
