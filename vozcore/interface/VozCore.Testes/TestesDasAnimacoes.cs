using System.Collections.Immutable;
using System.Text.Json;
using VozCore.PngTube;
using Xunit;
using Palco = VozCore.Testes.TestesDaLila.Palco;

namespace VozCore.Testes;

/// <summary>Quadros com tempo próprio, olhos, condições, comandos com várias animações e o que não chegou a ser salvo.</summary>
public sealed class TestesDasAnimacoes : IDisposable
{
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore-r4-").FullName;
    private readonly Oficina _oficina;

    public TestesDasAnimacoes() => _oficina = new(Path.Combine(_pasta, "personagens"), new() { UsarPlaca = false, NoObs = false });
    private Estante Estante => _oficina.Estante;

    public void Dispose()
    {
        _oficina.Dispose();
        Directory.Delete(_pasta, true);
    }

    private const uint Calado = 0xFF101010, Falando = 0xFF20FF20;
    private static uint Cor(int i) => 0xFF000000 | (uint)(0x40 + i * 0x18) << 16 | 0x55;

    /// <summary>Uma imagem para o silêncio, uma para a fala e mais algumas soltas, cada uma de uma cor.</summary>
    private Personagem Base(int soltas, Func<int, int, bool>? onde = null)
    {
        var p = Personagem.Novo("Teste") with { Largura = 64, Altura = 64, Boca = new() { TransicaoMs = 0 } };
        string Arquivo(string nome, uint cor, Func<int, int, bool>? parte)
        {
            var caminho = Path.Combine(_pasta, nome);
            File.WriteAllBytes(caminho, PngDeProva.Criar(64, 64, (x, y) => parte is null || parte(x, y) ? cor : 0));
            return caminho;
        }
        var (novas, ruins) = Estante.Importar(p.Id, [Arquivo("calado.png", Calado, null), Arquivo("falando.png", Falando, null), .. Enumerable.Range(0, soltas).Select(i => Arquivo($"q{i:00}.png", Cor(i), onde))]);
        Assert.Empty(ruins);
        return p with
        {
            Imagens = novas,
            Animacoes = [new() { Id = "calado", Nome = "Calado", Imagens = [novas[0].Id] }, new() { Id = "falando", Nome = "Falando", Imagens = [novas[1].Id] }],
            Camadas = [p.Camadas[0] with { Id = "corpo", Silencio = "calado", Fala = "falando", Movimentos = [] }],
        };
    }
    private static string Solta(Personagem p, int i) => p.Imagens[2 + i].Id;
    private static Troca NoCorpo(string animacao) => new("corpo", animacao, animacao);

    // --- Quadros ---

    [Fact]
    public void CadaQuadroFicaOProprioTempoEASaidaTocaAntesDaProxima()
    {
        var p = Base(5);
        var a = new Animacao { Id = "gesto", Nome = "Gesto", Imagens = [.. Enumerable.Range(0, 4).Select(i => Solta(p, i))], Duracoes = [50, 200, 0, 100], PorSegundo = 10, Suavizacao = Suavizacao.Quadros, QuadrosDeEntrada = 1, QuadrosDeSaida = 1 };
        p = (p with { Animacoes = p.Animacoes.Add(a), Expressoes = [new() { Id = "e", Nome = "Gesto", DuracaoPelaAnimacao = true, EntradaMs = 0, SaidaMs = 0, Trocas = [NoCorpo("gesto")] }] }).Corrigido();
        // Entrada de 50, e o meio com 200 e 100: a saída vem depois.
        Assert.Equal(350, Tocada.TempoDe(p, p.Expressoes[0]));
        using var palco = new Palco(Estante, p);
        palco.Modulo.Ativar("e");
        Assert.Equal([(Cor(0), 50), (Cor(1), 200), (Cor(2), 100), (Cor(3), 100)], Filmar(palco, 600).Where(x => x.Cor != Calado));
    }

