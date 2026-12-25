using System.Collections.Immutable;
using System.Text.RegularExpressions;
using VozCore.Nucleo;

namespace VozCore.PngTube;

// O que a pessoa monta no editor. Tudo é somente leitura: cada mudança cria um novo
// personagem, e é isso que faz o desfazer ser simples e o salvamento, seguro. As ligações
// são feitas pelo Id, então trocar uma imagem ou mudar a ordem não quebra nada.

/// <summary>Formas da boca. Um personagem não precisa ter todas.</summary>
public enum Visema { Fechada, A, E, I, O, U, Nasal, Labial, Labiodental, Dental, Palatal, Velar, Desconhecido }

public enum Repeticao { Continua, UmaVez, IdaEVolta, Aleatoria }

public enum Curva { Linear, Suave, Acelera, Desacelera, Elastica, Quica }

public enum Gesto { Respiracao, Balanco, Flutuacao, Salto, Tremor, Impacto, Volume }

public enum Quando { Sempre, Falando, Calado, AoComecarAFalar }

public enum Efeito { Nenhum, Dissolver, Crescer, Deslizar, Pular }

public enum Gatilho { Palavra, Volume, Frequencia, Entonacao }

public enum AcaoDoComando { Ativar, Alternar, Cancelar }

public enum TipoDeCamada { Inteiro, Grupo, Corpo, Cabeca, Cabelo, Olhos, Sobrancelhas, Boca, Bracos, Roupas, Acessorios, Efeitos }

public interface IComId
{
    string Id { get; }
}

public sealed record ImagemPng : IComId
{
    public string Id { get; init; } = "";
    public string Nome { get; init; } = "";
    /// <summary>Nome do arquivo na pasta do personagem: o SHA-256 do conteúdo.</summary>
    public string Arquivo { get; init; } = "";
    public int Largura { get; init; }
    public int Altura { get; init; }
    public bool Transparente { get; init; }
    /// <summary>Qual ponto da imagem encosta no mesmo ponto da tela: 0 é o começo, 1 é o fim.</summary>
    public float AlinharX { get; init; } = 0.5f;
    public float AlinharY { get; init; } = 1;
    public float X { get; init; }
    public float Y { get; init; }
    public float Escala { get; init; } = 1;
    public float Rotacao { get; init; }
    public bool Espelhar { get; init; }
    /// <summary>Cor de fundo que vira transparência, como "#00FF00"; vazia para não mexer.</summary>
    public string TirarCor { get; init; } = "";
    public float Tolerancia { get; init; } = 0.1f;
}

/// <summary>Uma ou mais imagens em sequência. Com uma só, é uma imagem parada.</summary>
public sealed record Animacao : IComId
{
    public string Id { get; init; } = "";
    public string Nome { get; init; } = "";
    public ImmutableArray<string> Imagens { get; init; } = [];
    public float PorSegundo { get; init; } = 8;
    public Repeticao Repeticao { get; init; }
    /// <summary>De 0 a 1: quanto o volume da voz muda a velocidade.</summary>
    public float VozNaVelocidade { get; init; }
    /// <summary>Mistura com a imagem anterior ao começar.</summary>
    public float TransicaoMs { get; init; }
    public Curva Curva { get; init; } = Curva.Suave;
}

public sealed record Movimento
{
    public Gesto Gesto { get; init; }
    public Quando Quando { get; init; }
    /// <summary>Pixels, graus ou por cento, conforme o gesto.</summary>
    public float Amplitude { get; init; } = 2;
    public float PeriodoMs { get; init; } = 3000;
    public float VozNaAmplitude { get; init; }
    public float VozNaVelocidade { get; init; }
    public Curva Curva { get; init; } = Curva.Suave;
}

public sealed record Camada : IComId
{
    public string Id { get; init; } = "";
    public string Nome { get; init; } = "";
    public TipoDeCamada Tipo { get; init; }
    public string? Pai { get; init; }
    public bool Visivel { get; init; } = true;
    public float Opacidade { get; init; } = 1;
    public float X { get; init; }
    public float Y { get; init; }
    public float Escala { get; init; } = 1;
    public float Rotacao { get; init; }
    /// <summary>Em volta de onde a camada gira e aumenta, de 0 a 1 na tela do personagem.</summary>
    public float OrigemX { get; init; } = 0.5f;
    public float OrigemY { get; init; } = 1;
    /// <summary>Outra camada: esta só aparece onde aquela aparece.</summary>
    public string? Mascara { get; init; }
    /// <summary>Outra camada cujo movimento esta acompanha.</summary>
    public string? Vinculo { get; init; }
    public float ForcaDoVinculo { get; init; } = 1;
    public float AtrasoDoVinculoMs { get; init; }

