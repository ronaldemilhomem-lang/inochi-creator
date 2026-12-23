using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace VozCore.App;

public partial class Aplicativo : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        var janela = new JanelaPrincipal();
        // Usado pela compilação automática: abre a janela, salva a imagem dela
        // e termina com 0 só se o motor tiver respondido.
        if (e.Args is ["--verificar", var arquivo])
        {
            janela.ContentRendered += (_, _) => Dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, () =>
            {
                SalvarImagem(janela, arquivo);
                Shutdown(janela.MotorPronto ? 0 : 1);
            });
        }
        janela.Show();
    }

    private static void SalvarImagem(JanelaPrincipal janela, string arquivo)
    {
        var conteudo = (FrameworkElement)janela.Content;
        var imagem = new RenderTargetBitmap(
            (int)(conteudo.ActualWidth * 2), (int)(conteudo.ActualHeight * 2), 192, 192, PixelFormats.Pbgra32);
        imagem.Render(conteudo);
        var png = new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(imagem));
        using var saida = File.Create(arquivo);
        png.Save(saida);
    }
}
