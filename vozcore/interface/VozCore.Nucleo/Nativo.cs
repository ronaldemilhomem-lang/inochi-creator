using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace VozCore.Nucleo;

internal enum Status
{
    Ok = 0,
    ArgumentoInvalido = 1,
    SemMemoria = 2,
    SemDados = 3,
    FilaCheia = 4,
    Ocupado = 5,
    NaoDisponivel = 6,
    ErroDoSistema = 7,
    ArquivoInvalido = 8,
}

[StructLayout(LayoutKind.Sequential)]
internal unsafe struct QuadroNativo
{
    public ulong Numero;
    public float RmsDbfs;
    public float PicoDbfs;
    public uint Saturacao;
    public uint Invalidas;
    public uint Voz;
    public uint Descontinuidade;
    public float LatenciaMs;
    public float OndaMin;
    public float OndaMax;
    public float F0Hz;
    public float Periodicidade;
    public float HnrDb;
    public fixed float FormanteHz[3];
    public fixed float FormanteLarguraHz[3];
    public fixed float HarmonicoDb[8];
    public float CentroideHz;
    public float Corte85Hz;
    public float Planura;
    public float InclinacaoStS;
    public uint Entonacao;
    public uint Som;
    public uint DuracaoMs;
    public uint EmPausa;
    public uint UltimaPausaMs;
    public fixed float EspectroDb[Faixas];
    public uint Fonema;
    public uint Palpite;
    public float ConfiancaDoPalpite;

    public const int Faixas = 128;
}

[StructLayout(LayoutKind.Sequential)]
internal struct FonemaNativo
{
    public ulong Inicio;
    public uint DuracaoMs;
    public uint Codigo;
    public uint Anterior;
    public uint Alternativa;
    public float Confianca;
    public uint Rejeitado;
}

[StructLayout(LayoutKind.Sequential)]
internal struct PalavraNativa
{
    public ulong Inicio;
    public uint Id;
    public uint DuracaoMs;
    public float Confianca;
    public uint Segunda;
    public uint Isolada;
    public uint Reservado;
}

[StructLayout(LayoutKind.Sequential)]
internal struct QualidadeNativa
{
    public uint Problemas;
    public uint InicioMs;
    public uint DuracaoMs;
    public float VozDbfs;
    public float AcimaDoRuidoDb;
}

[StructLayout(LayoutKind.Sequential)]
internal unsafe struct MicrofoneNativo
{
    public fixed byte Id[256];
    public fixed byte Nome[256];
    public uint Padrao;
}

[StructLayout(LayoutKind.Sequential)]
internal struct CapturaNativa
{
    public uint Estado;
    public uint TaxaHz;
    public uint Canais;
    public uint Reconexoes;
    public int UltimoErro;
    public uint Reservado;
    public ulong Descontinuidades;
}

[StructLayout(LayoutKind.Sequential)]
internal struct ConferenciaNativa
{
    public float Nota;
    public float Pior;
    public uint Sons;
}

internal sealed class IdentificadorMotor : SafeHandleZeroOrMinusOneIsInvalid
{
    public IdentificadorMotor() : base(ownsHandle: true) { }

    protected override bool ReleaseHandle()
    {
        Nativo.vz_destruir(handle);
        return true;
    }
}

/// <summary>Espelho exato de motor/include/vozcore/vozcore.h.</summary>
internal static partial class Nativo
{
    public const uint VersaoAbi = 8;
    private const string Biblioteca = "vozcore_motor";

    [LibraryImport(Biblioteca)]
    public static partial uint vz_versao_abi();

    [LibraryImport(Biblioteca)]
    public static partial nint vz_versao();

    [LibraryImport(Biblioteca)]
    public static partial Status vz_criar(uint taxaHz, out IdentificadorMotor motor);

    [LibraryImport(Biblioteca)]
    public static partial void vz_destruir(nint motor);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_definir_sensibilidade(IdentificadorMotor motor, float ganhoDb);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_definir_filtro(IdentificadorMotor motor, uint filtro);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_definir_rigor_da_voz(IdentificadorMotor motor, uint rigor);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_alimentar(
        IdentificadorMotor motor, ReadOnlySpan<float> amostras, uint quantidade);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_processar(IdentificadorMotor motor, out uint quadros);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_listar_microfones(
        Span<MicrofoneNativo> saida, uint maximo, out uint total);

