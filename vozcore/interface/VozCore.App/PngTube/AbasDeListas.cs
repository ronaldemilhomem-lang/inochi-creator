using System.Collections.Immutable;
using System.Globalization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.Nucleo;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

internal sealed class AbaImagens : EditorDeLista<ImagemPng>
{
    public AbaImagens(Bancada b) : base(b, "Imagens", "Arraste arquivos PNG para cá ou toque em Importar.",
        Bancada.BotaoDeIcone("IconeImportar", "Importar imagens", () => { if (Bancada.EscolherImagens() is { } a) _ = b.Importar(a); }),
        Bancada.BotaoDeIcone("IconeLigar", "Trocar pelas de mesmo nome", () => _ = TrocarVarias(b)))
    {
        Background = Brushes.Transparent; // para receber arquivos também no vazio
        Bancada.ReceberArquivos(this, a => _ = b.Importar(a));
    }

    private static async Task TrocarVarias(Bancada b)
    {
        if (Bancada.EscolherImagens() is not { } arquivos) return;
        var novas = 0;
        await b.Importar(arquivos, (p, imagens) =>
        {
            p = p.TrocarPeloNome(imagens, out var semPar);
            novas = semPar.Length;
            return p with { Imagens = p.Imagens.AddRange(semPar) };
        });
        if (novas > 0) Dialogo.Avisar(b.Janela, "Entraram imagens novas", $"{novas} não tinham o nome de nenhuma imagem do personagem e foram acrescentadas à lista.");
    }

    protected override ImmutableArray<ImagemPng> Ler(Personagem p) => p.Imagens;
    protected override Personagem Trocar(Personagem p, ImmutableArray<ImagemPng> v) => p with { Imagens = v };
    protected override ImagemPng Renomear(ImagemPng i, string id, string nome) => i with { Id = id, Nome = nome };
    protected override (string, string, ImageSource?) Descrever(Personagem p, ImagemPng i) => (i.Nome, $"{i.Largura} × {i.Altura}", B.Miniaturas.De(i));

    protected override void Montar(Campos c, string id)
    {
        ImagemPng I(Personagem p) => p.Imagens.Achar(id) ?? new ImagemPng();
        c.Titulo("Imagem")
            .Aviso(p => I(p).Transparente || I(p).TirarCor.Length > 0 ? "" : "Esta imagem não tem partes transparentes: o fundo dela vai aparecer no OBS. Use “Tirar cor” se o fundo for de uma cor só.")
            .Texto("Nome", p => I(p).Nome, (p, v) => Mudar(p, id, i => i with { Nome = v }))
            .Botoes(("Trocar o arquivo", () =>
            {
                if (Bancada.EscolherImagens(false) is { } a) _ = B.Importar(a, (p, novas) => p.TrocarImagem(id, novas[0]));
            }), ("Caber na tela", () => B.Oficina.Mudar(p => Mudar(p, id, i => i with
            {
                Escala = Math.Min((float)p.Largura / i.Largura, (float)p.Altura / i.Altura), X = 0, Y = 0, Rotacao = 0,
            }))), ("Tamanho original", () => B.Oficina.Mudar(p => Mudar(p, id, i => i with { Escala = 1, X = 0, Y = 0, Rotacao = 0 }))))
            .Titulo("Lugar")
            .Escolha("Na horizontal", _ => [new("0", "Esquerda"), new("0,5", "Centro"), new("1", "Direita")], p => Lado(I(p).AlinharX), (p, v) => Mudar(p, id, i => i with { AlinharX = Lado(v) })).Dica("De que lado da tela a imagem encosta.")
            .Escolha("Na vertical", _ => [new("0", "Em cima"), new("0,5", "Centro"), new("1", "Embaixo")], p => Lado(I(p).AlinharY), (p, v) => Mudar(p, id, i => i with { AlinharY = Lado(v) })).Dica("Em que altura da tela a imagem encosta.")
            .Numero("Mover para o lado", -1000, 1000, "px", p => I(p).X, (p, v) => Mudar(p, id, i => i with { X = v })).Dica("Positivo vai para a direita, negativo para a esquerda.")
            .Numero("Mover para baixo", -1000, 1000, "px", p => I(p).Y, (p, v) => Mudar(p, id, i => i with { Y = v })).Dica("Positivo desce, negativo sobe.")
            .Numero("Tamanho", 5, 300, "%", p => I(p).Escala, (p, v) => Mudar(p, id, i => i with { Escala = v }), 100).Dica("100% é o tamanho do arquivo.")
            .Numero("Girar", -180, 180, "°", p => I(p).Rotacao, (p, v) => Mudar(p, id, i => i with { Rotacao = v })).Dica("Positivo gira para a direita.")
            .Chave("Espelhar", p => I(p).Espelhar, (p, v) => Mudar(p, id, i => i with { Espelhar = v })).Dica("Troca a esquerda pela direita.")
            .Titulo("Tirar uma cor do fundo")
            .Escolha("Tirar cor", p => Cores(I(p).TirarCor), p => I(p).TirarCor, (p, v) => Mudar(p, id, i => i with { TirarCor = v ?? "" })).Dica("A cor que fica transparente. Serve para fundo liso.")
            .Numero("Tolerância", 0, 100, "%", p => I(p).Tolerancia, (p, v) => Mudar(p, id, i => i with { Tolerancia = v }), 100, dica: "Quanto uma cor pode ser diferente e ainda sair.");
    }

