using System.Text;
using VozCore.Nucleo;
using Xunit;

namespace VozCore.Testes;

public sealed class TestesDosPerfis : IDisposable
{
    /// <summary>No lugar da DPAPI, para rodar também fora do Windows.</summary>
    internal sealed class ProtecaoDeTeste(byte segredo) : IProtecaoDaChave
    {
        public byte[] Fechar(byte[] chave) => [segredo, .. chave.Select(b => (byte)(b ^ segredo))];
        public byte[] Abrir(byte[] fechada) => fechada[0] == segredo
            ? [.. fechada.Skip(1).Select(b => (byte)(b ^ segredo))]
            : throw new System.Security.Cryptography.CryptographicException();
    }

    private static readonly string Modelo = Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf");
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore").FullName;
    private string Arquivo => Path.Combine(_pasta, "perfis.db");
    private BancoDeVoz Abrir(byte segredo = 7) => new(Arquivo, new ProtecaoDeTeste(segredo));

    public void Dispose() => Directory.Delete(_pasta, true);

    /// <summary>Harmônicos com silêncio em volta: conferem o caminho dos dados, não o reconhecimento.</summary>
    internal static float[] Som(double hz, double amplitude = 0.1)
    {
        var x = new float[24000];
        for (var i = 8000; i < 16000; i++)
            for (var h = 1; h < 20; h++) x[i] += (float)(amplitude * Math.Sin(2 * Math.PI * hz * h * i / 16000) / h);
        return x;
    }

    [Fact]
    public void TreinaGuardaEReabreSemRepetirOTreino()
    {
        using var motor = new MotorVocal();
        motor.CarregarModelo(Modelo);
        var original = motor.LerAdaptacao();
        float[] adaptado;
        Perfil perfil;
        using (var banco = Abrir())
        {
            var treino = new Treinamento(motor, banco, Modelo);
            perfil = banco.CriarPerfil(" Ana ");
            Assert.Equal("Ana", perfil.Nome);
            Assert.False(perfil.GuardaAudio);
            treino.Usar(perfil);
            var vogal = banco.CriarItem(perfil.Id, TipoDeItem.Vogal, "a");
            var palavra = banco.CriarItem(perfil.Id, TipoDeItem.Palavra, "você", "você, ocê");
            Assert.Equal("/a/", vogal.Pronuncia);
            Assert.NotEqual(ProblemaDaGravacao.Nenhum, treino.Adicionar(vogal, Som(140, 3)).Problemas);
            Assert.Empty(banco.Amostras(vogal.Id));
            Assert.Equal(ProblemaDaGravacao.Nenhum, treino.Adicionar(vogal, Som(140)).Problemas);
            Assert.Equal(ProblemaDaGravacao.Nenhum, treino.Adicionar(palavra, Som(200)).Problemas);
            treino.Atualizar(palavra);
            adaptado = motor.LerAdaptacao();
            Assert.NotEqual(original, adaptado);
            // Sem autorização, a gravação não fica em lugar nenhum.
            var amostra = Assert.Single(banco.Amostras(vogal.Id));
            Assert.False(amostra.TemAudio);
            Assert.Null(banco.Audio(amostra.Id));
        }
        using (var banco = Abrir())
        {
            var treino = new Treinamento(motor, banco, Modelo);
            treino.Usar(null);
            Assert.Equal(original, motor.LerAdaptacao());
            treino.Usar(perfil);
            Assert.Equal(adaptado, motor.LerAdaptacao());
            Assert.Equal(2, banco.Itens(perfil.Id).Count);
            // Apagar as amostras desfaz o ajuste.
            foreach (var i in banco.Itens(perfil.Id))
            {
                banco.ExcluirItem(i);
                treino.Atualizar(i);
            }
            Assert.Equal(original, motor.LerAdaptacao());
        }
    }

    [Fact]
    public void AudioSoComAutorizacaoESomeQuandoElaEhRetirada()
    {
        using var motor = new MotorVocal();
        motor.CarregarModelo(Modelo);
        using var banco = Abrir();
        var treino = new Treinamento(motor, banco, Modelo);
        var perfil = banco.CriarPerfil("Ana");
        var item = banco.CriarItem(perfil.Id, TipoDeItem.Silaba, "ba");
        banco.AutorizarAudio(perfil.Id, true);
        treino.Adicionar(item, Som(140));
        var amostra = Assert.Single(banco.Amostras(item.Id));
        Assert.Equal(Som(140), banco.Audio(amostra.Id));

        // Ida e volta por um arquivo exportado, com e sem o áudio.
        var com = banco.Exportar(perfil.Id, "senha comprida", true);
        var sem = banco.Exportar(perfil.Id, "senha comprida", false);
        Assert.True(sem.Length < com.Length);
        var copia = banco.Importar(com, "senha comprida", true);
        Assert.Equal("Ana (2)", copia.Nome);
        var itemCopiado = Assert.Single(banco.Itens(copia.Id));
        Assert.Equal(("ba", 1), (itemCopiado.Texto, itemCopiado.Amostras));
        Assert.Equal(banco.Caracteristicas(perfil.Id)[item.Id], banco.Caracteristicas(copia.Id)[itemCopiado.Id]);
        Assert.True(Assert.Single(banco.Amostras(itemCopiado.Id)).TemAudio);
        var semAudio = banco.Importar(com, "senha comprida", false);
        Assert.False(Assert.Single(banco.Amostras(Assert.Single(banco.Itens(semAudio.Id)).Id)).TemAudio);

        banco.AutorizarAudio(perfil.Id, false);
        Assert.Null(banco.Audio(amostra.Id));
    }

