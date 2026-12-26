using System.Runtime.InteropServices;

namespace VozCore.App;

/// <summary>
/// Quando um programa cai, o Windows pode mandar à Microsoft um retrato da memória, que
/// aqui teria pedaços de voz. O VozCore desliga esse envio para si; as falhas ficam só em
/// falhas.txt, neste computador. A opção é do processo inteiro, e uma biblioteca do Windows
/// pode trocá-la por um instante ou não a devolver: por isso ela é conferida enquanto o programa roda.
/// </summary>
internal static partial class RelatoDoWindows
{
    private const uint SemRelato = 0x2; // SEM_NOGPFAULTERRORBOX: sem a janela de erro, o Windows também não faz o relato
    private const uint SemMemoria = 0x1; // WER_FAULT_REPORTING_FLAG_NOHEAP: se fizer mesmo assim, vai sem os dados

    private static Timer? _vigia;

    /// <summary>De quanto em quanto tempo a opção é conferida, em milissegundos.</summary>
    public const int Intervalo = 500;

    public static bool Desligado => (GetErrorMode() & SemRelato) != 0;

    public static void Desligar()
    {
        Garantir();
        WerSetFlags(SemMemoria);
        _vigia ??= new Timer(_ => Garantir(), null, Intervalo, Intervalo);
    }

    public static void Garantir()
    {
        if (!Desligado) SetErrorMode(GetErrorMode() | SemRelato);
    }

    /// <summary>Só para a verificação: faz o que uma biblioteca faria, para ver se a opção volta.</summary>
    public static void Religar() => SetErrorMode(GetErrorMode() & ~SemRelato);

    [LibraryImport("kernel32.dll")]
    private static partial uint GetErrorMode();

    [LibraryImport("kernel32.dll")]
    private static partial uint SetErrorMode(uint modo);

    [LibraryImport("kernel32.dll")]
    private static partial int WerSetFlags(uint opcoes);
}
