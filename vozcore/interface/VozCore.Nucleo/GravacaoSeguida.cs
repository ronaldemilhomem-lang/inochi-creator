namespace VozCore.Nucleo;

/// <summary>Várias gravações da mesma palavra com um toque só.</summary>
public static class GravacaoSeguida
{
    /// <summary>Quantas ruins seguidas bastam para parar: a pessoa saiu ou algo está errado.</summary>
    public const int MaximoDeRuins = 3;

    /// <param name="Numero">A gravação que vai ser feita agora, a partir de 1.</param>
    /// <param name="Anterior">Como ficou a de antes; nula na primeira.</param>
    public sealed record Passo(int Numero, int Meta, Avaliacao? Anterior);

    /// <param name="Guardadas">As que entraram no treino.</param>
    /// <param name="Ultima">A que fez parar, se foi uma ruim.</param>
    public sealed record Resultado(int Guardadas, Avaliacao? Ultima);

    /// <summary>
    /// Grava até a palavra ter <paramref name="meta"/> gravações boas. Quem já chegou lá grava
    /// só mais uma. A recusada ou separada não conta, e a pessoa repete.
    /// </summary>
    /// <param name="boas">As que já existem.</param>
    public static async Task<Resultado> Fazer(int boas, int meta, Func<Task<float[]>> gravar, Func<float[], Task<Avaliacao>> guardar, Action<Passo> dizer)
    {
        meta = Math.Max(meta, boas + 1);
        Avaliacao? anterior = null;
        for (var (feitas, ruins) = (0, 0); ;)
        {
            dizer(new(boas + feitas + 1, meta, anterior));
            var audio = await gravar();
            try
            {
                anterior = await guardar(audio);
            }
            finally
            {
                Array.Clear(audio);
            }
            if (Boa(anterior)) (feitas, ruins) = (feitas + 1, 0);
            else if (++ruins == MaximoDeRuins) return new(feitas, anterior);
            if (boas + feitas == meta) return new(feitas, null);
        }
    }

    public static bool Boa(Avaliacao a) => a.Amostra is not null && a.Separada.Length == 0;
}