    private static string Lado(float v) => v < 0.25f ? "0" : v > 0.75f ? "1" : "0,5";
    private static float Lado(string? v) => v switch { "0" => 0, "1" => 1, _ => 0.5f };

    internal static IEnumerable<Opcao> Cores(string atual)
    {
        Opcao[] fixas = [new("", "Nenhuma"), new("#00FF00", "Verde"), new("#0000FF", "Azul"), new("#FF00FF", "Rosa"), new("#FFFFFF", "Branco"), new("#000000", "Preto")];
        return fixas.Any(o => string.Equals(o.Id, atual, StringComparison.OrdinalIgnoreCase)) ? fixas : [.. fixas, new(atual, atual)];
    }
}

internal sealed class AbaAnimacoes : EditorDeLista<Animacao>
{
    public AbaAnimacoes(Bancada b) : base(b, "Animações", "Uma animação é uma sequência de imagens. Arraste vários PNG para cá, na ordem.",
        Bancada.BotaoDeIcone("IconeMais", "Nova animação", () => { if (Bancada.EscolherImagens() is { } a) _ = b.ImportarAnimacao("Animação", a, (p, _) => p); }))
    {
        Background = Brushes.Transparent;
        Bancada.ReceberArquivos(this, a => _ = b.ImportarAnimacao("Animação", a, (p, _) => p));
    }

    protected override ImmutableArray<Animacao> Ler(Personagem p) => p.Animacoes;
    protected override Personagem Trocar(Personagem p, ImmutableArray<Animacao> v) => p with { Animacoes = v };
    protected override Animacao Renomear(Animacao a, string id, string nome) => a with { Id = id, Nome = nome };
    protected override (string, string, ImageSource?) Descrever(Personagem p, Animacao a) =>
        (a.Nome, a.Imagens.Length == 1 ? "imagem parada" : $"{a.Imagens.Length} imagens, {a.PorSegundo:0.#} por segundo", B.Miniaturas.DaAnimacao(a.Id));
    protected override string Forma(Personagem p, Animacao a) => string.Join(',', a.Imagens);

    protected override void Montar(Campos c, string id)
    {
        Animacao A(Personagem p) => p.Animacoes.Achar(id) ?? new Animacao();
        var atual = B.Oficina.Atual!;
        c.Titulo("Animação").Texto("Nome", p => A(p).Nome, (p, v) => Mudar(p, id, a => a with { Nome = v })).Titulo("Imagens, na ordem");
        var tira = new WrapPanel();
        var imagens = A(atual).Imagens;
        for (var i = 0; i < imagens.Length; i++) tira.Children.Add(Quadro(atual, id, i, imagens));
        c.Por(tira).Botoes(("Acrescentar arquivos", () =>
        {
            if (Bancada.EscolherImagens() is { } arquivos)
                _ = B.Importar(arquivos, (p, novas) => Mudar(p with { Imagens = p.Imagens.AddRange(novas) }, id, a => a with { Imagens = a.Imagens.AddRange(novas.Select(n => n.Id)) }));
        }), ("Inverter a ordem", () => B.Oficina.Mudar(p => Mudar(p, id, a => a.ComQuadros(q => q.Reverse())))))
            .Escolha("Pôr imagem", p => [new("", "Escolha uma já importada"), .. p.Imagens.Select(i => new Opcao(i.Id, i.Nome))], _ => "",
                (p, v) => v is { Length: > 0 } ? Mudar(p, id, a => a with { Imagens = a.Imagens.Add(v) }) : p).Dica("Entra no fim da sequência.")
            .Titulo("Ritmo")
            .Numero("Velocidade", 1, 30, "/s", p => A(p).PorSegundo, (p, v) => Mudar(p, id, a => a with { PorSegundo = v }), passo: 0.5, dica: "Imagens por segundo.")
            .Escolha("Repetição", p => A(p).Repeticao, (p, v) => Mudar(p, id, a => a with { Repeticao = v }), Nomes.Repeticoes).Dica("O que acontece depois da última imagem.")
            .Numero("Voz na rapidez", 0, 100, "%", p => A(p).VozNaVelocidade, (p, v) => Mudar(p, id, a => a with { VozNaVelocidade = v }), 100, dica: "Quanto a voz mais alta acelera a animação.")
            .Titulo("Entrada")
            .Numero("Dissolver em", 0, 1000, "ms", p => A(p).TransicaoMs, (p, v) => Mudar(p, id, a => a with { TransicaoMs = v }), passo: 10, dica: "Mistura com a imagem anterior ao começar.")
            .Escolha("Curva", p => A(p).Curva, (p, v) => Mudar(p, id, a => a with { Curva = v }), Nomes.Curvas).Dica("O jeito da mistura: constante, ou mais rápida no começo ou no fim.");
    }

