using System.Collections.Immutable;
using VozCore.PngTube;
using Xunit;
using Palco = VozCore.Testes.TestesDaLila.Palco;

namespace VozCore.Testes;

/// <summary>O que o editor em árvore muda: corpo à parte, partes, expressões, comandos e sobras.</summary>
public sealed class TestesDasPartes : IDisposable
{
    private const uint Calado = 0xFF101010, Falando = 0xFF20FF20, DoCorpo = 0xFF3040F0, Figura = 0xFFE0A010, Outra = 0xFFD020C0;
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore-partes-").FullName;
    private readonly Estante _estante;

    public TestesDasPartes() => _estante = new(Path.Combine(_pasta, "personagens"));
    public void Dispose() => Directory.Delete(_pasta, true);

    private static bool NoCanto(int x, int y) => x < 24 && y < 24;
    private static bool NoMeio(int x, int y) => x is >= 24 and < 40 && y is >= 24 and < 40;

    private Personagem Importar(Personagem p, string nome, uint cor, Func<int, int, bool>? onde, out string id, int largura = 64, int altura = 64)
    {
        var caminho = Path.Combine(_pasta, nome);
        File.WriteAllBytes(caminho, PngDeProva.Criar(largura, altura, (x, y) => onde is null || onde(x, y) ? cor : 0));
        var (novas, ruins) = _estante.Importar(p.Id, [caminho]);
        Assert.Empty(ruins);
        p = p.Encaixar(novas, out var prontas);
        id = prontas[0].Id;
        return p with { Imagens = p.Imagens.AddRange(prontas) };
    }

    /// <summary>A boca só no canto, para dar para ver o que está por baixo e por cima dela.</summary>
    private Personagem Base()
    {
        var p = Personagem.Novo("Teste") with { Largura = 64, Altura = 64, Boca = new() { TransicaoMs = 0 } };
        p = Importar(p, "calado.png", Calado, NoCanto, out var a);
        p = Importar(p, "falando.png", Falando, NoCanto, out var b);
        return (p with
        {
            Animacoes = [new() { Id = "calado", Nome = "Calado", Imagens = [a] }, new() { Id = "falando", Nome = "Falando", Imagens = [b] }],
            Camadas = [p.Camadas[0] with { Id = "boca", Silencio = "calado", Fala = "falando", Movimentos = [] }],
        }).Corrigido();
    }

    [Fact]
    public void OCorpoFicaPorBaixoEABocaContinuaFalando()
    {
        var p = Importar(Base(), "corpo.png", DoCorpo, null, out var corpo);
        Assert.Null(Corpo.CamadaDe(p));
        p = Corpo.Por(p, corpo);
        var camada = Corpo.CamadaDe(p)!;
        Assert.Equal((camada.Id, "boca"), (p.Camadas[0].Id, p.Camadas[1].Id));
        Assert.Equal((camada.Id, TipoDeCamada.Boca), (p.Camadas[1].Pai, p.Camadas[1].Tipo));
        Assert.Equal("boca", MontagemDaBoca.CamadaDaBoca(p).Id);
        using (var palco = new Palco(_estante, p))
        {
            Assert.Equal((Calado, DoCorpo), palco.Ver());
            palco.Falar("a");
            Assert.Equal((Falando, DoCorpo), palco.Ver());
        }
        // Trocar a imagem não cria outra camada nem outra animação.
        var q = Importar(p, "corpo2.png", Outra, null, out var novo);
        q = Corpo.Por(q, novo);
        Assert.Equal((2, p.Animacoes.Length), (q.Camadas.Length, q.Animacoes.Length));
        Assert.Equal(novo, Assert.Single(q.Animacoes.Achar(camada.Silencio)!.Imagens));
    }

    [Fact]
    public void AsPartesFicamAbaixoDasReacoesEACopiaEIndependente()
    {
        var p = Importar(Base(), "laco.png", Figura, NoMeio, out var laco);
        p = Aparicoes.Criar(p, "Aceno", [laco], true, out var aceno);
        p = Partes.Criar(p, "Laço", TipoDeCamada.Acessorios, [laco], out var parte);
        Assert.Equal(["boca", parte, Aparicoes.Extra(p, p.Expressoes[0])!.Id], p.Camadas.Select(c => c.Id));
        Assert.Equal(parte, Assert.Single(Partes.Todas(p)).Id);

        p = Partes.Duplicar(p, parte, "Outro laço", out var copia);
        var (a, b) = (p.Camadas.Achar(parte)!, p.Camadas.Achar(copia)!);
        Assert.NotEqual(a.Silencio, b.Silencio);
        p = Importar(p, "verde.png", Outra, NoMeio, out var outra);
        p = p with { Animacoes = p.Animacoes.Trocar(b.Silencio!, x => x with { Imagens = [outra] }) };
        Assert.Equal(laco, Assert.Single(p.Animacoes.Achar(a.Silencio)!.Imagens));
        using var palco = new Palco(_estante, p.Corrigido());
        Assert.Equal((Calado, Outra), palco.Ver());
        Assert.NotNull(aceno);
    }