    [LibraryImport(Biblioteca, StringMarshalling = StringMarshalling.Utf8)]
    public static partial Status vz_iniciar_captura(IdentificadorMotor motor, string? id);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_pausar_captura(IdentificadorMotor motor, uint pausar);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_parar_captura(IdentificadorMotor motor);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_estado_da_captura(IdentificadorMotor motor, out CapturaNativa saida);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_ler_quadros(
        IdentificadorMotor motor, Span<QuadroNativo> saida, uint maximo, out uint lidos);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_ler_fonemas(
        IdentificadorMotor motor, Span<FonemaNativo> saida, uint maximo, out uint lidos);

    [LibraryImport(Biblioteca, StringMarshalling = StringMarshalling.Utf8)]
    public static partial Status vz_carregar_modelo(IdentificadorMotor motor, string caminho);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_definir_confianca_minima(IdentificadorMotor motor, float minima);

    [LibraryImport(Biblioteca, StringMarshalling = StringMarshalling.Utf8)]
    public static partial Status vz_cadastrar_palavra(
        IdentificadorMotor motor, uint id, string pronuncia, ReadOnlySpan<float> amostras, ReadOnlySpan<uint> tamanhos,
        uint quantidade);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_remover_palavra(IdentificadorMotor motor, uint id);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_definir_confianca_das_palavras(IdentificadorMotor motor, float minima);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_ler_palavras(
        IdentificadorMotor motor, Span<PalavraNativa> saida, uint maximo, out uint lidos);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_gravar(IdentificadorMotor motor, uint ligar);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_ler_gravacao(IdentificadorMotor motor, Span<float> saida, uint maximo, out uint lidos);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_avaliar_gravacao(
        IdentificadorMotor motor, ReadOnlySpan<float> audio, uint quantidade, uint curta, out QualidadeNativa qualidade,
        Span<float> amostra, uint maximo, out uint total);

    [LibraryImport(Biblioteca, StringMarshalling = StringMarshalling.Utf8)]
    public static partial Status vz_adaptar(
        IdentificadorMotor motor, string[] pronuncias, ReadOnlySpan<float> amostras, ReadOnlySpan<uint> tamanhos,
        uint quantidade);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_ler_adaptacao(
        IdentificadorMotor motor, Span<float> saida, uint maximo, out uint total);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_usar_adaptacao(
        IdentificadorMotor motor, ReadOnlySpan<float> dados, uint quantidade);

    [LibraryImport(Biblioteca, StringMarshalling = StringMarshalling.Utf8)]
    public static partial Status vz_conferir_amostra(
        IdentificadorMotor motor, ReadOnlySpan<float> medias, uint quantas, string pronuncia, ReadOnlySpan<float> amostra,
        uint tamanho, out ConferenciaNativa saida);

    [LibraryImport(Biblioteca)]
    public static partial Status vz_comparar_amostras(
        IdentificadorMotor motor, ReadOnlySpan<float> a, uint tamanhoA, ReadOnlySpan<float> b, uint tamanhoB, out float distancia);

    [LibraryImport(Biblioteca)]
    public static partial uint vz_total_de_fonemas();

    [LibraryImport(Biblioteca)]
    public static partial nint vz_simbolo_do_fonema(uint codigo);

    [LibraryImport(Biblioteca)]
    public static partial nint vz_classe_do_fonema(uint codigo);

    [LibraryImport(Biblioteca, StringMarshalling = StringMarshalling.Utf8)]
    public static partial Status vz_pronunciar(string palavra, Span<byte> saida, uint tamanho);

    [LibraryImport(Biblioteca)]
    public static partial ulong vz_amostras_descartadas(IdentificadorMotor motor);

    [LibraryImport(Biblioteca)]
    public static partial ulong vz_quadros_descartados(IdentificadorMotor motor);
}
