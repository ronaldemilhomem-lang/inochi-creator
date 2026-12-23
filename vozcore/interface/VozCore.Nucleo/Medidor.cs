using System.Diagnostics;

namespace VozCore.Nucleo;

/// <summary>Consumo deste processo, medido pelo sistema.</summary>
public sealed class Medidor
{
    private readonly Process _processo = Process.GetCurrentProcess();
    private TimeSpan _uso;
    private long _quando;

    public Medidor() => Medir();

    /// <summary>Do computador inteiro: 100 seria usar todos os núcleos.</summary>
    public double CpuPorCento { get; private set; }
    public double MemoriaMb { get; private set; }

    /// <summary>Vale para o tempo desde a chamada anterior; chame perto de uma vez por segundo.</summary>
    public void Medir()
    {
        _processo.Refresh();
        var (uso, agora) = (_processo.TotalProcessorTime, Stopwatch.GetTimestamp());
        if (_quando != 0)
            CpuPorCento = 100 * (uso - _uso) / Stopwatch.GetElapsedTime(_quando, agora) / Environment.ProcessorCount;
        (_uso, _quando) = (uso, agora);
        MemoriaMb = _processo.WorkingSet64 / 1048576.0;
    }
}