    private static void Levar(List<Quadrinho> l, int de, int para)
    {
        if (de >= l.Count || para < 0 || para >= l.Count) return;
        var q = l[de];
        l.RemoveAt(de);
        l.Insert(para, q);
    }

    private Border Quadro(Personagem p, string id, int i, ImmutableArray<string> imagens)
    {
        var imagem = p.Imagens.Achar(imagens[i]);
        var nome = $"{i + 1}, {imagem?.Nome}";
        var botoes = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Margin = new(0, 4, 0, 0) };
        void Por(string icone, string acao, Action fazer)
        {
            var b = Bancada.BotaoDeIcone(icone, $"{acao} {nome}", fazer);
            (b.Padding, b.Margin, b.MinHeight, b.MinWidth) = (new(4), new(1, 0, 1, 0), 0, 0);
            ((Icone)b.Content).Width = ((Icone)b.Content).Height = 14;
            botoes.Children.Add(b);
        }
        if (i > 0) Por("IconeAntes", "Mover para antes:", () => B.Oficina.Mudar(q => Mudar(q, id, a => a.ComQuadros(l => Levar(l, i, i - 1)))));
        if (i + 1 < imagens.Length) Por("IconeDepois", "Mover para depois:", () => B.Oficina.Mudar(q => Mudar(q, id, a => a.ComQuadros(l => Levar(l, i, i + 1)))));
        Por("IconeFechar", "Tirar", () => B.Oficina.Mudar(q => Mudar(q, id, a => a.ComQuadros(l => { if (i < l.Count) l.RemoveAt(i); }))));
        return new Border
        {
            Width = 92, Margin = new(0, 0, 6, 6), Padding = new(4), CornerRadius = new(6), Background = (Brush)Bancada.Recurso("Fosso"), ToolTip = nome,
            Child = new StackPanel { Children = { new Border { Height = 64, Background = Miniaturas.Xadrez, Child = new Image { Source = B.Miniaturas.De(imagem) } }, botoes } },
        };
    }
}

internal sealed class AbaCamadas : EditorDeLista<Camada>
{
    public AbaCamadas(Bancada b) : base(b, "Camadas, da frente para trás", "",
        Bancada.BotaoDeIcone("IconeImportar", "Uma camada para cada imagem", () => { if (Bancada.EscolherImagens() is { } a) Importar(b, a); }))
    {
        var nova = Bancada.BotaoDeIcone("IconeMais", "Nova camada vazia", () =>
            Acrescentar(new Camada { Id = Personagem.NovoId(), Nome = Bancada.NomeLivre("Camada", B.Oficina.Atual!.Camadas.Select(c => c.Nome)), Tipo = TipoDeCamada.Acessorios }));
        ((Panel)((Panel)Children[0]).Children[0]).Children.Insert(0, Campos.Com(nova, new(0, 0, 6, 6)));
        Background = Brushes.Transparent;
        Bancada.ReceberArquivos(this, a => Importar(b, a));
    }

    private static void Importar(Bancada b, string[] arquivos) => _ = b.Importar(arquivos.Order(StringComparer.CurrentCultureIgnoreCase), (p, novas) =>
    {
        p = p with { Imagens = p.Imagens.AddRange(novas) };
        foreach (var i in novas)
        {
            p = Espaco.ComAnimacaoDe(p, i.Id, out var animacao);
            p = p with { Camadas = p.Camadas.Add(new Camada { Id = Personagem.NovoId(), Nome = i.Nome, Tipo = TipoPeloNome(i.Nome), Silencio = animacao }) };
        }
        return p;
    });

    /// <summary>“boca aberta.png” vira uma camada do tipo Boca.</summary>
    internal static TipoDeCamada TipoPeloNome(string nome)
    {
        (string, TipoDeCamada)[] pistas =
        [
            ("sobrancelha", TipoDeCamada.Sobrancelhas), ("olho", TipoDeCamada.Olhos), ("boca", TipoDeCamada.Boca), ("cabelo", TipoDeCamada.Cabelo), ("franja", TipoDeCamada.Cabelo),
            ("cabeça", TipoDeCamada.Cabeca), ("cabeca", TipoDeCamada.Cabeca), ("rosto", TipoDeCamada.Cabeca), ("braço", TipoDeCamada.Bracos), ("braco", TipoDeCamada.Bracos), ("mão", TipoDeCamada.Bracos),
            ("roupa", TipoDeCamada.Roupas), ("camisa", TipoDeCamada.Roupas), ("corpo", TipoDeCamada.Corpo), ("efeito", TipoDeCamada.Efeitos),
        ];
        return pistas.FirstOrDefault(p => nome.Contains(p.Item1, StringComparison.CurrentCultureIgnoreCase)) is { Item1: not null } achou ? achou.Item2 : TipoDeCamada.Acessorios;
    }

