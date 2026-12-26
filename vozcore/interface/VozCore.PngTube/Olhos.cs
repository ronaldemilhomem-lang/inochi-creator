using System.Collections.Immutable;

namespace VozCore.PngTube;

public enum PosicaoDosOlhos { Abertos, Semi, Fechados }

/// <summary>O que some enquanto a piscada aparece.</summary>
/// <param name="Fala">A camada da fala; nula se a piscada já é dela.</param>
/// <param name="Corpo">A do corpo separado, se a piscada traz o personagem inteiro.</param>
/// <param name="Cobre">Se os olhos abertos também tapariam a boca.</param>
public sealed record Vez(string? Fala, string? Corpo, bool Cobre);

/// <summary>A piscada entra no lugar da fala, e não por cima dela.</summary>
public static class Revezamento
{
    /// <summary>A partir de quanto do personagem uma imagem é ele inteiro.</summary>
    private const float Inteiro = 0.5f;

    /// <param name="parte">O tamanho da parte de uma imagem que aparece; nulo se não dá para saber.</param>
    /// <returns>Nulo se a camada não pisca, ou se a pessoa quer as duas juntas.</returns>
    public static Vez? De(Personagem p, Camada c, Func<ImagemPng, (float W, float H)?> parte)
    {
        if (c.Piscada is null || c.PiscadaEFala == PiscadaEFala.Juntas || p.EDeReacao(c.Id)) return null;
        var boca = MontagemDaBoca.CamadaDaBoca(p);
        var corpo = Corpo.CamadaDe(p);
        if (corpo?.Id == c.Id || corpo?.Id == boca.Id) corpo = null;
        var doCorpo = corpo is null ? 0 : Area(p, corpo, corpo.Silencio, parte);
        var tudo = Math.Max(DaFala(p, boca, parte), doCorpo);
        return new(c.Id == boca.Id ? null : boca.Id,
            doCorpo > 0 && Area(p, c, c.Piscada, parte) >= Inteiro * doCorpo ? corpo!.Id : null,
            c.Id != boca.Id && tudo > 0 && Area(p, c, c.Silencio, parte) >= Inteiro * tudo);
    }

    /// <summary>Se a imagem da piscada é bem menor que a da fala: deve ter só os olhos.</summary>
    public static bool SoOsOlhos(Personagem p, Camada c, Func<ImagemPng, (float W, float H)?> parte) =>
        MontagemDaBoca.CamadaDaBoca(p) is var boca && boca.Id != c.Id && Area(p, c, c.Piscada, parte) is > 0 and var a && a < 0.25f * DaFala(p, boca, parte);

    internal static float DaFala(Personagem p, Camada boca, Func<ImagemPng, (float W, float H)?> parte) =>
        new[] { boca.Silencio, boca.Fala }.Concat(boca.Boca.Values).Select(a => Area(p, boca, a, parte)).FirstOrDefault(a => a > 0);

    /// <summary>A maior das primeiras imagens da animação, em pontos da tela do personagem.</summary>
    internal static float Area(Personagem p, Camada c, string? animacao, Func<ImagemPng, (float W, float H)?> parte)
    {
        var escala = c.Escala;
        for (var pai = p.Camadas.Achar(c.Pai); pai is not null; pai = p.Camadas.Achar(pai.Pai)) escala *= pai.Escala;
        return p.Animacoes.Achar(animacao)?.Imagens.Distinct().Take(5).Select(i => p.Imagens.Achar(i)).OfType<ImagemPng>()
            .Select(i => parte(i) is var (w, h) ? w * h * i.Escala * i.Escala * escala * escala : 0).DefaultIfEmpty(0).Max() ?? 0;
    }
}

/// <summary>
/// Os olhos em uma camada só deles, por cima do personagem: piscam enquanto a boca fala. A
/// piscada é uma animação comum, que a pessoa pode encher de imagens.
/// </summary>
public static class Olhos
{
    /// <summary>O tempo de cada imagem na piscada montada pelo programa.</summary>
    private const float PassagemMs = 45, FechadosMs = 90;

    /// <summary>A camada dos olhos; nula se o personagem não tem.</summary>
    public static Camada? CamadaDe(Personagem p) =>
        p.Camadas.FirstOrDefault(c => c.Tipo == TipoDeCamada.Olhos && !p.EDeReacao(c.Id)) ?? p.Camadas.FirstOrDefault(c => c.OlhosFechados is not null || c.OlhosSemi is not null);

    public static string? Imagem(Personagem p, Camada c, PosicaoDosOlhos onde) => onde switch
    {
        PosicaoDosOlhos.Abertos => p.Animacoes.Achar(c.Silencio)?.Imagens.FirstOrDefault(),
        PosicaoDosOlhos.Semi => c.OlhosSemi,
        _ => c.OlhosFechados,
    };

