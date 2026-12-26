using System.Collections.Immutable;
using System.Globalization;
using System.Text;

namespace VozCore.PngTube;

/// <summary>Um arquivo de uma importação em lote: onde ele parece entrar, e se o nome deixa dúvida.</summary>
public sealed record ArquivoDoLote(string Arquivo, Visema? Lugar, bool Certo);

/// <summary>
/// A montagem rápida da boca: uma imagem do personagem inteiro para cada posição. Só mexe nas
/// posições que a pessoa trocou; abrir e salvar um personagem antigo não muda a fala dele.
/// </summary>
public sealed class MontagemDaBoca
{
    /// <summary>A abertura comum, usada no modo simples.</summary>
    public const Visema Aberta = Visema.Desconhecido;
    public static readonly ImmutableArray<Visema> Vogais = [Visema.Fechada, Visema.A, Visema.E, Visema.I, Visema.O, Visema.U];
    public static readonly ImmutableArray<Visema> Simples = [Visema.Fechada, Aberta];
    private const int MaiorTela = 2048;

    /// <param name="Animacao">A que já está no personagem; nula em um arquivo que ainda vai entrar.</param>
    /// <param name="Problema">Por que o arquivo não serve sozinho; nulo se serve.</param>
    private sealed record Lugar(string Arquivo, int Largura, int Altura, string? Animacao, string? Problema, bool DeAntes);

    private readonly Estante _estante;
    private readonly bool _nova;
    private readonly Camada _original;
    private readonly ImmutableArray<ImagemPng> _imagensDeAntes;
    private readonly Dictionary<Visema, Lugar> _lugares = [];
    private readonly HashSet<Visema> _mexidos = [];
    private readonly HashSet<string> _criadas = [];
    private bool _aplicada;

    /// <param name="camada">A que tem a boca; nula escolhe sozinha.</param>
    public MontagemDaBoca(Estante estante, Personagem p, string? camada = null)
    {
        _estante = estante;
        _nova = p.Imagens.IsEmpty;
        _original = p.Camadas.Achar(camada) ?? CamadaDaBoca(p);
        EraDeVogais = _nova || Vogais.Skip(1).Any(_original.Boca.ContainsKey);
        EmVogais = EraDeVogais;
        _imagensDeAntes = p.Imagens;
        foreach (var v in Vogais.Add(Aberta))
        {
            var animacao = v switch { Visema.Fechada => _original.Silencio ?? _original.Boca.GetValueOrDefault(v), Aberta => _original.Fala ?? _original.Boca.GetValueOrDefault(v), _ => _original.Boca.GetValueOrDefault(v) };
            if (p.Animacoes.Achar(animacao) is { Imagens.Length: > 0 } a && p.Imagens.Achar(a.Imagens[0]) is { } i)
                _lugares[v] = new(estante.CaminhoDe(p.Id, i), i.Largura, i.Altura, a.Id, null, true);
        }
    }

    public string Camada => _original.Id;
    /// <summary>Seis posições, ou só fechada e aberta. Trocar não apaga as escolhas do outro modo.</summary>
    public bool EmVogais { get; set; }
    private bool EraDeVogais { get; }
    public ImmutableArray<Visema> Formas => EmVogais ? Vogais : Simples;
    /// <summary>A pessoa trocou alguma imagem ou o modo.</summary>
    public bool Mudou => _mexidos.Count > 0 || EmVogais != EraDeVogais;

    public static Camada CamadaDaBoca(Personagem p) =>
        p.Camadas.FirstOrDefault(c => c.Boca.Count > 0) ?? p.Camadas.FirstOrDefault(c => c.Tipo == TipoDeCamada.Boca) ?? p.Camadas.FirstOrDefault(c => !p.EDeReacao(c.Id)) ?? p.Camadas[0];

    public string? Arquivo(Visema v) => _lugares.GetValueOrDefault(v)?.Arquivo;

    /// <summary>Põe um arquivo na posição. Um que não serve também fica, para a pessoa ver qual é e trocar.</summary>
    public void Por(Visema v, string arquivo)
    {
        _mexidos.Add(v);
        try
        {
            var i = ModuloVisual.Examinar(arquivo);
            _lugares[v] = new(arquivo, i.Largura, i.Altura, null, i.Vazia ? "É toda transparente: não há nada para mostrar." : null, false);
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException)
        {
            _lugares[v] = new(arquivo, 0, 0, null, !File.Exists(arquivo) ? "O arquivo não está mais no lugar." : erro is ErroDoPngTubeException ? erro.Message : "O arquivo está em uso ou não pode ser lido.", false);
        }
    }

    public void Tirar(Visema v)
    {
        if (_lugares.Remove(v)) _mexidos.Add(v);
    }

    public ImmutableArray<Visema> Faltam => [.. Formas.Where(v => !_lugares.ContainsKey(v))];

