using System.Runtime.InteropServices;

namespace VozCore.App;

/// <summary>
/// Quando um programa cai, o Windows pode mandar à Microsoft um retrato da memória, que
/// aqui teria pedaços de voz. O VozCore desliga esse envio para si; as falhas ficam só em
/// falhas.txt, neste computador.
/// </summary>
internal static partial class RelatoDoWindows
{
    private const uint SemRelato = 0x2; // SEM_NOGPFAULTERRORBOX: sem a janela de erro, o Windows também não faz o relato
    private const uint SemMemoria = 0x1; // WER_FAULT_REPORTING_FLAG_NOHEAP: se fizer mesmo assim, vai sem os dados

    public static bool Desligado => (GetErrorMode() & SemRelato) != 0;

    public static void Desligar()
    {
        SetErrorMode(GetErrorMode() | SemRelato);
        WerSetFlags(SemMemoria);
    }

    [LibraryImport("kernel32.dll")]
    private static partial uint GetErrorMode();

    [LibraryImport("kernel32.dll")]
    private static partial uint SetErrorMode(uint modo);

    [LibraryImport("kernel32.dll")]
    private static partial int WerSetFlags(uint opcoes);
}
