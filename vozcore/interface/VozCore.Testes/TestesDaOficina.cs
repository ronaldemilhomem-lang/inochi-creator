using System.Runtime.InteropServices;
using VozCore.Nucleo;
using VozCore.PngTube;
using Xunit;

namespace VozCore.Testes;

/// <summary>O editor por baixo das telas: desfazer, salvar sozinho e levar ao desenho.</summary>
public sealed class TestesDaOficina : IDisposable
{
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore-oficina-").FullName;

    public void Dispose() => Directory.Delete(_pasta, true);

    private Oficina Nova(OpcoesDoPersonagem? opcoes = null) => new(Path.Combine(_pasta, "personagens"), opcoes ?? new() { UsarPlaca = false, NoObs = false });

    private Personagem ComImagem(Oficina o, uint cor = 0xFFFF0000)
    {
        var arquivo = Path.Combine(_pasta, $"{cor:X8}.png");
        File.WriteAllBytes(arquivo, TestesDosPersonagens.Png(64, 64, cor));
        var p = Personagem.Novo("Teste") with { Largura = 64, Altura = 64 };
        var imagem = o.Estante.Importar(p.Id, [arquivo]).Novas[0];
        var a = new Animacao { Id = Personagem.NovoId(), Nome = "Parada", Imagens = [imagem.Id] };
        return p with { Imagens = [imagem], Animacoes = [a], Camadas = [p.Camadas[0] with { Silencio = a.Id, Movimentos = [] }] };
    }

    private static async Task Esperar(Func<bool> certo, string oque)
    {
        for (var i = 0; i < 500; i++)
        {
            if (certo()) return;
            await Task.Delay(10);
        }
        Assert.Fail($"Esperei 5 s: {oque}");
    }

    [Fact]
    public void OsModelosDeMovimentoValemParaTodosOsPersonagens()
    {
        using (var o = Nova())
        {
            o.Modelos.Guardar(" Susto ", [new() { Gesto = Gesto.Tremor }, new() { Gesto = Gesto.Salto, Amplitude = 12 }]);
            o.Modelos.Guardar("susto", [new() { Gesto = Gesto.Salto, Amplitude = 40 }]);
            o.Modelos.Guardar("Calmo", [new() { Gesto = Gesto.Respiracao }]);
            o.Modelos.Guardar("", [new()]);
            o.Modelos.Guardar("Nada", []);
        }
        using (var o = Nova())
        {
            Assert.Equal(["susto", "Calmo"], o.Modelos.Lista.Select(m => m.Nome));
            Assert.Equal(40, Assert.Single(o.Modelos.Lista[0].Movimentos).Amplitude);
            o.Modelos.Excluir("Calmo");
            Assert.Empty(o.Estante.Listar());
        }
        var arquivo = Path.Combine(_pasta, "personagens", "movimentos.json");
        foreach (var ruim in new[] { "", "{", "null", "[null]", """[{"nome":null}]""", """[{"nome":"x","movimentos":[null]}]""", """[{"nome":"x","movimentos":[{"gesto":999,"periodoMs":-1}]}]""" })
        {
            File.WriteAllText(arquivo, ruim);
            Assert.All(new ModelosDeMovimento(arquivo).Lista, m => Assert.All(m.Movimentos, x => Assert.True(x.PeriodoMs >= 30)));
        }
    }

    [Fact]
    public void OsComandosProntosFuncionamEmQualquerPersonagem()
    {
        using var o = Nova();
        var p = ComImagem(o);
        p = p with { Camadas = [p.Camadas[0] with { Piscada = p.Animacoes[0].Id }] };
        var pronto = ComandosProntos.Acrescentar(p);
        Assert.Equal((5, 5), (pronto.Comandos.Length, pronto.Expressoes.Length));
        Assert.Same(pronto, ComandosProntos.Acrescentar(pronto)); // de novo, não repete
        var corrigido = pronto.Corrigido();
        Assert.All(corrigido.Expressoes, e => Assert.NotEmpty(e.Movimentos));
        Assert.Equal(p.Animacoes[0].Id, Assert.Single(corrigido.Expressoes.Single(e => e.Nome == "Dormindo").Trocas).Silencio);
        using var m = new ModuloVisual(0);
        m.Carregar(corrigido, o.Estante.PastaDasImagens(p.Id));
        foreach (var c in corrigido.Comandos)
        {
            m.Publicar(new Leitura([], [], [(new PalavraOuvida(1, 0, 400, 0.9f, null), new Item(1, 1, TipoDeItem.Palavra, c.Palavras[0], "", 0))]));
            m.Avancar(10);
            Assert.Equal(c.Expressoes[0], m.Desenho().Expressao);
            m.Cancelar();
            m.Avancar(10);
        }
    }