    [Fact]
    public void UmaAnimacaoPropriaEntraEOutraSai()
    {
        var p = Base(4);
        Animacao Uma(string id, params int[] quais) => new() { Id = id, Nome = id, Imagens = [.. quais.Select(i => Solta(p, i))], PorSegundo = 20 };
        p = (p with
        {
            Animacoes = p.Animacoes.AddRange(Uma("entra", 0), Uma("meio", 1, 2) with { Suavizacao = Suavizacao.Propria, EntradaId = "entra", SaidaId = "sai" }, Uma("sai", 3)),
            Expressoes = [new() { Id = "e", Nome = "E", DuracaoMs = 250, EntradaMs = 0, SaidaMs = 0, Trocas = [NoCorpo("meio")] }],
        }).Corrigido();
        using var palco = new Palco(Estante, p);
        palco.Modulo.Ativar("e");
        Assert.Equal([Cor(0), Cor(1), Cor(2), Cor(1), Cor(2), Cor(3)], Filmar(palco, 500).Select(x => x.Cor).Where(c => c != Calado));
        // Quem aponta para si mesma ou para uma que sumiu volta ao comum.
        var torta = (p with { Animacoes = p.Animacoes.Trocar("meio", a => a with { EntradaId = "meio", SaidaId = "nada" }) }).Corrigido();
        Assert.Equal((null, null), (torta.Animacoes.Achar("meio")!.EntradaId, torta.Animacoes.Achar("meio")!.SaidaId));
    }

    private static List<(uint Cor, int Ms)> Filmar(Palco palco, int ms, bool falando = false)
    {
        var v = new List<(uint Cor, int Ms)>();
        for (var t = 0; t < ms; t += 10)
        {
            if (falando) palco.Falar("a", 10);
            else palco.Calar(10);
            var cor = palco.Ver().Canto;
            if (v.Count == 0 || v[^1].Cor != cor) v.Add((cor, 0));
            v[^1] = (cor, v[^1].Ms + 10);
        }
        return v;
    }

    [Fact]
    public void OTempoAcompanhaAImagemQuandoAListaMuda()
    {
        var p = Base(4);
        var a = new Animacao { Id = "x", Nome = "x", Imagens = [.. Enumerable.Range(0, 4).Select(i => Solta(p, i))], Duracoes = [0, 20, 30] };
        var virada = a.ComQuadros(q => q.Reverse());
        Assert.Equal([0f, 30, 20, 0], virada.Duracoes.AsEnumerable());
        Assert.Equal([30f, 20, 0], virada.ComQuadros(q => q.RemoveAt(0)).Duracoes.AsEnumerable());
        // Excluir uma imagem do personagem tira o tempo dela, e só ele.
        var sem = (p with { Animacoes = p.Animacoes.Add(a) }).Sem(Solta(p, 1));
        Assert.Equal((3, 30f), (sem.Animacoes.Achar("x")!.Imagens.Length, sem.Animacoes.Achar("x")!.Duracoes[1]));
        Assert.Empty(a.ComQuadros(q => { for (var i = 0; i < q.Count; i++) q[i] = q[i] with { Ms = 0 }; }).Duracoes);
    }

    // --- Olhos ---

    [Fact]
    public void OsOlhosPiscamEnquantoABocaFala()
    {
        static bool Meio(int x, int y) => x is > 20 and < 44 && y is > 20 and < 44;
        var p = Base(4, Meio);
        p = Olhos.Por(p, PosicaoDosOlhos.Abertos, Solta(p, 0));
        p = Olhos.Por(p, PosicaoDosOlhos.Fechados, Solta(p, 2));
        var c = Olhos.CamadaDe(p)!;
        Assert.Equal((TipoDeCamada.Olhos, "corpo", 2), (c.Tipo, c.Pai, p.Camadas.Length));
        Assert.Equal([Solta(p, 2)], p.Animacoes.Achar(c.Piscada)!.Imagens.AsEnumerable());
        p = Olhos.Por(p, PosicaoDosOlhos.Semi, Solta(p, 1));
        c = Olhos.CamadaDe(p)!;
        Assert.True(Olhos.Montada(p, c));
        Assert.Equal([Solta(p, 1), Solta(p, 2), Solta(p, 1)], p.Animacoes.Achar(c.Piscada)!.Imagens.AsEnumerable());

        p = p with { Camadas = p.Camadas.Trocar(c.Id, x => x with { PiscadaDeMs = 1000, PiscadaAteMs = 1000, PiscadaEFala = PiscadaEFala.Juntas }) };
        using (var palco = new Palco(Estante, p))
        {
            palco.Falar("a", 300);
            List<uint> olhos = [];
            for (var t = 0; t < 3000; t += 10)
            {
                palco.Falar("a", 10);
                var (canto, meio) = palco.Ver();
                Assert.Equal(Falando, canto); // a boca não para
                if (olhos.Count == 0 || olhos[^1] != meio) olhos.Add(meio);
            }
            Assert.Equal([Cor(0), Cor(1), Cor(2), Cor(1), Cor(0)], olhos.Take(5));
            Assert.InRange(olhos.Count(o => o == Cor(2)), 2, 3);
        }

        // A piscada que a pessoa encheu de imagens não volta à montada.
        var minha = p with { Animacoes = p.Animacoes.Trocar(c.Piscada!, a => a.ComQuadros(q => q.Insert(1, new(Solta(p, 3), 30)))) };
        Assert.False(Olhos.Montada(minha, c));
        Assert.Equal(4, Olhos.Por(minha, PosicaoDosOlhos.Fechados, Solta(p, 3)).Animacoes.Achar(c.Piscada)!.Imagens.Length);
        // Desligada, só pisca quando pedem.
        using (var palco = new Palco(Estante, p with { Camadas = p.Camadas.Trocar(c.Id, x => x with { PiscadaLigada = false }) }))
        {
            palco.Calar(5000);
            Assert.Equal(Cor(0), palco.Ver().Meio);
            palco.Modulo.Piscar();
            palco.Calar(90);
            Assert.Equal(Cor(2), palco.Ver().Meio);
        }
        // Sem as duas, a piscada some.
        p = Olhos.Por(Olhos.Por(p, PosicaoDosOlhos.Semi, null), PosicaoDosOlhos.Fechados, null);
        Assert.Null(Olhos.CamadaDe(p)!.Piscada);
    }