    protected override bool AoContrario => true;
    protected override ImmutableArray<Camada> Ler(Personagem p) => p.Camadas;
    protected override Personagem Trocar(Personagem p, ImmutableArray<Camada> v) => p with { Camadas = v };
    protected override Camada Renomear(Camada c, string id, string nome) => c with { Id = id, Nome = nome };
    protected override (string, string, ImageSource?) Descrever(Personagem p, Camada c) => (c.Nome,
        Nomes.Camadas[(int)c.Tipo] + (p.Camadas.Achar(c.Pai) is { } pai ? $", em {pai.Nome}" : "") + (c.Visivel ? "" : ", escondida"), B.Miniaturas.DaAnimacao(c.Silencio ?? c.Fala ?? c.Boca.Values.FirstOrDefault()));
    protected override string Forma(Personagem p, Camada c) => Movimentos.Forma(c.Movimentos);

    protected override bool PodeExcluir(Personagem p, List<string> ids)
    {
        if (ids.Count < p.Camadas.Length) return true;
        Dialogo.Avisar(B.Janela, "O personagem precisa de uma camada", "Deixe pelo menos uma. Para começar de novo, crie outro personagem na aba Personagem.");
        return false;
    }

    protected override void Montar(Campos c, string id)
    {
        Camada C(Personagem p) => p.Camadas.Achar(id) ?? new Camada();
        IEnumerable<Opcao> Outras(Personagem p, string nenhuma) => Nomes.Lista([.. p.Camadas.Where(o => o.Id != id)], o => o.Nome, nenhuma);
        var espacos = new WrapPanel();
        Espaco E(string nome, string dica, Func<Camada, string?> ler, Func<Camada, string?, Camada> mudar)
        {
            var e = new Espaco(B, nome, dica, p => ler(C(p)), (p, v) => Mudar(p, id, x => mudar(x, v)), 56);
            espacos.Children.Add(e);
            return e;
        }
        Espaco[] todos =
        [
            E("Calado", "O que aparece no silêncio.", x => x.Silencio, (x, v) => x with { Silencio = v }), E("Falando", "Vazio, continua com a de calado.", x => x.Fala, (x, v) => x with { Fala = v }),
            E("Piscando", "Aparece por um instante, de tempos em tempos.", x => x.Piscada, (x, v) => x with { Piscada = v }),
            E("Piscando na fala", "Vazio, usa a mesma piscada.", x => x.PiscadaFalando, (x, v) => x with { PiscadaFalando = v }),
        ];
        c.Titulo("Camada")
            .Texto("Nome", p => C(p).Nome, (p, v) => Mudar(p, id, x => x with { Nome = v }))
            .Escolha("Tipo", p => C(p).Tipo, (p, v) => Mudar(p, id, x => x with { Tipo = v }), Nomes.Camadas).Dica("Ajuda a organizar. Não muda o desenho.")
            .Chave("Aparece", p => C(p).Visivel, (p, v) => Mudar(p, id, x => x with { Visivel = v })).Dica("Desligada, a camada some, mas continua guardada.")
            .Titulo("Imagens").Junto(espacos, () => { foreach (var e in todos) e.Atualizar(); })
            .Nota("As formas da boca desta camada ficam na aba Boca.")
            .Numero("Pisca a cada", 0.2, 20, "s", p => C(p).PiscadaDeMs, (p, v) => Mudar(p, id, x => x with { PiscadaDeMs = v, PiscadaAteMs = Math.Max(v, x.PiscadaAteMs) }), 0.001, 0.1, "O menor tempo entre duas piscadas.")
            .Numero("Até no máximo", 0.2, 20, "s", p => C(p).PiscadaAteMs, (p, v) => Mudar(p, id, x => x with { PiscadaAteMs = v, PiscadaDeMs = Math.Min(v, x.PiscadaDeMs) }), 0.001, 0.1, "O maior tempo entre duas piscadas.")
            .Titulo("Lugar")
            .Numero("Mover para o lado", -1000, 1000, "px", p => C(p).X, (p, v) => Mudar(p, id, x => x with { X = v })).Dica("Positivo vai para a direita, negativo para a esquerda.")
            .Numero("Mover para baixo", -1000, 1000, "px", p => C(p).Y, (p, v) => Mudar(p, id, x => x with { Y = v })).Dica("Positivo desce, negativo sobe.")
            .Numero("Tamanho", 5, 300, "%", p => C(p).Escala, (p, v) => Mudar(p, id, x => x with { Escala = v }), 100).Dica("100% é o tamanho do arquivo.")
            .Numero("Girar", -180, 180, "°", p => C(p).Rotacao, (p, v) => Mudar(p, id, x => x with { Rotacao = v })).Dica("Positivo gira para a direita.")
            .Numero("Opacidade", 0, 100, "%", p => C(p).Opacidade, (p, v) => Mudar(p, id, x => x with { Opacidade = v }), 100).Dica("Menos de 100% deixa a camada transparente.")
            .Titulo("Ponto em volta do qual gira")
            .Numero("Horizontal", 0, 100, "%", p => C(p).OrigemX, (p, v) => Mudar(p, id, x => x with { OrigemX = v }), 100, dica: "0 é a esquerda da tela do personagem, 100 é a direita.")
            .Numero("Vertical", 0, 100, "%", p => C(p).OrigemY, (p, v) => Mudar(p, id, x => x with { OrigemY = v }), 100, dica: "0 é o alto da tela do personagem, 100 é embaixo.")
            .Titulo("Ligação com outras camadas")
            .Escolha("Dentro de", p => Outras(p, "Nenhuma"), p => C(p).Pai, (p, v) => Mudar(p, id, x => x with { Pai = v }).Corrigido()).Dica("Esta camada acompanha tudo o que a outra faz.")
            .Escolha("Só aparece sobre", p => Outras(p, "Toda a tela"), p => C(p).Mascara, (p, v) => Mudar(p, id, x => x with { Mascara = v })).Dica("Esconde o que sai de cima da outra, como a pupila fora do olho.")
            .Escolha("Acompanha", p => Outras(p, "Nenhuma"), p => C(p).Vinculo, (p, v) => Mudar(p, id, x => x with { Vinculo = v })).Dica("Repete o movimento de outra camada. Bom para cabelo e brincos.")
            .Numero("Força", -200, 200, "%", p => C(p).ForcaDoVinculo, (p, v) => Mudar(p, id, x => x with { ForcaDoVinculo = v }), 100, dica: "Quanto do movimento da outra camada esta repete. Negativo vai ao contrário.")
            .Numero("Atraso", 0, 1000, "ms", p => C(p).AtrasoDoVinculoMs, (p, v) => Mudar(p, id, x => x with { AtrasoDoVinculoMs = v }), passo: 10).Dica("Quanto tempo depois ela repete o movimento.")
            .ComMovimentos(p => C(p).Movimentos, (p, v) => Mudar(p, id, x => x with { Movimentos = v }), B);
    }
}