    // Cada um é o Id de uma animação, ou nulo.
    public string? Silencio { get; init; }
    public string? Fala { get; init; }
    public string? Piscada { get; init; }
    public string? PiscadaFalando { get; init; }
    public float PiscadaDeMs { get; init; } = 2500;
    public float PiscadaAteMs { get; init; } = 6000;
    public ImmutableSortedDictionary<Visema, string> Boca { get; init; } = ImmutableSortedDictionary<Visema, string>.Empty;
    public ImmutableArray<Movimento> Movimentos { get; init; } = [];
}

/// <summary>O que uma expressão mostra em uma camada. Nulo nas duas esconde a camada.</summary>
public sealed record Troca(string Camada, string? Silencio, string? Fala = null, bool ManterBoca = false);

public sealed record MovimentoDaCamada(string Camada, Movimento Movimento);

public sealed record Expressao : IComId
{
    public string Id { get; init; } = "";
    public string Nome { get; init; } = "";
    /// <summary>A maior vence quando duas mexem na mesma camada; no empate, a mais nova.</summary>
    public int Prioridade { get; init; }
    /// <summary>Zero fica até ser cancelada.</summary>
    public float DuracaoMs { get; init; } = 3000;
    public Efeito Entrada { get; init; }
    public Efeito Saida { get; init; }
    public float EntradaMs { get; init; } = 200;
    public float SaidaMs { get; init; } = 200;
    public ImmutableArray<Troca> Trocas { get; init; } = [];
    public ImmutableArray<MovimentoDaCamada> Movimentos { get; init; } = [];
    public string Cor { get; init; } = "";
    public float ForcaDaCor { get; init; } = 0.3f;
}

public sealed record Comando : IComId
{
    public string Id { get; init; } = "";
    public string Nome { get; init; } = "";
    public bool Ligado { get; init; } = true;
    public Gatilho Gatilho { get; init; }
    /// <summary>Palavras ou frases do perfil de voz, na ordem em que devem ser ditas.</summary>
    public ImmutableArray<string> Palavras { get; init; } = [];
    /// <summary>O maior tempo entre uma palavra e a próxima.</summary>
    public float JanelaMs { get; init; } = 2500;
    public float Confianca { get; init; } = 0.7f;
    /// <summary>Aceita também as ditas sozinhas com menos certeza; no meio da fala ainda vale a das Configurações.</summary>
    public const float ConfiancaFacil = SessaoDeVoz.MinimaSozinha;
    /// <summary>Só vale quando dita sozinha, com silêncio antes e depois: quase não erra no meio da conversa.</summary>
    public bool SoSozinha { get; init; }
    /// <summary>dBFS no volume, hertz na frequência ou o número da entonação.</summary>
    public float Limite { get; init; }
    public bool Acima { get; init; } = true;
    public float DuranteMs { get; init; } = 200;
    /// <summary>O menor tempo entre duas execuções.</summary>
    public float IntervaloMs { get; init; } = 1500;
    public AcaoDoComando Acao { get; init; }
    public ImmutableArray<string> Expressoes { get; init; } = [];
}

public sealed record OpcoesDaBoca
{
    /// <summary>Falso usa só a atividade vocal e o volume.</summary>
    public bool Fonemas { get; init; } = true;
    public float Confianca { get; init; } = 0.25f;
    /// <summary>
    /// Abaixo dele a boca fecha mesmo com voz. Quem separa voz de silêncio é o motor, que se
    /// ajusta a cada microfone; suba só se ruídos baixos abrirem a boca.
    /// </summary>
    public float VolumeMinimoDb { get; init; } = -80;
    public float EstabilidadeMs { get; init; } = 20;
    public float DuracaoMinimaMs { get; init; } = 40;
    public float TransicaoMs { get; init; } = 40;
    /// <summary>Só os sons que a pessoa mudou; os outros usam <see cref="Sons"/>.</summary>
    public ImmutableSortedDictionary<string, Visema> Trocas { get; init; } = ImmutableSortedDictionary.Create<string, Visema>(StringComparer.Ordinal);
}

public sealed partial record Personagem : IComId
{
    public const int FormatoAtual = 1;
    public const int MaximoDeItens = 1000;