    // --- Condições e comandos ---

    private Personagem ComExpressoes(params Func<Expressao, Expressao>[] mudar)
    {
        var p = Base(mudar.Length);
        return (p with
        {
            Animacoes = p.Animacoes.AddRange(mudar.Select((_, i) => new Animacao { Id = $"a{i}", Nome = $"a{i}", Imagens = [Solta(p, i)] })),
            Expressoes = [.. mudar.Select((m, i) => m(new Expressao { Id = $"e{i}", Nome = $"Animação {i}", DuracaoMs = 300, EntradaMs = 0, SaidaMs = 0, Trocas = [NoCorpo($"a{i}")] }))],
        }).Corrigido();
    }

    [Fact]
    public void OBotaoTrocaAExpressaoEDeNovoVoltaAoNormal()
    {
        var p = ComExpressoes(e => e, e => e);
        using var palco = new Palco(Estante, p);
        AndamentoDaExpressao A(string id) => palco.Modulo.Andamentos()[id];
        palco.Modulo.Trocar("e0");
        palco.Calar(3000); // passa da duração dela
        Assert.True(A("e0") is { Valendo: true, DoBotao: true });
        Assert.Equal(Cor(0), palco.Ver().Canto);
        palco.Modulo.Trocar("e1");
        palco.Calar(20);
        Assert.True(!A("e0").Valendo && A("e1").DoBotao);
        Assert.Equal(Cor(1), palco.Ver().Canto);
        palco.Modulo.Ativar("e0"); // como a voz faria
        palco.Calar(20);
        Assert.Equal(Cor(0), palco.Ver().Canto);
        palco.Calar(1000);
        Assert.Equal(Cor(1), palco.Ver().Canto);
        palco.Modulo.Trocar("e1");
        palco.Calar(20);
        Assert.False(A("e1").Valendo);
        palco.Modulo.Trocar("e0");
        palco.Modulo.Trocar(null);
        palco.Calar(20);
        Assert.False(A("e0").Valendo);
    }

    [Fact]
    public async Task OBotaoSempreConsegueTirarOQueNaoSomeSozinho()
    {
        async Task<bool> Fica(Oficina o, string id, bool esperado)
        {
            for (var i = 0; i < 100 && (o.Modulo.Andamentos().TryGetValue(id, out var a) && a.Valendo) != esperado; i++) await Task.Delay(20);
            return o.Modulo.Andamentos()[id].Valendo;
        }
        using var oficina = new Oficina(_pasta, new() { NoObs = false, UsarPlaca = false, ReacaoFica = false });
        oficina.Criar(ComExpressoes(e => e with { DuracaoMs = 0 }, e => e with { DuracaoMs = 60000 }));
        await oficina.Carregado;
        oficina.Acionar("e0");
        Assert.True(await Fica(oficina, "e0", true));
        oficina.Acionar("e0");
        Assert.False(await Fica(oficina, "e0", false));
        oficina.Acionar("e1"); // esta some sozinha: apertar de novo só recomeça
        Assert.True(await Fica(oficina, "e1", true));
        // Um teste esquecido não cobre a reação do botão.
        oficina.Testar("e1");
        oficina.Acionar("e0");
        Assert.Null(oficina.Testando);
        Assert.True(await Fica(oficina, "e0", true));
        // O ensaio do editor segue a mesma preferência.
        using var rascunho = oficina.Rascunho(oficina.Atual!);
        await rascunho.Carregado;
        rascunho.Acionar("e1");
        Assert.True(await Fica(rascunho, "e1", true));
        Assert.False(rascunho.Modulo.Andamentos()["e1"].DoBotao);
    }

