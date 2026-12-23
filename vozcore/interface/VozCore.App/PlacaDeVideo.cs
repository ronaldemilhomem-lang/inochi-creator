using System.Runtime.InteropServices;

namespace VozCore.App;

/// <summary>
/// Sem uma placa de vídeo de verdade, o Windows imita uma no processador, e isso gasta
/// mais que o dobro do desenho por software que o próprio WPF faz (medido na etapa 9).
/// </summary>
internal static partial class PlacaDeVideo
{
    private const int LigadaATela = 1;
    // Intel, NVIDIA, AMD (duas) e Qualcomm.
    private static readonly string[] Fabricantes = ["VEN_8086", "VEN_10DE", "VEN_1002", "VEN_1022", "VEN_QCOM", "VEN_5143"];

    /// <summary>Alguma tela ligada usa uma placa de um fabricante conhecido.</summary>
    public static unsafe bool Existe()
    {
        for (var i = 0u; ; i++)
        {
            var d = new Dispositivo { Tamanho = sizeof(Dispositivo) };
            if (!EnumDisplayDevicesW(null, i, ref d, 0)) return false;
            var id = new string(d.Id);
            if ((d.Estado & LigadaATela) != 0 && Fabricantes.Any(f => id.Contains(f, StringComparison.OrdinalIgnoreCase))
                && !new string(d.Descricao).Contains("Basic Display", StringComparison.OrdinalIgnoreCase)) return true;
        }
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private unsafe struct Dispositivo
    {
        public int Tamanho;
        public fixed char Nome[32];
        public fixed char Descricao[128];
        public int Estado;
        public fixed char Id[128];
        public fixed char Chave[128];
    }

    [LibraryImport("user32.dll", StringMarshalling = StringMarshalling.Utf16)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool EnumDisplayDevicesW(string? nome, uint numero, ref Dispositivo saida, uint opcoes);
}