    public int Formato { get; init; } = FormatoAtual;
    public string Id { get; init; } = "";
    public string Nome { get; init; } = "";
    public int Largura { get; init; } = 1080;
    public int Altura { get; init; } = 1080;
    public ImmutableArray<ImagemPng> Imagens { get; init; } = [];
    public ImmutableArray<Animacao> Animacoes { get; init; } = [];
    /// <summary>De trás para a frente. Um personagem de imagens completas tem uma só.</summary>
    public ImmutableArray<Camada> Camadas { get; init; } = [];
    public ImmutableArray<Expressao> Expressoes { get; init; } = [];
    public ImmutableArray<Comando> Comandos { get; init; } = [];
    public OpcoesDaBoca Boca { get; init; } = new();
    public ImmutableArray<ReacaoRapida> ReacoesRapidas { get; init; } = [];

    public static string NovoId() => Guid.NewGuid().ToString("N")[..12];

    public static Personagem Novo(string nome) => new()
    {
        Id = NovoId(),
        Nome = nome,
        Camadas = [new Camada { Id = NovoId(), Nome = "Personagem", Movimentos = [new Movimento()] }],
    };

    /// <summary>Feito de partes. As camadas das reações por voz não contam: elas só aparecem por cima.</summary>
    public bool EmCamadas => Camadas.Count(c => !EDeReacao(c.Id)) > 1 || EDeReacao(Camadas[0].Id);

    /// <summary>A camada existe só para uma reação por voz.</summary>
    public bool EDeReacao(string camada) => ReacoesRapidas.Any(r => r.CamadaExtraId == camada);

    [GeneratedRegex("^[0-9a-f]{64}\\.png$")]
    private static partial Regex NomeDeArquivo();

    [GeneratedRegex("^[0-9A-Za-z_-]{1,64}$")]
    private static partial Regex NomeDeId();

    [GeneratedRegex("^#[0-9A-Fa-f]{6}$")]
    private static partial Regex NomeDeCor();

    public static bool IdValido(string? id) => id is not null && NomeDeId().IsMatch(id);
    public static bool ArquivoValido(string? nome) => nome is not null && NomeDeArquivo().IsMatch(nome);

