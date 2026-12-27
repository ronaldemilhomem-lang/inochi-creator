using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace VozCore.PngTube;

internal enum Status
{
    Ok = 0, ArgumentoInvalido = 1, SemMemoria = 2, FilaCheia = 3, ErroDoSistema = 4, SemDados = 5,
    CenaInvalida = 6, NaoAbre = 7, NaoEPng = 8, GrandeDemais = 9, Danificada = 10,
}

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

[StructLayout(LayoutKind.Sequential)]
internal struct ImagemNativa
{
    public uint Largura, Altura, Transparente, Vazia, X, Y, W, H;
}

[StructLayout(LayoutKind.Sequential)]
internal struct CargaNativa
{
    public uint Usadas, Lidas, Falhas, PrimeiraFalha, Motivo, Adiadas;
    public ulong Bytes;
}

[StructLayout(LayoutKind.Sequential)]
internal struct DesenhoNativo
{
    public uint Largura, Altura, PorSegundo, Modo, MemoriaMb, TelaLargura, TelaAltura;
}

[StructLayout(LayoutKind.Sequential)]
internal unsafe struct EstadoNativo
{
    public ulong Desenhados, Repetidos, Atrasados, Bytes;
    public float PorSegundo, DesenhoMs, MaiorDesenhoMs;
    public uint UsaGpu, Recuperacoes, Visema;
    public int Expressao, UltimoComando;
    public ulong Comandos, SemConfianca, CedoDemais, NoMeio, SemCondicao, TrocasDaBoca;
    public fixed byte Placa[128];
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

[StructLayout(LayoutKind.Sequential)]
internal struct SaidaNativa
{
    public uint Ligada, Ocupada, Recebendo, Meio, Largura, Altura;
    public ulong Enviados;
}

/// <summary>Espelho exato de pngtube/include/vozcore/pngtube.h.</summary>
internal static partial class Nativo
{
    public const uint VersaoAbi = 5;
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

    [LibraryImport(Biblioteca, StringMarshalling = StringMarshalling.Utf8)]
    public static partial Status vp_examinar_imagem(string caminho, out ImagemNativa saida);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_carregar(IdentificadorDoModulo modulo, ReadOnlySpan<byte> json, uint bytes, out CargaNativa carga);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_carregar_com_desenho(IdentificadorDoModulo modulo, ReadOnlySpan<byte> json, uint bytes, in DesenhoNativo desenho, out CargaNativa carga);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_definir_desenho(IdentificadorDoModulo modulo, in DesenhoNativo desenho);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_pausar(IdentificadorDoModulo modulo, uint pausar);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_executar_comando(IdentificadorDoModulo modulo, uint comando);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_ativar_expressao(IdentificadorDoModulo modulo, uint expressao);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_cancelar_expressao(IdentificadorDoModulo modulo, int expressao);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_segurar_expressao(IdentificadorDoModulo modulo, int expressao);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_trocar_expressao(IdentificadorDoModulo modulo, int expressao);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_apertar_tecla(IdentificadorDoModulo modulo, uint tecla);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_piscar(IdentificadorDoModulo modulo);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_ler_expressoes(IdentificadorDoModulo modulo, Span<uint> marcas, ref uint quantidade);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_pedir_previa(IdentificadorDoModulo modulo, uint largura, uint altura);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_ler_previa(IdentificadorDoModulo modulo, nint pontos, uint bytes, out uint largura, out uint altura, ref ulong numero);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_ler_estado(IdentificadorDoModulo modulo, out EstadoNativo saida);

    [LibraryImport(Biblioteca, StringMarshalling = StringMarshalling.Utf8)]
    public static partial Status vp_definir_saida(IdentificadorDoModulo modulo, string? nome);

    [LibraryImport(Biblioteca)]
    public static partial Status vp_ler_saida(IdentificadorDoModulo modulo, out SaidaNativa saida);
}
