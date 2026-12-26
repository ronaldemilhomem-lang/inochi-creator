using System.Collections.Immutable;
using System.Globalization;
using System.Text.RegularExpressions;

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

    /// <summary>Um número digitado: “2,5” e “2.5” são o mesmo, e “1.500” é mil e quinhentos onde o ponto separa os milhares.</summary>
    public static bool LerNumero(string texto, CultureInfo cultura, out double valor)
    {
        var (decimais, milhares) = (cultura.NumberFormat.NumberDecimalSeparator, cultura.NumberFormat.NumberGroupSeparator);
        var t = texto.Trim();
        if (decimais == "," && milhares == ".") t = Regex.IsMatch(t, @"^-?[1-9]\d{0,2}(\.\d{3})+(,\d*)?$") ? t.Replace(".", "") : t.Replace('.', ',');
        return double.TryParse(t, NumberStyles.Float, cultura, out valor) && double.IsFinite(valor);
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

    /// <summary>A imagem que representa o personagem: a escolhida, ou a de silêncio.</summary>
    public static ImagemPng? Rosto(this Personagem p) =>
        p.Imagens.Achar(p.Miniatura) ?? p.Imagens.Achar(p.Animacoes.Achar(MontagemDaBoca.CamadaDaBoca(p).Silencio)?.Imagens.FirstOrDefault()) ?? p.Imagens.FirstOrDefault();

    /// <summary>Imagens recém-importadas, no tamanho e no lugar do personagem. A primeira de todas decide a tela dele.</summary>
    public static Personagem Encaixar(this Personagem p, ImmutableArray<ImagemPng> novas, out ImmutableArray<ImagemPng> prontas)
    {
        const int MaiorTela = 2048;
        if (p.Imagens.IsEmpty && novas is [var primeira, ..])
        {
            var k = Math.Min(1.0, (double)MaiorTela / Math.Max(primeira.Largura, primeira.Altura));
            p = p with { Largura = Math.Max(64, (int)Math.Round(primeira.Largura * k)), Altura = Math.Max(64, (int)Math.Round(primeira.Altura * k)) };
        }
        var q = p;
        prontas = [.. novas.Select(n => Reacoes.Posicionar(q, n, (Math.Max(1, q.Largura), Math.Max(1, q.Altura))))];
        return p;
    }

    /// <summary>Uma cópia logo depois do original, com outro Id e outro nome.</summary>
    public static ImmutableArray<T> Duplicar<T>(this ImmutableArray<T> lista, string id, Func<T, T> copia) where T : class, IComId =>
        lista.Achar(id) is { } x ? lista.Insert(lista.IndexOf(x) + 1, copia(x)) : lista;

    // --- As imagens de uma animação, cada uma com o próprio tempo ---

    private static List<Quadrinho> Quadros(Animacao a) => [.. a.Imagens.Select((id, i) => new Quadrinho(id, i < a.Duracoes.Length ? a.Duracoes[i] : 0))];

    /// <summary>Muda a lista de imagens sem que o tempo de uma vá parar em outra.</summary>
    public static Animacao ComQuadros(this Animacao a, Action<List<Quadrinho>> mudar)
    {
        var q = Quadros(a);
        mudar(q);
        return a with { Imagens = [.. q.Select(x => x.Imagem)], Duracoes = q.Exists(x => x.Ms > 0) ? [.. q.Select(x => x.Ms)] : [] };
    }

    /// <summary>Todos os lugares do personagem que usam esta imagem, com palavras.</summary>
    public static ImmutableArray<string> UsosDaImagem(this Personagem p, string id) =>
    [
        .. p.Animacoes.Where(a => a.Imagens.Contains(id)).Select(a => a.Nome),
        .. p.Camadas.Where(c => c.OlhosSemi == id || c.OlhosFechados == id).Select(c => $"olhos de {c.Nome}"),
    ];
}
