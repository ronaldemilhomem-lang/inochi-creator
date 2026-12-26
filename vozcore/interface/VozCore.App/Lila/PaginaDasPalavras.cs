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
        Content = q;
        _oficina.Mudou += _aba.Atualizar;
        _aba.Atualizar();
    }

    public override void Fechar() => _oficina.Mudou -= _aba.Atualizar;

    public override void Atualizar(Painel painel)
    {
        if (DateTime.Now - _ultima < TimeSpan.FromMilliseconds(200)) return;
        _ultima = DateTime.Now;
        _b.Painel = painel;
        _aba.Passar();
    }
}
