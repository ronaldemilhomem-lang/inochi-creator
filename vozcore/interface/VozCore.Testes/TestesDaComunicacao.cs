using VozCore.Nucleo;
using Xunit;

namespace VozCore.Testes;

/// <summary>
/// Passam pelo motor nativo de verdade. Os sinais são gerados por fórmula e
/// conferem as contas; não representam voz humana.
/// </summary>
public class TestesDaComunicacao
{
    private static float[] Seno(int quantidade, double amplitude) =>
        [.. Enumerable.Range(0, quantidade)
            .Select(i => (float)(amplitude * Math.Sin(2 * Math.PI * 1000 * i / 48000)))];

    [Fact]
    public void VersaoDoMotorEhADoAplicativo() =>
        Assert.Equal(typeof(MotorVocal).Assembly.GetName().Version!.ToString(3), MotorVocal.Versao);

    [Fact]
    public void MedidaAtravessaAFronteiraSemMudar()
    {
        using var motor = new MotorVocal(48000);
        Assert.Null(motor.LerNivel());
        Assert.Equal(960, motor.Alimentar(Seno(960, 0.5)));
        Assert.Equal(2, motor.Processar());
        var nivel = Assert.NotNull(motor.LerNivel());
        Assert.Equal(1UL, nivel.Bloco);
        Assert.Equal(-6.02f, nivel.PicoDbfs, 0.01f);
        Assert.Equal(-9.03f, nivel.RmsDbfs, 0.01f);
        Assert.False(nivel.Saturou);
        Assert.Equal(0u, nivel.AmostrasInvalidas);
    }

    [Fact]
    public void SaturacaoEAmostrasInvalidasChegamAoCSharp()
    {
        using var motor = new MotorVocal(48000);
        var amostras = new float[480];
        amostras[0] = 1f;
        amostras[1] = float.NaN;
        amostras[2] = float.PositiveInfinity;
        motor.Alimentar(amostras);
        motor.Processar();
        var nivel = Assert.NotNull(motor.LerNivel());
        Assert.True(nivel.Saturou);
        Assert.Equal(2u, nivel.AmostrasInvalidas);
    }

    [Fact]
    public void FilaCheiaInformaAPerda()
    {
        using var motor = new MotorVocal(48000);
        Assert.Equal(65536, motor.Alimentar(new float[70000]));
        Assert.Equal(4464UL, motor.AmostrasDescartadas);
    }

    [Fact]
    public void ErroDoMotorViraMensagemEmPortugues()
    {
        var erro = Assert.Throws<ErroDoMotorException>(() => new MotorVocal(1));
        Assert.Equal("O motor recusou um valor inválido.", erro.Message);
    }

    [Fact]
    public void MotorFechadoNaoEhUsado()
    {
        var motor = new MotorVocal(48000);
        motor.Dispose();
        motor.Dispose();
        Assert.Throws<ObjectDisposedException>(() => motor.Processar());
    }

    [Fact]
    public void DestinoComErroNaoParaOsOutros()
    {
        var bom = new Destino(false);
        var distribuidor = new Distribuidor([new Destino(true), bom]);
        distribuidor.Publicar(default, out var falhas);
        Assert.Equal("ruim", Assert.Single(falhas).Destino);
        distribuidor.Publicar(default, out falhas);
        Assert.Empty(falhas);
        Assert.Equal(2, bom.Recebidas);
    }

    private sealed class Destino(bool falha) : IDestino
    {
        public int Recebidas { get; private set; }
        public string Nome => falha ? "ruim" : "bom";

        public void Publicar(Nivel nivel)
        {
            if (falha) throw new IOException();
            Recebidas++;
        }
    }
}
