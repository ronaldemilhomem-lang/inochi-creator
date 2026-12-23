using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using VozCore.Nucleo;

namespace VozCore.App;

/// <summary>Desenho de 24 por 24 em traço, que acompanha o tamanho do controle.</summary>
public sealed class Icone : FrameworkElement
{
    public static readonly DependencyProperty DesenhoProperty = DependencyProperty.Register(
        nameof(Desenho), typeof(object), typeof(Icone), new FrameworkPropertyMetadata(null, FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty TracoProperty = DependencyProperty.Register(
        nameof(Traco), typeof(Brush), typeof(Icone), new FrameworkPropertyMetadata(null, FrameworkPropertyMetadataOptions.AffectsRender));

    public object? Desenho { get => GetValue(DesenhoProperty); set => SetValue(DesenhoProperty, value); }
    public Brush? Traco { get => (Brush?)GetValue(TracoProperty); set => SetValue(TracoProperty, value); }

    protected override void OnRender(DrawingContext dc)
    {
        if (Desenho is not Geometry g) return;
        var escala = Math.Min(ActualWidth, ActualHeight) / 24;
        dc.PushTransform(new ScaleTransform(escala, escala));
        dc.DrawGeometry(null, new Pen(Traco, 2)
        {
            StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round, LineJoin = PenLineJoin.Round,
        }, g);
        dc.Pop();
    }
}

/// <summary>Base dos gráficos: guarda o painel e redesenha quando ele muda.</summary>
public abstract class Grafico : FrameworkElement
{
    protected static readonly Brush Roxo = Pincel(0xFF, 0xC0, 0x66, 0xFF);
    protected static readonly Brush RoxoSuave = Pincel(0x70, 0x8E, 0x35, 0xD6);
    protected static readonly Brush Texto = Pincel(0xFF, 0xBB, 0xA8, 0xD6);
    protected static readonly Pen Grade = Caneta(Pincel(0x50, 0x7A, 0x52, 0xA8), 1);
    protected static readonly Pen Linha = Caneta(Roxo, 1.6);
    private static readonly Typeface Letra = new("Segoe UI");
    private long _desenhado = -1;

    protected Painel? Dados { get; private set; }
    protected float Px => (float)VisualTreeHelper.GetDpi(this).PixelsPerDip;

    protected Grafico()
    {
        ClipToBounds = true;
        SnapsToDevicePixels = true;
    }

    /// <summary>Não faz nada se não chegou som novo.</summary>
    public void Mostrar(Painel dados)
    {
        if (ReferenceEquals(Dados, dados) && _desenhado == dados.Total) return;
        (Dados, _desenhado) = (dados, dados.Total);
        Preparar(dados);
        InvalidateVisual();
    }

    protected virtual void Preparar(Painel dados) { }

    protected override Size MeasureOverride(Size disponivel) => new(0, 0);

    protected static SolidColorBrush Pincel(byte a, byte r, byte g, byte b)
    {
        var p = new SolidColorBrush(Color.FromArgb(a, r, g, b));
        p.Freeze();
        return p;
    }

    protected static Pen Caneta(Brush cor, double largura)
    {
        var p = new Pen(cor, largura) { LineJoin = PenLineJoin.Round };
        p.Freeze();
        return p;
    }

    private readonly Dictionary<string, FormattedText> _textos = [];

    /// <summary>Texto com o meio da altura em <paramref name="y"/> e o fim em <paramref name="direita"/>.</summary>
    protected void Rotulo(DrawingContext dc, string texto, double direita, double y)
    {
        if (!_textos.TryGetValue(texto, out var t))
            _textos[texto] = t = new FormattedText(texto, System.Globalization.CultureInfo.CurrentCulture,
                FlowDirection.LeftToRight, Letra, 11, Texto, Px);
        dc.DrawText(t, new Point(direita - t.Width, Math.Clamp(y - t.Height / 2, 0, Math.Max(0, ActualHeight - t.Height))));
    }
}

/// <summary>Forma de onda dos últimos <see cref="Segundos"/>.</summary>
public sealed class GraficoDaOnda : Grafico
{
    public double Segundos { get; set; } = 5;

    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth, h = ActualHeight, meio = h / 2;
        if (w < 2 || h < 2) return;
        for (var x = w; x > 0; x -= w / 10) dc.DrawLine(Grade, new Point(x, 0), new Point(x, h));
        dc.DrawLine(Linha, new Point(0, meio), new Point(w, meio));
        if (Dados is not { Preenchidos: > 1 } d) return;
        var quadros = (int)(Segundos * 100);
        var n = Math.Min(d.Preenchidos, quadros);
        // A altura acompanha o maior som visível, mas nunca passa de 20 vezes.
        var pico = 0.05f;
        for (var i = 0; i < n; i++) pico = Math.Max(pico, Math.Max(d.OndaMax[d.Posicao(i)], -d.OndaMin[d.Posicao(i)]));
        var escala = meio * 0.95 / pico;
        var desenho = new StreamGeometry();
        using (var c = desenho.Open())
        {
            double X(int idade) => w - idade * w / (quadros - 1);
            c.BeginFigure(new Point(X(0), meio - d.OndaMax[d.Posicao(0)] * escala - 0.5), true, true);
            for (var i = 1; i < n; i++) c.LineTo(new Point(X(i), meio - d.OndaMax[d.Posicao(i)] * escala - 0.5), false, false);
            for (var i = n - 1; i >= 0; i--) c.LineTo(new Point(X(i), meio - d.OndaMin[d.Posicao(i)] * escala + 0.5), false, false);
        }
        desenho.Freeze();
        dc.DrawGeometry(Roxo, null, desenho);
    }
}

public enum Medida { Volume, Tom }

/// <summary>Volume ou frequência vocal ao longo do tempo.</summary>
public sealed class GraficoDeLinha : Grafico
{
    public Medida Medida { get; set; }
    public bool Eixo { get; set; } = true;
    public double Segundos { get; set; } = 10;