    /// <summary>O que impede cada posição do modo em uso; as outras continuam valendo.</summary>
    public IReadOnlyDictionary<Visema, string> Problemas()
    {
        var saida = new Dictionary<Visema, string>();
        var certo = TamanhoCerto();
        foreach (var v in Formas)
        {
            if (_lugares.GetValueOrDefault(v) is not { DeAntes: false } l) continue;
            if (l.Problema is { } problema) saida[v] = problema;
            else if (!File.Exists(l.Arquivo)) saida[v] = "O arquivo não está mais no lugar.";
            else if (certo is { } t && (l.Largura, l.Altura) != t) saida[v] = $"Tem {l.Largura} × {l.Altura} pontos. As outras têm {t.Largura} × {t.Altura}.";
        }
        return saida;
    }

    /// <summary>
    /// O tamanho que a maioria tem; no empate, o da boca fechada. Nulo se não há com o que
    /// comparar, ou se o personagem veio do editor completo com recortes de vários tamanhos.
    /// </summary>
    private (int Largura, int Altura)? TamanhoCerto()
    {
        var bons = Formas.Where(_lugares.ContainsKey).Select(v => (V: v, L: _lugares[v])).Where(x => x.L.Problema is null).ToList();
        if (bons.Where(x => x.L.DeAntes).Select(x => (x.L.Largura, x.L.Altura)).Distinct().Skip(1).Any()) return null;
        return bons.GroupBy(x => (x.L.Largura, x.L.Altura)).OrderByDescending(g => g.Any(x => x.L.DeAntes)).ThenByDescending(g => g.Count()).ThenBy(g => g.Min(x => x.V))
            .Select(g => ((int, int)?)g.Key).FirstOrDefault();
    }

    /// <summary>
    /// O personagem com a boca montada até aqui. As posições vazias ou com problema ficam de
    /// fora. Pode ser chamado a cada mudança: cada arquivo entra uma vez só.
    /// </summary>
    public Personagem Aplicar(Personagem p)
    {
        if (!(Mudou || _aplicada) || p.Camadas.Achar(Camada) is null) return p;
        _aplicada = true;
        var ruins = Problemas();
        var tela = _nova && TamanhoCerto() is { } t ? t : ((int Largura, int Altura)?)null;
        if (tela is { } nova)
        {
            var k = Math.Min(1.0, (double)MaiorTela / Math.Max(nova.Largura, nova.Altura));
            p = p with { Largura = Math.Max(64, (int)Math.Round(nova.Largura * k)), Altura = Math.Max(64, (int)Math.Round(nova.Altura * k)) };
        }
        foreach (var v in Formas)
        {
            if (_lugares.GetValueOrDefault(v) is not { Animacao: null } l || ruins.ContainsKey(v)) continue;
            var (novas, recusadas) = _estante.Importar(p.Id, [l.Arquivo]);
            if (novas.IsEmpty) throw new ErroDoPngTubeException($"{Path.GetFileName(l.Arquivo)}: {recusadas[0].Motivo}");
            var a = new Animacao { Id = Personagem.NovoId(), Nome = Nome(v), Imagens = [novas[0].Id] };
            _criadas.Add(a.Id);
            _lugares[v] = l with { Animacao = a.Id };
            p = p with { Imagens = p.Imagens.Add(novas[0]), Animacoes = p.Animacoes.Add(a) };
        }
        // O que entrou e depois foi trocado não precisa ficar.
        var usadas = _lugares.Where(x => Formas.Contains(x.Key)).Select(x => x.Value.Animacao).ToHashSet();
        foreach (var a in p.Animacoes.Where(a => _criadas.Contains(a.Id) && !usadas.Contains(a.Id)).ToList())
        {
            p = p with { Animacoes = p.Animacoes.Sem(a.Id), Imagens = p.Imagens.Sem(a.Imagens[0]) };
            foreach (var (v, l) in _lugares.Where(x => x.Value.Animacao == a.Id).ToList()) _lugares[v] = l with { Animacao = null };
        }
        var minhas = p.Animacoes.Where(a => _criadas.Contains(a.Id)).Select(a => a.Imagens[0]).ToHashSet();
        p = p with { Imagens = [.. p.Imagens.Select(i => minhas.Contains(i.Id) ? Encaixar(p, i, _imagensDeAntes) : i)] };

        string? A(Visema v) => ruins.ContainsKey(v) ? null : _lugares.GetValueOrDefault(v)?.Animacao;
        var c = _original;
        var boca = c.Boca;
        void Usar(Visema v, string? animacao) => boca = animacao is null ? boca.Remove(v) : boca.SetItem(v, animacao);
        if (!EmVogais)
        {
            if (EraDeVogais) foreach (var v in Vogais.Add(Aberta)) Usar(v, null);
            c = c with { Silencio = A(Visema.Fechada), Fala = A(Aberta) };
        }
        else
        {
            foreach (var v in Vogais.Skip(1)) if (_mexidos.Contains(v)) Usar(v, A(v));
            if (_mexidos.Contains(Visema.Fechada) || !EraDeVogais)
            {
                c = c with { Silencio = A(Visema.Fechada) };
                Usar(Visema.Fechada, A(Visema.Fechada));
            }
            // A de E também serve para o som que não tem imagem, a menos que já houvesse outra para isso.
            var antiga = _original.Boca.GetValueOrDefault(Visema.E);
            if (_mexidos.Contains(Visema.E) || !EraDeVogais || _nova)
            {
                var reserva = A(Visema.E) ?? A(Visema.A) ?? A(Visema.O) ?? A(Visema.I) ?? A(Visema.U) ?? _original.Fala;
                if (!EraDeVogais || _original.Fala is null || _original.Fala == antiga) c = c with { Fala = reserva };
                if (!EraDeVogais || !_original.Boca.TryGetValue(Aberta, out var comum) || comum == antiga) Usar(Aberta, reserva);
            }
        }
        return (p with
        {
            Camadas = p.Camadas.Trocar(Camada, x => x with { Silencio = c.Silencio, Fala = c.Fala, Boca = boca }),
            Boca = EmVogais ? p.Boca with { Fonemas = true } : p.Boca,
        }).Corrigido();
    }

