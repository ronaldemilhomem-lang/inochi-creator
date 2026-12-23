using System.Security.Cryptography;

namespace VozCore.Nucleo;

/// <summary>Liga os perfis guardados ao motor. Cada mudança refaz só o que é preciso.</summary>
public sealed class Treinamento
{
    private readonly MotorVocal _motor;
    private readonly BancoDeVoz _banco;
    private readonly string _modeloBase;
    private readonly HashSet<uint> _cadastradas = [];

    /// <param name="arquivoDoModelo">O mesmo que o motor carregou.</param>
    public Treinamento(MotorVocal motor, BancoDeVoz banco, string arquivoDoModelo)
    {
        (_motor, _banco) = (motor, banco);
        _modeloBase = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(arquivoDoModelo)));
    }

    public Perfil? Atual { get; private set; }

    /// <summary>Troca o vocabulário e o modelo do motor pelos do perfil. Nulo volta ao modelo geral.</summary>
    public void Usar(Perfil? perfil)
    {
        foreach (var id in _cadastradas) _motor.RemoverPalavra(id);
        _cadastradas.Clear();
        Atual = perfil;
        if (perfil is null)
        {
            _motor.Adaptar([]);
            return;
        }
        var itens = _banco.Itens(perfil.Id);
        var amostras = _banco.Caracteristicas(perfil.Id);
        if (_banco.Modelo(perfil.Id, _modeloBase) is { } pronto) _motor.UsarAdaptacao(pronto);
        else Adaptar(perfil, itens, amostras);
        foreach (var i in itens) Cadastrar(i, [.. amostras[i.Id]]);
    }

    /// <summary>Confere uma gravação e, se ela servir, guarda a amostra. Depois use <see cref="Atualizar"/>.</summary>
    public Avaliacao Adicionar(Item item, ReadOnlySpan<float> audio)
    {
        var avaliacao = _motor.Avaliar(audio, item.Tipo != TipoDeItem.Palavra);
        if (avaliacao.Amostra is not null) _banco.GuardarAmostra(item, avaliacao, audio);
        return avaliacao;
    }

    /// <summary>Leva ao motor o que mudou em um item do perfil em uso.</summary>
    public void Atualizar(Item item)
    {
        if (Atual is null || item.Perfil != Atual.Id) return;
        var itens = _banco.Itens(item.Perfil);
        var amostras = _banco.Caracteristicas(item.Perfil);
        Adaptar(Atual, itens, amostras);
        if (itens.FirstOrDefault(i => i.Id == item.Id) is { } vivo) Cadastrar(vivo, [.. amostras[vivo.Id]]);
        else if (_cadastradas.Remove((uint)item.Id)) _motor.RemoverPalavra((uint)item.Id);
    }

    private void Adaptar(Perfil perfil, IReadOnlyList<Item> itens, ILookup<long, float[]> amostras)
    {
        var exemplos = itens.SelectMany(i => amostras[i.Id].Select(a => (i.Pronuncia, a))).ToList();
        _motor.Adaptar(exemplos);
        if (exemplos.Count > 0) _banco.GuardarModelo(perfil.Id, _modeloBase, _motor.LerAdaptacao());
    }

    /// <summary>Vogais e fonemas soltos ajustam o modelo; só sílabas e palavras são procuradas na fala.</summary>
    private void Cadastrar(Item item, float[][] amostras)
    {
        if (item.Tipo is not (TipoDeItem.Silaba or TipoDeItem.Palavra)) return;
        _motor.CadastrarPalavra((uint)item.Id, item.Pronuncia, amostras);
        _cadastradas.Add((uint)item.Id);
    }
}
