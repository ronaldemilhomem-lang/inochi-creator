using System.Collections.Immutable;
using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>
/// Um personagem pronto para experimentar, desenhado aqui mesmo com formas simples. Existe em
/// imagens completas e em camadas, com os mesmos desenhos.
/// </summary>
internal static class Exemplo
{
    private const int Lado = 800;

    private static readonly Brush Pele = Cor("#F6C9A8"), Sombra = Cor("#E3A988"), Cabelo = Cor("#5B2C91"), Mecha = Cor("#7B45B8"), Roupa = Cor("#2B2140"), Detalhe = Cor("#B47CFF"),
        Escuro = Cor("#2A1530"), Branco = Brushes.White, Lingua = Cor("#E0607A"), Corado = Cor("#66E87A8A");

    /// <summary>Cria o personagem na estante e devolve pronto para usar.</summary>
    public static Personagem Criar(Oficina oficina, string nome, bool camadas)
    {
        var pasta = Directory.CreateTempSubdirectory("vozcore-exemplo-").FullName;
        try
        {
            var p = Personagem.Novo(nome) with { Largura = Lado, Altura = Lado };
            var partes = new Dictionary<string, Drawing>
            {
                ["Cabelo de trás"] = Atras(), ["Corpo"] = Corpo(), ["Cabeça"] = Cabeca(), ["Franja"] = Franja(),
                ["Olhos abertos"] = Olhos(1), ["Olhos fechados"] = Olhos(0), ["Olhos felizes"] = Olhos(-1), ["Olhos arregalados"] = Olhos(1.35),
                ["Sobrancelhas"] = Sobrancelhas(0, 0), ["Sobrancelhas no alto"] = Sobrancelhas(-26, 0), ["Sobrancelhas tristes"] = Sobrancelhas(-4, 14),
                ["Boca fechada"] = Traco("M372,430 Q400,446 428,430"), ["Boca A"] = Aberta(36, 34), ["Boca E"] = Aberta(42, 20, dentes: true), ["Boca I"] = Aberta(44, 12, dentes: true),
                ["Boca O"] = Aberta(24, 28), ["Boca U"] = Aberta(14, 15), ["Boca nasal"] = Aberta(26, 9), ["Boca F e V"] = Aberta(30, 9, dentes: true),
                ["Boca sorrindo"] = Sorriso(), ["Boca triste"] = Traco("M370,444 Q400,416 430,444"),
                ["Boca triste meio aberta"] = Triste(8), ["Boca triste aberta"] = Triste(22), ["Boca sorrindo fechada"] = Traco("M352,424 Q400,462 448,424"),
            };
            Drawing Junto(string olhos, string sobrancelhas, string boca)
            {
                var g = new DrawingGroup();
                foreach (var parte in (string[])["Cabelo de trás", "Corpo", "Cabeça", boca, olhos, "Franja", sobrancelhas]) g.Children.Add(partes[parte]);
                return g;
            }
            if (!camadas)
                partes = new()
                {
                    ["Calado"] = Junto("Olhos abertos", "Sobrancelhas", "Boca fechada"), ["Piscando"] = Junto("Olhos fechados", "Sobrancelhas", "Boca fechada"),
                    ["Falando A"] = Junto("Olhos abertos", "Sobrancelhas", "Boca A"), ["Falando E"] = Junto("Olhos abertos", "Sobrancelhas", "Boca E"),
                    ["Falando O"] = Junto("Olhos abertos", "Sobrancelhas", "Boca O"), ["Feliz"] = Junto("Olhos felizes", "Sobrancelhas no alto", "Boca sorrindo"),
                    ["Assustado"] = Junto("Olhos arregalados", "Sobrancelhas no alto", "Boca O"), ["Triste"] = Junto("Olhos abertos", "Sobrancelhas tristes", "Boca triste"),
                    ["Triste falando"] = Junto("Olhos abertos", "Sobrancelhas tristes", "Boca triste aberta"), ["Feliz falando"] = Junto("Olhos felizes", "Sobrancelhas no alto", "Boca sorrindo fechada"),
                };
            var imagens = new Dictionary<string, ImagemPng>();
            foreach (var (parte, desenho) in partes)
            {
                // Só o pedaço desenhado vira imagem: ocupa menos memória e é mais rápido de juntar.
                var b = desenho.Bounds;
                b.Inflate(2, 2);
                b.Intersect(new Rect(0, 0, Lado, Lado));
                var r = new Int32Rect((int)b.X, (int)b.Y, (int)Math.Ceiling(b.Right) - (int)b.X, (int)Math.Ceiling(b.Bottom) - (int)b.Y);
                var arquivo = Path.Combine(pasta, parte + ".png");
                Gravar(desenho, r, arquivo);
                var (novas, recusadas) = oficina.Estante.Importar(p.Id, [arquivo]);
                if (recusadas.Count > 0) throw new ErroDoPngTubeException(recusadas[0].Motivo);
                imagens[parte] = novas[0] with { AlinharX = 0, AlinharY = 0, X = r.X, Y = r.Y };
            }
            var animacoes = partes.Keys.ToDictionary(k => k, k => new Animacao { Id = Personagem.NovoId(), Nome = k, Imagens = [imagens[k].Id] });
            string A(string parte) => animacoes[parte].Id;
            // As expressões falam com a boca delas, para o rosto não voltar ao normal a cada palavra.
            void Falando(string nome, params string[] quais) => animacoes[nome] = new Animacao { Id = Personagem.NovoId(), Nome = nome, Imagens = [.. quais.Select(q => imagens[q].Id)], PorSegundo = 7 };
            if (camadas)
            {
                Falando("Fala triste", "Boca triste meio aberta", "Boca triste aberta", "Boca triste", "Boca triste aberta");
                Falando("Fala feliz", "Boca sorrindo", "Boca sorrindo fechada");
            }
            else
            {
                Falando("Fala triste", "Triste falando", "Triste");
                Falando("Fala feliz", "Feliz", "Feliz falando");
            }
            p = p with { Imagens = [.. imagens.Values], Animacoes = [.. animacoes.Values] };
            p = camadas ? EmCamadas(p, A) : Completo(p, A);
            var susto = p.Expressoes.First(e => e.Nome == "Susto").Id;
            return p with { Comandos = [new Comando { Id = Personagem.NovoId(), Nome = "Gritar", Gatilho = Gatilho.Volume, Limite = -8, DuranteMs = 150, IntervaloMs = 4000, Expressoes = [susto] }] };
        }
        finally
        {
            Directory.Delete(pasta, true);
        }
    }