    /// <summary>
    /// O personagem com tudo dentro dos limites e sem ligações para o que não existe. Vale
    /// para arquivos editados à mão, de outra pessoa ou estragados.
    /// </summary>
    public Personagem Corrigido()
    {
        var imagens = Unicos(Imagens).Where(i => ArquivoValido(i.Arquivo) && i.Largura is > 0 and <= 8192 && i.Altura is > 0 and <= 8192)
            .Select(i => i with
            {
                Nome = Texto(i.Nome), AlinharX = N(i.AlinharX, 0, 1, 0.5f), AlinharY = N(i.AlinharY, 0, 1, 1), X = N(i.X, -20000, 20000), Y = N(i.Y, -20000, 20000),
                Escala = N(i.Escala, 0.01f, 50, 1), Rotacao = N(i.Rotacao, -360, 360), TirarCor = Cor(i.TirarCor), Tolerancia = N(i.Tolerancia, 0, 1, 0.1f),
            }).ToImmutableArray();
        var daImagem = imagens.Select(i => i.Id).ToHashSet();
        var animacoes = Unicos(Animacoes).Select(a => a with
        {
            Nome = Texto(a.Nome), Imagens = [.. Lista(a.Imagens).Where(daImagem.Contains).Take(MaximoDeItens)], PorSegundo = N(a.PorSegundo, 0.1f, 60, 8),
            Repeticao = E(a.Repeticao), VozNaVelocidade = N(a.VozNaVelocidade, 0, 1), TransicaoMs = N(a.TransicaoMs, 0, 5000), Curva = E(a.Curva),
        }).ToImmutableArray();
        var daAnimacao = animacoes.Select(a => a.Id).ToHashSet();
        string? A(string? id) => id is not null && daAnimacao.Contains(id) ? id : null;

        var cruas = Unicos(Camadas).ToImmutableArray();
        var daCamada = cruas.Select(c => c.Id).ToHashSet();
        string? C(string? id, string propria) => id is not null && id != propria && daCamada.Contains(id) ? id : null;
        var camadas = cruas.Select(c => c with
        {
            Nome = Texto(c.Nome), Tipo = E(c.Tipo), Pai = C(c.Pai, c.Id), Opacidade = N(c.Opacidade, 0, 1, 1), X = N(c.X, -20000, 20000), Y = N(c.Y, -20000, 20000),
            Escala = N(c.Escala, 0.01f, 50, 1), Rotacao = N(c.Rotacao, -360, 360), OrigemX = N(c.OrigemX, -2, 3, 0.5f), OrigemY = N(c.OrigemY, -2, 3, 1),
            Mascara = C(c.Mascara, c.Id), Vinculo = C(c.Vinculo, c.Id), ForcaDoVinculo = N(c.ForcaDoVinculo, -5, 5, 1), AtrasoDoVinculoMs = N(c.AtrasoDoVinculoMs, 0, 5000),
            Silencio = A(c.Silencio), Fala = A(c.Fala), Piscada = A(c.Piscada), PiscadaFalando = A(c.PiscadaFalando),
            PiscadaDeMs = N(c.PiscadaDeMs, 200, 600000, 2500), PiscadaAteMs = Math.Max(N(c.PiscadaDeMs, 200, 600000, 2500), N(c.PiscadaAteMs, 200, 600000, 6000)),
            Boca = (c.Boca ?? ImmutableSortedDictionary<Visema, string>.Empty).Where(p => Enum.IsDefined(p.Key) && A(p.Value) is not null).ToImmutableSortedDictionary(),
            Movimentos = [.. Lista(c.Movimentos).Select(Limitado)],
        }).ToList();
        SoltarCirculos(camadas);
        if (camadas.Count == 0) camadas.Add(new Camada { Id = NovoId(), Nome = "Personagem" });

        var expressoes = Unicos(Expressoes).Select(e => e with
        {
            Nome = Texto(e.Nome), Prioridade = Math.Clamp(e.Prioridade, -100, 100), DuracaoMs = N(e.DuracaoMs, 0, 3600000, 3000), Entrada = E(e.Entrada), Saida = E(e.Saida),
            EntradaMs = N(e.EntradaMs, 0, 10000, 200), SaidaMs = N(e.SaidaMs, 0, 10000, 200), Cor = Cor(e.Cor), ForcaDaCor = N(e.ForcaDaCor, 0, 1, 0.3f),
            Trocas = [.. Lista(e.Trocas).Where(t => t.Camada is not null && daCamada.Contains(t.Camada)).DistinctBy(t => t.Camada).Select(t => t with { Silencio = A(t.Silencio), Fala = A(t.Fala) })],
            Movimentos = [.. Lista(e.Movimentos).Where(m => m.Camada is not null && daCamada.Contains(m.Camada)).Select(m => m with { Movimento = Limitado(m.Movimento ?? new()) })],
        }).ToImmutableArray();
        var daExpressao = expressoes.Select(e => e.Id).ToHashSet();
        var comandos = Unicos(Comandos).Select(c => c with
        {
            Nome = Texto(c.Nome), Gatilho = E(c.Gatilho), Palavras = [.. Lista(c.Palavras).Select(p => Texto(p).Trim()).Where(p => p.Length > 0).Take(8)],
            JanelaMs = N(c.JanelaMs, 200, 60000, 2500), Confianca = N(c.Confianca, 0, 1, 0.7f), Limite = N(c.Limite, -120, 2000), DuranteMs = N(c.DuranteMs, 0, 60000, 200),
            IntervaloMs = N(c.IntervaloMs, 0, 3600000, 1500), Acao = E(c.Acao), Expressoes = [.. Lista(c.Expressoes).Where(daExpressao.Contains).Distinct()],
        }).ToImmutableArray();
        var reacoes = Unicos(ReacoesRapidas).Where(r => daExpressao.Contains(r.Id) && IdValido(r.GatilhoId) && IdValido(r.CancelarId) && IdValido(r.AnimacaoId) && IdValido(r.CamadaExtraId))
            .Select(r => r with { Nome = Texto(r.Nome) }).ToImmutableArray();
        var b = Boca ?? new();
        return this with
        {
            Formato = FormatoAtual, Id = IdValido(Id) ? Id : NovoId(), Nome = Texto(Nome).Trim() is { Length: > 0 } nome ? nome : "Personagem",
            Largura = Math.Clamp(Largura, 64, 4096), Altura = Math.Clamp(Altura, 64, 4096),
            Imagens = imagens, Animacoes = animacoes, Camadas = [.. camadas], Expressoes = expressoes, Comandos = comandos, ReacoesRapidas = reacoes,
            Boca = b with
            {
                Confianca = N(b.Confianca, 0, 1, 0.25f), VolumeMinimoDb = N(b.VolumeMinimoDb, -90, 0, -80), EstabilidadeMs = N(b.EstabilidadeMs, 0, 500, 20),
                DuracaoMinimaMs = N(b.DuracaoMinimaMs, 0, 1000, 40), TransicaoMs = N(b.TransicaoMs, 0, 1000, 40),
                Trocas = (b.Trocas ?? new OpcoesDaBoca().Trocas).Where(t => Sons.Preferidos.ContainsKey(t.Key) && Enum.IsDefined(t.Value))
                    .ToImmutableSortedDictionary(t => t.Key, t => t.Value, StringComparer.Ordinal),
            },
        };
    }

