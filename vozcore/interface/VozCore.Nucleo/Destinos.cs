namespace VozCore.Nucleo;

/// <summary>Programa que recebe os resultados do motor, como o OBS Studio.</summary>
public interface IDestino
{
    string Nome { get; }
    /// <summary>Chamado na thread de leitura: precisa voltar na hora.</summary>
    void Publicar(Leitura leitura);
}

/// <summary>Entrega cada leitura a todos os destinos ativos.</summary>
public sealed class Distribuidor(IEnumerable<IDestino> destinos)
{
    private readonly List<IDestino> _ativos = [.. destinos];

    public IReadOnlyList<IDestino> Ativos => _ativos;

    /// <summary>
    /// Um destino com erro é desligado e devolvido em <paramref name="falhas"/>.
    /// Os outros continuam recebendo, assim um problema no OBS não para a análise.
    /// </summary>
    public void Publicar(Leitura leitura, out IReadOnlyList<(string Destino, Exception Erro)> falhas)
    {
        var erros = new List<(string, Exception)>();
        foreach (var destino in _ativos.ToArray())
        {
            try
            {
                destino.Publicar(leitura);
            }
            catch (Exception erro)
            {
                _ativos.Remove(destino);
                erros.Add((destino.Nome, erro));
            }
        }
        falhas = erros;
    }
}