    private static Personagem Completo(Personagem p, Func<string, string> a)
    {
        var unica = p.Camadas[0].Id;
        Expressao Humor(string nome, string imagem, string? fala, Movimento? movimento) => new()
        {
            Id = Personagem.NovoId(), Nome = nome, Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver, Trocas = [new Troca(unica, a(imagem), fala is null ? null : a(fala))],
            Movimentos = movimento is null ? [] : [new MovimentoDaCamada(unica, movimento)],
        };
        return p with
        {
            Camadas =
            [
                p.Camadas[0] with
                {
                    Silencio = a("Calado"), Fala = a("Falando E"), Piscada = a("Piscando"),
                    Boca = Bocas((Visema.Fechada, a("Calado")), (Visema.A, a("Falando A")), (Visema.E, a("Falando E")), (Visema.O, a("Falando O")), (Visema.Desconhecido, a("Falando E"))),
                    Movimentos = [new Movimento { Gesto = Gesto.Respiracao, Amplitude = 1.5f, PeriodoMs = 3600 }, new Movimento { Gesto = Gesto.Salto, Quando = Quando.AoComecarAFalar, Amplitude = 10, PeriodoMs = 260 }],
                },
            ],
            Expressoes = [Humor("Feliz", "Feliz", "Fala feliz", Pulos), Humor("Susto", "Assustado", null, Susto), Humor("Tristeza", "Triste", "Fala triste", null)],
        };
    }

