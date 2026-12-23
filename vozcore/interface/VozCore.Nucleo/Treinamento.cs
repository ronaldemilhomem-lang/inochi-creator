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
    private readonly SortedSet<string> _recusados = [];
    private int _estragadas;

    /// <summary>O que não pôde ser usado do perfil; vazio se está tudo bem.</summary>
    public string Aviso => string.Join(" ", new[]
    {
        _recusados.Count > 0 ? $"Grave de novo as amostras de: {string.Join(", ", _recusados)}." : "",
        _estragadas > 0 ? $"{(_estragadas == 1 ? "Uma amostra estragada ficou" : $"{_estragadas} amostras estragadas ficaram")} de fora." : "",
    }.Where(t => t.Length > 0));

    /// <summary>Troca o vocabulário e o modelo do motor pelos do perfil. Nulo volta ao modelo geral.</summary>
    public void Usar(Perfil? perfil)
    {
        foreach (var id in _cadastradas) _motor.RemoverPalavra(id);
        _cadastradas.Clear();
        _recusados.Clear();
        _estragadas = 0;
        Atual = perfil;
        if (perfil is null)
        {
            _motor.Adaptar([]);
            return;
        }
        var itens = _banco.Itens(perfil.Id);
        var amostras = _banco.Caracteristicas(perfil.Id, out _estragadas);
        if (_banco.Modelo(perfil.Id, _modeloBase) is not { } pronto || !Aceita(() => _motor.UsarAdaptacao(pronto))) Adaptar(perfil, itens, amostras);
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
        var amostras = _banco.Caracteristicas(item.Perfil, out _estragadas);
        Adaptar(Atual, itens, amostras);
        if (itens.FirstOrDefault(i => i.Id == item.Id) is { } vivo) Cadastrar(vivo, [.. amostras[vivo.Id]]);
        else if (_cadastradas.Remove((uint)item.Id)) _motor.RemoverPalavra((uint)item.Id);
    }

    private void Adaptar(Perfil perfil, IReadOnlyList<Item> itens, ILookup<long, float[]> amostras)
    {
        var exemplos = itens.SelectMany(i => amostras[i.Id].Select(a => (i.Pronuncia, a))).ToList();
        if (!Aceita(() => _motor.Adaptar(exemplos)))
        {
            _motor.Adaptar([]);
            return;
        }
        if (exemplos.Count > 0) _banco.GuardarModelo(perfil.Id, _modeloBase, _motor.LerAdaptacao());
    }

    /// <summary>Vogais e fonemas soltos ajustam o modelo; só sílabas e palavras são procuradas na fala.</summary>
    private void Cadastrar(Item item, float[][] amostras)
    {
        if (item.Tipo is not (TipoDeItem.Silaba or TipoDeItem.Palavra)) return;
        _recusados.Remove(item.Texto);
        if (!Aceita(() => _motor.CadastrarPalavra((uint)item.Id, item.Pronuncia, amostras)))
        {
            // Um item estragado não pode impedir o perfil de abrir: vale a escrita.
            _recusados.Add(item.Texto);
            if (!Aceita(() => _motor.CadastrarPalavra((uint)item.Id, item.Pronuncia))) return;
        }
        _cadastradas.Add((uint)item.Id);
    }

    private static bool Aceita(Action acao)
    {
        try
        {
            acao();
            return true;
        }
        catch (ErroDoMotorException)
        {
            return false;
        }
    }
}