    [Fact]
    public void UmaParteNovaNaoFicaPorCimaDeQuemTrocaOPersonagemInteiro()
    {
        var p = Importar(Base(), "figura.png", Figura, null, out var figura);
        p = Importar(p, "parte.png", Outra, NoMeio, out var parte);
        p = Importar(p, "corpo.png", DoCorpo, null, out var corpo);
        p = Aparicoes.Criar(p, "Susto", [figura], false, out var id);
        p = Aparicoes.Mudar(p, id, LugarDaReacao.Inteiro, null).Corrigido();
        p = Corpo.Por(p, corpo);
        p = Partes.Criar(p, "Enfeite", TipoDeCamada.Acessorios, [parte], out var enfeite);
        p = Partes.Duplicar(p, enfeite, "Enfeite 2", out _);
        p = Olhos.Por(p, PosicaoDosOlhos.Abertos, parte).Corrigido();
        Assert.Equal(LugarDaReacao.Inteiro, Aparicoes.Onde(p, p.Expressoes[0]).Lugar);
        using var palco = new Palco(_estante, p);
        Assert.Equal(Outra, palco.Ver().Meio);
        palco.Modulo.Ativar(id);
        palco.Calar(600);
        Assert.Equal((Figura, Figura), palco.Ver());
    }

    [Fact]
    public void APiscadaDoPersonagemInteiroEAFalaSeRevezam()
    {
        // Cada PNG é o personagem inteiro: o da piscada taparia o da fala.
        var p = Personagem.Novo("Teste") with { Largura = 64, Altura = 64, Boca = new() { TransicaoMs = 0 } };
        p = Importar(p, "calado.png", Calado, null, out var a);
        p = Importar(p, "falando.png", Falando, (x, y) => !NoMeio(x, y), out var b); // um buraco no meio mostra se algo ficou por baixo
        p = Importar(p, "pisca.png", Figura, (x, y) => !NoMeio(x, y), out var fechados);
        p = Importar(p, "abertos.png", Outra, null, out var abertos);
        p = Importar(p, "olhos.png", DoCorpo, NoMeio, out var soOlhos);
        p = p with { Animacoes = [new() { Id = "calado", Nome = "Calado", Imagens = [a] }, new() { Id = "falando", Nome = "Falando", Imagens = [b] }], Camadas = [p.Camadas[0] with { Id = "boca", Silencio = "calado", Fala = "falando", Movimentos = [] }] };
        Personagem Sem(Personagem q) => q with { Camadas = [.. q.Camadas.Select(c => c with { PiscadaLigada = false, PiscadaDuracaoMs = 500 })] };

        foreach (var comAbertos in new[] { false, true })
        {
            var q = Olhos.Por(p, PosicaoDosOlhos.Fechados, fechados);
            if (comAbertos) q = Olhos.Por(q, PosicaoDosOlhos.Abertos, abertos);
            using var palco = new Palco(_estante, Sem(q));
            var parado = comAbertos ? (Outra, Outra) : (Calado, Calado);
            Assert.Equal(parado, palco.Ver());
            palco.Modulo.Piscar();
            palco.Calar(100);
            Assert.Equal((Figura, 0u), palco.Ver()); // a fala sumiu, até no buraco do meio
            palco.Falar("a", 30);
            Assert.Equal((Falando, 0u), palco.Ver()); // falou: a fala volta na hora
            palco.Modulo.Piscar();
            palco.Falar("a", 100);
            Assert.Equal((Falando, 0u), palco.Ver()); // e tem a vez enquanto dura
            palco.Calar(400);
            Assert.Equal(parado, palco.Ver());
            palco.Modulo.Piscar();
            palco.Calar(100);
            Assert.Equal((Figura, 0u), palco.Ver());
            palco.Calar(600);
            Assert.Equal(parado, palco.Ver()); // a animação acabou
        }

        // Uma imagem pequena também entra no lugar da fala, e a fala volta ao falar.
        var separados = Sem(Olhos.Por(p, PosicaoDosOlhos.Fechados, soOlhos));
        using (var palco = new Palco(_estante, separados))
        {
            palco.Modulo.Piscar();
            palco.Calar(100);
            Assert.Equal((0u, DoCorpo), palco.Ver());
            palco.Falar("a", 100);
            Assert.Equal((Falando, 0u), palco.Ver());
        }
        var olhos = Olhos.CamadaDe(separados)!.Id;
        using (var palco = new Palco(_estante, separados with { Camadas = separados.Camadas.Trocar(olhos, c => c with { PiscadaEFala = PiscadaEFala.Juntas }) }))
        {
            palco.Modulo.Piscar();
            palco.Falar("a", 100);
            Assert.Equal((Falando, DoCorpo), palco.Ver());
        }
        // Com o corpo separado, a piscada do personagem inteiro também toma o lugar dele.
        var comCorpo = Sem(Olhos.Por(Corpo.Por(p, abertos), PosicaoDosOlhos.Fechados, fechados));
        using (var palco = new Palco(_estante, comCorpo))
        {
            palco.Modulo.Piscar();
            palco.Calar(100);
            Assert.Equal((Figura, 0u), palco.Ver());
            palco.Calar(600);
            Assert.Equal((Calado, Calado), palco.Ver());
        }
        // Os arquivos da 0.15.0 guardavam "Automático".
        Assert.Equal(PiscadaEFala.Revezam, (p with { Camadas = [p.Camadas[0] with { PiscadaEFala = PiscadaEFala.Automatico }] }).Corrigido().Camadas[0].PiscadaEFala);
        var inteiros = Sem(Olhos.Por(p, PosicaoDosOlhos.Fechados, fechados));
        using (var palco = new Palco(_estante, inteiros with { Camadas = inteiros.Camadas.Trocar(Olhos.CamadaDe(inteiros)!.Id, c => c with { PiscadaEFala = PiscadaEFala.Juntas }) }))
        {
            palco.Modulo.Piscar();
            palco.Calar(100);
            Assert.Equal((Figura, Calado), palco.Ver());
        }
    }

