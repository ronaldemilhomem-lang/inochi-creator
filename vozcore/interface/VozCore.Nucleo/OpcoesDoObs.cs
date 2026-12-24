namespace VozCore.Nucleo;

public enum TipoDeAcao { TrocarCena, MostrarOuEsconder, SilenciarOuAtivar, IniciarGravacao, PararGravacao, SalvarReplay }

/// <summary>O que fazer no OBS quando uma palavra é ouvida.</summary>
/// <param name="Item">A palavra, pelo número dela no banco de perfis.</param>
/// <param name="Palavra">O texto dela. Se o banco for trocado por uma cópia, o mesmo número pode virar outra
/// palavra; nesse caso o comando não vale. Vazio nos comandos de versões antigas.</param>
/// <param name="Cena">Para trocar de cena, ou a cena da fonte que aparece e some.</param>
/// <param name="Fonte">A fonte que aparece e some, ou a entrada de áudio.</param>
public sealed record AcaoPorPalavra(long Item, TipoDeAcao Tipo, string Cena = "", string Fonte = "", string Palavra = "")
{
    public bool Vale(Item item) => Item == item.Id && (Palavra.Length == 0 || Palavra == item.Texto);
}

/// <summary>Tudo começa desligado: nada sai do programa sem a pessoa pedir.</summary>
public sealed record OpcoesDoObs
{
    /// <summary>Abre a conexão local usada pelo plugin e por outros programas.</summary>
    public bool EnviarDados { get; init; }
    public bool Atividade { get; init; } = true;
    public bool Volume { get; init; } = true;
    public bool Frequencia { get; init; } = true;
    public bool Entonacao { get; init; } = true;
    public bool Fonemas { get; init; } = true;
    public bool Palavras { get; init; }

    /// <summary>Liga os comandos por OBS WebSocket.</summary>
    public bool Comandos { get; init; }
    public int Porta { get; init; } = 4455;
    /// <summary>Fechada com <see cref="IProtecaoDaChave"/>.</summary>
    public byte[]? SenhaFechada { get; init; }
    /// <summary>Uma fonte de texto do OBS para escrever, sem precisar do plugin. Vazio não escreve.</summary>
    public string FonteDeTexto { get; init; } = "";
    /// <summary>{estado}, {fonema}, {palavra}, {volume} e {tom} são trocados pelos valores.</summary>
    public string ModeloDeTexto { get; init; } = "{estado} {fonema}";
    public IReadOnlyList<AcaoPorPalavra> Acoes { get; init; } = [];
}
