using System.Collections.Immutable;
using System.Text.Json;

namespace VozCore.PngTube;

/// <summary>Um ou mais movimentos que a pessoa ajustou e guardou para usar em outro lugar.</summary>
public sealed record ModeloDeMovimento(string Nome, ImmutableArray<Movimento> Movimentos);

/// <summary>Os modelos da pessoa, que valem para todos os personagens. Ficam em um arquivo só.</summary>
public sealed class ModelosDeMovimento
{
    private const int Maximo = 100;
    private readonly string _arquivo;

    public ModelosDeMovimento(string arquivo)
    {
        _arquivo = arquivo;
        try
        {
            if (!File.Exists(arquivo) || new FileInfo(arquivo).Length > 1 << 20) return;
            Lista = [.. (JsonSerializer.Deserialize<ModeloDeMovimento?[]>(File.ReadAllBytes(arquivo), Estante.Opcoes) ?? [])
                .Where(m => m is { Nome.Length: > 0, Movimentos.IsDefaultOrEmpty: false })
                .Select(m => new ModeloDeMovimento(m!.Nome.Length > 100 ? m.Nome[..100] : m.Nome, [.. m.Movimentos.Where(x => x is not null).Take(20).Select(Personagem.Limitado)]))
                .Where(m => !m.Movimentos.IsEmpty).DistinctBy(m => m.Nome, StringComparer.CurrentCultureIgnoreCase).Take(Maximo)];
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException or JsonException or NotSupportedException)
        {
            // Sem os modelos da pessoa, os que vêm com o programa continuam.
        }
    }

    public ImmutableArray<ModeloDeMovimento> Lista { get; private set; } = [];

    /// <summary>Guarda, ou troca o que tinha o mesmo nome.</summary>
    public void Guardar(string nome, ImmutableArray<Movimento> movimentos)
    {
        nome = nome.Trim();
        if (nome.Length == 0 || movimentos.IsEmpty) return;
        if (Lista.Length >= Maximo) throw new ErroDoPngTubeException($"Já há {Maximo} modelos guardados. Apague algum antes.");
        Gravar([.. Sem(nome), new(nome, movimentos)]);
    }

    public void Excluir(string nome) => Gravar([.. Sem(nome)]);

    private IEnumerable<ModeloDeMovimento> Sem(string nome) => Lista.Where(m => !string.Equals(m.Nome, nome, StringComparison.CurrentCultureIgnoreCase));

    private void Gravar(ImmutableArray<ModeloDeMovimento> nova)
    {
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(_arquivo)!);
            File.WriteAllBytes(_arquivo + ".novo", JsonSerializer.SerializeToUtf8Bytes(nova, Estante.Opcoes));
            File.Move(_arquivo + ".novo", _arquivo, true);
            Lista = nova;
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            throw new ErroDoPngTubeException("Não consegui guardar o modelo: a pasta está cheia ou sem permissão para gravar.", erro);
        }
    }
}