    [Fact]
    public void UmaParteApareceSoQuandoATeclaOuAPalavraAtiva()
    {
        var p = Importar(Base(), "chapeu.png", Figura, NoMeio, out var chapeu);
        p = Importar(p, "outro.png", Outra, NoMeio, out var outro);
        p = Partes.Criar(p, "Chapéu", TipoDeCamada.Acessorios, [chapeu], out var id);
        Assert.Equal(ModoDaParte.Sempre, Partes.Modo(p, id));

        p = Partes.Ativar(p, id, ModoDaParte.SoAtivada);
        var e = Partes.AtivacaoDe(p, id)!;
        Assert.True(e is { Nome: "Chapéu", FicaLigada: true });
        p = PalavrasDaExpressao.Ligar(p, e.Id, "chapéu");
        Assert.Equal(AcaoDoComando.Alternar, Assert.Single(p.Comandos).Acao);
        Assert.Empty(Reacoes.Todas(p)); // ela se edita na página da parte
        p = p.Corrigido();
        using (var palco = new Palco(_estante, p))
        {
            Assert.Equal((Calado, 0u), palco.Ver());
            palco.Dizer("chapéu");
            palco.Calar(4000);
            Assert.Equal((Calado, Figura), palco.Ver()); // e continua
            palco.Falar("a");
            Assert.Equal((Falando, Figura), palco.Ver());
            palco.Dizer("chapéu");
            palco.Calar(600);
            Assert.Equal((Calado, 0u), palco.Ver());
        }

        Assert.Same(p, p.EmDia()); // quem cancela um diálogo volta ao mesmo personagem

        // Sempre aparece, e muda. A palavra continua a mesma.
        var q = Partes.Ativar(p, id, ModoDaParte.MudaAtivada);
        Assert.Equal((e.Id, 1), (Partes.AtivacaoDe(q, id)!.Id, q.Comandos.Length));
        q = q with { Animacoes = q.Animacoes.Trocar(Partes.AtivacaoDe(q, id)!.Trocas[0].Silencio!, a => a with { Imagens = [outro] }) };
        using (var palco = new Palco(_estante, q))
        {
            Assert.Equal((Calado, Figura), palco.Ver());
            palco.Modulo.Ativar(e.Id);
            palco.Calar(600);
            Assert.Equal((Calado, Outra), palco.Ver());
        }

        // Olhos postos depois ficam no rosto, atrás do chapéu.
        var comOlhos = Olhos.Por(p, PosicaoDosOlhos.Fechados, outro);
        Assert.Equal(["boca", Olhos.CamadaDe(comOlhos)!.Id, id], comOlhos.Camadas.Select(x => x.Id));

        // A cópia tem a própria ativação, sem roubar a tecla; excluir leva a ativação junto.
        var c = Partes.Duplicar(Oficina.ComTecla(q, e.Id, 0x70), id, "Chapéu 2", out var copia).Corrigido();
        var nova = Partes.AtivacaoDe(c, copia)!;
        Assert.True(nova.Id != e.Id && nova is { Nome: "Chapéu 2", Tecla: 0 } && nova.Trocas[0].Camada == copia && nova.Trocas[0].Silencio != Partes.AtivacaoDe(c, id)!.Trocas[0].Silencio);
        Assert.Null(Partes.AtivacaoDe(c.Sem(copia), copia));
        Assert.Single(c.Sem(copia).Expressoes);

        var sempre = Partes.Ativar(p, id, ModoDaParte.Sempre);
        Assert.True(sempre.Expressoes.IsEmpty && sempre.Comandos.IsEmpty && !sempre.Camadas.Achar(id)!.SoQuandoAtivar);
        // Um arquivo estragado não deixa a parte escondida para sempre.
        Assert.False((p with { Expressoes = [] }).Corrigido().Camadas.Achar(id)!.SoQuandoAtivar);
    }