    private static Personagem EmCamadas(Personagem p, Func<string, string> a)
    {
        Camada C(string nome, TipoDeCamada tipo, string imagem, string? pai = null) => new() { Id = Personagem.NovoId(), Nome = nome, Tipo = tipo, Silencio = a(imagem), Pai = pai };
        var corpo = C("Corpo", TipoDeCamada.Corpo, "Corpo") with { Movimentos = [new Movimento { Gesto = Gesto.Respiracao, Amplitude = 1.5f, PeriodoMs = 3600 }] };
        var cabeca = C("Cabeça", TipoDeCamada.Cabeca, "Cabeça", corpo.Id) with
        {
            OrigemY = 0.62f, Movimentos = [new Movimento { Gesto = Gesto.Balanco, Amplitude = 1.5f, PeriodoMs = 4400 }, new Movimento { Gesto = Gesto.Salto, Quando = Quando.AoComecarAFalar, Amplitude = 8, PeriodoMs = 260 }],
        };
        var atras = C("Cabelo de trás", TipoDeCamada.Cabelo, "Cabelo de trás", cabeca.Id) with { OrigemY = 0.3f, Vinculo = cabeca.Id, ForcaDoVinculo = 0.6f, AtrasoDoVinculoMs = 140 };
        var boca = C("Boca", TipoDeCamada.Boca, "Boca fechada", cabeca.Id) with
        {
            Fala = a("Boca E"),
            Boca = Bocas((Visema.Fechada, a("Boca fechada")), (Visema.A, a("Boca A")), (Visema.E, a("Boca E")), (Visema.I, a("Boca I")), (Visema.O, a("Boca O")), (Visema.U, a("Boca U")),
                (Visema.Nasal, a("Boca nasal")), (Visema.Labiodental, a("Boca F e V")), (Visema.Dental, a("Boca I")), (Visema.Desconhecido, a("Boca E"))),
        };
        var olhos = C("Olhos", TipoDeCamada.Olhos, "Olhos abertos", cabeca.Id) with { Piscada = a("Olhos fechados"), PiscadaEFala = PiscadaEFala.Juntas };
        var franja = C("Franja", TipoDeCamada.Cabelo, "Franja", cabeca.Id);
        var sobrancelhas = C("Sobrancelhas", TipoDeCamada.Sobrancelhas, "Sobrancelhas", cabeca.Id);
        Expressao Humor(string nome, string o, string s, string b, string? fala, Movimento? m) => new()
        {
            Id = Personagem.NovoId(), Nome = nome, Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver, EntradaMs = 120,
            Trocas = [new Troca(olhos.Id, a(o)), new Troca(sobrancelhas.Id, a(s)), new Troca(boca.Id, a(b), fala is null ? null : a(fala))],
            Movimentos = m is null ? [] : [new MovimentoDaCamada(corpo.Id, m)],
        };
        return p with
        {
            // O cabelo de trás fica atrás do corpo, mas acompanha a cabeça.
            Camadas = [atras, corpo, cabeca, boca, olhos, franja, sobrancelhas],
            Expressoes =
            [
                Humor("Feliz", "Olhos felizes", "Sobrancelhas no alto", "Boca sorrindo", "Fala feliz", Pulos), Humor("Susto", "Olhos arregalados", "Sobrancelhas no alto", "Boca O", null, Susto),
                Humor("Tristeza", "Olhos abertos", "Sobrancelhas tristes", "Boca triste", "Fala triste", null),
            ],
        };
    }

    private static Movimento Pulos => new() { Gesto = Gesto.Salto, Amplitude = 24, PeriodoMs = 380, Curva = Curva.Desacelera };
    private static Movimento Susto => new() { Gesto = Gesto.Tremor, Amplitude = 6, PeriodoMs = 70 };

    private static ImmutableSortedDictionary<Visema, string> Bocas(params (Visema V, string A)[] v) => v.ToImmutableSortedDictionary(x => x.V, x => x.A);

    // --- Os desenhos ---

    private static SolidColorBrush Cor(string c)
    {
        var b = new SolidColorBrush((Color)ColorConverter.ConvertFromString(c));
        b.Freeze();
        return b;
    }

