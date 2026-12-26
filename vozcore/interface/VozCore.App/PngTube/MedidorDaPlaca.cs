using System.Runtime.InteropServices;

namespace VozCore.App.PngTube;

/// <summary>
/// Quanto este programa usa da placa de vídeo, pelos mesmos contadores do Gerenciador de
/// Tarefas. Eles existem desde o Windows 10 1709 e só com um driver WDDM 2.
/// </summary>
internal sealed partial class MedidorDaPlaca : IDisposable
{
    private const uint Dobro = 0x200, MaisDados = 0x800007D2;
    private nint _consulta, _contador;

    public MedidorDaPlaca()
    {
        if (PdhOpenQuery(null, 0, out _consulta) != 0) return;
        if (PdhAddEnglishCounter(_consulta, $@"\GPU Engine(pid_{Environment.ProcessId}_*)\Utilization Percentage", 0, out _contador) != 0) Dispose();
        else _ = PdhCollectQueryData(_consulta);
    }

    /// <summary>De 0 a 100, desde a chamada anterior; nulo se o Windows não informa.</summary>
    public unsafe double? Medir()
    {
        if (_consulta == 0 || PdhCollectQueryData(_consulta) != 0) return null;
        uint bytes = 0;
        if (PdhGetFormattedCounterArray(_contador, Dobro, ref bytes, out _, null) != MaisDados || bytes == 0) return null;
        var dados = new byte[bytes];
        fixed (byte* p = dados)
        {
            if (PdhGetFormattedCounterArray(_contador, Dobro, ref bytes, out var n, (Item*)p) != 0) return null;
            // Cada parte da placa (desenho 3D, cópia, vídeo) tem o próprio uso; vale a mais ocupada.
            var porParte = new Dictionary<string, double>();
            for (var i = 0; i < n; i++)
            {
                var item = ((Item*)p)[i];
                if (item.Estado > 1) continue; // 0 e 1 são valores válidos
                var nome = Marshal.PtrToStringUni(item.Nome) ?? "";
                var parte = nome[(nome.IndexOf("_luid_", StringComparison.Ordinal) + 1)..];
                porParte[parte] = porParte.GetValueOrDefault(parte) + item.Valor;
            }
            return porParte.Count == 0 ? null : porParte.Values.Max();
        }
    }

    public void Dispose()
    {
        if (_consulta != 0) _ = PdhCloseQuery(_consulta);
        _consulta = 0;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Item
    {
        public nint Nome;
        public uint Estado;
        public double Valor;
    }

    [LibraryImport("pdh.dll", EntryPoint = "PdhOpenQueryW", StringMarshalling = StringMarshalling.Utf16)]
    private static partial uint PdhOpenQuery(string? fonte, nint dado, out nint consulta);
    [LibraryImport("pdh.dll", EntryPoint = "PdhAddEnglishCounterW", StringMarshalling = StringMarshalling.Utf16)]
    private static partial uint PdhAddEnglishCounter(nint consulta, string caminho, nint dado, out nint contador);
    [LibraryImport("pdh.dll")]
    private static partial uint PdhCollectQueryData(nint consulta);
    [LibraryImport("pdh.dll", EntryPoint = "PdhGetFormattedCounterArrayW")]
    private static unsafe partial uint PdhGetFormattedCounterArray(nint contador, uint formato, ref uint bytes, out uint itens, Item* dados);
    [LibraryImport("pdh.dll")]
    private static partial uint PdhCloseQuery(nint consulta);
}