    [Fact]
    public void APersonalizadaRepeteAteDesligarEAPalavraAcompanha()
    {
        var p = Importar(Base(), "um.png", Figura, NoMeio, out var um);
        p = Importar(p, "dois.png", Outra, NoMeio, out var dois);
        p = Aparicoes.Criar(p, "Aceno", [um, dois], true, out var id);
        p = PalavrasDaExpressao.Ligar(p, id, "aceno");
        Assert.Equal(AcaoDoComando.Alternar, p.Comandos[0].Acao);
        using (var palco = new Palco(_estante, p.Corrigido()))
        {
            palco.Dizer("aceno");
            var vistas = new HashSet<uint>();
            for (var i = 0; i < 100; i++)
            {
                palco.Calar(100);
                if (i > 80) vistas.Add(palco.Ver().Meio);
            }
            Assert.Equal(new HashSet<uint> { Figura, Outra }, vistas); // dez segundos depois, ainda repete
            palco.Dizer("aceno");
            palco.Calar(600);
            Assert.Equal(0u, palco.Ver().Meio);
        }
        p = Aparicoes.ComFim(p, id, e => e with { DuracaoMs = 2000 });
        Assert.Equal(AcaoDoComando.Ativar, p.Comandos[0].Acao);
        p = Aparicoes.Criar(p, "Riso", [um], false, out var riso);
        Assert.Equal(3000, p.Expressoes.Achar(riso)!.DuracaoMs);
    }

    [Fact]
    public async Task ParteEPersonalizadaNaoTiramOBotaoDaExpressao()
    {
        using var oficina = new Oficina(_pasta, new() { NoObs = false, UsarPlaca = false, ReacaoFica = true });
        var p = Partes.Ativar(Partes.Criar(Base(), "Braço", TipoDeCamada.Bracos, [], out var parte), parte, ModoDaParte.SoAtivada);
        p = Aparicoes.Criar(Aparicoes.Criar(p, "Aceno", [], true, out var aceno), "Riso", [], false, out var riso);
        var braco = Partes.AtivacaoDe(p, parte)!.Id;
        oficina.Criar(p.Corrigido());
        await oficina.Carregado;
        string[] todas = [braco, aceno, riso];
        async Task Esperar(params string[] ids)
        {
            string[] Valendo() => [.. todas.Where(x => oficina.Modulo.Andamentos().TryGetValue(x, out var a) && a.Valendo)];
            for (var i = 0; i < 100 && !Valendo().SequenceEqual(ids); i++) await Task.Delay(20);
            Assert.Equal(ids, Valendo());
        }
        foreach (var x in todas) oficina.Acionar(x);
        await Esperar(todas);
        oficina.Acionar(braco);
        await Esperar(aceno, riso);
        oficina.Acionar(aceno);
        await Esperar(riso);
    }

