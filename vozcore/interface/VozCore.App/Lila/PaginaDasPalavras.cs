using System.Windows;
using System.Windows.Controls;
using VozCore.App.PngTube;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

/// <summary>Quem fala, o que diz e o que aparece, em uma tela só: a mesma aba Palavras do editor.</summary>
internal sealed class PaginaDasPalavras : Pagina
{
    private readonly Bancada _b;
    private readonly Oficina _oficina;
    private readonly AbaPalavras _aba;
    private readonly Previa _previa;
    private DateTime _ultima;

    public PaginaDasPalavras(Contexto contexto, Caminhos ir)
    {
        _oficina = contexto.PngTube.Oficina!;
        _b = new Bancada(contexto, _oficina, this);
        _aba = new AbaPalavras(_b, () => ir.Tela("Perfis"));
        MinHeight = 420;
        var estudio = Botao("Abrir estúdio", ir.Estudio, true);
        DockPanel.SetDock(estudio, Dock.Right);
        var cabeca = new DockPanel { Children = { estudio, Titulo("Palavras e voz", 26) } };
        var topo = Pilha(cabeca, Nota($"No personagem {_oficina.Atual?.Nome}. Para juntar várias animações, condições e mais opções, vá em “Editar personagem”, no estúdio.").Com(0, 4, 0, 12));
        var tudo = new DockPanel();
        DockPanel.SetDock(topo, Dock.Top);
        foreach (var e in (UIElement[])[topo, _aba]) tudo.Children.Add(e);
        var q = Quadro(Amarelo, tudo, 24);
        q.MaxWidth = 920;
        // Testar uma palavra sem ver o personagem não diz nada.
        _previa = new Previa { Oficina = _oficina };
        System.Windows.Automation.AutomationProperties.SetName(_previa, "Personagem ao vivo");
        var palco = Quadro(Pessego, new Border { CornerRadius = new(14), ClipToBounds = true, Child = _previa }, 12);
        (palco.Width, palco.Height, palco.VerticalAlignment) = (300, 320, VerticalAlignment.Top);
        DockPanel.SetDock(palco.Com(12), Dock.Right);
        Content = new DockPanel { Children = { palco, q } };
        SizeChanged += (_, e) => palco.Mostrar(e.NewSize.Width >= 1000);
        _oficina.Mudou += _aba.Atualizar;
        _aba.Atualizar();
    }

    public override void Fechar()
    {
        _oficina.Mudou -= _aba.Atualizar;
        _previa.Parar();
        // Um rosto de teste esquecido não pode ficar preso no OBS.
        if (_oficina.Testando is not null && ReferenceEquals(_b.Contexto.PngTube.Oficina, _oficina)) _b.Tentar(() => _oficina.Testar(null));
    }

    public override void Atualizar(Painel painel)
    {
        _previa.Atualizar();
        if (DateTime.Now - _ultima < TimeSpan.FromMilliseconds(200)) return;
        _ultima = DateTime.Now;
        _b.Painel = painel;
        _aba.Passar();
    }
}
