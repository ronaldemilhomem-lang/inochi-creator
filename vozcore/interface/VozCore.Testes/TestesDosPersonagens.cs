using System.Buffers.Binary;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Text;
using VozCore.Nucleo;
using VozCore.PngTube;
using Xunit;

namespace VozCore.Testes;

/// <summary>Importar, guardar, trocar e levar personagens, com arquivos de verdade e o módulo em C++.</summary>
public sealed class TestesDosPersonagens : IDisposable
{
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore ção ").FullName;
    private readonly Estante _estante;

    public TestesDosPersonagens() => _estante = new(Path.Combine(_pasta, "personagens"));

    public void Dispose() => Directory.Delete(_pasta, true);

    /// <summary>Um PNG de uma cor só, com uma borda transparente.</summary>
    internal static byte[] Png(int largura, int altura, uint argb, int borda = 0) =>
        PngDeProva.Criar(largura, altura, (x, y) => x >= borda && y >= borda && x < largura - borda && y < altura - borda ? argb : 0);

    private string Arquivo(string nome, byte[] dados)
    {
        var caminho = Path.Combine(_pasta, nome);
        Directory.CreateDirectory(Path.GetDirectoryName(caminho)!);
        File.WriteAllBytes(caminho, dados);
        return caminho;
    }

    /// <summary>Um personagem com quantas imagens forem pedidas, uma cor para cada.</summary>
    private Personagem Simples(int imagens, int largura = 64, int altura = 64)
    {
        var p = Personagem.Novo("Teste") with { Largura = 64, Altura = 64 };
        var arquivos = Enumerable.Range(0, imagens).Select(i => Arquivo($"entrada{imagens}/{i:000}.png", Png(largura, altura, 0xFF000000 | (uint)(i * 40 + 10)))).ToList();
        var (novas, recusadas) = _estante.Importar(p.Id, arquivos);
        Assert.Empty(recusadas);
        var animacoes = novas.Select(i => new Animacao { Id = "a" + i.Id, Nome = i.Nome, Imagens = [i.Id] }).ToArray();
        return p with
        {
            Imagens = novas, Animacoes = [.. animacoes],
            Camadas = [p.Camadas[0] with { Silencio = animacoes[0].Id, Fala = animacoes.ElementAtOrDefault(1)?.Id, Piscada = animacoes.ElementAtOrDefault(2)?.Id, Movimentos = [] }],
        };
    }