    /// <summary>Centenas de mudanças em qualquer ordem, com a voz tocando: nenhuma pode quebrar o personagem nem o desenho.</summary>
    [Fact]
    public void MudancasAoAcasoNuncaQuebramOPersonagem()
    {
        for (var semente = 1; semente <= 12; semente++)
        {
            var r = new Random(semente);
            var p = Importar(Base(), "a.png", Figura, null, out _);
            p = Importar(p, "b.png", Outra, NoMeio, out _);
            p = Importar(p, "c.png", DoCorpo, null, out _);
            using var palco = new Palco(_estante, p);
            T? Um<T>(ImmutableArray<T> v) where T : class => v.IsEmpty ? null : v[r.Next(v.Length)];
            string? Id<T>(ImmutableArray<T> v) where T : class, IComId => Um(v)?.Id;
            Condicao Sorteada(int fundo) => new()
            {
                Tipo = (TipoDeCondicao)r.Next(fundo > 2 ? 2 : 0, 14), Negar = r.Next(3) == 0, Ms = r.Next(3) * 200, AteMs = r.Next(1000), Palavra = r.Next(2) == 0 ? "oi" : "", Tecla = r.Next(2) * 65,
                Expressao = Id(p.Expressoes), Filhas = [.. Enumerable.Range(0, r.Next(3)).Select(_ => fundo > 2 ? new Condicao { Tipo = TipoDeCondicao.Fala } : Sorteada(fundo + 1))],
            };
            for (var i = 0; i < 150; i++)
            {
                var (e, a, c, k) = (Id(p.Expressoes) ?? "", Id(p.Animacoes) ?? "", Id(p.Camadas)!, Id(p.Comandos) ?? "");
                var imagem = Id(p.Imagens);
                var oQue = r.Next(21);
                p = oQue switch
                {
                    0 when imagem is not null => Aparicoes.Criar(p, $"E{i}", [imagem], r.Next(2) == 0, out _),
                    1 => Aparicoes.Mudar(p, e, (LugarDaReacao)r.Next(3), c),
                    2 => Aparicoes.Duplicar(p, e, $"E{i}", out _),
                    3 => Aparicoes.Excluir(p, e),
                    4 when imagem is not null => Partes.Criar(p, $"P{i}", TipoDeCamada.Acessorios, [imagem], out _),
                    5 => Partes.Duplicar(p, c, $"P{i}", out _),
                    6 => p.Camadas.Length > 1 ? p.Sem(c) : p,
                    7 => Olhos.Por(p, (PosicaoDosOlhos)r.Next(3), r.Next(3) == 0 ? null : imagem),
                    8 when imagem is not null => Corpo.Por(p, imagem),
                    9 => p with { Animacoes = p.Animacoes.Trocar(a, x => x.ComQuadros(q => { if (q.Count > 0 && r.Next(2) == 0) q.RemoveAt(r.Next(q.Count)); else if (imagem is not null) q.Add(new(imagem, r.Next(200))); })) },
                    10 => p with { Animacoes = p.Animacoes.Trocar(a, x => x with { Suavizacao = (Suavizacao)r.Next(4), QuadrosDeEntrada = r.Next(4), QuadrosDeSaida = r.Next(4), EntradaId = Id(p.Animacoes), SaidaId = Id(p.Animacoes), Repeticao = (Repeticao)r.Next(4), Vezes = r.Next(3), Inverso = r.Next(2) == 0 }) },
                    11 => p with { Expressoes = p.Expressoes.Trocar(e, x => x with { Comecar = Sorteada(0), Terminar = r.Next(2) == 0 ? Sorteada(0) : null, EnquantoValer = r.Next(2) == 0, SeJa = (SeJaEstiver)r.Next(4), DuracaoMs = r.Next(3) * 300, DuracaoPelaAnimacao = r.Next(3) == 0 }) },
                    12 => p with { Expressoes = p.Expressoes.Mover(e, r.Next(9)) },
                    13 => p with { Camadas = p.Camadas.Mover(c, r.Next(9)) },
                    14 => p with { Comandos = p.Comandos.Add(new() { Id = Personagem.NovoId(), Nome = "C", Palavras = ["oi"], IntervaloMs = 0, Acao = (AcaoDoComando)r.Next(4), Encerrar = r.Next(2) == 0 ? "chega" : "", Expressoes = p.Expressoes.IsEmpty ? [] : [e], Condicao = r.Next(3) == 0 ? Sorteada(0) : null }) },
                    15 => Comandos.Excluir(p, k),
                    16 => Sobras.Tirar(p),
                    17 when p.Animacoes.Length > 2 => p.Sem(a),
                    18 when p.Imagens.Length > 3 => p.Sem(imagem!),
                    19 => Partes.Ativar(p, c, (ModoDaParte)r.Next(3)),
                    _ => p.Corrigido(),
                };
                // O editor leva ao desenho antes de corrigir; o que fica no disco é o corrigido.
                if (r.Next(2) == 0) p = p.Corrigido();
                var carga = palco.Modulo.Carregar(p, _estante.PastaDasImagens(p.Id));
                Assert.True(carga.Falhas == 0, $"semente {semente}, passo {i}, mudança {oQue}: {carga.Problema}");
                if (r.Next(2) == 0) palco.Modulo.Dizer(r.Next(3) == 0 ? "chega" : "oi");
                if (r.Next(4) == 0) palco.Modulo.Apertar(65);
                if (r.Next(2) == 0) palco.Falar("a", 60);
                else palco.Calar(60);
                Assert.Equal(p.Expressoes.Length, palco.Modulo.Andamentos().Count);
                foreach (var x in p.Expressoes) _ = (Avisos.De(p, x), Aparicoes.Onde(p, x));
                foreach (var x in p.Comandos) _ = Comandos.Encerra(p, x);
            }
            Assert.Equal(p.Corrigido().Expressoes.Length, p.Expressoes.Length);
        }
    }