    internal static Movimento Limitado(Movimento m) => m with
    {
        Gesto = E(m.Gesto), Quando = E(m.Quando), Amplitude = N(m.Amplitude, -2000, 2000), PeriodoMs = N(m.PeriodoMs, 30, 600000, 3000),
        VozNaAmplitude = N(m.VozNaAmplitude, 0, 1), VozNaVelocidade = N(m.VozNaVelocidade, 0, 1), Curva = E(m.Curva),
    };

    private static void SoltarCirculos(List<Camada> camadas)
    {
        for (var i = 0; i < camadas.Count; i++)
        {
            var vistas = new HashSet<string> { camadas[i].Id };
            for (var k = camadas[i]; k.Pai is { } pai; k = camadas.Find(c => c.Id == pai)!)
            {
                if (vistas.Add(pai)) continue;
                camadas[i] = camadas[i] with { Pai = null };
                break;
            }
        }
    }

    private static ImmutableArray<T> Lista<T>(ImmutableArray<T> v) => v.IsDefault ? [] : v.Any(x => x is null) ? [.. v.Where(x => x is not null)] : v;
    private static IEnumerable<T> Unicos<T>(ImmutableArray<T> v) where T : class, IComId => Lista(v).Where(x => IdValido(x.Id)).DistinctBy(x => x.Id).Take(MaximoDeItens);
    private static float N(float v, float de, float ate, float padrao = 0) => float.IsFinite(v) ? Math.Clamp(v, de, ate) : padrao;
    private static TE E<TE>(TE v) where TE : struct, Enum => Enum.IsDefined(v) ? v : default;
    private static string Texto(string? t) => t is null ? "" : t.Length > 200 ? t[..200] : t;
    private static string Cor(string? c) => c is not null && NomeDeCor().IsMatch(c) ? c : "";
}

/// <summary>Que forma da boca cada som pede.</summary>
public static class Sons
{
    /// <summary>
    /// Da melhor para a mais próxima. Quando o personagem não tem a imagem da primeira, vale
    /// a seguinte; sem nenhuma, vale a boca aberta comum.
    /// </summary>
    public static ImmutableDictionary<string, Visema[]> Preferidos { get; } = new Dictionary<string, Visema[]>
    {
        ["a"] = [Visema.A], ["ɛ"] = [Visema.E], ["e"] = [Visema.E], ["i"] = [Visema.I], ["ɔ"] = [Visema.O], ["o"] = [Visema.O], ["u"] = [Visema.U],
        ["ɐ̃"] = [Visema.Nasal, Visema.A], ["ẽ"] = [Visema.Nasal, Visema.E], ["ĩ"] = [Visema.Nasal, Visema.I], ["õ"] = [Visema.Nasal, Visema.O], ["ũ"] = [Visema.Nasal, Visema.U],
        ["j"] = [Visema.I], ["w"] = [Visema.U],
        // Nestes os lábios se encostam: sem imagem própria, a boca fechada está certa.
        ["p"] = [Visema.Labial, Visema.Fechada], ["b"] = [Visema.Labial, Visema.Fechada], ["m"] = [Visema.Labial, Visema.Fechada],
        ["f"] = [Visema.Labiodental], ["v"] = [Visema.Labiodental],
        ["t"] = [Visema.Dental], ["d"] = [Visema.Dental], ["n"] = [Visema.Dental], ["l"] = [Visema.Dental], ["ɾ"] = [Visema.Dental], ["s"] = [Visema.Dental], ["z"] = [Visema.Dental],
        ["ʃ"] = [Visema.Palatal, Visema.Dental], ["ʒ"] = [Visema.Palatal, Visema.Dental], ["tʃ"] = [Visema.Palatal, Visema.Dental], ["dʒ"] = [Visema.Palatal, Visema.Dental],
        ["ɲ"] = [Visema.Palatal, Visema.Dental], ["ʎ"] = [Visema.Palatal, Visema.Dental],
        ["k"] = [Visema.Velar], ["ɡ"] = [Visema.Velar], ["h"] = [Visema.Velar],
    }.ToImmutableDictionary(StringComparer.Ordinal);

    /// <summary>A forma que este personagem mostra para um som.</summary>
    public static Visema Para(string som, OpcoesDaBoca opcoes, IReadOnlySet<Visema> comImagem)
    {
        if (opcoes.Trocas.TryGetValue(som, out var escolhida)) return escolhida;
        if (!Preferidos.TryGetValue(som, out var preferidas)) return Visema.Desconhecido;
        foreach (var v in preferidas) if (v == Visema.Fechada || comImagem.Contains(v)) return v;
        return Visema.Desconhecido;
    }
}
