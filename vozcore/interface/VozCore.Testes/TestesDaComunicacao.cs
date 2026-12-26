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
    public void MedidasAtravessamAFronteiraSemMudar()
    {
        using var motor = new MotorVocal(48000);
        motor.DefinirFiltro(Filtro.Desligado);
        var quadros = new List<Quadro>();
        Assert.Equal(0, motor.LerQuadros(quadros));
        Assert.True(motor.Alimentar(Seno(4800, 0.5)));
        Assert.Equal(10, motor.Processar());
        Assert.Equal(10, motor.LerQuadros(quadros));
        var ultimo = quadros[^1];
        Assert.Equal(9UL, ultimo.Numero);
        Assert.Equal(-6.02f, ultimo.PicoDbfs, 0.05f);
        Assert.Equal(-9.03f, ultimo.RmsDbfs, 0.05f);
        Assert.Equal(Saturacao.Nenhuma, ultimo.Saturacao);
        Assert.Null(ultimo.LatenciaMs);
        // O último campo da estrutura só bate se todos os anteriores baterem.
        Assert.Equal(128, ultimo.Analise.Espectro.Count);
        Assert.Equal(16, ultimo.Analise.Espectro.ToList().IndexOf(ultimo.Analise.Espectro.Max()));
        Assert.Equal(1000f, ultimo.Analise.CentroideHz, 10f);
        Assert.Equal(0.5f, ultimo.Analise.OndaMax, 0.01f);
    }

    [Fact]
    public void SaturacaoEAmostrasInvalidasChegamAoCSharp()
    {
        using var motor = new MotorVocal(16000);
        var amostras = new float[160];
        amostras[0] = 1f;
        amostras[1] = float.NaN;
        amostras[2] = float.PositiveInfinity;
        motor.Alimentar(amostras);
        motor.Processar();
        var quadros = new List<Quadro>();
        motor.LerQuadros(quadros);
        var quadro = Assert.Single(quadros);
        Assert.Equal(Saturacao.NaEntrada, quadro.Saturacao);
        Assert.Equal(2u, quadro.AmostrasInvalidas);
    }

    [Fact]
    public void FilaCheiaInformaAPerda()
    {
        using var motor = new MotorVocal(16000);
        Assert.False(motor.Alimentar(new float[70000]));
        Assert.True(motor.AmostrasDescartadas > 0);
    }

    [Fact]
    public void CapturaLigaPausaEDesliga()
    {
        using var motor = new MotorVocal();
        if (!OperatingSystem.IsWindows())
        {
            Assert.Throws<ErroDoMotorException>(() => motor.IniciarCaptura());
            return;
        }
        foreach (var m in MotorVocal.ListarMicrofones()) Assert.NotEmpty(m.Nome);
        motor.IniciarCaptura();
        Assert.Throws<ErroDoMotorException>(() => motor.IniciarCaptura());
        motor.PausarCaptura(true);
        Assert.True(SpinWait.SpinUntil(
            () => motor.EstadoDaCaptura().Estado == EstadoDaCaptura.Pausada, TimeSpan.FromSeconds(5)));
        motor.PararCaptura();
        Assert.Equal(EstadoDaCaptura.Parada, motor.EstadoDaCaptura().Estado);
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
    public void PalavrasQueSoamParecidasSaoAvisadas()
    {
        Assert.Equal("pato", Parecidas.Achar("gato", ["vitória", "pato", "Gato"]));
        Assert.Equal("socorro agora", Parecidas.Achar("socorro", ["dormir", "socorro agora"]));
        Assert.Null(Parecidas.Achar("socorro", ["vitória", "dormir", "obrigado", "triste", "123", ""]));
        Assert.Null(Parecidas.Achar("", ["vitória"]));
        Assert.Equal(0, Parecidas.Distancia("sela", "cela"));
    }

    [Fact]
    public void FonemasEPronunciaChegamAoCSharp()
    {
        Assert.Equal(36, Fonema.Todos.Count);
        Assert.Equal("fricativa", Fonema.Todos.Single(f => f.Simbolo == "ʃ").Classe);
        Assert.Equal("ʃ a", MotorVocal.Pronunciar("chá"));
        Assert.Equal("", MotorVocal.Pronunciar("123"));
        using var motor = new MotorVocal();
        Assert.Throws<ErroDoMotorException>(() => motor.CarregarModelo("não existe.vzf"));
        motor.CarregarModelo(Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
        motor.Alimentar(new float[16000]);
        motor.Processar();
        Assert.Empty(motor.LerFonemas());
    }

    [Fact]
    public void PalavrasEAmostrasAtravessamAFronteira()
    {
        using var motor = new MotorVocal();
        Assert.Throws<ErroDoMotorException>(() => motor.CadastrarPalavra(1, "casa"));
        motor.CarregarModelo(Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
        motor.CadastrarPalavra(1, "casa, caza");
        Assert.Throws<ErroDoMotorException>(() => motor.CadastrarPalavra(2, "123"));
        Assert.Throws<ErroDoMotorException>(() => motor.CadastrarPalavra(2, "gato", new float[7]));

        // Harmônicos de 140 Hz com silêncio em volta: o detector aceita como voz.
        var audio = new float[24000];
        for (var i = 8000; i < 16000; i++)
            for (var h = 1; h < 20; h++) audio[i] += (float)(0.1 * Math.Sin(2 * Math.PI * 140 * h * i / 16000) / h);
        motor.Gravar(true);
        motor.Alimentar(audio);
        motor.Processar();
        motor.Gravar(false);
        var gravado = motor.LerGravacao();
        Assert.InRange(gravado.Length, 23000, 24000);

        var avaliacao = motor.Avaliar(gravado, false);
        Assert.Equal(ProblemaDaGravacao.Nenhum, avaliacao.Problemas);
        Assert.InRange(avaliacao.DuracaoMs, 450, 600);
        motor.CadastrarPalavra(2, "gato", avaliacao.Amostra!, avaliacao.Amostra!);
        motor.Adaptar([("a", avaliacao.Amostra!)]);
        motor.Adaptar([]);
        motor.RemoverPalavra(2);
        Assert.Empty(motor.LerPalavras());
        Assert.Null(motor.Avaliar(new float[16000], true).Amostra);
        Assert.Equal(ProblemaDaGravacao.SemVoz, motor.Avaliar(new float[16000], true).Problemas);
    }

    [Fact]
    public void DestinoComErroNaoParaOsOutros()
    {
        var bom = new Destino(false);
        var distribuidor = new Distribuidor([new Destino(true), bom]);
        distribuidor.Publicar(new Leitura([], [], []), out var falhas);
        Assert.Equal("ruim", Assert.Single(falhas).Destino);
        distribuidor.Publicar(new Leitura([], [], []), out falhas);
        Assert.Empty(falhas);
        Assert.Equal(2, bom.Recebidas);
    }

    private sealed class Destino(bool falha) : IDestino
    {
        public int Recebidas { get; private set; }
        public string Nome => falha ? "ruim" : "bom";

        public void Publicar(Leitura quadro)
        {
            if (falha) throw new IOException();
            Recebidas++;
        }
    }
}