    [Fact]
    public void UmaPastaDeQuadrosEntraNaOrdemDosNumeros()
    {
        var pasta = Directory.CreateDirectory(Path.Combine(_pasta, "quadros")).FullName;
        foreach (var n in new[] { 10, 2, 1 }) File.WriteAllBytes(Path.Combine(pasta, $"quadro{n}.png"), PngDeProva.Criar(8, 8, (_, _) => 0xFF000000 + (uint)n));
        Assert.Equal(["quadro1", "quadro2", "quadro10"], _estante.Importar(Personagem.NovoId(), [pasta]).Novas.Select(i => i.Nome));
    }

    [Theory]
    [InlineData(LugarDaReacao.PorCima)]
    [InlineData(LugarDaReacao.Camada)]
    [InlineData(LugarDaReacao.Inteiro)]
    public void AExpressaoVaiParaOLugarEscolhidoEACopiaVaiJunto(LugarDaReacao lugar)
    {
        var p = Importar(Base(), "corpo.png", DoCorpo, null, out var corpo);
        p = Importar(Corpo.Por(p, corpo), "figura.png", Figura, null, out var figura);
        p = Partes.Criar(p, "Enfeite", TipoDeCamada.Acessorios, [corpo], out var parte);
        p = Aparicoes.Criar(p, "Susto", [figura], false, out var id);
        p = Aparicoes.Mudar(p, id, lugar, parte).Corrigido();
        Assert.Equal(lugar, Aparicoes.Onde(p, p.Expressoes[0]).Lugar);
        if (lugar == LugarDaReacao.Camada) Assert.Equal(parte, Aparicoes.Onde(p, p.Expressoes[0]).Camada);

        p = Aparicoes.Duplicar(p, id, "Susto 2", out var copia).Corrigido();
        var (a, b) = (p.Expressoes.Achar(id)!, p.Expressoes.Achar(copia)!);
        Assert.Equal(lugar, Aparicoes.Onde(p, b).Lugar);
        Assert.NotEqual(a.Trocas[0].Silencio, b.Trocas[0].Silencio);
        if (lugar != LugarDaReacao.Camada) Assert.NotEqual(Aparicoes.Extra(p, a)!.Id, Aparicoes.Extra(p, b)!.Id);

        using (var palco = new Palco(_estante, p))
        {
            palco.Modulo.Ativar(copia);
            palco.Calar(600);
            Assert.Equal(Figura, palco.Ver().Meio);
        }
        // Excluir a cópia não leva a imagem, nem a original.
        p = Aparicoes.Excluir(p, copia);
        Assert.NotNull(p.Imagens.Achar(figura));
        Assert.Equal((id, lugar), (Assert.Single(p.Expressoes).Id, Aparicoes.Onde(p, p.Expressoes[0]).Lugar));
        Assert.Equal(lugar != LugarDaReacao.Camada, Aparicoes.Extra(p, p.Expressoes[0]) is { } x && a.Trocas[0].Camada == x.Id);
    }

