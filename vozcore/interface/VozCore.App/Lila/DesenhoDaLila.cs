using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

/// <summary>A mascote: um desenho só, com a boca pintada por cima para cada vogal.</summary>
internal static class DesenhoDaLila
{
    public const int Largura = 1000, Altura = 800;

    private static readonly Brush Pele = Tinta("#FBDDD6"), Dentro = Tinta("#A43645"), Lingua = Tinta("#FF898E");
    private static readonly Pen Contorno = Caneta();

    private static Pen Caneta()
    {
        var p = new Pen(Tinta("#5E1A2C"), 4) { LineJoin = PenLineJoin.Round, StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
        p.Freeze();
        return p;
    }

    /// <param name="boca">Uma vogal; nula deixa o sorriso fechado do desenho.</param>
    public static DrawingGroup De(char? boca)
    {
        var g = new DrawingGroup();
        g.Children.Add(new ImageDrawing(Arte("lila"), new Rect(0, 0, Largura, Altura)));
        if (boca is not { } vogal) return g;
        // O rosto está um pouco inclinado; o centro é o do sorriso.
        var b = new DrawingGroup { Transform = new TransformGroup { Children = { new RotateTransform(11), new TranslateTransform(517, 512) } } };
        b.Children.Add(new GeometryDrawing(Pele, null, new EllipseGeometry(new Point(0, 0), 40, 15)));
        Geometry forma = vogal switch
        {
            'A' => Geometry.Parse("M-34,-13 Q0,-3 34,-13 C34,46 -34,46 -34,-13 Z"),
            'E' => Geometry.Parse("M-33,-11 Q0,-3 33,-11 C33,25 -33,25 -33,-11 Z"),
            'I' => Geometry.Parse("M-35,-9 Q0,-3 35,-9 C33,14 -33,14 -35,-9 Z"),
            'O' => new EllipseGeometry(new Point(0, 5), 16, 21),
            _ => new EllipseGeometry(new Point(0, 3), 9, 11),
        };
        var dentro = new DrawingGroup { ClipGeometry = forma, Children = { new GeometryDrawing(Dentro, null, forma) } };
        var fundo = forma.Bounds;
        if (vogal != 'I') dentro.Children.Add(new GeometryDrawing(Lingua, null, new EllipseGeometry(new Point(0, fundo.Bottom), fundo.Width * 0.36, fundo.Height * 0.34)));
        if (vogal is 'E' or 'I') dentro.Children.Add(new GeometryDrawing(Brushes.White, null, Geometry.Parse(vogal == 'E' ? "M-40,-14 H40 V-3 Q0,4 -40,-3 Z" : "M-40,-14 H40 V3 Q0,8 -40,3 Z")));
        b.Children.Add(dentro);
        b.Children.Add(new GeometryDrawing(null, Contorno, forma));
        g.Children.Add(b);
        return g;
    }

    public static ImageSource Falando
    {
        get
        {
            var d = new DrawingImage(De('A'));
            d.Freeze();
            return d;
        }
    }

    public static void Gravar(Drawing desenho, string arquivo)
    {
        var v = new DrawingVisual();
        using (var dc = v.RenderOpen()) dc.DrawDrawing(desenho);
        var imagem = new RenderTargetBitmap(Largura, Altura, 96, 96, PixelFormats.Pbgra32);
        imagem.Render(v);
        var png = new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(imagem));
        using var saida = File.Create(arquivo);
        png.Save(saida);
    }
}