    [Fact]
    public void DesfazerERefazerVoltamCadaMudanca()
    {
        using var o = Nova();
        var avisos = 0;
        o.Criar(Personagem.Novo("A"));
        o.Mudou += () => avisos++;
        o.Mudar(p => p with { Nome = "B" });
        o.Mudar(p => p with { Nome = "C" });
        o.Mudar(p => p); // não mudou nada, então não conta
        o.Desfazer();
        Assert.Equal("B", o.Atual!.Nome);
        o.Desfazer();
        Assert.Equal(("A", false, true), (o.Atual!.Nome, o.PodeDesfazer, o.PodeRefazer));
        o.Desfazer();
        o.Refazer();
        Assert.Equal("B", o.Atual!.Nome);
        o.Mudar(p => p with { Nome = "D" });
        Assert.False(o.PodeRefazer);
        o.Desfazer();
        Assert.Equal("B", o.Atual!.Nome);
        Assert.Equal(7, avisos);
    }

    [Fact]
    public void ArrastarUmControleEDesfeitoDeUmaVez()
    {
        using var o = Nova();
        o.Criar(Personagem.Novo("A"));
        for (var i = 1; i <= 50; i++) o.Mudar(p => p with { Largura = 1000 + i }, "Largura");
        for (var i = 1; i <= 50; i++) o.Mudar(p => p with { Altura = 1000 + i }, "Altura");
        o.Desfazer();
        Assert.Equal((1050, 1080), (o.Atual!.Largura, o.Atual.Altura));
        o.Desfazer();
        Assert.Equal((1080, false), (o.Atual!.Largura, o.PodeDesfazer));
    }

    [Fact]
    public async Task SalvaSozinhoEAbreIgualDaProximaVez()
    {
        string id;
        using (var o = Nova())
        {
            o.Criar(ComImagem(o));
            id = o.Atual!.Id;
            o.Mudar(p => p with { Nome = "Salvo sozinho" });
            Assert.True(o.Salvando);
            await Esperar(() => !o.Salvando, "o salvamento sozinho");
            Assert.Equal("Salvo sozinho", o.Estante.Abrir(id, out _).Nome);
            o.Mudar(p => p with { Nome = "Salvo ao fechar" });
        }
        using var outra = Nova(new() { UsarPlaca = false, NoObs = false, Id = id });
        Assert.Equal("Salvo ao fechar", outra.Atual!.Nome);
        Assert.Null(outra.Aviso);
        await outra.Carregado;
        Assert.Equal(1, outra.Carga!.Usadas);
        outra.Fechar();
        Assert.Null(outra.Atual);
    }

    [Fact]
    public void UmDiscoSemEspacoAvisaENaoPerdeAMudanca()
    {
        using var o = Nova();
        o.Criar(Personagem.Novo("A"));
        var pasta = Path.Combine(o.Estante.Pasta, o.Atual!.Id);
        // Um arquivo no lugar da pasta falha igual em qualquer sistema e com qualquer permissão.
        Directory.Move(pasta, pasta + "-fora");
        File.WriteAllText(pasta, "");
        o.Mudar(p => p with { Nome = "B" });
        o.SalvarJa();
        Assert.NotNull(o.Aviso);
        Assert.True(o.Salvando);
        File.Delete(pasta);
        Directory.Move(pasta + "-fora", pasta);
        o.SalvarJa();
        Assert.Null(o.Aviso);
        Assert.Equal("B", o.Estante.Abrir(o.Atual.Id, out _).Nome);
    }

