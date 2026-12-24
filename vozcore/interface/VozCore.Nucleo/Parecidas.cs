namespace VozCore.Nucleo;

/// <summary>Avisa quando duas palavras soam tão perto que uma pode ser ouvida no lugar da outra.</summary>
public static class Parecidas
{
    private const double Limite = 0.3;

    /// <returns>A que mais se parece com <paramref name="palavra"/>; nulo se nenhuma chega perto.</returns>
    public static string? Achar(string palavra, IEnumerable<string> outras)
    {
        var a = Sons(palavra);
        if (a.Length == 0) return null;
        var melhor = (Palavra: (string?)null, Distancia: double.MaxValue);
        foreach (var o in outras.Where(o => !string.Equals(o, palavra, StringComparison.CurrentCultureIgnoreCase)))
            if (Distancia(a, Sons(o)) is var d && d < melhor.Distancia) melhor = (o, d);
        return melhor.Distancia <= Limite ? melhor.Palavra : null;
    }

    /// <summary>De 0, quando soam igual, a 1.</summary>
    public static double Distancia(string a, string b) => Distancia(Sons(a), Sons(b));

    private static readonly Dictionary<string, string> Classes = Fonema.Todos.GroupBy(f => f.Simbolo).ToDictionary(g => g.Key, g => g.First().Classe);

    private static string[] Sons(string palavra) => MotorVocal.Pronunciar(palavra).Split(' ', StringSplitOptions.RemoveEmptyEntries);

    private static double Distancia(string[] a, string[] b)
    {
        if (a.Length > b.Length) (a, b) = (b, a);
        if (a.Length == 0) return 1;
        var inteira = Alinhar(a, b, false) / b.Length;
        // Uma palavra dita dentro da outra dispara junto com ela. As muito curtas o motor só ouve sozinhas.
        return a.Length >= 4 && Alinhar(a, b, true) / a.Length <= Limite / 2 ? Math.Min(inteira, Limite / 2) : inteira;
    }

    private static double Alinhar(string[] a, string[] b, bool dentro)
    {
        var antes = Enumerable.Range(0, b.Length + 1).Select(j => dentro ? 0.0 : j).ToArray();
        for (var i = 1; i <= a.Length; i++)
        {
            var agora = new double[b.Length + 1];
            agora[0] = i;
            for (var j = 1; j <= b.Length; j++)
                agora[j] = Math.Min(antes[j - 1] + Troca(a[i - 1], b[j - 1]), Math.Min(antes[j], agora[j - 1]) + 1);
            antes = agora;
        }
        return dentro ? antes.Min() : antes[^1];
    }

    // Sons da mesma família, como p e t, são os que o motor mais confunde. As vogais de cada
    // grupo trocam de lugar conforme a palavra seguinte e o sotaque.
    private static double Troca(string a, string b) =>
        a == b ? 0
        : Vogais.Any(v => v.Contains(a) && v.Contains(b)) ? 0.25
        : Classes.TryGetValue(a, out var x) && Classes.TryGetValue(b, out var y) && x == y ? 0.5 : 1;

    private static readonly string[][] Vogais = [["o", "ɔ", "u"], ["e", "ɛ", "i"]];
}
