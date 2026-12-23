namespace VozCore.Nucleo;

/// <summary>
/// Programa ou arquivo que recebe as medidas do motor. A futura integração
/// com o OBS Studio entra aqui, sem alterar o motor nem a interface.
/// </summary>
public interface IDestino
{
    string Nome { get; }
    void Publicar(Nivel nivel);
}

/// <summary>Entrega cada medida a todos os destinos ativos.</summary>
public sealed class Distribuidor(IEnumerable<IDestino> destinos)
{
    private readonly List<IDestino> _ativos = [.. destinos];

    public IReadOnlyList<IDestino> Ativos => _ativos;

    /// <summary>
    /// Um destino com erro é desligado e devolvido em <paramref name="falhas"/>.
    /// Os outros continuam recebendo, assim o OBS fechado não para a análise.
    /// </summary>
    public void Publicar(Nivel nivel, out IReadOnlyList<(string Destino, Exception Erro)> falhas)
    {
        var erros = new List<(string, Exception)>();
        foreach (var destino in _ativos.ToArray())
        {
            try
            {
                destino.Publicar(nivel);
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
