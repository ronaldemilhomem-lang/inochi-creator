using System.Security.Cryptography;

namespace VozCore.Nucleo;

/// <summary>Quanto dois treinos acertam um item, nas mesmas amostras. De 0 a 100.</summary>
/// <param name="Geral">O modelo que veio com o programa, sem treino nenhum.</param>
public sealed record ComparacaoDoItem(Item Item, int Amostras, float Geral, float Antes, float Depois);

/// <summary>Liga os perfis guardados ao motor. Cada mudança refaz só o que é preciso.</summary>
public sealed class Treinamento : IDisposable
{
    // Limites medidos com gravações de verdade em validacao/amostras_erradas.py.
    private const float NotaMinima = -5f;
    private const float NotaMinimaDoSom = -6f; // vogais e fonemas soltos
    private const float DistanciaParecida = 1.5f; // duas iguais a esta: é o jeito da pessoa
    private const float DistanciaMaxima = 2.25f;
    private const float NotaZero = -6f; // vale 0 na escala de 0 a 100 da comparação
    private const float QuedaMaxima = 0.3f;

    // Faz as contas de conferência sem tocar no motor que está ouvindo o microfone.
    private readonly MotorVocal _ensaio = new();
    private long? _versaoDestaVez;

    private readonly MotorVocal _motor;
    private readonly BancoDeVoz _banco;
    private readonly string _modeloBase;
    private readonly HashSet<uint> _cadastradas = [];

    /// <param name="arquivoDoModelo">O mesmo que o motor carregou.</param>
    public Treinamento(MotorVocal motor, BancoDeVoz banco, string arquivoDoModelo)
    {
        (_motor, _banco) = (motor, banco);
        _modeloBase = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(arquivoDoModelo)));
        try
        {
            _ensaio.CarregarModelo(arquivoDoModelo);
        }
        catch
        {
            _ensaio.Dispose();
            throw;
        }
    }

    public void Dispose() => _ensaio.Dispose();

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
        _versaoDestaVez = null;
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

    /// <summary>
    /// Confere uma gravação e, se ela servir, guarda a amostra. A que parece errada fica
    /// separada, sem mudar o modelo, até a pessoa decidir. Depois use <see cref="Atualizar"/>.
    /// </summary>
    public Avaliacao Adicionar(Item item, ReadOnlySpan<float> audio)
    {
        var avaliacao = _motor.Avaliar(audio, item.Tipo != TipoDeItem.Palavra);
        if (avaliacao.Amostra is null) return avaliacao;
        avaliacao = avaliacao with { Separada = Duvidar(item, avaliacao.Amostra) };
        _banco.GuardarAmostra(item, avaliacao, audio, avaliacao.Separada);
        return avaliacao;
    }

    /// <summary>O motivo para não confiar em uma amostra nova; vazio se ela parece certa.</summary>
    private string Duvidar(Item item, float[] nova)
    {
        var guardadas = _banco.TodasAsAmostras(item.Perfil).Where(a => a.EmUso).ToList();
        var exemplos = guardadas.ConvertAll(a => (a.Item.Pronuncia, a.Dados));
        if (!Aceita(() => _ensaio.Adaptar(exemplos))) _ensaio.Adaptar([]);
        var antes = _ensaio.LerAdaptacao();
        // Vale a melhor das duas notas: quem está começando ainda não mudou o modelo.
        if (_ensaio.Conferir(item.Pronuncia, nova, antes) is not { } nota) return $"Ficou curta demais para “{item.Texto}”.";
        nota = Math.Max(nota, _ensaio.Conferir(item.Pronuncia, nova) ?? nota);
        var solto = item.Tipo is TipoDeItem.Vogal or TipoDeItem.Fonema;
        var iguais = guardadas.Where(a => a.Item.Id == item.Id).Select(a => _ensaio.Comparar(nova, a.Dados)).ToList();
        // Quem repete do mesmo jeito tem razão, mesmo que o modelo não reconheça bem esse jeito.
        if (nota < (solto ? NotaMinimaDoSom : NotaMinima) && !(iguais.Count >= 2 && iguais.Count(d => d < DistanciaParecida) >= 2))
            return $"Não parece com “{item.Texto}”.";
        if (iguais.Count >= 3 && iguais.Min() > DistanciaMaxima) return "Ficou muito diferente das outras amostras deste item.";
        // O ensaio final: com a amostra nova, as aprovadas não podem piorar.
        if (guardadas.Count == 0) return "";
        exemplos.Add((item.Pronuncia, nova));
        if (!Aceita(() => _ensaio.Adaptar(exemplos))) return "O modelo não conseguiu usar esta amostra.";
        var depois = _ensaio.LerAdaptacao();
        var queda = guardadas.Average(a => (_ensaio.Conferir(a.Item.Pronuncia, a.Dados, antes) ?? 0) - (_ensaio.Conferir(a.Item.Pronuncia, a.Dados, depois) ?? 0));
        return queda > QuedaMaxima ? "Piorou o reconhecimento das amostras que já estavam boas." : "";
    }

    /// <summary>Passa a usar uma amostra separada, ou separa uma que estava em uso.</summary>
    public void Separar(Item item, long amostra, bool separar) => _banco.SepararAmostra(item, amostra, separar ? "Separada por você." : "");

    public IReadOnlyList<VersaoDoTreino> Versoes() => Atual is { } p ? _banco.Versoes(p.Id) : [];

    /// <summary>Volta ao treino de uma versão guardada. O que veio depois fica separado, não apagado.</summary>
    public void Restaurar(VersaoDoTreino versao)
    {
        if (Atual is not { } perfil || versao.Perfil != perfil.Id) return;
        _banco.RestaurarVersao(versao, _modeloBase);
        Usar(perfil);
    }

    /// <summary>
    /// Compara uma versão com o treino em uso, item por item, em todas as amostras que ainda
    /// existem. As que ajudaram a treinar puxam a própria nota para cima.
    /// </summary>
    public IReadOnlyList<ComparacaoDoItem> Comparar(VersaoDoTreino versao)
    {
        var todas = _banco.TodasAsAmostras(versao.Perfil);
        float[] Treinar(IEnumerable<(long Amostra, Item Item, bool EmUso, float[] Dados)> usar)
        {
            _ensaio.Adaptar([.. usar.Select(a => (a.Item.Pronuncia, a.Dados))]);
            return _ensaio.LerAdaptacao();
        }
        var antes = _banco.ModeloDaVersao(versao.Id, _modeloBase) ?? Treinar(todas.Where(a => versao.Amostras.Contains(a.Amostra)));
        var depois = Treinar(todas.Where(a => a.EmUso));
        return [.. todas.GroupBy(a => a.Item).Select(g =>
        {
            float Nota(float[]? modelo) => 100 * g.Average(a => Math.Clamp(1 + (_ensaio.Conferir(a.Item.Pronuncia, a.Dados, modelo) ?? NotaZero) / -NotaZero, 0, 1));
            return new ComparacaoDoItem(g.Key, g.Count(), Nota(null), Nota(antes), Nota(depois));
        }).OrderBy(c => c.Item.Texto, StringComparer.CurrentCulture)];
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
        if (exemplos.Count == 0) return;
        var modelo = _motor.LerAdaptacao();
        _banco.GuardarModelo(perfil.Id, _modeloBase, modelo);
        // As mudanças feitas de uma vez só, com o programa aberto, formam uma versão.
        _versaoDestaVez = _banco.GuardarVersao(perfil.Id, _modeloBase, modelo, _versaoDestaVez);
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
