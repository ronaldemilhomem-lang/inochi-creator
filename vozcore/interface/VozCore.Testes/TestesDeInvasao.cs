using System.IO.Compression;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using VozCore.Nucleo;
using Xunit;

namespace VozCore.Testes;

/// <summary>Arquivos feitos de má-fé ou estragados: o programa recusa e continua inteiro.</summary>
public sealed class TestesDeInvasao : IDisposable
{
    private const string Senha = "uma senha boa";
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore").FullName;
    private string Arquivo => Path.Combine(_pasta, "perfis.db");
    private BancoDeVoz Abrir() => new(Arquivo, new TestesDosPerfis.ProtecaoDeTeste(7));

    public void Dispose() => Directory.Delete(_pasta, true);

    private static byte[] Fechar(byte[] conteudo)
    {
        using var memoria = new MemoryStream();
        using (var zip = new GZipStream(memoria, CompressionLevel.Fastest)) zip.Write(conteudo);
        return [.. "VZPERF1\n"u8, .. Cifra.FecharComSenha(Senha, memoria.ToArray())];
    }

    private static JsonObject Perfil(JsonArray itens) => new() { ["Nome"] = "Ana", ["Itens"] = itens };
    private static JsonObject Item(string? texto, JsonArray? amostras = null, int tipo = 4, string? som = null) =>
        new() { ["Tipo"] = tipo, ["Texto"] = texto, ["Pronuncia"] = som, ["Amostras"] = amostras ?? [] };
    private static JsonObject Amostra(int bytes = 52 * 20) => new()
    {
        ["Dados"] = Convert.ToBase64String(new byte[bytes]), ["DuracaoMs"] = 300, ["VozDbfs"] = -20, ["AcimaDoRuidoDb"] = 30,
    };

    [Fact]
    public void PerfilDeMaFeNaoEntraNemPelaMetade()
    {
        using var banco = Abrir();
        void Recusar(JsonNode perfil)
        {
            Assert.Throws<ErroDoBancoException>(() => banco.Importar(Fechar(Encoding.UTF8.GetBytes(perfil.ToJsonString())), Senha, false));
            Assert.Empty(banco.Perfis());
        }
        Recusar(new JsonArray());
        Recusar(new JsonObject());
        Recusar(Perfil([Item("casa"), Item(null)]));
        Recusar(Perfil([Item("casa"), Item("casa")]));
        Recusar(Perfil([Item("casa"), Item("ca\u0000sa")]));
        Recusar(Perfil([Item("casa"), Item("ca\u202Esa")])); // muda a direção do texto na tela
        Recusar(Perfil([Item("casa", null, 9)]));
        Recusar(Perfil([Item("casa", null, 4, new string('a', 100_000))]));
        Recusar(Perfil([Item("casa", [Amostra(53)])]));
        Recusar(Perfil([Item("casa", [Amostra(52 * 100_000)])]));
        Recusar(Perfil([.. Enumerable.Range(0, BancoDeVoz.MaximoDeItens + 1).Select(i => Item(EmLetras(i)))]));
        Recusar(Perfil([Item("casa", [.. Enumerable.Range(0, BancoDeVoz.MaximoDeAmostras + 1).Select(_ => Amostra())])]));
        // 300 MB que cabem em poucos KB.
        Assert.Throws<ErroDoBancoException>(() => banco.Importar(Fechar(new byte[300 << 20]), Senha, false));
        Assert.Throws<ErroDoBancoException>(() => banco.Importar(Fechar(Encoding.UTF8.GetBytes(new string('[', 100_000))), Senha, false));
        Assert.NotNull(banco.Importar(Fechar(Encoding.UTF8.GetBytes(Perfil([Item("casa", [Amostra()])]).ToJsonString())), Senha, false));
    }

    private static string EmLetras(int n) => string.Concat(n.ToString().Select(c => "abdefghijk"[c - '0'])) + "a";

    [Fact]
    public void PerfilSorteadoSoDaErroConhecido()
    {
        using var banco = Abrir();
        var bom = Encoding.UTF8.GetBytes(Perfil([Item("casa", [Amostra(104)]), Item("a", null, 1), Item("você", null, 4, "você, ocê")]).ToJsonString());
        var sorte = new Random(1);
        var entraram = 0;
        for (var r = 0; r < 60; r++) // cada senha custa 600 mil contas de propósito
        {
            try
            {
                banco.Importar(Fechar(Estragar(bom, sorte)), Senha, r % 2 == 0);
                entraram++;
            }
            catch (ErroDoBancoException)
            {
            }
            Assert.Equal(entraram, banco.Perfis().Count);
        }
    }

