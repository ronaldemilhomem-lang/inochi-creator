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

    /// <summary>O que cada qualidade quer dizer.</summary>
    public (int Lado, int PorSegundo, int MemoriaMb) Valores => Qualidade switch
    {
        Qualidade.Economico => (480, 15, 32),
        Qualidade.Equilibrado => (720, 30, 96),
        Qualidade.Maxima => (0, 60, 256),
        _ => (Lado, PorSegundo, 128),
    };

    internal OpcoesDoPersonagem Corrigida() => this with
    {
        Qualidade = Enum.IsDefined(Qualidade) ? Qualidade : Qualidade.Equilibrado,
        Lado = Lado == 0 ? 0 : Math.Clamp(Lado, 128, 4096),
        PorSegundo = Math.Clamp(PorSegundo, 5, 60),
    };
}