    [Fact]
    public void UmaExpressaoSemImagemPodeReceberUma()
    {
        var p = ComExpressoes(e => e with { Trocas = [], Cor = "#FF0000" });
        Assert.True(Aparicoes.Onde(p, p.Expressoes[0]).Camada is null);
        var com = Aparicoes.ComImagem(p, "e0", [p.Imagens[0].Id]).Corrigido();
        var e = com.Expressoes[0];
        var troca = Assert.Single(e.Trocas);
        Assert.Equal([p.Imagens[0].Id], com.Animacoes.Achar(troca.Silencio)!.Imagens.AsEnumerable());
        Assert.Equal((LugarDaReacao.Inteiro, Aparicoes.Extra(com, e)!.Id), Aparicoes.Onde(com, e));
        Assert.Equal("#FF0000", e.Cor);
        Assert.Same(p, Aparicoes.ComImagem(p, "nenhuma", [p.Imagens[0].Id]));
    }

    [Fact]
    public void UmaTeclaEDeUmBotaoSo()
    {
        var p = ComExpressoes(e => e with { Tecla = 0x71 }, e => e with { Comecar = new() { Tipo = TipoDeCondicao.Tecla, Tecla = 0x72 } });
        Assert.Equal([0x72, 0x71], Oficina.Teclas(p).AsEnumerable());
        p = Oficina.ComTecla(p, "e1", 0x71);
        Assert.Equal([0, 0x71], p.Expressoes.Select(e => e.Tecla));
        Assert.Equal([0, 0], Oficina.ComTecla(p, "e1", 0).Expressoes.Select(e => e.Tecla));
        // A cópia começa sem tecla, e um número impossível em um arquivo não conta.
        Assert.Equal(0, Aparicoes.Duplicar(p, "e1", "Cópia", out var copia).Expressoes.Achar(copia)!.Tecla);
        Assert.Equal([0, 0], (p with { Expressoes = [p.Expressoes[0] with { Tecla = -5 }, p.Expressoes[1] with { Tecla = 9999 }] }).Corrigido().Expressoes.Select(e => e.Tecla));
    }

    [Fact]
    public void UmaAnimacaoComecaPelaPalavraETerminaPelaTecla()
    {
        var p = ComExpressoes(e => e with
        {
            DuracaoMs = 0, Comecar = new() { Tipo = TipoDeCondicao.Todas, Filhas = [new() { Tipo = TipoDeCondicao.Palavra, Palavra = "Dança" }, new() { Tipo = TipoDeCondicao.Fala, Negar = true }] },
            Terminar = new() { Tipo = TipoDeCondicao.Tecla, Tecla = 256 + 0x70 },
        });
        Assert.Equal([256 + 0x70], Oficina.Teclas(p).AsEnumerable());
        using var palco = new Palco(Estante, p);
        palco.Modulo.Dizer("dança");
        palco.Calar(20);
        Assert.True(palco.Modulo.Andamentos()["e0"].Valendo);
        palco.Calar(3000);
        Assert.Equal(Cor(0), palco.Ver().Canto);
        palco.Modulo.Apertar(0x70);
        palco.Calar(20);
        Assert.True(palco.Modulo.Andamentos()["e0"].Valendo);
        palco.Modulo.Apertar(256 + 0x70);
        palco.Calar(20);
        Assert.False(palco.Modulo.Andamentos()["e0"].Valendo);
        // Falando, a palavra não basta.
        palco.Falar("a", 1500);
        palco.Modulo.Dizer("dança");
        palco.Falar("a", 20);
        Assert.False(palco.Modulo.Andamentos()["e0"].Valendo);
    }

    [Fact]
    public void UmaCondicaoPelaMetadeNuncaVale()
    {
        foreach (var negar in new[] { false, true })
        {
            var p = ComExpressoes(e => e with { Comecar = new() { Tipo = TipoDeCondicao.Qualquer, Filhas = [new() { Tipo = TipoDeCondicao.Palavra, Negar = negar }, new() { Tipo = TipoDeCondicao.Terminou, Negar = negar, Expressao = "sumiu" }] } });
            using var palco = new Palco(Estante, p);
            palco.Calar(1000);
            Assert.False(palco.Modulo.Andamentos()["e0"].Valendo);
            Assert.Contains(Avisos.De(p, p.Expressoes[0]), a => a.Impede && a.Texto.Contains("pela metade"));
        }
        // "Nenhuma destas", sem nada escolhido, não é o mesmo que sempre.
        var q = ComExpressoes(e => e with { DuracaoMs = 0, Comecar = new() { Tipo = TipoDeCondicao.Qualquer, Negar = true, Filhas = [new() { Tipo = TipoDeCondicao.Palavra }] } });
        using var outro = new Palco(Estante, q);
        outro.Calar(1000);
        Assert.False(outro.Modulo.Andamentos()["e0"].Valendo);
    }