    private static readonly (double Valor, string Texto)[] Niveis = [(-20, "-20"), (-40, "-40"), (-60, "-60")];
    private static readonly (double Valor, string Texto)[] Tons = [(100, "100"), (200, "200"), (400, "400")];

    private double Altura(double v) => Medida == Medida.Volume
        ? Math.Clamp(-v / 80, 0, 1) * ActualHeight
        : (1 - Math.Clamp(Math.Log2(Math.Max(v, 1) / 60) / Math.Log2(600.0 / 60), 0, 1)) * ActualHeight;

    protected override void OnRender(DrawingContext dc)
    {
        var margem = Eixo ? 34.0 : 0;
        double w = ActualWidth - margem, h = ActualHeight;
        if (w < 2 || h < 2) return;
        if (Eixo)
        {
            foreach (var (valor, texto) in Medida == Medida.Volume ? Niveis : Tons)
            {
                dc.DrawLine(Grade, new Point(margem, Altura(valor)), new Point(margem + w, Altura(valor)));
                Rotulo(dc, texto, margem - 6, Altura(valor));
            }
        }
        if (Dados is not { Preenchidos: > 1 } d) return;
        var quadros = (int)(Segundos * 100);
        var n = Math.Min(d.Preenchidos, quadros);
        var desenho = new StreamGeometry();
        using (var c = desenho.Open())
        {
            var aberto = false;
            for (var i = n - 1; i >= 0; i--)
            {
                var p = d.Posicao(i);
                var v = Medida == Medida.Volume ? d.RmsDbfs[p] : d.F0Hz[p];
                if (Medida == Medida.Tom && v <= 0) // sem vibração não há frequência: a linha se interrompe
                {
                    aberto = false;
                    continue;
                }
                var ponto = new Point(margem + w - i * w / (quadros - 1), Altura(v));
                if (aberto) c.LineTo(ponto, true, true);
                else c.BeginFigure(ponto, false, false);
                aberto = true;
            }
        }
        desenho.Freeze();
        dc.DrawGeometry(null, Linha, desenho);
    }
}

/// <summary>Espectro do último quadro, de 0 a 8 kHz.</summary>
public sealed class GraficoDoEspectro : Grafico
{
    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth, h = ActualHeight - 16;
        if (w < 2 || h < 2) return;
        for (var k = 0; k <= 8; k += 2)
        {
            dc.DrawLine(Grade, new Point(w * k / 8, 0), new Point(w * k / 8, h));
            Rotulo(dc, k == 0 ? "0" : $"{k} kHz", k == 0 ? 8 : w * k / 8 - (k == 8 ? 0 : -14), h + 9);
        }
        if (Dados is not { Preenchidos: > 0 } d) return;
        var inicio = d.Posicao(0) * Painel.Faixas;
        var desenho = new StreamGeometry();
        using (var c = desenho.Open())
        {
            c.BeginFigure(new Point(0, h), true, true);
            for (var f = 0; f < Painel.Faixas; f++)
                c.LineTo(new Point(w * f / (Painel.Faixas - 1), h * Math.Clamp(-(d.Espectro[inicio + f] + 10) / 90, 0, 1)), true, true);
            c.LineTo(new Point(w, h), false, false);
        }
        desenho.Freeze();
        dc.DrawGeometry(RoxoSuave, Linha, desenho);
    }
}

