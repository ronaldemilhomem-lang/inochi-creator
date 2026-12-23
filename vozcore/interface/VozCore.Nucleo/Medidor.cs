using System.Diagnostics;
using System.Runtime.InteropServices;

namespace VozCore.Nucleo;

/// <summary>Consumo deste processo, medido pelo sistema.</summary>
public sealed partial class Medidor
{
    private readonly Process _processo = Process.GetCurrentProcess();
    private TimeSpan _uso;
    private long _quando, _ocioso, _total;

    public Medidor() => Medir();

    /// <summary>Do computador inteiro: 100 seria usar todos os núcleos.</summary>
    public double CpuPorCento { get; private set; }
    /// <summary>O uso de todos os programas juntos, de 0 a 100. Zero fora do Windows.</summary>
    public double ComputadorPorCento { get; private set; }
    public double MemoriaMb { get; private set; }

    /// <summary>Vale para o tempo desde a chamada anterior; chame perto de uma vez por segundo.</summary>
    public void Medir()
    {
        _processo.Refresh();
        var (uso, agora) = (_processo.TotalProcessorTime, Stopwatch.GetTimestamp());
        if (_quando != 0)
            CpuPorCento = 100 * (uso - _uso) / Stopwatch.GetElapsedTime(_quando, agora) / Environment.ProcessorCount;
        (_uso, _quando) = (uso, agora);
        if (OperatingSystem.IsWindows() && GetSystemTimes(out var ocioso, out var nucleo, out var usuario))
        {
            var total = nucleo + usuario; // o tempo do núcleo já inclui o ocioso
            if (_total != 0 && total > _total) ComputadorPorCento = 100.0 * (1 - (double)(ocioso - _ocioso) / (total - _total));
            (_ocioso, _total) = (ocioso, total);
        }
        MemoriaMb = _processo.WorkingSet64 / 1048576.0;
    }

    [LibraryImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool GetSystemTimes(out long ocioso, out long nucleo, out long usuario);
}