    [Fact]
    public void ExcluirUmaExpressaoNaoFazOComandoQueAEncerravaEncerrarTodas()
    {
        var p = ComExpressoes(e => e with { DuracaoMs = 0 }, e => e) with
        {
            Comandos = [new() { Id = "um", Nome = "Parar", Palavras = ["chega"], Acao = AcaoDoComando.Cancelar, Expressoes = ["e1"], IntervaloMs = 0 }, new() { Id = "todas", Nome = "Tudo", Palavras = ["fim"], Acao = AcaoDoComando.Cancelar, IntervaloMs = 0 }],
        };
        p = Aparicoes.Excluir(p.Corrigido(), "e1").Corrigido();
        Assert.Equal([false, true], p.Comandos.Select(c => c.Ligado));
        using var palco = new Palco(Estante, p);
        palco.Modulo.Ativar("e0");
        palco.Modulo.Dizer("chega");
        palco.Calar(20);
        Assert.True(palco.Modulo.Andamentos()["e0"].Valendo);
        palco.Modulo.Dizer("fim");
        palco.Calar(20);
        Assert.False(palco.Modulo.Andamentos()["e0"].Valendo);
    }

    [Fact]
    public void MudarAOrdemOuOPersonagemNaoLigaOutraExpressao()
    {
        var p = ComExpressoes(e => e with { DuracaoMs = 0 }, e => e with { DuracaoMs = 0 });
        using var palco = new Palco(Estante, p);
        palco.Modulo.Ativar("e0");
        palco.Calar(20);
        void Trocar(Personagem q)
        {
            palco.Modulo.Carregar(q, Estante.PastaDasImagens(p.Id));
            palco.Calar(20);
        }
        Trocar(p with { Expressoes = p.Expressoes.Mover("e0", 1) });
        Assert.Equal((true, false), (palco.Modulo.Andamentos()["e0"].Valendo, palco.Modulo.Andamentos()["e1"].Valendo));
        // Criar outra expressão também não apaga a que estava na tela.
        Trocar(p with { Expressoes = p.Expressoes.Insert(0, new() { Id = "nova", Nome = "Nova" }) });
        Assert.Equal(["e0"], palco.Modulo.Andamentos().Where(a => a.Value.Valendo).Select(a => a.Key));
        Trocar(p with { Id = Personagem.NovoId() });
        Assert.DoesNotContain(palco.Modulo.Andamentos().Values, a => a.Valendo);
    }

    [Fact]
    public void TirarImagensDaEntradaEDaSaidaNaoQuebraOTempo()
    {
        var p = ComExpressoes(e => e with { DuracaoPelaAnimacao = true });
        var id = p.Expressoes[0].Trocas[0].Silencio!;
        p = p with { Animacoes = p.Animacoes.Trocar(id, a => a with { Suavizacao = Suavizacao.Quadros, QuadrosDeEntrada = 3, QuadrosDeSaida = 3 }) };
        var a = p.Animacoes.Achar(id)!;
        Assert.True(Tocada.De(p, a) is var t && t.Entrada + t.Saida <= t.Quadros.Length);
        Assert.True(Tocada.TempoDe(p, p.Expressoes[0]) >= 50);
        using var palco = new Palco(Estante, p);
        palco.Modulo.Ativar("e0");
        palco.Calar(200);
    }

    [Fact]
    public async Task PararDeVerAntesDeAsImagensChegaremNaoDeixaAAnimacaoPresa()
    {
        var p = ComExpressoes(e => e);
        _oficina.Criar(p);
        using var edicao = new EdicaoDoPersonagem(_oficina, _oficina.Atual);
        var o = edicao.Oficina;
        for (var i = 0; i < 20; i++)
        {
            o.Experimentar("a0", "corpo");
            if (i % 2 == 1) await Task.Yield();
            o.PararExperiencia();
            await o.Carregado;
            await Task.Delay(80);
            Assert.DoesNotContain(o.Modulo.Andamentos().Values, a => a.Valendo);
        }
    }