internal sealed class AbaExpressoes : EditorDeLista<Expressao>
{
    public AbaExpressoes(Bancada b) : base(b, "Expressões", "Uma expressão troca imagens e movimentos por um tempo, como rir ou se assustar.")
    {
        var nova = Bancada.BotaoDeIcone("IconeMais", "Nova expressão", () => Acrescentar(new Expressao
        {
            Id = Personagem.NovoId(), Nome = Bancada.NomeLivre("Expressão", B.Oficina.Atual!.Expressoes.Select(e => e.Nome)), Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver,
        }));
        ((Panel)((Panel)Children[0]).Children[0]).Children.Insert(0, Campos.Com(nova, new(0, 0, 6, 6)));
    }

    protected override ImmutableArray<Expressao> Ler(Personagem p) => p.Expressoes;
    protected override Personagem Trocar(Personagem p, ImmutableArray<Expressao> v) => p with { Expressoes = v };
    protected override Expressao Renomear(Expressao e, string id, string nome) => id == e.Id ? e with { Nome = nome } : e with { Id = id, Nome = nome, Tecla = 0, Parte = null };
    protected override (string, string, ImageSource?) Descrever(Personagem p, Expressao e) =>
        (e.Nome, e.DuracaoMs > 0 ? $"{e.DuracaoMs / 1000:0.#} s" : "até ser desligada", B.Miniaturas.DaAnimacao(e.Trocas.Select(t => t.Silencio ?? t.Fala).FirstOrDefault(t => t is not null)));
    protected override string Forma(Personagem p, Expressao e) => string.Join(',', p.Camadas.Select(c => c.Id + c.Nome)) + "|"
        + string.Join(',', e.Trocas.Select(t => t.Camada)) + "|" + string.Join(',', e.Movimentos.Select(m => m.Camada)) + Movimentos.Forma(e.Movimentos.Select(m => m.Movimento));