    [Fact]
    public void ArquivoEstranhoOuAlteradoEhRecusadoSemMudarNada()
    {
        using var banco = Abrir();
        var perfil = banco.CriarPerfil("Ana");
        banco.CriarItem(perfil.Id, TipoDeItem.Palavra, "gato");
        var bom = banco.Exportar(perfil.Id, "senha comprida", false);
        Assert.DoesNotContain("gato", Encoding.UTF8.GetString(bom));
        var alterado = (byte[])bom.Clone();
        alterado[^1] ^= 1;
        Assert.Contains("senha", Assert.Throws<ErroDoBancoException>(() => banco.Importar(bom, "outra senha", false)).Message);
        Assert.Throws<ErroDoBancoException>(() => banco.Importar(alterado, "senha comprida", false));
        Assert.Throws<ErroDoBancoException>(() => banco.Importar("qualquer coisa"u8, "senha comprida", false));
        Assert.Throws<ErroDoBancoException>(() => banco.Importar(bom.AsSpan(0, 12), "senha comprida", false));
        Assert.Throws<ErroDoBancoException>(() => banco.Exportar(perfil.Id, "curta", false));
        Assert.Single(banco.Perfis());
    }

    [Fact]
    public void EdicaoExclusaoERepeticao()
    {
        using var banco = Abrir();
        var ana = banco.CriarPerfil("Ana");
        var bia = banco.CriarPerfil("Bia");
        Assert.Throws<ErroDoBancoException>(() => banco.CriarPerfil("ana"));
        Assert.Throws<ErroDoBancoException>(() => banco.RenomearPerfil(bia.Id, "Ana"));
        Assert.Throws<ErroDoBancoException>(() => banco.CriarPerfil("  "));
        banco.RenomearPerfil(bia.Id, "Beatriz");
        var item = banco.CriarItem(ana.Id, TipoDeItem.Palavra, "gato");
        Assert.Throws<ErroDoBancoException>(() => banco.CriarItem(ana.Id, TipoDeItem.Palavra, "gato"));
        Assert.Throws<ErroDoBancoException>(() => banco.CriarItem(ana.Id, TipoDeItem.Palavra, "123"));
        Assert.Throws<ErroDoBancoException>(() => banco.CriarItem(ana.Id, TipoDeItem.Vogal, "xyz"));
        item = banco.EditarItem(item, "pato", "pato, patu");
        Assert.Equal(item, Assert.Single(banco.Itens(ana.Id)));
        banco.ExcluirPerfil(ana.Id);
        Assert.Empty(banco.Itens(ana.Id));
        Assert.Equal("Beatriz", Assert.Single(banco.Perfis()).Nome);
    }

    [Theory]
    [InlineData("computador ")]
    [InlineData("axa")] // o x tem as formas mais compridas
    [InlineData("ás,")]
    [InlineData("rs")]
    public void AMaiorPronunciaAceitaPeloBancoCabeNoMotor(string pedaco)
    {
        using var motor = new MotorVocal();
        motor.CarregarModelo(Modelo);
        using var banco = Abrir();
        var ana = banco.CriarPerfil("Ana");
        string Repetir(int n) => string.Concat(Enumerable.Repeat(pedaco, 300))[..n].Trim(' ', ',');
        Assert.Throws<ErroDoBancoException>(() => banco.CriarItem(ana.Id, TipoDeItem.Palavra, "x", Repetir(230)));
        var item = banco.CriarItem(ana.Id, TipoDeItem.Palavra, "x", Repetir(200));
        motor.CadastrarPalavra(1, item.Pronuncia);
    }

    [Fact]
    public void LetraComAcentoSeparadoEhAMesmaLetra()
    {
        using var banco = Abrir();
        var ana = banco.CriarPerfil("Ana");
        Assert.Equal(MotorVocal.Pronunciar("café"), MotorVocal.Pronunciar("cafe\u0301"));
        banco.CriarItem(ana.Id, TipoDeItem.Palavra, "café");
        Assert.Throws<ErroDoBancoException>(() => banco.CriarItem(ana.Id, TipoDeItem.Palavra, "cafe\u0301"));
    }

    [Fact]
    public void OutraContaNaoAbreEOsDadosNaoFicamLegiveis()
    {
        using (var motor = new MotorVocal())
        using (var banco = Abrir())
        {
            motor.CarregarModelo(Modelo);
            var perfil = banco.CriarPerfil("Ana");
            var item = banco.CriarItem(perfil.Id, TipoDeItem.Palavra, "gato");
            new Treinamento(motor, banco, Modelo).Adicionar(item, Som(140));
            var dados = System.Runtime.InteropServices.MemoryMarshal.AsBytes(
                banco.Caracteristicas(perfil.Id)[item.Id].Single().AsSpan(100, 8)).ToArray();
            using var arquivo = new FileStream(Arquivo, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
            var bytes = new byte[arquivo.Length];
            arquivo.ReadExactly(bytes);
            Assert.Equal(-1, bytes.AsSpan().IndexOf(dados));
        }
        Assert.Contains("outra conta", Assert.Throws<ErroDoBancoException>(() => Abrir(9)).Message);
        File.WriteAllText(Arquivo, "isto não é um banco de dados, é só um texto comprido o bastante");
        Assert.Throws<ErroDoBancoException>(() => Abrir());
    }

    [Fact]
    public void ProtecaoDoWindowsFuncionaOndeExiste()
    {
        if (!OperatingSystem.IsWindows()) return;
        var p = new ProtecaoDoWindows();
        byte[] chave = [1, 2, 3];
        Assert.NotEqual(chave, p.Fechar(chave));
        Assert.Equal(chave, p.Abrir(p.Fechar(chave)));
    }
}