    [Theory]
    [InlineData("2,5", 2.5)]
    [InlineData("2.5", 2.5)]
    [InlineData(" -0.25 ", -0.25)]
    [InlineData("0.125", 0.125)]
    [InlineData("1.500", 1500)]
    [InlineData("1.500,5", 1500.5)]
    public void ONumeroDigitadoAceitaPontoEVirgula(string texto, double esperado)
    {
        Assert.True(Edicao.LerNumero(texto, System.Globalization.CultureInfo.GetCultureInfo("pt-BR"), out var v));
        Assert.Equal(esperado, v, 6);
        Assert.False(Edicao.LerNumero("a", System.Globalization.CultureInfo.GetCultureInfo("pt-BR"), out _));
    }

    [Fact]
    public void UmComandoMostraVariasAnimacoesETemDuracaoPropria()
    {
        var p = ComExpressoes(e => e, e => e);
        p = p with
        {
            Camadas = p.Camadas.Add(new() { Id = "extra", Nome = "Chapéu" }),
            Expressoes = p.Expressoes.Trocar("e1", e => e with { Trocas = [new("extra", "a1", "a1")] }),
            Comandos = [new() { Id = "c", Nome = "Festa", Palavras = ["festa"], IntervaloMs = 0, Expressoes = ["e0", "e1"], DuracaoMs = 0, Encerrar = "chega" }],
        };
        p = p.Corrigido();
        using var palco = new Palco(Estante, p);
        void Andar(string palavra)
        {
            palco.Modulo.Dizer(palavra);
            palco.Calar(20);
        }
        Andar("festa");
        palco.Calar(5000); // sem duração, fica até encerrar
        Assert.All(palco.Modulo.Andamentos().Values, a => Assert.True(a.Valendo));
        Andar("Chega");
        Assert.All(palco.Modulo.Andamentos().Values, a => Assert.False(a.Valendo));
        // Executar à mão usa a posição do comando, e não a da palavra de encerrar.
        palco.Modulo.Executar("c");
        palco.Calar(20);
        Assert.All(palco.Modulo.Andamentos().Values, a => Assert.True(a.Valendo));
    }

    [Fact]
    public void UmComandoSoValeComOPerfilDeVozDele()
    {
        var p = ComExpressoes(e => e) with { Comandos = [new() { Id = "c", Nome = "Oi", Palavras = ["oi"], IntervaloMs = 0, Expressoes = ["e0"], Perfil = "Ruty" }] };
        foreach (var (perfil, vale) in new[] { ("Outra pessoa", false), ("ruty", true) })
        {
            using var m = new ModuloVisual(0) { Perfil = perfil };
            m.Carregar(p, Estante.PastaDasImagens(p.Id));
            m.Dizer("oi");
            m.Avancar(20);
            Assert.Equal(vale, m.Andamentos()["e0"].Valendo);
            Assert.Equal(!vale, Avisos.De(p, p.Comandos[0], _ => 5, perfil).Any(a => a.Impede));
        }
    }

    [Fact]
    public void OsAvisosDizemOQueFaltaEOQueBriga()
    {
        var p = ComExpressoes(e => e, e => e with { Trocas = [] });
        Comando C(string id, params string[] palavras) => new() { Id = id, Nome = id, Palavras = [.. palavras], Expressoes = ["e0"], DuracaoMs = 1000 };
        string[] De(Comando c, Personagem? q = null, int? gravacoes = 5) => [.. Avisos.De((q ?? p) with { Comandos = (q ?? p).Comandos.Sem(c.Id).Add(c) }, c, _ => gravacoes, "Minha voz").Select(a => a.Texto)];
        Assert.Empty(De(C("um", "dançar")));
        Assert.Contains(De(C("um")), t => t.Contains("palavra-chave"));
        Assert.Contains(De(C("um", "dançar") with { Expressoes = [] }), t => t.Contains("Escolha a animação"));
        Assert.Contains(De(C("um", "dançar") with { Expressoes = ["e1"] }), t => t.Contains("não tem imagem"));
        Assert.Contains(De(C("um", "dançar"), null, null), t => t.Contains("não está no seu perfil"));
        Assert.Contains(De(C("um", "dançar"), null, 0), t => t.Contains("não tem gravação"));
        Assert.Contains(De(C("um", "dançar"), null, 2), t => t.Contains("2 de 5"));
        Assert.Contains(De(C("um", "dançar") with { Encerrar = "Dançar" }), t => t.Contains("outra palavra para encerrar"));
        Assert.Contains(De(C("um", "dançar") with { DuracaoMs = 0 }), t => t.Contains("fica até você cancelar"));
        var com = p with { Comandos = [C("Baile", "dançar")] };
        Assert.Contains(De(C("um", " DANÇAR "), com), t => t.Contains("já chama Baile"));
        Assert.Contains(De(C("um", "dançou"), com), t => t.Contains("soa parecido"));
        Assert.Contains(De(C("um", "parar") with { Encerrar = "dançar" }, com), t => t.Contains("também chama Baile"));
        // Em perfis diferentes, a mesma palavra não briga.
        Assert.DoesNotContain(De(C("um", "dançar") with { Perfil = "Minha voz" }, p with { Comandos = [C("Baile", "dançar") with { Perfil = "Outra" }] }), t => t.Contains("já chama"));
        var disputa = p with { Expressoes = p.Expressoes.Trocar("e1", e => e with { Trocas = [NoCorpo("a1")] }) };
        Assert.Contains(De(C("um", "dançar") with { Expressoes = ["e0", "e1"] }, disputa), t => t.Contains("usam a mesma parte"));

        var circulo = ComExpressoes(e => e with { Comecar = new() { Tipo = TipoDeCondicao.Terminou, Expressao = "e1" } }, e => e with { Comecar = new() { Tipo = TipoDeCondicao.Terminou, Expressao = "e0" } });
        Assert.Contains(Avisos.De(circulo, circulo.Expressoes[0]), a => a.Texto.Contains("uma à outra"));
    }