    /// <summary>
    /// Põe ou tira uma das três imagens. Na primeira, cria a camada, que acompanha os movimentos
    /// do personagem. Uma piscada que a pessoa mudou à mão não é refeita.
    /// </summary>
    /// <param name="imagem">Uma que já está no personagem; nula tira.</param>
    public static Personagem Por(Personagem p, PosicaoDosOlhos onde, string? imagem)
    {
        var c = CamadaDe(p);
        if (c is null)
        {
            if (imagem is null) return p;
            var corpo = p.Camadas.FirstOrDefault(x => x.Pai is null && !p.EDeReacao(x.Id)) ?? p.Camadas[0];
            c = new Camada { Id = Personagem.NovoId(), Nome = "Olhos", Tipo = TipoDeCamada.Olhos, Pai = corpo.Id };
            // Logo acima do rosto: o cabelo, o chapéu e as outras partes continuam na frente.
            var rosto = new[] { corpo.Id, MontagemDaBoca.CamadaDaBoca(p).Id };
            var lugar = p.Camadas.Select((x, i) => (x, i)).Where(x => rosto.Contains(x.x.Id)).Max(x => x.i) + 1;
            p = (p with { Camadas = p.Camadas.Insert(lugar, c) }).EsconderNasInteiras(p, c.Id);
        }
        var id = c.Id;
        var minha = p.Animacoes.Achar(c.Piscada) is null || Montada(p, c);
        if (onde == PosicaoDosOlhos.Abertos)
        {
            var antes = p.Animacoes.Achar(c.Silencio);
            if (imagem is null) p = p with { Camadas = p.Camadas.Trocar(id, x => x with { Silencio = null, Fala = null }) };
            else if (antes is not null) p = p with { Animacoes = p.Animacoes.Trocar(antes.Id, a => a with { Imagens = [imagem], Duracoes = [] }) };
            else
            {
                var a = new Animacao { Id = Personagem.NovoId(), Nome = "Olhos abertos", Imagens = [imagem] };
                p = p with { Animacoes = p.Animacoes.Add(a), Camadas = p.Camadas.Trocar(id, x => x with { Silencio = a.Id }) };
            }
            return p.Corrigido();
        }
        p = p with { Camadas = p.Camadas.Trocar(id, x => onde == PosicaoDosOlhos.Semi ? x with { OlhosSemi = imagem } : x with { OlhosFechados = imagem }) };
        return (minha ? Montar(p, id) : p).Corrigido();
    }

    /// <summary>Se a piscada ainda é a que o programa montou.</summary>
    public static bool Montada(Personagem p, Camada c) => p.Animacoes.Achar(c.Piscada) is { } a && a.Imagens.SequenceEqual(Padrao(c)) && a.Duracoes.SequenceEqual(Tempos(c));

    private static ImmutableArray<string> Padrao(Camada c) => (c.OlhosSemi, c.OlhosFechados) switch
    {
        ({ } s, { } f) => [s, f, s],
        (null, { } f) => [f],
        ({ } s, null) => [s],
        _ => [],
    };
    private static ImmutableArray<float> Tempos(Camada c) => c is { OlhosSemi: not null, OlhosFechados: not null } ? [PassagemMs, FechadosMs, PassagemMs] : Padrao(c).IsEmpty ? [] : [2 * PassagemMs + FechadosMs];

    /// <summary>Refaz a piscada com as três imagens: semiabertos, fechados e semiabertos.</summary>
    public static Personagem Montar(Personagem p, string camada)
    {
        if (p.Camadas.Achar(camada) is not { } c) return p;
        var imagens = Padrao(c);
        if (imagens.IsEmpty) return p with { Animacoes = p.Animacoes.Achar(c.Piscada) is null ? p.Animacoes : p.Animacoes.Sem(c.Piscada!), Camadas = p.Camadas.Trocar(camada, x => x with { Piscada = null, PiscadaFalando = null }) };
        var a = (p.Animacoes.Achar(c.Piscada) ?? new Animacao { Id = Personagem.NovoId(), Nome = "Piscada", Suavizacao = Suavizacao.Instantanea }) with { Imagens = imagens, Duracoes = Tempos(c), QuadrosDeEntrada = 0, QuadrosDeSaida = 0 };
        return p with
        {
            Animacoes = p.Animacoes.Achar(a.Id) is null ? p.Animacoes.Add(a) : p.Animacoes.Trocar(a.Id, _ => a),
            Camadas = p.Camadas.Trocar(camada, x => x with { Piscada = a.Id, PiscadaFalando = a.Id }),
        };
    }
}
