using System.IO;
using System.Windows.Media;
using VozCore.PngTube;

namespace VozCore.App.Lila;

/// <summary>A Lila como personagem: a mesma montagem por vogais que a pessoa faz com as imagens dela.</summary>
internal static class PersonagemLila
{
    public static Personagem Criar(Oficina oficina, string nome)
    {
        var pasta = Directory.CreateTempSubdirectory("vozcore-lila-").FullName;
        try
        {
            var p = Personagem.Novo(nome);
            var boca = new MontagemDaBoca(oficina.Estante, p);
            foreach (var v in MontagemDaBoca.Vogais)
            {
                var arquivo = Path.Combine(pasta, MontagemDaBoca.Nome(v) + ".png");
                DesenhoDaLila.Gravar(DesenhoDaLila.De(v == Visema.Fechada ? null : v.ToString()[0]), arquivo);
                boca.Por(v, arquivo);
            }
            p = boca.Aplicar(p);
            return p with
            {
                Camadas = p.Camadas.SetItem(0, p.Camadas[0] with
                {
                    Movimentos = [new Movimento { Gesto = Gesto.Respiracao, Amplitude = 1.5f, PeriodoMs = 3600 }, new Movimento { Gesto = Gesto.Salto, Quando = Quando.AoComecarAFalar, Amplitude = 10, PeriodoMs = 260 }],
                }),
            };
        }
        finally
        {
            Directory.Delete(pasta, true);
        }
    }

    /// <summary>Um coração, para a pessoa ter com o que experimentar uma reação.</summary>
    public static void GravarCoracao(string arquivo)
    {
        var g = new DrawingGroup();
        g.Children.Add(new GeometryDrawing(Visual.Tinta("#FF5C7A"), new Pen(Visual.Tinta("#7A1430"), 10) { LineJoin = PenLineJoin.Round },
            Geometry.Parse("M790,330 C790,270 700,240 700,170 C700,110 770,100 790,150 C810,100 880,110 880,170 C880,240 790,270 790,330 Z")));
        DesenhoDaLila.Gravar(g, arquivo);
    }
}