    // --- Formato antigo e recuperação ---

    [Fact]
    public void UmPersonagemAntigoAbreIgualEOOriginalFicaGuardado()
    {
        var p = ComExpressoes(e => e with { DuracaoMs = 700 }) with { Comandos = [new() { Id = "c", Nome = "Oi", Palavras = ["oi"], Expressoes = ["e0"] }] };
        var pasta = Path.GetDirectoryName(Estante.PastaDasImagens(p.Id))!;
        var arquivo = Path.Combine(pasta, "personagem.json");
        // Como a 0.11 gravava: sem nenhum dos campos novos.
        var antigo = $$"""
            { "formato": 1, "id": "{{p.Id}}", "nome": "Lila", "largura": 64, "altura": 64,
              "imagens": {{JsonSerializer.Serialize(p.Imagens, Estante.Opcoes)}},
              "animacoes": [ { "id": "calado", "nome": "Calado", "imagens": ["{{p.Imagens[0].Id}}"], "porSegundo": 8, "repeticao": "continua" },
                             { "id": "falando", "nome": "Falando", "imagens": ["{{p.Imagens[1].Id}}"], "porSegundo": 8, "repeticao": "continua", "transicaoMs": 120 },
                             { "id": "a0", "nome": "a0", "imagens": ["{{p.Imagens[2].Id}}"], "porSegundo": 8, "repeticao": "umaVez" } ],
              "camadas": [ { "id": "corpo", "nome": "Personagem", "silencio": "calado", "fala": "falando", "piscadaDeMs": 900, "piscadaAteMs": 1200 } ],
              "expressoes": [ { "id": "e0", "nome": "Oi", "duracaoMs": 700, "trocas": [ { "camada": "corpo", "silencio": "a0", "fala": "a0", "manterBoca": false } ] } ],
              "comandos": [ { "id": "c", "nome": "Oi", "ligado": true, "gatilho": "palavra", "palavras": ["oi"], "confianca": 0.5, "acao": "ativar", "expressoes": ["e0"] } ] }
            """;
        File.WriteAllText(arquivo, antigo);
        var lido = Estante.Abrir(p.Id, out var recuperado);
        Assert.False(recuperado);
        Assert.Equal((2, "Lila", "", 120f, Suavizacao.Mistura), (lido.Formato, lido.Nome, lido.Descricao, lido.Animacoes[1].TransicaoMs, lido.Animacoes[1].Suavizacao));
        Assert.True(lido.Camadas[0] is { PiscadaLigada: true, PiscadaVezes: 1, PiscadaDeMs: 900, PiscadaQuando: Quando.Sempre });
        Assert.True(lido.Expressoes[0] is { SeJa: SeJaEstiver.Renovar, Comecar: null, DuracaoMs: 700, DuracaoPelaAnimacao: false });
        Assert.True(lido.Comandos[0] is { DuracaoMs: null, Prioridade: null, Encerrar: "", Perfil: "", Confianca: 0.5f });
        Assert.Equal(antigo, File.ReadAllText(arquivo)); // abrir não grava

        Estante.Salvar(lido with { Imagens = lido.Imagens.RemoveAt(2), Animacoes = [.. lido.Animacoes.Take(2)], Expressoes = [], Comandos = [] });
        Estante.Salvar(lido);
        Assert.Equal(antigo, File.ReadAllText(Path.Combine(pasta, "personagem.formato1.json")));
        // E as imagens que só o original usa não são apagadas.
        Estante.Limpar(lido with { Imagens = lido.Imagens.RemoveAt(2) });
        Assert.True(File.Exists(Estante.CaminhoDe(p.Id, p.Imagens[2])));
        // Uma versão ainda mais nova não é aberta pela metade.
        File.WriteAllText(arquivo, antigo.Replace("\"formato\": 1", "\"formato\": 3"));
        Assert.Contains("mais nova", Assert.Throws<ErroDoPngTubeException>(() => Estante.Abrir(p.Id, out _)).Message);
    }