    private static (int Largura, int Altura, uint[] Pontos) Ver(ModuloVisual m, int lado = 64)
    {
        var pontos = new uint[lado * lado];
        ulong numero = 0;
        var preso = GCHandle.Alloc(pontos, GCHandleType.Pinned);
        try
        {
            Assert.True(m.LerPrevia(preso.AddrOfPinnedObject(), pontos.Length * 4, out var l, out var a, ref numero));
            return (l, a, pontos);
        }
        finally
        {
            preso.Free();
        }
    }

    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(5)]
    [InlineData(40)]
    public void UmPersonagemTemQuantasImagensQuiser(int quantas)
    {
        var p = Simples(quantas);
        _estante.Salvar(p);
        var lido = _estante.Abrir(p.Id, out var recuperado);
        Assert.False(recuperado);
        Assert.Equal(p.Imagens.Select(i => i.Nome), lido.Imagens.Select(i => i.Nome));
        Assert.Equal((p.Nome, quantas), (lido.Nome, lido.Imagens.Length));
        Assert.Equal(System.Text.Json.JsonSerializer.Serialize(p, Estante.Opcoes), System.Text.Json.JsonSerializer.Serialize(lido, Estante.Opcoes));
        using var m = new ModuloVisual(0);
        var carga = m.Carregar(lido, _estante.PastaDasImagens(p.Id));
        Assert.True(carga is { Falhas: 0, Problema: "" } && carga.Usadas == Math.Min(3, quantas));
        Assert.Equal((p.Id, "Teste", quantas), (_estante.Listar().Single().Id, _estante.Listar()[0].Nome, _estante.Listar()[0].Imagens));
    }

    [Theory]
    [InlineData(1, 1)]
    [InlineData(3, 700)]
    [InlineData(1920, 1080)]
    [InlineData(4096, 4096)]
    public void QualquerTamanhoDentroDoLimiteEntra(int largura, int altura)
    {
        var (novas, recusadas) = _estante.Importar("tamanhos", [Arquivo("x.png", Png(largura, altura, 0xFF3366CC))]);
        Assert.Empty(recusadas);
        Assert.Equal((largura, altura, false), (novas[0].Largura, novas[0].Altura, novas[0].Transparente));
    }

    [Fact]
    public void OArquivoRuimEExplicadoENaoImpedeOsOutros()
    {
        var bom = Png(30, 30, 0xFF112233);
        var (novas, recusadas) = _estante.Importar("mistura",
        [
            Arquivo("a.png", bom), Arquivo("cortado.png", bom[..^20]), Arquivo("texto.png", "oi"u8.ToArray()), Arquivo("vazio.png", Png(8, 8, 0)),
            Path.Combine(_pasta, "sumiu.png"), Arquivo("enorme.png", Png(9000, 2, 0xFFFFFFFF)), Arquivo("b.png", Png(30, 30, 0x80112233)),
        ]);
        Assert.Equal(["a", "b"], novas.Select(i => i.Nome));
        Assert.Equal((false, true), (novas[0].Transparente, novas[1].Transparente));
        Assert.Equal(["cortado.png", "texto.png", "vazio.png", "sumiu.png", "enorme.png"], recusadas.Select(r => r.Arquivo));
        Assert.Equal(5, recusadas.Select(r => r.Motivo).Distinct().Count());
        // O que foi recusado não fica na pasta.
        Assert.Equal(2, Directory.GetFiles(_estante.PastaDasImagens("mistura")).Length);
        // Uma pasta entra com o que há nela, em ordem.
        Arquivo("pasta/2.png", bom);
        Arquivo("pasta/1.png", bom);
        Arquivo("pasta/leia.txt", bom);
        Assert.Equal(["1", "2"], _estante.Importar("pasta", [Path.Combine(_pasta, "pasta")]).Novas.Select(i => i.Nome));
    }

    [Fact]
    public void TrocarUmaImagemNaoPerdeAsConfiguracoes()
    {
        var p = Simples(2);
        p = p with { Imagens = [p.Imagens[0] with { X = 7, Escala = 0.5f, Rotacao = 10 }, p.Imagens[1]] };
        var nova = _estante.Importar(p.Id, [Arquivo("nova.png", Png(100, 50, 0xFF00FF00))]).Novas[0];
        var depois = p.TrocarImagem(p.Imagens[0].Id, nova);
        Assert.Equal((p.Imagens[0].Id, 7f, 0.5f, 10f, nova.Arquivo, 100, 50), (depois.Imagens[0].Id, depois.Imagens[0].X, depois.Imagens[0].Escala, depois.Imagens[0].Rotacao, depois.Imagens[0].Arquivo, depois.Imagens[0].Largura, depois.Imagens[0].Altura));
        Assert.Equal(p.Camadas[0].Silencio, depois.Camadas[0].Silencio);
        Assert.Equal(p.Animacoes, depois.Animacoes);
    }

    [Fact]
    public void AVozTrocaAImagemQueAparece()
    {
        var p = Simples(2);
        using var m = new ModuloVisual(0);
        m.DefinirDesenho(new(64, 64, 30, ModoDeDesenho.Processador));
        m.Carregar(p, _estante.PastaDasImagens(p.Id));
        m.PedirPrevia(64, 64);
        m.Avancar(10);
        Assert.Equal(0xFF00000Au, Ver(m).Pontos[32 * 64 + 32]);
        for (var i = 0; i < 10; i++)
        {
            m.Publicar(new Leitura([new Quadro(0, -20, -10, Saturacao.Nenhuma, 0, true, false, null, new Analise(0, 0, 150, 0, 0, [], [], 0, 0, 0, 0, Entonacao.Indefinida, Som.Vozeado, 0, false, 0, []), null)], [], []));
            m.Avancar(10);
        }
        Assert.Equal(0xFF000032u, Ver(m).Pontos[32 * 64 + 32]);
        Assert.True(m.Desenho() is { UsaPlaca: false, Placa: "Processador", Desenhados: 2, Expressao: null });
    }

    [Fact]
    public void UmaPalavraDoPerfilLigaAExpressao()
    {
        var p = Simples(3);
        var medo = new Expressao { Id = "medo", Nome = "Pânico", DuracaoMs = 500, SaidaMs = 0, Trocas = [new(p.Camadas[0].Id, p.Animacoes[2].Id)] };
        p = p with
        {
            Camadas = [p.Camadas[0] with { Piscada = null }], Expressoes = [medo],
            Comandos =
            [
                new Comando { Id = "vazio", Nome = "Ainda sem palavra" },
                new Comando { Id = "socorro", Nome = "Socorro", Palavras = ["SOCORRO "], Expressoes = ["medo"] },
            ],
        };
        using var m = new ModuloVisual(0);
        m.Carregar(p, _estante.PastaDasImagens(p.Id));
        m.Publicar(new Leitura([], [], [(new PalavraOuvida(9, 0, 400, 0.95f, null), new Item(9, 1, TipoDeItem.Palavra, "socorro", "socorro", 0))]));
        m.Avancar(10);
        Assert.True(m.Desenho() is { Expressao: "medo", UltimoComando: "socorro", Comandos: 1 });
        m.Avancar(250);
        m.Avancar(250);
        Assert.Null(m.Desenho().Expressao);
        // Só sozinha: no meio da conversa não vale.
        m.Carregar(p with { Comandos = [p.Comandos[1] with { SoSozinha = true, IntervaloMs = 0 }] }, _estante.PastaDasImagens(p.Id));
        foreach (var isolada in new[] { false, true })
        {
            m.Publicar(new Leitura([], [], [(new PalavraOuvida(9, 0, 400, 0.95f, null, isolada), new Item(9, 1, TipoDeItem.Palavra, "socorro", "socorro", 0))]));
            m.Avancar(10);
            Assert.True(m.Desenho() is { NoMeio: 1 } d && d.Expressao == (isolada ? "medo" : null));
        }
        // Com a certeza em 10%, até um palpite fraco serve; com 50%, não.
        foreach (var (pedida, mostra) in new[] { (0.5f, false), (0.1f, true) })
        {
            m.Carregar(p with { Comandos = [p.Comandos[1] with { Confianca = pedida, IntervaloMs = 0 }] }, _estante.PastaDasImagens(p.Id));
            m.Cancelar("medo");
            m.Avancar(10);
            m.Publicar(new Leitura([], [], []) { Quase = [(new PalavraOuvida(9, 0, 400, 0.15f, null), new Item(9, 1, TipoDeItem.Palavra, "socorro", "socorro", 0))] });
            m.Avancar(10);
            Assert.Equal(mostra ? "medo" : null, m.Desenho().Expressao);
        }
        m.Carregar(p, _estante.PastaDasImagens(p.Id));
        m.Executar("socorro");
        m.Avancar(10);
        Assert.Equal("medo", m.Desenho().Expressao);
        m.Cancelar("medo");
        m.Avancar(10);
        Assert.Null(m.Desenho().Expressao);
        m.Executar("vazio"); // incompleto: não faz nada
        m.Ativar("não existe");
        m.Avancar(10);
        Assert.Equal(4, m.Desenho().Comandos);
    }

    [Fact]
    public void OPersonagemSobreviveAoArquivoEstragado()
    {
        var p = Simples(2);
        _estante.Salvar(p);
        _estante.Salvar(p with { Nome = "Mais novo" });
        var arquivo = Path.Combine(_estante.Pasta, p.Id, "personagem.json");
        foreach (var ruim in new[] { "", "{", "null", "[]", """{"camadas":{"x":1}}""", """{"largura":"grande"}""" })
        {
            File.WriteAllText(arquivo, ruim);
            Assert.Equal("Teste", _estante.Abrir(p.Id, out var recuperado).Nome);
            Assert.True(recuperado);
        }
        File.WriteAllText(arquivo, """{"formato":99,"nome":"Futuro"}""");
        Assert.Contains("versão mais nova", Assert.Throws<ErroDoPngTubeException>(() => _estante.Abrir(p.Id, out _)).Message);
        Assert.Throws<ErroDoPngTubeException>(() => _estante.Abrir("../../etc", out _));
        Assert.Throws<ErroDoPngTubeException>(() => _estante.Excluir(".."));
    }

    [Fact]
    public void LigacoesQuebradasEValoresAbsurdosSaoCorrigidos()
    {
        var texto = """
            {"id":"x","nome":null,"largura":-5,"altura":999999,"imagens":[null,{"id":"i","arquivo":"../../../segredo.png","largura":9,"altura":9},{"id":"../x","arquivo":"a"}],
             "animacoes":[{"id":"a","imagens":["i","nada"],"porSegundo":1e30},{"id":"a"}],
             "camadas":[{"id":"1","pai":"2","silencio":"nada","opacidade":-4,"boca":{"a":"nada","e":"a"}},{"id":"2","pai":"3"},{"id":"3","pai":"1","mascara":"3"}],
             "expressoes":[{"id":"e","trocas":[{"camada":"9","silencio":"a"},{"camada":"1","silencio":"a"}],"movimentos":[{"camada":"1"}],"cor":"vermelho"}],
             "comandos":[{"id":"c","palavras":["  ",null,"oi"],"expressoes":["e","z"]}],"boca":null}
            """;
        var p = System.Text.Json.JsonSerializer.Deserialize<Personagem>(texto, Estante.Opcoes)!.Corrigido();
        Assert.Equal(("Personagem", 64, 4096), (p.Nome, p.Largura, p.Altura));
        Assert.Empty(p.Imagens);
        Assert.Equal(60, p.Animacoes.Single().PorSegundo);
        Assert.Equal((null, 0f), (p.Camadas[0].Silencio, p.Camadas[0].Opacidade));
        Assert.Equal([Visema.E], p.Camadas[0].Boca.Keys);
        Assert.Contains(p.Camadas, c => c.Pai is null);
        Assert.Null(p.Camadas[2].Mascara);
        Assert.Equal(["1"], p.Expressoes[0].Trocas.Select(t => t.Camada));
        Assert.Equal(("", 1), (p.Expressoes[0].Cor, p.Expressoes[0].Movimentos.Length));
        Assert.Equal("oi", p.Comandos[0].Palavras.Single());
        Assert.Equal("e", p.Comandos[0].Expressoes.Single());
        using var m = new ModuloVisual(0);
        m.Carregar(p, _pasta); // o módulo aceita tudo o que o corretor deixa passar
        m.Avancar(10);
    }

    /// <summary>O que a 0.10.0 gravou continua valendo, e o que é novo começa no padrão.</summary>
    [Fact]
    public void OsDadosDa0_10_0ContinuamValendo()
    {
        var arquivo = Path.Combine(_pasta, "configuracao.json");
        File.WriteAllText(arquivo, """{"Microfone":"m","ConfiancaDasPalavras":0.7,"Perfil":4,"PngTube":true,"Personagem":{"Id":"abc","Qualidade":2,"Lado":720,"PorSegundo":30,"UsarPlaca":false,"NoObs":true}}""");
        var c = Nucleo.Configuracao.Ler(arquivo);
        Assert.Equal((4L, true, "abc", Nucleo.Qualidade.Maxima, false), (c.Perfil!.Value, c.PngTube, c.Personagem.Id, c.Personagem.Qualidade, c.Personagem.UsarPlaca));
        Assert.True(c.Personagem.LigarMicrofone);
        Assert.False(c.Personagem.Avancado);
        var p = System.Text.Json.JsonSerializer.Deserialize<Personagem>("""
            {"formato":1,"id":"abc","nome":"Meu","camadas":[{"id":"c"}],"expressoes":[{"id":"e","nome":"Tristeza","cor":"#3060FF"}],
             "comandos":[{"id":"k","nome":"Triste","palavras":["triste"],"confianca":0.7,"expressoes":["e"]}]}
            """, Estante.Opcoes)!.Corrigido();
        Assert.Equal((0.7f, "triste", "e"), (p.Comandos[0].Confianca, p.Comandos[0].Palavras[0], p.Comandos[0].Expressoes[0]));
    }

    [Fact]
    public void ExportarETrazerDevolvemOMesmoPersonagem()
    {
        var p = Simples(3);
        _estante.Salvar(p);
        var arquivo = Path.Combine(_pasta, "meu" + Estante.Extensao);
        _estante.Exportar(p, arquivo);
        _estante.Exportar(p, arquivo); // por cima
        var outra = new Estante(Path.Combine(_pasta, "outro computador"));
        var q = outra.Trazer(arquivo);
        Assert.NotEqual(p.Id, q.Id);
        Assert.Equal(System.Text.Json.JsonSerializer.Serialize(p, Estante.Opcoes), System.Text.Json.JsonSerializer.Serialize(q with { Id = p.Id }, Estante.Opcoes));
        using var m = new ModuloVisual(0);
        Assert.Equal(0, m.Carregar(q, outra.PastaDasImagens(q.Id)).Falhas);
    }

    [Fact]
    public void UmArquivoMaliciosoNaoEntraNemDeixaRestos()
    {
        var p = Simples(1);
        var bom = Path.Combine(_pasta, "bom.vozpng");
        _estante.Exportar(p, bom);
        var antes = Directory.GetDirectories(_estante.Pasta).Length;
        void Recusa(string nome, Action<ZipArchive> mexer)
        {
            var c = Path.Combine(_pasta, nome);
            File.Copy(bom, c, true);
            using (var z = ZipFile.Open(c, ZipArchiveMode.Update)) mexer(z);
            Assert.Throws<ErroDoPngTubeException>(() => _estante.Trazer(c));
            Assert.Equal(antes, Directory.GetDirectories(_estante.Pasta).Length);
        }
        static void Por(ZipArchive z, string nome, byte[] dados)
        {
            z.GetEntry(nome)?.Delete();
            using var s = z.CreateEntry(nome).Open();
            s.Write(dados);
        }
        var imagem = "imagens/" + p.Imagens[0].Arquivo;
        Recusa("sem-imagem.zip", z => z.GetEntry(imagem)!.Delete());
        Recusa("trocada.zip", z => Por(z, imagem, Png(9, 9, 0xFFFFFFFF)));       // o resumo não bate
        Recusa("bomba.zip", z => Por(z, imagem, new byte[70 << 20]));            // zeros: pequena fechada, enorme aberta
        Recusa("sem-projeto.zip", z => z.GetEntry("personagem.json")!.Delete());
        Recusa("json.zip", z => Por(z, "personagem.json", "{{{"u8.ToArray()));
        var falso = Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData("nada"u8)) + ".png";
        Recusa("nao-png.zip", z =>
        {
            Por(z, "imagens/" + falso, "nada"u8.ToArray());
            Por(z, "personagem.json", System.Text.Json.JsonSerializer.SerializeToUtf8Bytes(p with { Imagens = [p.Imagens[0] with { Arquivo = falso }] }, Estante.Opcoes));
        });
        File.WriteAllText(Path.Combine(_pasta, "texto.vozpng"), "não sou um zip");
        Assert.Throws<ErroDoPngTubeException>(() => _estante.Trazer(Path.Combine(_pasta, "texto.vozpng")));
        // Um caminho que tenta sair da pasta é descartado, e nada é gravado fora.
        var fuga = Path.Combine(_pasta, "fuga.zip");
        File.Copy(bom, fuga);
        using (var z = ZipFile.Open(fuga, ZipArchiveMode.Update))
        {
            Por(z, "../fora.png", Png(4, 4, 0xFFFFFFFF));
            Por(z, "personagem.json", System.Text.Json.JsonSerializer.SerializeToUtf8Bytes(p with { Imagens = [p.Imagens[0] with { Arquivo = "../fora.png" }] }, Estante.Opcoes));
        }
        Assert.Empty(_estante.Trazer(fuga).Imagens);
        Assert.Empty(Directory.GetFiles(_pasta, "fora.png", SearchOption.AllDirectories));
    }

    [Fact]
    public void LimparTiraSoOQueNinguemUsa()
    {
        var p = Simples(3);
        _estante.Salvar(p);
        var menos = p with { Imagens = [p.Imagens[0]] };
        _estante.Salvar(menos);
        _estante.Limpar(menos); // a cópia anterior ainda usa as três
        Assert.Equal(3, Directory.GetFiles(_estante.PastaDasImagens(p.Id)).Length);
        _estante.Salvar(menos);
        _estante.Limpar(menos);
        Assert.Single(Directory.GetFiles(_estante.PastaDasImagens(p.Id)));
        var copia = _estante.Duplicar(menos, "Cópia");
        _estante.Excluir(p.Id);
        Assert.Equal("Cópia", _estante.Listar().Single().Nome);
        Assert.Single(Directory.GetFiles(_estante.PastaDasImagens(copia.Id)));
    }

    [Fact]
    public void CadaSomUsaAMelhorBocaQueExiste()
    {
        var o = new OpcoesDaBoca();
        var completa = Enum.GetValues<Visema>().ToHashSet();
        Assert.Equal(Fonema.Todos.Skip(1).Select(f => f.Simbolo).Order(StringComparer.Ordinal), Sons.Preferidos.Keys.Order(StringComparer.Ordinal));
        Assert.DoesNotContain(Sons.Preferidos.Keys, s => Sons.Para(s, o, completa) == Visema.Desconhecido);
        Assert.Equal(Visema.A, Sons.Para("ɐ̃", o, new HashSet<Visema> { Visema.A }));
        Assert.Equal(Visema.Fechada, Sons.Para("m", o, new HashSet<Visema> { Visema.A }));
        Assert.Equal(Visema.Desconhecido, Sons.Para("s", o, new HashSet<Visema> { Visema.A }));
        Assert.Equal(Visema.U, Sons.Para("s", o with { Trocas = o.Trocas.Add("s", Visema.U) }, new HashSet<Visema>()));
    }
}