    /// <summary>
    /// No lugar de uma imagem do mesmo tamanho que o personagem já tinha; sem nenhuma, do
    /// tamanho da tela dele.
    /// </summary>
    internal static ImagemPng Encaixar(Personagem p, ImagemPng nova, ImmutableArray<ImagemPng> antigas)
    {
        if (antigas.FirstOrDefault(i => i.Id != nova.Id && (i.Largura, i.Altura) == (nova.Largura, nova.Altura)) is { } m)
            return nova with { Escala = m.Escala, X = m.X, Y = m.Y, AlinharX = m.AlinharX, AlinharY = m.AlinharY, Rotacao = m.Rotacao, Espelhar = m.Espelhar };
        return nova with { Escala = Math.Min((float)p.Largura / nova.Largura, (float)p.Altura / nova.Altura) };
    }

    /// <summary>O nome de cada posição para a pessoa.</summary>
    public static string Nome(Visema v) => v switch { Visema.Fechada => "Fechada", Aberta => "Aberta", _ => v.ToString() };

    // --- Vários arquivos de uma vez ---

    private static readonly Dictionary<string, Visema> Palavras = new(StringComparer.Ordinal)
    {
        ["fechada"] = Visema.Fechada, ["fechado"] = Visema.Fechada, ["silencio"] = Visema.Fechada, ["calado"] = Visema.Fechada, ["calada"] = Visema.Fechada, ["closed"] = Visema.Fechada, ["idle"] = Visema.Fechada,
        ["aberta"] = Aberta, ["aberto"] = Aberta, ["falando"] = Aberta, ["open"] = Aberta, ["talk"] = Aberta, ["talking"] = Aberta,
        ["a"] = Visema.A, ["e"] = Visema.E, ["i"] = Visema.I, ["o"] = Visema.O, ["u"] = Visema.U,
    };
    private static readonly HashSet<string> Enfeites = ["boca", "vogal", "som", "letra", "mouth", "png"];

    /// <summary>
    /// Descobre pelo nome onde cada arquivo entra, em qualquer ordem. Nomes repetidos ou que
    /// podem querer dizer outra coisa voltam sem certeza, para a pessoa confirmar.
    /// </summary>
    public static ImmutableArray<ArquivoDoLote> Identificar(IReadOnlyCollection<string> arquivos)
    {
        var partes = arquivos.Select(a => (Arquivo: a, Pedacos: Pedacos(Path.GetFileNameWithoutExtension(a)))).ToList();
        // "lila_a", "lila_e": o que todos têm igual não diz nada.
        var comuns = partes.Count < 2 ? [] : partes.Skip(1).Aggregate(partes[0].Pedacos.ToHashSet(), (s, x) => { s.IntersectWith(x.Pedacos); return s; });
        var lidos = partes.Select(x =>
        {
            var uteis = x.Pedacos.Where(t => (!comuns.Contains(t) || Palavras.ContainsKey(t)) && !Enfeites.Contains(t) && !t.All(char.IsAsciiDigit)).Distinct().ToList();
            var lugares = uteis.Where(Palavras.ContainsKey).Select(t => Palavras[t]).Distinct().ToList();
            Visema? lugar = lugares.Count == 0 ? null : lugares[0];
            // "gato e cachorro" não é a vogal E.
            return new ArquivoDoLote(x.Arquivo, lugar, lugares.Count == 1 && uteis.Count == 1);
        }).ToList();
        return [.. lidos.Select(l => l with { Certo = l.Certo && lidos.Count(o => o.Lugar == l.Lugar) == 1 })];
    }

    private static List<string> Pedacos(string nome)
    {
        var b = new StringBuilder();
        var antes = ' ';
        foreach (var c in nome.Normalize(NormalizationForm.FormD))
        {
            if (CharUnicodeInfo.GetUnicodeCategory(c) == UnicodeCategory.NonSpacingMark) continue;
            // "BocaA" e "vogal1" também se separam.
            if ((char.IsUpper(c) && char.IsLower(antes)) || (char.IsAsciiDigit(c) != char.IsAsciiDigit(antes))) b.Append(' ');
            b.Append(char.IsLetterOrDigit(c) ? char.ToLowerInvariant(c) : ' ');
            antes = c;
        }
        return [.. b.ToString().Split(' ', StringSplitOptions.RemoveEmptyEntries)];
    }
}
