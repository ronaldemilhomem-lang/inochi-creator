using System.Collections.Immutable;

namespace VozCore.Nucleo;

public enum Qualidade { Economico, Equilibrado, Maxima, Personalizada }

/// <summary>Como o personagem do PNGTube é desenhado. O personagem em si fica na pasta dele.</summary>
public sealed record OpcoesDoPersonagem
{
    /// <summary>O personagem em uso; nulo se nenhum.</summary>
    public string? Id { get; init; }
    public Qualidade Qualidade { get; init; } = Qualidade.Equilibrado;
    /// <summary>Só na qualidade personalizada: o maior lado da imagem, em pontos. Zero usa o tamanho do personagem.</summary>
    public int Lado { get; init; } = 720;
    /// <summary>Só na qualidade personalizada.</summary>
    public int PorSegundo { get; init; } = 30;
    /// <summary>Falso desenha só pelo processador.</summary>
    public bool UsarPlaca { get; init; } = true;
    /// <summary>Entrega o personagem à fonte do OBS.</summary>
    public bool NoObs { get; init; } = true;

    /// <summary>A tela do PNGTube liga o microfone sozinha, a menos que a pessoa o tenha desligado.</summary>
    public bool LigarMicrofone { get; init; } = true;
    /// <summary>A reação de um botão ou tecla fica até ser apertada de novo; falso usa a duração dela.</summary>
    public bool ReacaoFica { get; init; } = true;
    /// <summary>Mostra todas as abas do editor, e não só as que quase todo mundo usa.</summary>
    public bool Avancado { get; init; }

    /// <summary>
    /// A tecla que põe cada personagem em uso, pelo Id. Fica aqui, e não no personagem, para não
    /// ir junto em uma cópia ou em um arquivo exportado.
    /// </summary>
    public ImmutableDictionary<string, int> Teclas { get; init; } = ImmutableDictionary<string, int>.Empty;
    /// <summary>A tecla que passa para o próximo personagem; zero se nenhuma.</summary>
    public int TeclaDoProximo { get; init; }
    /// <summary>Outro personagem, de outro tamanho, ocupa o mesmo lugar na cena do OBS.</summary>
    public bool MesmaTela { get; init; } = true;
    /// <summary>A tela que ficou de um personagem para o outro; zero usa a do personagem.</summary>
    public int TelaLargura { get; init; }
    public int TelaAltura { get; init; }

    /// <summary>Dá a tecla a um personagem, ou à troca para o próximo com nulo; zero tira. Ela sai de quem a tinha.</summary>
    public OpcoesDoPersonagem ComTecla(string? id, int tecla)
    {
        var teclas = tecla > 0 ? Teclas.RemoveRange(Teclas.Where(t => t.Value == tecla).Select(t => t.Key)) : Teclas;
        if (id is not null) teclas = tecla > 0 ? teclas.SetItem(id, tecla) : teclas.Remove(id);
        return this with { Teclas = teclas, TeclaDoProximo = id is null ? tecla : tecla > 0 && TeclaDoProximo == tecla ? 0 : TeclaDoProximo };
    }

    /// <summary>As teclas que trocam de personagem.</summary>
    public IEnumerable<int> TeclasDeTroca => Teclas.Values.Append(TeclaDoProximo).Where(t => t > 0);

    /// <summary>O que cada qualidade quer dizer.</summary>
    public (int Lado, int PorSegundo, int MemoriaMb) Valores => Qualidade switch
    {
        Qualidade.Economico => (480, 15, 32),
        Qualidade.Equilibrado => (720, 30, 96),
        Qualidade.Maxima => (0, 60, 256),
        _ => (Lado, PorSegundo, 128),
    };

    private bool ComTela => TelaLargura > 0 && TelaAltura > 0;

    // O número do Windows, com 256, 512 e 1024 para Ctrl, Shift e Alt.
    private static bool Serve(int tecla) => tecla is > 0 and < 2048 && (tecla & 0xFF) != 0;

    internal OpcoesDoPersonagem Corrigida() => this with
    {
        Qualidade = Enum.IsDefined(Qualidade) ? Qualidade : Qualidade.Equilibrado,
        Lado = Lado == 0 ? 0 : Math.Clamp(Lado, 128, 4096),
        PorSegundo = Math.Clamp(PorSegundo, 5, 60),
        Teclas = (Teclas ?? ImmutableDictionary<string, int>.Empty).RemoveRange((Teclas ?? ImmutableDictionary<string, int>.Empty).Where(t => !Serve(t.Value)).Select(t => t.Key)),
        TeclaDoProximo = Serve(TeclaDoProximo) ? TeclaDoProximo : 0,
        TelaLargura = ComTela ? Math.Clamp(TelaLargura, 64, 4096) : 0,
        TelaAltura = ComTela ? Math.Clamp(TelaAltura, 64, 4096) : 0,
    };
}