    [Fact]
    public void ConfiguracaoEstragadaSempreAbre()
    {
        var arquivo = Path.Combine(_pasta, "configuracao.json");
        File.WriteAllText(arquivo, """{"Obs":{"FonteDeTexto":null,"ModeloDeTexto":null,"Acoes":[null,{"Item":1,"Tipo":0,"Cena":null,"Fonte":null,"Palavra":null},{"Item":1,"Tipo":77}]},"Microfone":""}""");
        var lida = Configuracao.Ler(arquivo);
        Assert.Equal(("", ""), (lida.Obs.FonteDeTexto, lida.Obs.ModeloDeTexto));
        var acao = Assert.Single(lida.Obs.Acoes);
        Assert.Equal(("", "", ""), (acao.Cena, acao.Fonte, acao.Palavra));
        new Configuracao { Microfone = "x", Obs = new() { Acoes = [new(1, TipoDeAcao.TrocarCena, "Cena")], SenhaFechada = [1, 2] } }.Guardar(arquivo);
        var bom = File.ReadAllBytes(arquivo);
        var sorte = new Random(1);
        for (var r = 0; r < 5000; r++)
        {
            File.WriteAllBytes(arquivo, Estragar(bom, sorte));
            var c = Configuracao.Ler(arquivo);
            Assert.InRange(c.SensibilidadeDb, -20, 40);
            Assert.InRange(c.ConfiancaDasPalavras, 0, 1);
            Assert.InRange(c.Obs.Porta, 1, 65535);
            Assert.True(c.Obs.FonteDeTexto is not null && c.Obs.ModeloDeTexto is not null && c.Obs.Acoes.All(a => a.Cena is not null && a.Fonte is not null && a.Palavra is not null));
        }
    }

    [Fact]
    public void ApagarOPerfilApagaTambemOArquivoDanificadoGuardado()
    {
        using (var banco = Abrir()) banco.CriarPerfil("Ana");
        BancoDeVoz.RestaurarCopia(Arquivo);
        Assert.Single(Directory.GetFiles(_pasta, "perfis.danificado-*.db"));
        using var volta = Abrir();
        volta.ExcluirPerfil(Assert.Single(volta.Perfis()).Id);
        Assert.Equal([Arquivo], Directory.GetFiles(_pasta).Where(a => new FileInfo(a).Length > 0));
    }

    [Fact]
    public void ONucleoSoSabeFalarComEsteComputador()
    {
        // O que não está aqui não tem como ser chamado. O WebSocket só recebe a porta, nunca o endereço.
        var rede = typeof(BancoDeVoz).Assembly.GetReferencedAssemblies().Select(a => a.Name!)
            .Where(n => n.StartsWith("System.Net", StringComparison.Ordinal)).Order();
        Assert.Equal(["System.Net.Primitives", "System.Net.WebSockets", "System.Net.WebSockets.Client"], rede);
    }

    /// <summary>Troca, tira ou repete alguns pedaços.</summary>
    private static byte[] Estragar(byte[] bom, Random sorte)
    {
        var b = bom.ToList();
        string[] pedacos = ["null", "-1", "1e999", "\"\"", "{}", "[]", ",", "\"", "99999999999999999999", "\\u0000", "true"];
        for (var n = sorte.Next(1, 5); n > 0; n--)
        {
            var onde = sorte.Next(b.Count);
            switch (sorte.Next(4))
            {
                case 0: b[onde] = (byte)sorte.Next(256); break;
                case 1: b.RemoveRange(onde, Math.Min(sorte.Next(1, 12), b.Count - onde)); break;
                case 2: b.InsertRange(onde, Encoding.UTF8.GetBytes(pedacos[sorte.Next(pedacos.Length)])); break;
                default:
                    // Troca um valor inteiro, para o arquivo continuar sendo JSON.
                    var inicio = b.IndexOf((byte)':', onde) + 1;
                    var fim = inicio == 0 ? -1 : b.IndexOf((byte)',', inicio);
                    if (fim < 0) break;
                    b.RemoveRange(inicio, fim - inicio);
                    b.InsertRange(inicio, Encoding.UTF8.GetBytes(pedacos[sorte.Next(pedacos.Length)]));
                    break;
            }
            if (b.Count == 0) b.Add(0);
        }
        return [.. b];
    }
}