/// <summary>Frequência por tempo, dez segundos. Só pinta as colunas novas.</summary>
public sealed class Espectrograma : Grafico
{
    private const int Margem = 44;
    private static readonly int[] Cores = CriarCores();
    // Duas cópias lado a lado: qualquer janela de 1000 colunas é um pedaço contínuo.
    private readonly WriteableBitmap _imagem = new(Painel.Quadros * 2, Painel.Faixas, 96, 96, PixelFormats.Bgr32, null);
    private int[] _colunas = [];
    private long _pintados;

    public Espectrograma() => Limpar();

    private void Limpar()
    {
        var tudo = new int[Painel.Quadros * 2 * Painel.Faixas];
        Array.Fill(tudo, Cores[0]);
        _imagem.WritePixels(new Int32Rect(0, 0, Painel.Quadros * 2, Painel.Faixas), tudo, Painel.Quadros * 8, 0);
    }

    protected override void Preparar(Painel d)
    {
        if (d.Total < _pintados)
        {
            Limpar();
            _pintados = 0;
        }
        // Cada cópia para a imagem tem um custo fixo, então as colunas vizinhas vão juntas.
        for (var faltam = (int)Math.Min(d.Total - _pintados, d.Preenchidos); faltam > 0;)
        {
            var x = d.Posicao(faltam - 1);
            var n = Math.Min(faltam, Painel.Quadros - x);
            if (_colunas.Length < n * Painel.Faixas) _colunas = new int[n * Painel.Faixas];
            for (var c = 0; c < n; c++)
                for (var f = 0; f < Painel.Faixas; f++)
                    _colunas[(Painel.Faixas - 1 - f) * n + c] =
                        Cores[(int)Math.Clamp((d.Espectro[(x + c) * Painel.Faixas + f] + 90) * (255 / 75f), 0, 255)];
            _imagem.WritePixels(new Int32Rect(x, 0, n, Painel.Faixas), _colunas, n * 4, 0);
            _imagem.WritePixels(new Int32Rect(x + Painel.Quadros, 0, n, Painel.Faixas), _colunas, n * 4, 0);
            faltam -= n;
        }
        _pintados = d.Total;
    }

    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth - Margem, h = ActualHeight;
        if (w < 2 || h < 2) return;
        for (var k = 0; k <= 8; k += 2) Rotulo(dc, k == 0 ? "0 Hz" : $"{k} kHz", Margem - 6, h * (1 - k / 8.0));
        dc.PushClip(new RectangleGeometry(new Rect(Margem, 0, w, h)));
        var inicio = (Dados?.Total ?? 0) % Painel.Quadros;
        dc.DrawImage(_imagem, new Rect(Margem - inicio * w / Painel.Quadros, 0, w * 2, h));
        dc.Pop();
    }

    /// <summary>Do roxo escuro ao amarelo, com o brilho sempre crescente.</summary>
    private static int[] CriarCores()
    {
        (double R, double G, double B)[] pontos = [(22, 10, 38), (72, 20, 130), (170, 30, 150), (240, 90, 90), (255, 190, 70), (255, 250, 190)];
        var cores = new int[256];
        for (var i = 0; i < 256; i++)
        {
            var p = i / 255.0 * (pontos.Length - 1);
            var k = Math.Min((int)p, pontos.Length - 2);
            int Misturar(double a, double b) => (int)(a + (b - a) * (p - k));
            cores[i] = Misturar(pontos[k].R, pontos[k + 1].R) << 16 | Misturar(pontos[k].G, pontos[k + 1].G) << 8
                | Misturar(pontos[k].B, pontos[k + 1].B);
        }
        return cores;
    }
}

/// <summary>Barra de 0 a 1.</summary>
public sealed class Barra : FrameworkElement
{
    private static readonly Brush Fundo = Congelar(Color.FromRgb(0x3A, 0x24, 0x57));
    private static readonly Brush Verde = Congelar(Color.FromRgb(0x5F, 0xE5, 0x8A));
    private static readonly Brush Vermelho = Congelar(Color.FromRgb(0xFF, 0x82, 0x96));
    private double _valor;
    private bool _alerta;

    public Barra() => Height = 10;

    public void Mostrar(double valor, bool alerta = false)
    {
        valor = Math.Clamp(valor, 0, 1);
        if (Math.Abs(valor - _valor) < 0.002 && alerta == _alerta) return;
        (_valor, _alerta) = (valor, alerta);
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth, h = ActualHeight;
        dc.DrawRoundedRectangle(Fundo, null, new Rect(0, 0, w, h), h / 2, h / 2);
        if (_valor * w >= h) dc.DrawRoundedRectangle(_alerta ? Vermelho : Verde, null, new Rect(0, 0, _valor * w, h), h / 2, h / 2);
    }

    private static Brush Congelar(Color c)
    {
        var p = new SolidColorBrush(c);
        p.Freeze();
        return p;
    }
}
