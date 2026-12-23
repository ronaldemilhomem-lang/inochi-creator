using System.Runtime.InteropServices;

namespace VozCore.Nucleo;

/// <summary>Medida de um bloco de 10 ms, em dBFS.</summary>
public readonly record struct Nivel(
    ulong Bloco, float RmsDbfs, float PicoDbfs, bool Saturou, uint AmostrasInvalidas);

public sealed class ErroDoMotorException(string mensagem) : Exception(mensagem);

/// <summary>
/// Acesso ao motor em C++. <see cref="Alimentar"/> pode rodar em uma thread
/// enquanto outra usa <see cref="Processar"/> e <see cref="LerNivel"/>.
/// </summary>
public sealed class MotorVocal : IDisposable
{
    private readonly IdentificadorMotor _motor;

    public MotorVocal(int taxaHz)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(taxaHz);
        ConferirAbi();
        Conferir(Nativo.vz_criar((uint)taxaHz, out _motor));
    }

    public static string Versao
    {
        get
        {
            ConferirAbi();
            return Marshal.PtrToStringUTF8(Nativo.vz_versao()) ?? "";
        }
    }

    public ulong AmostrasDescartadas => Nativo.vz_descartadas(_motor);

    /// <returns>Quantas amostras couberam na fila.</returns>
    public int Alimentar(ReadOnlySpan<float> amostras)
    {
        Conferir(Nativo.vz_alimentar(_motor, amostras, (uint)amostras.Length, out var aceitas));
        return (int)aceitas;
    }

    /// <returns>Quantos blocos de 10 ms foram medidos.</returns>
    public int Processar()
    {
        Conferir(Nativo.vz_processar(_motor, out var blocos));
        return (int)blocos;
    }

    /// <returns>O último bloco medido, ou nulo se ainda não houver medida.</returns>
    public Nivel? LerNivel()
    {
        var status = Nativo.vz_ler_nivel(_motor, out var n);
        if (status == Status.SemDados) return null;
        Conferir(status);
        return new Nivel(n.Bloco, n.RmsDbfs, n.PicoDbfs, n.Saturou != 0, n.Invalidas);
    }

    public void Dispose() => _motor.Dispose();

    private static void ConferirAbi()
    {
        var encontrada = Nativo.vz_versao_abi();
        if (encontrada != Nativo.VersaoAbi)
            throw new ErroDoMotorException(
                $"O motor usa a ABI {encontrada}, mas este programa precisa da {Nativo.VersaoAbi}.");
    }

    private static void Conferir(Status status)
    {
        if (status == Status.Ok) return;
        throw new ErroDoMotorException(status switch
        {
            Status.ArgumentoInvalido => "O motor recusou um valor inválido.",
            Status.SemMemoria => "Faltou memória para iniciar o motor.",
            _ => $"O motor devolveu o erro {(int)status}.",
        });
    }
}