    [Fact]
    public async Task OQueNaoFoiSalvoPodeSerRecuperado()
    {
        var p = Base(1);
        _oficina.Criar(p);
        var edicao = new EdicaoDoPersonagem(_oficina, _oficina.Atual);
        edicao.Oficina.Mudar(q => q with { Descricao = "no meio" });
        for (var i = 0; i < 100 && Estante.Rascunhos().Count == 0; i++) await Task.Delay(100);
        // O programa caiu aqui: ninguém chamou Dispose da edição. O personagem salvo não mudou.
        Assert.Equal("", Estante.Abrir(p.Id, out _).Descricao);
        var r = Assert.Single(Estante.Rascunhos());
        Assert.Equal((p.Id, "no meio", false), (r.Personagem.Id, r.Personagem.Descricao, r.Novo));
        using (var outra = new EdicaoDoPersonagem(_oficina, null, r))
        {
            Assert.True(outra.PorSalvar && !outra.Novo);
            outra.Guardar("Recuperada");
            Assert.False(outra.PorSalvar);
            Assert.Empty(Estante.Rascunhos());
            outra.Oficina.Mudar(q => q with { Descricao = "de novo" });
            Assert.True(outra.PorSalvar);
        }
        Assert.Equal(("Recuperada", "no meio"), (_oficina.Atual!.Nome, Estante.Abrir(p.Id, out _).Descricao));
        await Task.Delay(2500); // o rascunho da última mudança não volta depois de fechar
        Assert.Empty(Estante.Rascunhos());
        edicao.Dispose();

        // Um que nunca foi salvo: descartar leva tudo.
        var novo = new EdicaoDoPersonagem(_oficina, null);
        var id = novo.Atual.Id;
        novo.Oficina.Mudar(q => q with { Descricao = "novo" });
        for (var i = 0; i < 100 && Estante.Rascunhos().Count == 0; i++) await Task.Delay(100);
        Assert.True(Assert.Single(Estante.Rascunhos()).Novo);
        novo.Dispose();
        Assert.False(Estante.Existe(id));
    }

    [Fact]
    public async Task ExperimentarNaoMudaOPersonagemNemOQueEstaEmUso()
    {
        var p = ComExpressoes(e => e);
        _oficina.Criar(p);
        using var edicao = new EdicaoDoPersonagem(_oficina, _oficina.Atual);
        var o = edicao.Oficina;
        o.Experimentar("a0", "corpo");
        await o.Carregado;
        for (var i = 0; i < 100 && o.Modulo.Andamentos().Count != 2; i++) await Task.Delay(20);
        Assert.Equal("a0", o.Experimentando);
        Assert.Same(_oficina.Atual, edicao.Atual);
        Assert.False(edicao.Mudou);
        Assert.DoesNotContain(_oficina.Modulo.Andamentos().Values, a => a.Valendo);
        o.PararExperiencia();
        Assert.Null(o.Experimentando);
    }

    [Fact]
    public void ODesfazerVoltaTambemAsCondicoesEOsQuadros()
    {
        _oficina.Criar(ComExpressoes(e => e with { NoLugar = false }));
        var antes = _oficina.Atual;
        _oficina.Mudar(p => p with { Expressoes = p.Expressoes.Trocar("e0", e => e with { Comecar = new() { Tipo = TipoDeCondicao.Fala } }) });
        _oficina.Mudar(p => p with { Animacoes = p.Animacoes.Trocar("a0", a => a.ComQuadros(q => q.Add(q[0] with { Ms = 40 }))) });
        _oficina.Desfazer();
        _oficina.Desfazer();
        Assert.Same(antes, _oficina.Atual);
        _oficina.Refazer();
        _oficina.Refazer();
        Assert.Equal((TipoDeCondicao.Fala, 40f), (_oficina.Atual!.Expressoes[0].Comecar!.Tipo, _oficina.Atual.Animacoes.Achar("a0")!.Duracoes[1]));
        // E o que foi gravado volta igual.
        _oficina.SalvarJa();
        Assert.Equal(JsonSerializer.Serialize(_oficina.Atual, Estante.Opcoes), JsonSerializer.Serialize(Estante.Abrir(_oficina.Atual.Id, out _), Estante.Opcoes));
    }
}