    protected override void Montar(Campos c, string id)
    {
        Expressao E(Personagem p) => p.Expressoes.Achar(id) ?? new Expressao();
        var atual = B.Oficina.Atual!;
        c.Titulo("Expressão")
            .Texto("Nome", p => E(p).Nome, (p, v) => Mudar(p, id, e => e with { Nome = v }))
            .Botoes(("Testar", () => B.Tentar(() => B.Oficina.Testar(id))), ("Parar", () => B.Tentar(() => B.Oficina.Testar(null))))
            .Nota("No teste, ela fica até você tocar em Parar, mesmo falando. Na hora de usar, vale a duração.");
        var palavras = new PalavrasNaExpressao(B.Contexto, B.Oficina, id);
        c.Titulo("Palavra-chave").Nota("Diga uma destas para mostrar a expressão.").Junto(palavras, palavras.Atualizar)
            .Titulo("Duração")
            .Numero("Duração", 0, 30, "s", p => E(p).DuracaoMs, (p, v) => Mudar(p, id, e => e with { DuracaoMs = v }), 0.001, 0.1, "Zero fica até um comando desligar.")
            .Numero("Prioridade", -10, 10, "", p => E(p).Prioridade, (p, v) => Mudar(p, id, e => e with { Prioridade = (int)v }), dica: "Quando duas mexem no mesmo lugar, vale a maior.")
            .Titulo("Entrada e saída")
            .Escolha("Entrada", p => E(p).Entrada, (p, v) => Mudar(p, id, e => e with { Entrada = v }), Nomes.Efeitos).Dica("Como o rosto aparece.")
            .Numero("Entra em", 0, 2000, "ms", p => E(p).EntradaMs, (p, v) => Mudar(p, id, e => e with { EntradaMs = v }), passo: 10).Dica("Quanto tempo leva para aparecer.")
            .Escolha("Saída", p => E(p).Saida, (p, v) => Mudar(p, id, e => e with { Saida = v }), Nomes.Efeitos).Dica("Como o rosto vai embora.")
            .Numero("Sai em", 0, 2000, "ms", p => E(p).SaidaMs, (p, v) => Mudar(p, id, e => e with { SaidaMs = v }), passo: 10).Dica("Quanto tempo leva para sumir.");
        c.Titulo(atual.EmCamadas ? "Imagens em cada camada" : "Imagens");
        foreach (var camada in atual.Camadas) Camada(c, id, camada.Id, atual.EmCamadas ? camada.Nome : "Durante a expressão", E(atual).Trocas.Any(t => t.Camada == camada.Id));
        c.Titulo("Cor por cima")
            .Escolha("Cor", p => [new("", "Nenhuma"), new("#FF2030", "Vermelho"), new("#3060FF", "Azul"), new("#30D060", "Verde"), new("#FFD030", "Amarelo"), new("#A040FF", "Roxo"), new("#000000", "Escuro"),
                .. OutraCor(E(p).Cor)], p => E(p).Cor, (p, v) => Mudar(p, id, e => e with { Cor = v ?? "" })).Dica("Tinge o personagem durante a expressão.")
            .Numero("Força", 0, 100, "%", p => E(p).ForcaDaCor, (p, v) => Mudar(p, id, e => e with { ForcaDaCor = v }), 100, dica: "Quanto da cor aparece.");
        // Os movimentos de uma expressão valem para a camada de baixo, que leva o resto junto,
        // ou para cada camada quando a pessoa escolhe.
        foreach (var camada in atual.Camadas.Where(x => !atual.EmCamadas || x.Pai is null || E(atual).Movimentos.Any(m => m.Camada == x.Id)))
        {
            if (atual.EmCamadas) c.Titulo(camada.Nome);
            c.ComMovimentos(p => [.. E(p).Movimentos.Where(m => m.Camada == camada.Id).Select(m => m.Movimento)],
                (p, v) => Mudar(p, id, e => e with { Movimentos = [.. e.Movimentos.Where(m => m.Camada != camada.Id), .. v.Select(m => new MovimentoDaCamada(camada.Id, m))] }), B);
        }
    }

    private static readonly HashSet<string> CoresFixas = ["", "#FF2030", "#3060FF", "#30D060", "#FFD030", "#A040FF", "#000000"];
    private static IEnumerable<Opcao> OutraCor(string cor) => CoresFixas.Contains(cor) ? [] : [new(cor, cor)];

    private void Camada(Campos c, string id, string camada, string nome, bool troca)
    {
        Troca? T(Personagem p) => p.Expressoes.Achar(id)?.Trocas.FirstOrDefault(t => t.Camada == camada);
        Personagem Com(Personagem p, Func<Troca, Troca> f) => Mudar(p, id, e => e with { Trocas = [.. e.Trocas.Where(t => t.Camada != camada), f(e.Trocas.FirstOrDefault(t => t.Camada == camada) ?? new Troca(camada, null))] });
        c.Escolha(nome, _ => [new("nao", "Não muda"), new("sim", "Muda")], p => T(p) is null ? "nao" : "sim",
            (p, v) => v == "sim" ? Com(p, t => t) : Mudar(p, id, e => e with { Trocas = [.. e.Trocas.Where(t => t.Camada != camada)] }));
        if (!troca) return;
        Espaco[] espacos =
        [
            new(B, "Calado", "Vazio nos dois esconde a camada.", p => T(p)?.Silencio, (p, v) => Com(p, t => t with { Silencio = v }), 56),
            new(B, "Falando", "Vazio, continua com a de calado.", p => T(p)?.Fala, (p, v) => Com(p, t => t with { Fala = v }), 56),
        ];
        var fila = new WrapPanel();
        foreach (var e in espacos) fila.Children.Add(e);
        c.Junto(fila, () => { foreach (var e in espacos) e.Atualizar(); })
            .Aviso(p => T(p) is { Silencio: null, Fala: null } ? $"Sem imagem, a expressão esconde {(p.EmCamadas ? "esta camada" : "o personagem")}." : "")
            .Chave("Manter a boca acompanhando a fala", p => T(p)?.ManterBoca == true, (p, v) => Com(p, t => t with { ManterBoca = v })).Dica("A boca continua fazendo A, E e O durante esta expressão.");
    }
}

internal sealed class AbaComandos : EditorDeLista<Comando>
{
    private readonly Action<string> _abrir;
    private HashSet<string> _treinadas = [], _todas = [];

