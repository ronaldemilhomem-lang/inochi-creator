using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>O personagem ao vivo, como vai para o OBS. Escondida, não pede nada ao desenho.</summary>
internal sealed class Previa : FrameworkElement
{
    private const int Maior = 720; // mais que isto não se nota em um painel lateral
    private WriteableBitmap? _imagem;
    private (int, int) _pedida;
    private ulong _numero;
    private Window? _janela;

    public Previa()
    {
        Loaded += (_, _) => _janela = Window.GetWindow(this);
        IsVisibleChanged += (_, _) => { if (!IsVisible) Parar(); };
        Unloaded += (_, _) => Parar();
    }

    public Oficina? Oficina { get; set; }

    public void Parar()
    {
        if (_pedida == (0, 0) || Oficina is null) return;
        _pedida = (0, 0);
        try
        {
            Oficina.Modulo.PedirPrevia(0, 0);
        }
        catch (ObjectDisposedException)
        {
            // A expansão foi desligada.
        }
    }

    public void Atualizar()
    {
        if (Oficina is not { Atual: not null } || !IsVisible || _janela is { WindowState: WindowState.Minimized } || ActualWidth < 16 || ActualHeight < 16)
        {
            Parar();
            if (Oficina?.Atual is null && _imagem is not null)
            {
                _imagem = null;
                InvalidateVisual();
            }
            return;
        }
        // Só há uma prévia por vez: enquanto uma janela por cima mostra a dela, esta espera e depois pede de novo.
        if (_janela?.OwnedWindows.Cast<Window>().Any(w => w.IsVisible) == true)
        {
            _pedida = (0, 0);
            return;
        }
        var (largura, altura) = Oficina.Tela;
        var escala = VisualTreeHelper.GetDpi(this).DpiScaleX;
        var k = Math.Min(Math.Min(ActualWidth * escala, Maior) / largura, Math.Min(ActualHeight * escala, Maior) / altura);
        var tamanho = (Math.Max(16, (int)(largura * k)), Math.Max(16, (int)(altura * k)));
        if (tamanho != _pedida)
        {
            Oficina.Modulo.PedirPrevia(tamanho.Item1, tamanho.Item2);
            _pedida = tamanho;
            _imagem = new WriteableBitmap(tamanho.Item1, tamanho.Item2, 96, 96, PixelFormats.Pbgra32, null);
            InvalidateVisual();
        }
        // Escreve direto na imagem da janela, sem uma cópia no meio.
        _imagem!.Lock();
        try
        {
            if (Oficina.Modulo.LerPrevia(_imagem.BackBuffer, _imagem.BackBufferStride * _imagem.PixelHeight, out var l, out var a, ref _numero) && (l, a) != (0, 0))
            {
                // Um quadro que ainda saiu no tamanho antigo não serve: fica vazio até o próximo.
                if ((l, a) != tamanho) Limpar(_imagem);
                _imagem.AddDirtyRect(new Int32Rect(0, 0, _imagem.PixelWidth, _imagem.PixelHeight));
            }
        }
        finally
        {
            _imagem.Unlock();
        }
    }

    private static unsafe void Limpar(WriteableBitmap imagem) => new Span<byte>((void*)imagem.BackBuffer, imagem.BackBufferStride * imagem.PixelHeight).Clear();

    protected override void OnRenderSizeChanged(SizeChangedInfo info)
    {
        base.OnRenderSizeChanged(info);
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        dc.DrawRectangle(Miniaturas.Xadrez, null, new Rect(RenderSize));
        if (_imagem is null) return;
        var k = Math.Min(ActualWidth / _imagem.PixelWidth, ActualHeight / _imagem.PixelHeight);
        double w = _imagem.PixelWidth * k, h = _imagem.PixelHeight * k;
        dc.DrawImage(_imagem, new Rect((ActualWidth - w) / 2, (ActualHeight - h) / 2, w, h));
    }
}
