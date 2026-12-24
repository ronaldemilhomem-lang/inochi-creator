using System.Collections.Immutable;

namespace VozCore.PngTube;

/// <summary>As mudanças do editor que mexem em mais de um lugar do personagem.</summary>
public static class Edicao
{
    public static ImmutableArray<T> Trocar<T>(this ImmutableArray<T> lista, string id, Func<T, T> mudar) where T : IComId => [.. lista.Select(x => x.Id == id ? mudar(x) : x)];

    public static ImmutableArray<T> Sem<T>(this ImmutableArray<T> lista, string id) where T : IComId => lista.RemoveAll(x => x.Id == id);

    /// <summary>Leva um item para outra posição, contada sem ele.</summary>
    public static ImmutableArray<T> Mover<T>(this ImmutableArray<T> lista, string id, int para) where T : IComId
    {
        var item = lista.FirstOrDefault(x => x.Id == id);
        if (item is null) return lista;
        var resto = lista.Sem(id);
        return resto.Insert(Math.Clamp(para, 0, resto.Length), item);
    }

    public static T? Achar<T>(this ImmutableArray<T> lista, string? id) where T : class, IComId => id is null ? null : lista.FirstOrDefault(x => x.Id == id);

    /// <summary>Outro PNG no lugar, com a posição, a escala e todas as ligações de antes.</summary>
    public static Personagem TrocarImagem(this Personagem p, string id, ImagemPng nova) => p with
    {
        Imagens = p.Imagens.Trocar(id, i => i with { Arquivo = nova.Arquivo, Largura = nova.Largura, Altura = nova.Altura, Transparente = nova.Transparente }),
    };

    /// <summary>
    /// Troca de uma vez as imagens que têm o mesmo nome das novas, como ao exportar de novo
    /// do programa de desenho. As que não têm par ficam de fora da resposta.
    /// </summary>
    public static Personagem TrocarPeloNome(this Personagem p, IEnumerable<ImagemPng> novas, out ImmutableArray<ImagemPng> semPar)
    {
        var sobra = ImmutableArray.CreateBuilder<ImagemPng>();
        foreach (var nova in novas)
        {
            var antigas = p.Imagens.Where(i => string.Equals(i.Nome, nova.Nome, StringComparison.CurrentCultureIgnoreCase)).ToList();
            if (antigas.Count == 0) sobra.Add(nova);
            foreach (var antiga in antigas) p = p.TrocarImagem(antiga.Id, nova);
        }
        semPar = sobra.ToImmutable();
        return p;
    }

    /// <summary>Tira um item e as ligações que apontavam para ele.</summary>
    public static Personagem Sem(this Personagem p, string id) => (p with
    {
        Imagens = p.Imagens.Sem(id), Animacoes = p.Animacoes.Sem(id), Camadas = p.Camadas.Sem(id), Expressoes = p.Expressoes.Sem(id), Comandos = p.Comandos.Sem(id),
    }).Corrigido();
}
