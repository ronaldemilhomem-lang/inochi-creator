using System.Collections.Immutable;

namespace VozCore.PngTube;

public enum PosicaoDosOlhos { Abertos, Semi, Fechados }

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
            // Logo acima do que já existe, e abaixo do que só aparece em reações.
            var lugar = p.Camadas.Select((x, i) => (x, i)).Where(x => !p.EDeReacao(x.x.Id)).Select(x => x.i + 1).DefaultIfEmpty(p.Camadas.Length).Max();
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