    [Fact]
    public void AExpressaoEntraNoLugarDoPersonagem()
    {
        // A expressão é menor: em volta dela, nada do personagem pode aparecer.
        var p = Importar(Base(), "corpo.png", DoCorpo, null, out var corpo);
        p = Importar(Corpo.Por(p, corpo), "riso.png", Figura, NoMeio, out var riso);
        p = Importar(p, "choro.png", Outra, NoMeio, out var choro);
        p = Importar(p, "aceno.png", Calado, NoCanto, out var aceno);
        p = Aparicoes.Criar(p, "Riso", [riso], false, out var a);
        p = Aparicoes.Criar(p, "Choro", [choro], false, out var b);
        p = Aparicoes.Criar(p, "Aceno", [aceno], true, out var c);
        p = Partes.Criar(p, "Enfeite", TipoDeCamada.Acessorios, [corpo], out _).Corrigido(); // criada depois também some
        Assert.Equal([LugarDaReacao.Inteiro, LugarDaReacao.Inteiro, LugarDaReacao.PorCima], p.Expressoes.Select(e => Aparicoes.Onde(p, e).Lugar));
        using (var palco = new Palco(_estante, p))
        {
            Assert.Equal((DoCorpo, DoCorpo), palco.Ver());
            palco.Modulo.Ativar(a);
            palco.Calar(20);
            Assert.Equal((0u, Figura), palco.Ver()); // sem misturar as duas na entrada
            palco.Falar("a", 300);
            Assert.Equal((0u, Figura), palco.Ver());
            palco.Modulo.Ativar(b);
            palco.Calar(20);
            Assert.Equal((0u, Outra), palco.Ver()); // nem duas expressões juntas
            palco.Calar(3500);
            Assert.Equal((DoCorpo, DoCorpo), palco.Ver());
            palco.Modulo.Ativar(c); // a personalizada se soma
            palco.Calar(600);
            Assert.Equal((Calado, DoCorpo), palco.Ver());
            palco.Modulo.Ativar(a);
            palco.Calar(50);
            Assert.Equal((Calado, Figura), palco.Ver());
        }

        // Um PNG de outro tamanho aparece na altura do personagem e no mesmo chão.
        var q = Importar(p, "pequeno.png", Figura, (x, y) => x is >= 6 and < 42 && y is >= 2 and < 38, out var pequeno, 48, 40);
        q = Aparicoes.Criar(q, "Pequeno", [pequeno], false, out var d);
        (float, float, float, float)? Desenhado(ImagemPng i) => ModuloVisual.Desenhado(_estante.CaminhoDe(q.Id, i));
        Assert.Same(p, Aparicoes.NaAltura(p, a, Desenhado)); // o do mesmo tamanho já está certo
        q = Aparicoes.NaAltura(q, d, Desenhado);
        using (var palco = new Palco(_estante, q.Corrigido()))
        {
            palco.Modulo.Ativar(d);
            palco.Calar(50);
            Assert.Equal((Figura, Figura), palco.Ver());
        }
        q = Aparicoes.Mudar(q, d, LugarDaReacao.PorCima, null);
        Assert.Equal((0, 0, 1), (Aparicoes.Extra(q, q.Expressoes.Achar(d)!)!.X, Aparicoes.Extra(q, q.Expressoes.Achar(d)!)!.Y, Aparicoes.Extra(q, q.Expressoes.Achar(d)!)!.Escala));

        // Um personagem salvo antes da 0.15.2 é acertado ao abrir, menos a figura pequena e a que é da pessoa.
        p = Importar(p, "gota.png", Outra, (x, y) => x is > 30 and < 36 && y is > 30 and < 36, out var gota);
        p = Aparicoes.Criar(p, "Gota", [gota], false, out var g);
        foreach (var e in p.Expressoes) p = Aparicoes.Mudar(p, e.Id, LugarDaReacao.PorCima, null);
        var antiga = p with { Expressoes = [.. p.Expressoes.Select(e => e with { NoLugar = null, Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver })] };
        _estante.Salvar(antiga);
        var aberta = _estante.Abrir(p.Id, out _);
        Assert.Equal([true, true, false, false], aberta.Expressoes.Select(e => e.NoLugar!.Value));
        Assert.Equal((Efeito.Nenhum, Efeito.Dissolver), (aberta.Expressoes.Achar(a)!.Entrada, aberta.Expressoes.Achar(g)!.Entrada));
        // Depois disso, quem escolheu "por cima" continua com a escolha.
        aberta = Aparicoes.Mudar(aberta, a, LugarDaReacao.PorCima, null);
        _estante.Salvar(aberta);
        Assert.Equal(LugarDaReacao.PorCima, Aparicoes.Onde(aberta, _estante.Abrir(p.Id, out _).Expressoes.Achar(a)!).Lugar);
    }

