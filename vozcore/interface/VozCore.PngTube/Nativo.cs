using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace VozCore.PngTube;

internal enum Status { Ok = 0, ArgumentoInvalido = 1, SemMemoria = 2, FilaCheia = 3, ErroDoSistema = 4 }

internal enum TipoDeEvento : uint { Quadro = 1, Fonema = 2, Palavra = 3 }

[StructLayout(LayoutKind.Sequential)]
internal unsafe struct EventoNativo
{
    public const int TamanhoDoSom = 12;

    public TipoDeEvento Tipo;
    public uint Palavra;
    public float VolumeDbfs;
    public float FrequenciaHz;
    public float InclinacaoStS;
    public uint Entonacao;
    public uint Voz;
    public uint Silencio;
    public float Confianca;
    public uint Rejeitado;
    public uint DuracaoMs;
    public fixed byte Som[TamanhoDoSom];
}

[StructLayout(LayoutKind.Sequential)]
internal unsafe struct VozNativa
{
    public ulong Quadros;
    public ulong Fonemas;
    public ulong Palavras;
    public ulong Descartados;
    public uint Ativa;
    public uint Falando;
    public uint Silencio;
    public uint FalaMs;
    public uint CaladoMs;
    public float VolumeDbfs;
    public float FrequenciaHz;
    public float InclinacaoStS;
    public uint Entonacao;
    public fixed byte Som[EventoNativo.TamanhoDoSom];
    public fixed byte SomConfirmado[EventoNativo.TamanhoDoSom];
    public float ConfiancaDoSom;
    public uint Palavra;
    public float ConfiancaDaPalavra;
    public float EsperaMs;
    public float MaiorEsperaMs;
}

internal sealed class IdentificadorDoModulo : SafeHandleZeroOrMinusOneIsInvalid
{
    public IdentificadorDoModulo() : base(ownsHandle: true) { }

    protected override bool ReleaseHandle()
    {
        Nativo.vp_destruir(handle);
        return true;
    }
}

/// <summary>Espelho exato de pngtube/include/vozcore/pngtube.h.</summary>
internal static partial class Nativo
{
    public const uint VersaoAbi = 1;
    private const string Biblioteca = "vozcore_pngtube";

    [LibraryImport(Biblioteca)]
    public static partial uint vp_versao_abi();

    [LibraryImport(Biblioteca)]
    public static partial nint vp_versao();

    [LibraryImport(Biblioteca)]
    public static partial Status vp_criar(uint porSegundo, out IdentificadorDoModulo modulo);

    [LibraryImport(Biblioteca)]
    public static partial void vp_destruir(nint modulo);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_publicar(IdentificadorDoModulo modulo, ReadOnlySpan<EventoNativo> eventos, uint quantidade);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_avancar(IdentificadorDoModulo modulo, uint ms);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_ler_voz(IdentificadorDoModulo modulo, out VozNativa saida);
}
