using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>As imagens do personagem em tamanho pequeno, lidas uma vez só.</summary>
internal sealed class Miniaturas(Oficina oficina)
{
    private readonly Dictionary<string, ImageSource?> _prontas = [];
    private string? _de;

    public ImageSource? De(ImagemPng? imagem)
    {
        if (imagem is null || oficina.Atual is not { } p) return null;
        if (_de != p.Id)
        {
            _prontas.Clear();
            _de = p.Id;
        }
        if (_prontas.TryGetValue(imagem.Arquivo, out var pronta)) return pronta;
        return _prontas[imagem.Arquivo] = Ler(oficina.Estante.CaminhoDe(p.Id, imagem), 96);
    }

    /// <summary>Um PNG reduzido, sem prender o arquivo; nulo se ele não abre.</summary>
    /// <param name="lado">O maior lado, em pontos.</param>
    public static ImageSource? Ler(string arquivo, int lado)
    {
        try
        {
            using var dados = File.OpenRead(arquivo);
            var quadro = BitmapDecoder.Create(dados, BitmapCreateOptions.IgnoreColorProfile | BitmapCreateOptions.DelayCreation, BitmapCacheOption.None).Frames[0];
            var (largura, altura) = (quadro.PixelWidth, quadro.PixelHeight);
            dados.Position = 0;
            var b = new BitmapImage();
            b.BeginInit();
            b.CacheOption = BitmapCacheOption.OnLoad; // para o arquivo poder ser apagado depois
            b.CreateOptions = BitmapCreateOptions.IgnoreColorProfile;
            if (largura > altura) b.DecodePixelWidth = Math.Min(lado, largura);
            else b.DecodePixelHeight = Math.Min(lado, altura);
            b.StreamSource = dados;
            b.EndInit();
            b.Freeze();
            return b;
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException or NotSupportedException or FileFormatException or ArgumentException or OverflowException)
        {
            return null;
        }
    }

    /// <summary>Só a parte desenhada: um coração pequeno em uma tela grande quase não se vê.</summary>
    public static ImageSource? SemSobra(ImageSource? imagem)
    {
        if (imagem is not BitmapSource b) return imagem;
        var c = new FormatConvertedBitmap(b, PixelFormats.Bgra32, null, 0);
        var (l, a) = (c.PixelWidth, c.PixelHeight);
        var pontos = new byte[l * a * 4];
        c.CopyPixels(pontos, l * 4, 0);
        var (x0, y0, x1, y1) = (l, a, -1, -1);
        for (var y = 0; y < a; y++)
            for (var x = 0; x < l; x++)
                if (pontos[(y * l + x) * 4 + 3] > 8)
                    (x0, y0, x1, y1) = (Math.Min(x0, x), Math.Min(y0, y), Math.Max(x1, x), Math.Max(y1, y));
        if (x1 < 0) return imagem;
        var corte = new CroppedBitmap(c, new Int32Rect(x0, y0, x1 - x0 + 1, y1 - y0 + 1));
        corte.Freeze();
        return corte;
    }

    public ImageSource? DaAnimacao(string? id) =>
        oficina.Atual is { } p && p.Animacoes.Achar(id) is { Imagens.Length: > 0 } a ? De(p.Imagens.Achar(a.Imagens[0])) : null;

    /// <summary>O xadrez que mostra onde é transparente.</summary>
    public static Brush Xadrez { get; } = CriarXadrez();

    private static DrawingBrush CriarXadrez()
    {
        var g = new DrawingGroup();
        g.Children.Add(new GeometryDrawing(new SolidColorBrush(Color.FromRgb(0xFB, 0xF3, 0xEA)), null, new RectangleGeometry(new Rect(0, 0, 16, 16))));
        g.Children.Add(new GeometryDrawing(new SolidColorBrush(Color.FromRgb(0xEE, 0xE0, 0xD2)), null, Geometry.Parse("M0,0H8V8H0ZM8,8H16V16H8Z")));
        var b = new DrawingBrush(g) { TileMode = TileMode.Tile, Viewport = new Rect(0, 0, 16, 16), ViewportUnits = BrushMappingMode.Absolute };
        b.Freeze();
        return b;
    }
}