    public AbaComandos(Bancada b, Action<string> abrir) : base(b, "Comandos", "Um comando liga uma expressão quando você diz uma palavra, grita ou muda o tom. O balão acrescenta cinco já prontos.",
        Bancada.BotaoDeIcone("IconeFala", "Acrescentar comandos prontos: socorro, vitória, dormir, obrigado e triste", () => b.Oficina.Mudar(ComandosProntos.Acrescentar)))
    {
        _abrir = abrir;
        var nova = Bancada.BotaoDeIcone("IconeMais", "Novo comando", () => Acrescentar(new Comando
        {
            Id = Personagem.NovoId(), Nome = Bancada.NomeLivre("Comando", B.Oficina.Atual!.Comandos.Select(c => c.Nome)), Expressoes = [.. B.Oficina.Atual!.Expressoes.Take(1).Select(e => e.Id)],
        }));
        ((Panel)((Panel)Children[0]).Children[0]).Children.Insert(0, Campos.Com(nova, new(0, 0, 6, 6)));
        LerPalavras();
        b.Contexto.PerfilMudou += LerPalavras;
        IsVisibleChanged += (_, _) => { if (IsVisible) LerPalavras(); };
    }

    // Só o vocabulário do VozCore reconhece palavras; aqui apenas se escolhe entre elas.
    private void LerPalavras()
    {
        try
        {
            var itens = B.Contexto.Sessao.Perfil is { } p ? B.Contexto.Banco.Itens(p.Id).Where(i => i.Tipo is TipoDeItem.Palavra).ToList() : [];
            _todas = itens.Select(i => i.Texto).ToHashSet(StringComparer.CurrentCultureIgnoreCase);
            _treinadas = itens.Where(i => i.EmUso > 0).Select(i => i.Texto).ToHashSet(StringComparer.CurrentCultureIgnoreCase);
        }
        catch (ErroDoBancoException)
        {
            // A tela Vocabulário explica o que houve com os perfis.
        }
    }

    protected override ImmutableArray<Comando> Ler(Personagem p) => p.Comandos;
    protected override Personagem Trocar(Personagem p, ImmutableArray<Comando> v) => p with { Comandos = v };
    protected override Comando Renomear(Comando c, string id, string nome) => c with { Id = id, Nome = nome };
    protected override (string, string, ImageSource?) Descrever(Personagem p, Comando c) => (c.Nome, (c.Ligado ? "" : "desligado, ") + c.Gatilho switch
    {
        Gatilho.Palavra => c.Palavras.IsEmpty ? "falta a palavra" : string.Join(" + ", c.Palavras),
        var g => Textos.NoMeio(Nomes.Gatilhos[(int)g]),
    }, B.Miniaturas.DaAnimacao(p.Expressoes.Achar(c.Expressoes.FirstOrDefault())?.Trocas.FirstOrDefault()?.Silencio));
    protected override string Forma(Personagem p, Comando c) => $"{c.Gatilho}|{c.Palavras.Length}|{string.Join(',', p.Expressoes.Select(e => e.Id + e.Nome))}|{string.Join(',', _todas)}";

    private static (string Palavra, string Outra)? Confusa(Personagem p, Comando c)
    {
        var outras = p.Comandos.Where(o => o.Id != c.Id && o.Ligado && o.Gatilho == Gatilho.Palavra).SelectMany(o => o.Palavras).ToHashSet();
        foreach (var palavra in c.Palavras)
            if (Parecidas.Achar(palavra, outras) is { } outra) return (palavra, outra);
        return null;
    }