    private static Pen Caneta(Brush cor, double largura) => new(cor, largura) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round, LineJoin = PenLineJoin.Round };
    private static GeometryDrawing Forma(Brush cor, string caminho) => new(cor, null, Geometry.Parse(caminho));
    private static GeometryDrawing Oval(Brush cor, double x, double y, double rx, double ry) => new(cor, null, new EllipseGeometry(new Point(x, y), rx, ry));
    private static GeometryDrawing Traco(string caminho, double largura = 7) => new(null, Caneta(Escuro, largura), Geometry.Parse(caminho));
    private static DrawingGroup Grupo(params Drawing[] d) => new() { Children = [.. d] };

    private static DrawingGroup Atras() => Grupo(Forma(Cabelo, "M400,90 C210,90 170,260 180,400 C186,520 150,600 200,640 C300,680 500,680 600,640 C650,600 614,520 620,400 C630,260 590,90 400,90 Z"));

    private static DrawingGroup Corpo() => Grupo(
        Forma(Sombra, "M352,470 H448 V580 H352 Z"),
        Forma(Roupa, "M170,800 C176,660 250,590 340,570 Q400,620 460,570 C550,590 624,660 630,800 Z"),
        Forma(Detalhe, "M340,570 Q400,620 460,570 L478,580 Q400,652 322,580 Z"),
        new GeometryDrawing(null, Caneta(Detalhe, 9), Geometry.Parse("M352,700 V740 M376,676 V764 M400,694 V746 M424,664 V776 M448,704 V736")));

    private static DrawingGroup Cabeca() => Grupo(
        Oval(Pele, 232, 350, 26, 38), Oval(Pele, 568, 350, 26, 38), Forma(Pele, "M236,300 C236,180 564,180 564,300 C564,440 500,520 400,520 C300,520 236,440 236,300 Z"),
        Oval(Corado, 296, 402, 32, 18), Oval(Corado, 504, 402, 32, 18), Traco("M394,384 Q400,392 406,384", 5));

    private static DrawingGroup Franja() => Grupo(
        Forma(Cabelo, "M400,120 C250,116 206,230 214,352 C240,330 262,296 270,262 C300,284 356,276 392,232 C420,270 500,286 532,256 C540,300 560,334 586,352 C594,230 550,116 400,120 Z"),
        Forma(Mecha, "M400,120 C336,150 300,200 296,258 C340,262 376,244 392,232 C376,196 382,152 400,120 Z"));

    /// <param name="abertura">1 é o normal, 0 é fechado e -1 é o sorriso dos olhos.</param>
    private static DrawingGroup Olhos(double abertura)
    {
        if (abertura <= 0)
        {
            var curva = abertura == 0 ? 16 : -26;
            return Grupo([.. new[] { 318, 482 }.Select(x => Traco(FormattableString.Invariant($"M{x - 34},346 Q{x},{346 + curva} {x + 34},346"), 8))]);
        }
        var g = new DrawingGroup();
        foreach (var x in (int[])[318, 482])
        {
            g.Children.Add(new GeometryDrawing(Branco, Caneta(Escuro, 6), new EllipseGeometry(new Point(x, 340), 32, 36 * abertura)));
            var iris = abertura > 1 ? 14 : 21;
            g.Children.Add(Oval(Mecha, x, 344, iris, iris * 1.2));
            g.Children.Add(Oval(Escuro, x, 344, iris * 0.55, iris * 0.7));
            g.Children.Add(Oval(Branco, x + 8, 332, 6, 7));
        }
        return g;
    }

    private static DrawingGroup Sobrancelhas(double altura, double pena) => Grupo(
        Traco(FormattableString.Invariant($"M284,{280 + altura + pena} Q318,{264 + altura} 350,{278 + altura - pena}"), 9),
        Traco(FormattableString.Invariant($"M450,{278 + altura - pena} Q482,{264 + altura} 516,{280 + altura + pena}"), 9));

    private static DrawingGroup Aberta(double rx, double ry, bool dentes = false)
    {
        var fora = new EllipseGeometry(new Point(400, 438), rx, ry);
        var dentro = new DrawingGroup { ClipGeometry = fora, Children = { Oval(Escuro, 400, 438, rx, ry), Oval(Lingua, 400, 438 + ry, rx * 0.8, ry * 0.7) } };
        if (dentes) dentro.Children.Add(new GeometryDrawing(Branco, null, new RectangleGeometry(new Rect(400 - rx, 438 - ry, 2 * rx, ry * 0.8))));
        return Grupo(dentro, new GeometryDrawing(null, Caneta(Escuro, 5), fora));
    }

    private static DrawingGroup Triste(double altura) => Grupo(new GeometryDrawing(Escuro, Caneta(Escuro, 6),
        Geometry.Parse(FormattableString.Invariant($"M368,448 Q400,{426 - altura} 432,448 Q400,{440 + altura / 2} 368,448 Z"))));

    private static DrawingGroup Sorriso() => Grupo(new GeometryDrawing(Escuro, Caneta(Escuro, 6), Geometry.Parse("M352,418 Q400,430 448,418 Q440,476 400,476 Q360,476 352,418 Z")), Oval(Lingua, 400, 462, 24, 11));

    private static void Gravar(Drawing desenho, Int32Rect r, string arquivo)
    {
        var v = new DrawingVisual();
        using (var dc = v.RenderOpen())
        {
            dc.PushTransform(new TranslateTransform(-r.X, -r.Y));
            dc.DrawDrawing(desenho);
        }
        var imagem = new RenderTargetBitmap(r.Width, r.Height, 96, 96, PixelFormats.Pbgra32);
        imagem.Render(v);
        var png = new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(imagem));
        using var saida = File.Create(arquivo);
        png.Save(saida);
    }
}