    [Fact]
    public async Task AUltimaMudancaEAQueApareceNoDesenho()
    {
        using var o = Nova();
        o.Criar(ComImagem(o));
        for (var i = 0; i < 200; i++) o.Mudar(p => p with { Camadas = [p.Camadas[0] with { Opacidade = i / 200f }] });
        o.Mudar(p => p with { Camadas = [p.Camadas[0] with { Opacidade = 1 }] });
        await o.Carregado;
        o.Modulo.PedirPrevia(64, 64);
        var memoria = Marshal.AllocHGlobal(64 * 64 * 4);
        try
        {
            ulong numero = 0;
            uint Ponto()
            {
                o.Modulo.LerPrevia(memoria, 64 * 64 * 4, out _, out _, ref numero);
                return (uint)Marshal.ReadInt32(memoria, (32 * 64 + 32) * 4);
            }
            await Esperar(() => Ponto() == 0xFFFF0000, "o vermelho inteiro na prévia");
        }
        finally
        {
            Marshal.FreeHGlobal(memoria);
        }
    }

    [Fact]
    public async Task AFalaSimuladaParaQuandoChegaVozDeVerdade()
    {
        using var o = Nova();
        o.Criar(ComImagem(o));
        o.Simular(true);
        await Esperar(() => o.Modulo.Voz().Quadros > 20, "a fala simulada");
        var silencio = new Quadro(0, -80, -74, Saturacao.Nenhuma, 0, false, false, null,
            new Analise(0, 0, 0, 0, 0, [], [], 0, 0, 0, 0, Entonacao.Indefinida, Som.Silencio, 0, true, 0, []), null);
        o.Publicar(new Leitura([silencio], [], []));
        Assert.True(o.Simulando);
        var voz = silencio with { Voz = true };
        o.Publicar(new Leitura([voz], [], [])); // um estalo não é voz
        o.Publicar(new Leitura([silencio, .. Enumerable.Repeat(voz, 14)], [], []));
        Assert.True(o.Simulando);
        o.Publicar(new Leitura([voz], [], []));
        Assert.False(o.Simulando);
    }

    [Fact]
    public async Task ORostoEmTesteFicaDuranteAFalaEAsMudancas()
    {
        using var o = Nova();
        var p = ComImagem(o);
        var triste = new Expressao { Id = Personagem.NovoId(), Nome = "Tristeza", DuracaoMs = 100, Trocas = [new(p.Camadas[0].Id, p.Animacoes[0].Id)] };
        o.Criar(p with { Expressoes = [triste] });
        await o.Carregado;
        o.Testar(triste.Id);
        await Esperar(() => o.Modulo.Desenho().Expressao == triste.Id, "a expressão em teste");
        o.Simular(true);
        await Task.Delay(500); // bem mais que a duração dela
        Assert.Equal(triste.Id, o.Modulo.Desenho().Expressao);
        o.Mudar(q => q with { Nome = "Outro nome", Expressoes = [new Expressao { Id = Personagem.NovoId(), Nome = "Nova" }, .. q.Expressoes] });
        await o.Carregado;
        await Task.Delay(300);
        Assert.Equal(triste.Id, o.Modulo.Desenho().Expressao);
        o.Testar(null);
        await Esperar(() => o.Modulo.Desenho().Expressao is null, "o rosto normal");
    }

