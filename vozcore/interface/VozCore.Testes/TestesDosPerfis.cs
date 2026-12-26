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
            using var treino = new Treinamento(motor, banco, Modelo);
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
            // Harmônicos não soam como a palavra e podem ficar separados; aqui a pessoa manda usar.
            foreach (var i in new[] { vogal, palavra }) banco.SepararAmostra(i, Assert.Single(banco.Amostras(i.Id)).Id, "");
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
            using var treino = new Treinamento(motor, banco, Modelo);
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
        using var treino = new Treinamento(motor, banco, Modelo);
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
            using var treino = new Treinamento(motor, banco, Modelo);
            treino.Adicionar(item, Som(140));
            var dados = System.Runtime.InteropServices.MemoryMarshal.AsBytes(
                banco.TodasAsAmostras(perfil.Id).Single().Dados.AsSpan(100, 8)).ToArray();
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

    private static Item Guardar(BancoDeVoz banco, Item item, float valor, string motivo = "")
    {
        banco.GuardarAmostra(item, new Avaliacao(0, 0, 500, -30, 20, [.. Enumerable.Repeat(valor, 13 * 50)]), [], motivo);
        return item;
    }

    [Fact]
    public void VersoesGuardamRestauramERespeitamOQueFoiApagado()
    {
        using var banco = Abrir();
        var ana = banco.CriarPerfil("Ana");
        var gato = Guardar(banco, banco.CriarItem(ana.Id, TipoDeItem.Palavra, "gato"), 1);
        var primeira = banco.GuardarVersao(ana.Id, "base", [1, 2, 3])!.Value;
        Assert.Null(banco.GuardarVersao(ana.Id, "base", [1, 2, 3])); // nada mudou
        Guardar(banco, gato, 2);
        Guardar(banco, gato, 3, "Não parece.");
        Assert.NotNull(banco.GuardarVersao(ana.Id, "base", [4, 5, 6]));
        Assert.Equal([true, false], banco.Versoes(ana.Id).Select(v => v.EmUso));

        banco.RestaurarVersao(banco.Versoes(ana.Id)[1], "base");
        Assert.Equal([1f, 2f, 3f], banco.Modelo(ana.Id, "base")!);
        Assert.Equal([true, false, false], banco.Amostras(gato.Id).Select(a => a.EmUso));
        Assert.Equal(["", "Fora da versão restaurada.", "Não parece."], banco.Amostras(gato.Id).Select(a => a.Motivo));
        Assert.Single(banco.Caracteristicas(ana.Id)[gato.Id]);
        Assert.Null(banco.ModeloDaVersao(primeira, "outra base"));

        // Pôr de volta à mão recompõe o conjunto da segunda.
        banco.SepararAmostra(gato, banco.Amostras(gato.Id)[1].Id, "");
        Assert.Equal([true, false], banco.Versoes(ana.Id).Select(v => v.EmUso));

        // Apagada a amostra, o modelo que aprendeu com ela some e a versão não volta vazia.
        banco.ExcluirAmostra(gato, banco.Amostras(gato.Id)[0].Id);
        Assert.Null(banco.ModeloDaVersao(primeira, "base"));
        var vazia = banco.Versoes(ana.Id)[1];
        Assert.Equal((0, 1), (vazia.Amostras.Count, vazia.Excluidas));
        Assert.Throws<ErroDoBancoException>(() => banco.RestaurarVersao(vazia, "base"));
        Assert.Single(banco.Caracteristicas(ana.Id)[gato.Id]);

        for (var i = 0; i < BancoDeVoz.MaximoDeVersoes + 5; i++)
        {
            Guardar(banco, gato, i);
            banco.GuardarVersao(ana.Id, "base", [i]);
        }
        Assert.Equal(BancoDeVoz.MaximoDeVersoes, banco.Versoes(ana.Id).Count);
        banco.ExcluirPerfil(ana.Id);
        Assert.Empty(banco.Versoes(ana.Id));
    }

    [Fact]
    public void AmostraSeparadaNaoMudaOTreinoAtePessoaDecidir()
    {
        using var motor = new MotorVocal();
        motor.CarregarModelo(Modelo);
        using var banco = Abrir();
        using var treino = new Treinamento(motor, banco, Modelo);
        var ana = banco.CriarPerfil("Ana");
        treino.Usar(ana);
        var original = motor.LerAdaptacao();
        // Um tom de meio segundo não é a palavra "computador".
        var item = banco.CriarItem(ana.Id, TipoDeItem.Palavra, "computador");
        Assert.NotEmpty(treino.Adicionar(item, Som(140)).Separada);
        treino.Atualizar(item);
        Assert.Equal(original, motor.LerAdaptacao());
        Assert.Empty(treino.Versoes());
        var amostra = Assert.Single(banco.Amostras(item.Id));
        Assert.False(amostra.EmUso);
        Assert.Contains("computador", amostra.Motivo);
        // Só com a separada, a palavra ainda não foi gravada para as telas, mas excluir avisa que ela existe.
        var guardado = Assert.Single(banco.Itens(ana.Id));
        Assert.Equal((1, 0), (guardado.Amostras, guardado.EmUso));

        treino.Separar(item, amostra.Id, false);
        Assert.Equal(1, Assert.Single(banco.Itens(ana.Id)).EmUso);
        treino.Atualizar(item);
        Assert.NotEqual(original, motor.LerAdaptacao());
        var versao = Assert.Single(treino.Versoes());
        Assert.True(versao.EmUso);
        var comparada = Assert.Single(treino.Comparar(versao));
        Assert.Equal(comparada.Antes, comparada.Depois, 3);
        Assert.InRange(comparada.Depois, 0, 100);
    }

    [Fact]
    public void BancoDaVersaoAnteriorAbreSemPerderNada()
    {
        long perfil;
        using (var banco = Abrir())
        {
            perfil = banco.CriarPerfil("Ana").Id;
            Guardar(banco, banco.CriarItem(perfil, TipoDeItem.Palavra, "gato"), 1);
        }
        Rodar(Arquivo, """
            DROP TRIGGER amostra_apagada; DROP TABLE versao_amostra; DROP TABLE versao;
            ALTER TABLE amostra DROP COLUMN em_uso; ALTER TABLE amostra DROP COLUMN motivo;
            PRAGMA user_version = 1;
            """);
        using var aberto = Abrir();
        var item = Assert.Single(aberto.Itens(perfil));
        Assert.True(Assert.Single(aberto.Amostras(item.Id)).EmUso);
        Assert.Equal(1f, Assert.Single(aberto.Caracteristicas(perfil)[item.Id])[0]);
        Assert.NotNull(aberto.GuardarVersao(perfil, "base", [1]));
    }

    private static void Rodar(string arquivo, string sql)
    {
        using var conexao = new Microsoft.Data.Sqlite.SqliteConnection($"Data Source={arquivo};Pooling=False");
        conexao.Open();
        using var comando = conexao.CreateCommand();
        comando.CommandText = sql;
        comando.ExecuteNonQuery();
    }

    [Fact]
    public void ACopiaSalvaUmBancoDanificadoENaoGuardaOQueFoiApagado()
    {
        var copia = BancoDeVoz.LocalDaCopia(Arquivo);
        using (var banco = Abrir())
        {
            var perfil = banco.CriarPerfil("Ana");
            for (var i = 0; i < 50; i++) Guardar(banco, banco.CriarItem(perfil.Id, TipoDeItem.Palavra, "gato" + new string('o', i)), i);
        }
        Assert.True(File.Exists(copia));
        var bytes = File.ReadAllBytes(Arquivo);
        Array.Fill(bytes, (byte)0xA5, 4096, bytes.Length - 4096); // o disco estragou tudo depois do começo
        File.WriteAllBytes(Arquivo, bytes);
        Assert.True(Assert.Throws<ErroDoBancoException>(() => Abrir()).Danificado);
        Assert.False(Assert.Throws<ErroDoBancoException>(() => { File.WriteAllBytes(Arquivo, File.ReadAllBytes(copia)); Abrir(9); }).Danificado);
        BancoDeVoz.RestaurarCopia(Arquivo);
        using (var banco = Abrir())
        {
            var itens = banco.Itens(Assert.Single(banco.Perfis()).Id);
            Assert.Equal(50, itens.Count);
            banco.ExcluirItem(itens[0]);
            Assert.False(File.Exists(copia));
        }
        Assert.True(File.Exists(copia)); // refeita ao fechar, já sem o item
        File.Copy(copia, Arquivo, true);
        using var final = Abrir();
        Assert.Equal(49, final.Itens(final.Perfis()[0].Id).Count);
    }
}
