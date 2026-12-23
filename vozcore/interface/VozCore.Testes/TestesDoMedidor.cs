using System.Diagnostics;
using VozCore.Nucleo;
using Xunit;

namespace VozCore.Testes;

public class TestesDoMedidor
{
    /// <summary>
    /// Trabalho de 3 ms logo depois de cada batida do relógio: medido pelo tempo que o Windows cobra, some.
    /// </summary>
    [Fact]
    public void ContaOTrabalhoCurto()
    {
        var medidor = new Medidor();
        var (inteiro, trabalho) = (Stopwatch.StartNew(), new Stopwatch());
        medidor.Medir();
        inteiro.Restart();
        while (inteiro.ElapsedMilliseconds < 2000)
        {
            trabalho.Start();
            var fim = Stopwatch.GetTimestamp() + Stopwatch.Frequency * 3 / 1000;
            while (Stopwatch.GetTimestamp() < fim) { }
            trabalho.Stop();
            Thread.Sleep(10);
        }
        medidor.Medir();
        var medido = medidor.CpuPorCento * Environment.ProcessorCount;
        var feito = 100 * trabalho.Elapsed / inteiro.Elapsed;
        Assert.InRange(medido, feito * 0.6, 400); // os outros testes podem rodar ao mesmo tempo
    }
}