    [Fact]
    public async Task TrocarDePersonagemMantemATelaDoObs()
    {
        using var o = Nova();
        var a = ComImagem(o) with { Nome = "A" };
        var b = ComImagem(o, 0xFF00FF00) with { Nome = "B", Largura = 128, Altura = 256 };
        var c = Personagem.Novo("C");
        foreach (var p in new[] { a, b, c }) o.Estante.Salvar(p);
        File.WriteAllText(Path.Combine(_pasta, "personagens", c.Id, "personagem.json"), "{");
        o.Abrir(a.Id);
        Assert.Equal((64, 64), o.Tela);
        Assert.False(o.TrocarPara(a.Id)); // já é ele
        Assert.True(o.TrocarPara(b.Id));
        Assert.Equal(((64, 64), (64, 64)), (o.Tela, o.TamanhoDaSaida));
        await o.Carregado;
        Assert.Null(o.Aviso);

        // Um personagem danificado não tira o que está na tela, e o próximo pula por cima dele.
        Assert.False(o.TrocarPara(c.Id));
        Assert.Equal(b.Id, o.Atual!.Id);
        Assert.Contains("danificado", o.Aviso);
        Assert.True(o.TrocarParaOProximo());
        Assert.Equal(a.Id, o.Atual!.Id);
        Assert.True(o.TrocarParaOProximo());
        Assert.Equal(b.Id, o.Atual!.Id);

        // O que foi lembrado vale na próxima vez, e desligar volta ao tamanho de cada um.
        var lembrado = o.Lembrar(new() { UsarPlaca = false, NoObs = false });
        Assert.Equal((b.Id, 64, 64), (lembrado.Id, lembrado.TelaLargura, lembrado.TelaAltura));
        using (var outra = Nova(lembrado)) Assert.Equal((64, 64), outra.Tela);
        o.Aplicar(lembrado with { MesmaTela = false });
        Assert.Equal((128, 256), o.Tela);
        Assert.True(o.TrocarPara(a.Id));
        Assert.Equal((64, 64), o.Tela);
        await o.Carregado;
    }

    [Fact]
    public void UmaTeclaEDeUmPersonagemSo()
    {
        var o = new OpcoesDoPersonagem().ComTecla("a", 0x76).ComTecla("b", 0x77).ComTecla(null, 0x78);
        Assert.Equal([0x76, 0x77, 0x78], o.TeclasDeTroca.Order());
        o = o.ComTecla("b", 0x76);
        Assert.Equal((false, 0x76), (o.Teclas.ContainsKey("a"), o.Teclas["b"]));
        o = o.ComTecla("a", 0x78);
        Assert.Equal((0x78, 0), (o.Teclas["a"], o.TeclaDoProximo));
        Assert.Empty(o.ComTecla("a", 0).ComTecla("b", 0).ComTecla(null, 0).TeclasDeTroca);

        // Volta igual do arquivo, e um arquivo estragado não derruba.
        var arquivo = Path.Combine(_pasta, "configuracao.json");
        new Configuracao { Personagem = o }.Guardar(arquivo);
        Assert.Equal([0x76, 0x78], Configuracao.Ler(arquivo).Personagem.TeclasDeTroca.Order());
        File.WriteAllText(arquivo, """{"Personagem":{"Teclas":null,"TeclaDoProximo":-5,"TelaLargura":99999,"TelaAltura":0}}""");
        Assert.Equal((0, 0), (Configuracao.Ler(arquivo).Personagem.TeclasDeTroca.Count(), Configuracao.Ler(arquivo).Personagem.TelaLargura));
        File.WriteAllText(arquivo, """{"Personagem":{"Teclas":{"a":99999,"b":118}}}""");
        Assert.Equal([118], Configuracao.Ler(arquivo).Personagem.TeclasDeTroca);
    }

    [Fact]
    public void ATeclaDeUmaReacaoEAchadaEmQualquerPersonagem()
    {
        using var o = Nova();
        var a = Personagem.Novo("A");
        a = Oficina.ComTecla(a with { Expressoes = [new Expressao { Id = "e1", Nome = "Feliz" }] }, "e1", 0x71);
        o.Estante.Salvar(a);
        o.Criar(Personagem.Novo("B"));
        Assert.Equal(("A", "Feliz"), o.Estante.QuemUsa(0x71, o.Atual));
        Assert.Null(o.Estante.QuemUsa(0x72, o.Atual));
        // Vale o que está aberto, mesmo antes de ir para o disco.
        Assert.Null(o.Estante.QuemUsa(0x71, a with { Expressoes = [] }));
    }

    [Theory]
    [InlineData(1080, 1920, 720, 404, 720)]
    [InlineData(500, 300, 720, 500, 300)]
    [InlineData(4096, 64, 480, 480, 16)]
    [InlineData(1081, 1081, 0, 1080, 1080)]
    public void OTamanhoDaSaidaCabeEEPar(int largura, int altura, int lado, int l, int a) =>
        Assert.Equal((l, a), Oficina.Tamanho(Personagem.Novo("A") with { Largura = largura, Altura = altura }, lado));
}