    [Fact]
    public void APalavraQueEncerraUmaReacaoAntigaPassaParaOComando()
    {
        var p = Importar(Base(), "figura.png", Figura, null, out var figura);
        var r = new ReacaoRapida { Nome = "Festa" };
        p = Aparicoes.Criar(p, "Festa", [figura], false, out var id);
        p = p with
        {
            // Como a 0.11 gravava: um comando chama, outro encerra.
            ReacoesRapidas = [p.ReacoesRapidas[0] with { GatilhoId = r.GatilhoId, CancelarId = r.CancelarId }],
            Comandos = [new() { Id = r.GatilhoId, Nome = "Festa", Palavras = ["festa"], Expressoes = [id] }, new() { Id = r.CancelarId, Nome = "Encerrar Festa", Palavras = ["chega"], Expressoes = [id], Acao = AcaoDoComando.Cancelar }],
        };
        Assert.Equal("chega", Comandos.Encerra(p, p.Comandos[0]));
        Assert.True(Comandos.SoEncerra(p, p.Comandos[1]) && !Comandos.SoEncerra(p, p.Comandos[0]));
        Assert.Equal("chega", Comandos.Inteiro(p, p.Comandos[0]).Encerrar);

        var q = Comandos.ComEncerrar(p, r.GatilhoId, "basta");
        Assert.Equal("basta", Assert.Single(q.Comandos).Encerrar);
        Assert.Equal("", Comandos.Encerra(Comandos.ComEncerrar(p, r.GatilhoId, ""), Comandos.ComEncerrar(p, r.GatilhoId, "").Comandos[0]));
        Assert.Empty(Comandos.Excluir(p, r.GatilhoId).Comandos);
        Assert.Single(Comandos.Excluir(p, r.GatilhoId).Expressoes);

        using var palco = new Palco(_estante, q.Corrigido());
        palco.Dizer("festa");
        palco.Calar(600);
        Assert.Equal(Figura, palco.Ver().Meio);
        palco.Dizer("basta");
        palco.Calar(600);
        Assert.NotEqual(Figura, palco.Ver().Meio);
    }

    [Fact]
    public void SoSaiOQueNadaMostra()
    {
        var p = Importar(Base(), "entrada.png", Figura, null, out var entrada);
        p = Importar(p, "semi.png", Figura, NoMeio, out var semi);
        p = Importar(p, "rosto.png", Outra, NoMeio, out var rosto);
        p = Importar(p, "sobra.png", Outra, null, out var sobra);
        p = p with
        {
            Miniatura = rosto,
            Animacoes = [.. p.Animacoes.Select(a => a.Id == "calado" ? a with { Suavizacao = Suavizacao.Propria, EntradaId = "entra" } : a), new() { Id = "entra", Nome = "Entra", Imagens = [entrada] }, new() { Id = "solta", Nome = "Solta", Imagens = [sobra] }],
            Camadas = p.Camadas.Trocar("boca", c => c with { OlhosSemi = semi }),
        };
        var q = Sobras.Tirar(p);
        Assert.Equal(["calado", "falando", "entra"], q.Animacoes.Select(a => a.Id));
        Assert.Null(q.Imagens.Achar(sobra));
        Assert.All([entrada, semi, rosto], i => Assert.NotNull(q.Imagens.Achar(i)));
    }

    [Fact]
    public void APrimeiraImagemDecideATelaEAsOutrasSeEncaixam()
    {
        var p = Importar(Personagem.Novo("Teste"), "grande.png", Figura, null, out _, 3000, 1500);
        Assert.Equal((2048, 1024), (p.Largura, p.Altura));
        p = Importar(p, "menor.png", Outra, null, out var outra, 1500, 750);
        Assert.Equal((2048, 1024), (p.Largura, p.Altura));
        // Metade do tamanho continua metade: um chapéu pequeno não vira do tamanho do personagem.
        Assert.Equal(1024.0, p.Imagens.Achar(outra)!.Escala * 1500, 1.0);
    }
}
