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
        try
        {
            var b = new BitmapImage();
            b.BeginInit();
            b.CacheOption = BitmapCacheOption.OnLoad; // para o arquivo poder ser apagado depois
            b.CreateOptions = BitmapCreateOptions.IgnoreColorProfile;
            if (imagem.Largura > imagem.Altura) b.DecodePixelWidth = Math.Min(96, imagem.Largura);
            else b.DecodePixelHeight = Math.Min(96, imagem.Altura);
            using var dados = File.OpenRead(oficina.Estante.CaminhoDe(p.Id, imagem));
            b.StreamSource = dados;
            b.EndInit();
            b.Freeze();
            return _prontas[imagem.Arquivo] = b;
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException or NotSupportedException or FileFormatException)
        {
            return _prontas[imagem.Arquivo] = null;
        }
    }

    public ImageSource? DaAnimacao(string? id) =>
        oficina.Atual is { } p && p.Animacoes.Achar(id) is { Imagens.Length: > 0 } a ? De(p.Imagens.Achar(a.Imagens[0])) : null;

    /// <summary>O xadrez que mostra onde é transparente.</summary>
    public static Brush Xadrez { get; } = CriarXadrez();

    private static DrawingBrush CriarXadrez()
    {
        var g = new DrawingGroup();
        g.Children.Add(new GeometryDrawing(new SolidColorBrush(Color.FromRgb(0x2A, 0x20, 0x38)), null, new RectangleGeometry(new Rect(0, 0, 16, 16))));
        g.Children.Add(new GeometryDrawing(new SolidColorBrush(Color.FromRgb(0x38, 0x2C, 0x4A)), null, Geometry.Parse("M0,0H8V8H0ZM8,8H16V16H8Z")));
        var b = new DrawingBrush(g) { TileMode = TileMode.Tile, Viewport = new Rect(0, 0, 16, 16), ViewportUnits = BrushMappingMode.Absolute };
        b.Freeze();
        return b;
    }
}