    protected override void Montar(Campos c, string id)
    {
        Comando C(Personagem p) => p.Comandos.Achar(id) ?? new Comando();
        var atual = C(B.Oficina.Atual!);
        c.Titulo("Comando")
            .Texto("Nome", p => C(p).Nome, (p, v) => Mudar(p, id, x => x with { Nome = v }))
            .Chave("Ligado", p => C(p).Ligado, (p, v) => Mudar(p, id, x => x with { Ligado = v })).Dica("Desligado, o comando fica guardado e não faz nada.")
            .Botoes(("Testar", () => B.Tentar(() => B.Oficina.Modulo.Executar(id))), ("Parar tudo", () => B.Tentar(() =>
            {
                B.Oficina.Testar(null);
                B.Oficina.Modulo.Cancelar();
            })))
            .Nota("O teste acontece como na hora de usar: a expressão aparece pela duração dela e sai.")
            .Titulo("Quando")
            .Escolha("Começa com", p => C(p).Gatilho, (p, v) => Mudar(p, id, x => x with { Gatilho = v, Limite = v switch { Gatilho.Volume => -15, Gatilho.Frequencia => 250, Gatilho.Entonacao => 3, _ => 0 } }), Nomes.Gatilhos).Dica("O que faz o rosto mudar.");
        switch (atual.Gatilho)
        {
            case Gatilho.Palavra:
                // Uma palavra por campo, na ordem em que são ditas.
                for (var i = 0; i <= Math.Min(atual.Palavras.Length, 7); i++)
                {
                    var n = i;
                    c.Escolha(n == 0 ? "Palavra" : "E depois", p => [new("", n < C(p).Palavras.Length ? "Tirar esta" : n == 0 ? "Escolha uma palavra" : "Nada mais"),
                            .. _todas.Union(C(p).Palavras, StringComparer.CurrentCultureIgnoreCase).Order(StringComparer.CurrentCultureIgnoreCase).Select(t => new Opcao(t, t))],
                        p => n < C(p).Palavras.Length ? _todas.FirstOrDefault(t => string.Equals(t, C(p).Palavras[n], StringComparison.CurrentCultureIgnoreCase)) ?? C(p).Palavras[n] : "",
                        (p, v) => Mudar(p, id, x => x with
                        {
                            Palavras = v is not { Length: > 0 } ? n < x.Palavras.Length ? x.Palavras.RemoveAt(n) : x.Palavras : n < x.Palavras.Length ? x.Palavras.SetItem(n, v) : x.Palavras.Add(v),
                        }));
                }
                c.Aviso(p => C(p).Palavras.FirstOrDefault(t => !_todas.Contains(t)) is { } falta ? $"“{falta}” não está no vocabulário deste perfil, então não será reconhecida."
                        : C(p).Palavras.FirstOrDefault(t => !_treinadas.Contains(t)) is { } crua ? $"“{crua}” ainda não foi treinada com a sua voz. O reconhecimento melhora depois do treino."
                        : Confusa(p, C(p)) is { } par ? $"“{par.Palavra}” soa parecido com “{par.Outra}”, de outro comando. Uma pode ser ouvida no lugar da outra."
                        : _todas.Count == 0 ? "O perfil de voz ainda não tem palavras. Cadastre na tela Vocabulário." : "")
                    .Botoes(("Abrir o vocabulário", () => _abrir("Vocabulário")))
                    .Numero("Certeza mínima", 10, 100, "%", p => C(p).Confianca, (p, v) => Mudar(p, id, x => x with { Confianca = Math.Clamp(v, SessaoDeVoz.MinimaPossivel, 1) }), 100, dica: "Suba se o comando disparar sem você ter dito a palavra. De 50% para cima, no meio da conversa vale também a certeza das Configurações. Abaixo de 50%, vale só este número, e “Só quando dita sozinha” evita a maioria dos enganos.")
                    .Chave("Só quando dita sozinha", p => C(p).SoSozinha, (p, v) => Mudar(p, id, x => x with { SoSozinha = v })).Nota("Dita sozinha: com silêncio antes e depois. Evita que o comando dispare no meio da conversa.");
                if (atual.Palavras.Length > 1)
                    c.Numero("Entre palavras", 0.2, 10, "s", p => C(p).JanelaMs, (p, v) => Mudar(p, id, x => x with { JanelaMs = v }), 0.001, 0.1, "O maior tempo entre uma palavra e a próxima.");
                break;
            case Gatilho.Volume:
                Lado("Mais alto que", "Mais baixo que").Numero("Volume", -60, 0, "dB", p => C(p).Limite, (p, v) => Mudar(p, id, x => x with { Limite = v })).Dica("Mais perto de zero é mais alto. Um grito passa de uns -15.");
                Durante();
                break;
            case Gatilho.Frequencia:
                Lado("Mais agudo que", "Mais grave que").Numero("Tom", 60, 600, "Hz", p => C(p).Limite, (p, v) => Mudar(p, id, x => x with { Limite = v })).Dica("Vozes graves ficam perto de 100, agudas perto de 250.");
                Durante();
                break;
            default:
                c.Escolha("Entonação", _ => [new("3", "Subindo"), new("1", "Descendo"), new("2", "Estável")], p => $"{C(p).Limite:0}", (p, v) => Mudar(p, id, x => x with { Limite = float.Parse(v!, CultureInfo.InvariantCulture) })).Dica("Para onde o tom da voz vai.");
                Durante();
                break;
        }
        c.Numero("Descanso", 0, 60, "s", p => C(p).IntervaloMs, (p, v) => Mudar(p, id, x => x with { IntervaloMs = v }), 0.001, 0.1, "O menor tempo entre duas vezes.");
        if (atual.Gatilho != Gatilho.Palavra) c.Nota("Volume, tom e entonação são medidas do som. Eles não dizem o que você está sentindo.");
        c.Titulo("O que faz").Escolha("Ação", p => C(p).Acao, (p, v) => Mudar(p, id, x => x with { Acao = v }), Nomes.Acoes).Dica("Ligar mostra a expressão. Desligar tira a que estiver na tela.");
        var expressoes = B.Oficina.Atual!.Expressoes;
        if (expressoes.IsEmpty) c.Nota("Crie primeiro uma expressão, na aba Expressões.");
        foreach (var e in expressoes)
            c.Chave(e.Nome, p => C(p).Expressoes.Contains(e.Id), (p, v) => Mudar(p, id, x => x with { Expressoes = v ? x.Expressoes.Add(e.Id) : x.Expressoes.Remove(e.Id) }));

        Campos<Personagem> Lado(string acima, string abaixo) => c.Escolha("Condição", _ => [new("1", acima), new("0", abaixo)], p => C(p).Acima ? "1" : "0", (p, v) => Mudar(p, id, x => x with { Acima = v == "1" })).Dica("De que lado do valor abaixo a voz precisa estar.");
        void Durante() => c.Numero("Por pelo menos", 0, 5, "s", p => C(p).DuranteMs, (p, v) => Mudar(p, id, x => x with { DuranteMs = v }), 0.001, 0.05).Dica("Quanto a voz precisa ficar assim. Mais tempo dispara menos por engano.");
    }
}
