using System.Text.Json;

namespace VozCore.Nucleo;

/// <summary>Escolhas da pessoa, guardadas em um arquivo JSON local.</summary>
public sealed record Configuracao
{
    /// <summary>Nulo acompanha o microfone padrão do Windows.</summary>
    public string? Microfone { get; init; }
    public float SensibilidadeDb { get; init; }
    public Filtro Filtro { get; init; } = Filtro.Graves;
    public int RigorDaVoz { get; init; } = 2;
    public float ConfiancaDosFonemas { get; init; } = 0.5f;
    public float ConfiancaDasPalavras { get; init; } = 0.7f;
    public int AtualizacoesPorSegundo { get; init; } = 30;
    public long? Perfil { get; init; }
    /// <summary>O programa escolhe o ritmo do desenho; <see cref="AtualizacoesPorSegundo"/> e <see cref="ModoLeve"/> ficam sem efeito.</summary>
    public bool ModoAutomatico { get; init; } = true;
    /// <summary>Sem os gráficos de espectro da tela inicial. Não muda o reconhecimento.</summary>
    public bool ModoLeve { get; init; }
    public OpcoesDoObs Obs { get; init; } = new();
    /// <summary>Liga a expansão PNGTube. Desligada, nada dela é carregado.</summary>
    public bool PngTube { get; init; }
    public OpcoesDoPersonagem Personagem { get; init; } = new();

    public static string LocalPadrao => Path.Combine(Path.GetDirectoryName(BancoDeVoz.LocalPadrao)!, "configuracao.json");

    /// <summary>Um arquivo ausente ou estragado volta ao padrão; valores fora do limite são corrigidos.</summary>
    public static Configuracao Ler(string arquivo)
    {
        try
        {
            return (JsonSerializer.Deserialize<Configuracao>(File.ReadAllBytes(arquivo)) ?? new()).Corrigida();
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException or JsonException)
        {
            return new();
        }
    }

    /// <summary>Troca o arquivo de uma vez, para uma queda de energia não deixar metade gravada.</summary>
    public void Guardar(string arquivo)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(arquivo))!);
        File.WriteAllBytes(arquivo + ".novo", JsonSerializer.SerializeToUtf8Bytes(this, Opcoes));
        File.Move(arquivo + ".novo", arquivo, true);
    }

    private static readonly JsonSerializerOptions Opcoes = new() { WriteIndented = true };

    private Configuracao Corrigida() => this with
    {
        SensibilidadeDb = float.IsFinite(SensibilidadeDb) ? Math.Clamp(SensibilidadeDb, -20, 40) : 0,
        Filtro = Enum.IsDefined(Filtro) ? Filtro : Filtro.Graves,
        RigorDaVoz = Math.Clamp(RigorDaVoz, 0, 3),
        ConfiancaDosFonemas = Math.Clamp(ConfiancaDosFonemas, 0, 1),
        ConfiancaDasPalavras = Math.Clamp(ConfiancaDasPalavras, 0, 1),
        Obs = (Obs ?? new()) with
        {
            Porta = Obs?.Porta is > 0 and < 65536 and var porta ? porta : 4455,
            FonteDeTexto = Obs?.FonteDeTexto ?? "",
            ModeloDeTexto = Obs?.ModeloDeTexto ?? "",
            Acoes = [.. (Obs?.Acoes ?? []).Where(a => a is not null && Enum.IsDefined(a.Tipo))
                .Select(a => a with { Cena = a.Cena ?? "", Fonte = a.Fonte ?? "", Palavra = a.Palavra ?? "" })],
        },
        Personagem = (Personagem ?? new()).Corrigida(),
        AtualizacoesPorSegundo = Math.Clamp(AtualizacoesPorSegundo, 5, 60),
    };
}
