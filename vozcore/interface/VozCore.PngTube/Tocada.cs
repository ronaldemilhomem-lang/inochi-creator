using System.Collections.Immutable;

namespace VozCore.PngTube;

public readonly record struct Quadrinho(string Imagem, float Ms);

/// <summary>
/// Uma animação como ela toca de verdade: as imagens de entrada, que passam uma vez, o meio,
/// que se repete, e as de saída.
/// </summary>
public sealed record Tocada(ImmutableArray<Quadrinho> Quadros, int Entrada, int Saida)
{
    public static Tocada De(Personagem p, Animacao a)
    {
        IEnumerable<Quadrinho> Um(Animacao? x) => x is null ? [] : x.Imagens.Select((id, i) => new Quadrinho(id, x.DuracaoDe(i)));
        if (a.Suavizacao == Suavizacao.Quadros)
        {
            // A pessoa pode ter tirado imagens depois de escolher quantas são da entrada e da saída.
            var entrada = Math.Clamp(a.QuadrosDeEntrada, 0, a.Imagens.Length);
            return new([.. Um(a)], entrada, Math.Clamp(a.QuadrosDeSaida, 0, a.Imagens.Length - entrada));
        }
        if (a.Suavizacao != Suavizacao.Propria) return new([.. Um(a)], 0, 0);
        var (antes, depois) = (p.Animacoes.Achar(a.EntradaId), p.Animacoes.Achar(a.SaidaId));
        return new([.. Um(antes), .. Um(a), .. Um(depois)], antes?.Imagens.Length ?? 0, depois?.Imagens.Length ?? 0);
    }

    /// <summary>Da entrada até o meio terminar, sem a saída. A que repete sem parar conta uma volta.</summary>
    public float TempoAteSair(Animacao a)
    {
        var tempos = Quadros.Select(q => q.Ms).ToArray();
        var meio = tempos[Entrada..^Saida];
        var volta = meio.Sum();
        if (a.Repeticao == Repeticao.IdaEVolta && meio.Length > 1) volta = 2 * volta - meio[0] - meio[^1];
        var vezes = a.Repeticao is Repeticao.UmaVez ? 1 : Math.Max(1, a.Vezes);
        return tempos[..Entrada].Sum() + volta * vezes;
    }

    /// <summary>Quanto a expressão dura quando termina com a animação: a mais comprida das que ela mostra.</summary>
    public static float TempoDe(Personagem p, Expressao e)
    {
        var tempos = e.Trocas.SelectMany(t => new[] { t.Silencio, t.Fala }).Distinct().Select(id => p.Animacoes.Achar(id)).OfType<Animacao>()
            .Where(a => !a.Imagens.IsEmpty).Select(a => De(p, a).TempoAteSair(a)).DefaultIfEmpty(0).Max();
        return Math.Max(50, tempos);
    }
}
