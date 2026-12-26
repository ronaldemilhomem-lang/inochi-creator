using System.Runtime.InteropServices;
using System.Text.Json;
using VozCore.Nucleo;
using VozCore.PngTube;
using Xunit;

namespace VozCore.Testes;

/// <summary>A montagem por vogais e as reações por voz, com voz de mentira e o desenho de verdade.</summary>
public sealed class TestesDaLila : IDisposable
{
    private const uint Coracao = 0xFFFF00FF;
    private static readonly Dictionary<Visema, uint> Cores = new()
    {
        [Visema.Fechada] = 0xFF101010, [Visema.A] = 0xFFAA0000, [Visema.E] = 0xFF00EE00, [Visema.I] = 0xFF0000FF, [Visema.O] = 0xFFFFAA00, [Visema.U] = 0xFF00FFFF, [MontagemDaBoca.Aberta] = 0xFF808080,
    };

    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore-lila-").FullName;
    private readonly Oficina _oficina;

    public TestesDaLila() => _oficina = new(Path.Combine(_pasta, "personagens"), new() { UsarPlaca = false, NoObs = false });
    private Estante Estante => _oficina.Estante;

    public void Dispose()
    {
        _oficina.Dispose();
        Directory.Delete(_pasta, true);
    }

    private string Arquivo(string nome, uint cor, int lado = 64, Func<int, int, bool>? onde = null)
    {
        var caminho = Path.Combine(_pasta, nome);
        File.WriteAllBytes(caminho, PngDeProva.Criar(lado, lado, (x, y) => onde is null || onde(x, y) ? cor : 0));
        return caminho;
    }

    private string FiguraNoMeio(string nome = "coracao.png", uint cor = Coracao) => Arquivo(nome, cor, 64, (x, y) => x is > 20 and < 44 && y is > 20 and < 44);

    private Personagem Lila(bool vogais = true)
    {
        var p = Personagem.Novo("Lila");
        p = p with { Camadas = [p.Camadas[0] with { Movimentos = [] }] };
        var m = new MontagemDaBoca(Estante, p) { EmVogais = vogais };
        foreach (var v in m.Formas) m.Por(v, Arquivo($"{MontagemDaBoca.Nome(v)}.png", Cores[v]));
        Assert.Empty(m.Problemas());
        return m.Aplicar(p) with { Boca = new() { TransicaoMs = 0 } };
    }

    // --- Ver e ouvir ---

    /// <summary>O personagem no desenho de verdade, com o tempo andando só quando o teste manda.</summary>
    internal sealed class Palco : IDisposable
    {
        private readonly ModuloVisual _m = new(0);
        private ulong _numero;
        private readonly uint[] _pontos = new uint[64 * 64];

        public Palco(Estante estante, Personagem p)
        {
            _m.DefinirDesenho(new(64, 64, 30, ModoDeDesenho.Processador));
            Assert.Equal(0, _m.Carregar(p, estante.PastaDasImagens(p.Id)).Falhas);
            _m.PedirPrevia(64, 64);
            Calar(100);
        }

        public ModuloVisual Modulo => _m;
        public void Dispose() => _m.Dispose();

        public void Falar(string som, int ms = 200) => Passar(ms, som);
        public void Calar(int ms) => Passar(ms, "");

        private void Passar(int ms, string som)
        {
            for (var t = 0; t < ms; t += 10)
            {
                var voz = som.Length > 0;
                _m.Publicar(new Leitura([new Quadro(0, voz ? -20 : -80, voz ? -14 : -74, Saturacao.Nenhuma, 0, voz, false, null,
                    new Analise(0, 0, voz ? 150 : 0, 0, 0, [], [], 0, 0, 0, 0, Entonacao.Indefinida, voz ? Som.Vozeado : Som.Silencio, 0, !voz, 0, []), null)
                { Palpite = Fonema.Todos.FirstOrDefault(f => f.Simbolo == som), ConfiancaDoPalpite = voz ? 0.9f : 0 }], [], []));
                _m.Avancar(10);
            }
        }

        public void Dizer(string palavra, bool sozinha = true, float confianca = 0.8f)
        {
            _m.Publicar(new Leitura([], [], [(new PalavraOuvida(1, 0, 400, confianca, null) { Isolada = sozinha }, new Item(1, 1, TipoDeItem.Palavra, palavra, "", 0))]));
            _m.Avancar(10);
        }

        /// <summary>O canto mostra a boca, porque ela ocupa a imagem inteira; o meio, a figura por cima.</summary>
        public (uint Canto, uint Meio) Ver()
        {
            var preso = GCHandle.Alloc(_pontos, GCHandleType.Pinned);
            try
            {
                _m.LerPrevia(preso.AddrOfPinnedObject(), _pontos.Length * 4, out _, out _, ref _numero);
            }
            finally
            {
                preso.Free();
            }
            return (_pontos[2 * 64 + 2], _pontos[32 * 64 + 32]);
        }
    }

    private static ReacaoRapida Nova() => new();

    private Personagem Com(Personagem p, OpcoesDaReacao o, out ReacaoRapida r)
    {
        r = Nova();
        return Reacoes.Aplicar(Estante, p, ref r, o);
    }

    private OpcoesDaReacao Obrigado => new() { Nome = "Coração", Palavra = "obrigado", Quadros = [new(FiguraNoMeio())], Segundos = 3 };

    // --- A boca ---

    [Fact]
    public void AsSeisImagensForaDeOrdemFicamCadaUmaNoSeuSom()
    {
        var arquivos = new[] { "U.png", "boca_o.png", "Lila E.png", "FECHADA.png", "vogal-a.png", "som I.png" }.Zip([Visema.U, Visema.O, Visema.E, Visema.Fechada, Visema.A, Visema.I], (n, v) => (Nome: n, V: v)).ToList();
        // "Lila E" tem uma palavra a mais que os outros não têm: pede confirmação, com a sugestão certa.
        var lidos = MontagemDaBoca.Identificar([.. arquivos.Select(a => Arquivo(a.Nome, Cores[a.V]))]);
        Assert.Equal(arquivos.Select(a => (Visema?)a.V), lidos.Select(l => l.Lugar));
        Assert.Equal("Lila E.png", Path.GetFileName(Assert.Single(lidos, l => !l.Certo).Arquivo));

        var p = Personagem.Novo("Lila");
        var m = new MontagemDaBoca(Estante, p);
        Assert.True(m.EmVogais);
        foreach (var l in lidos) m.Por(l.Lugar!.Value, l.Arquivo);
        Assert.Empty(m.Faltam);
        _oficina.Criar(m.Aplicar(p));
        var salvo = Estante.Abrir(p.Id, out _);
        var c = Assert.Single(salvo.Camadas);
        Assert.True(salvo.Boca.Fonemas);
        Assert.Equal((64, 64), (salvo.Largura, salvo.Altura));
        Assert.Equal(c.Boca[Visema.E], c.Fala);
        Assert.Equal(c.Boca[Visema.E], c.Boca[Visema.Desconhecido]);
        Assert.Equal(c.Boca[Visema.Fechada], c.Silencio);
        using var palco = new Palco(Estante, salvo with { Boca = salvo.Boca with { TransicaoMs = 0 }, Camadas = [c with { Movimentos = [] }] });
        Assert.Equal(Cores[Visema.Fechada], palco.Ver().Canto);
        foreach (var (som, v) in new[] { ("a", Visema.A), ("ɛ", Visema.E), ("i", Visema.I), ("ɔ", Visema.O), ("u", Visema.U), ("m", Visema.Fechada), ("ɐ̃", Visema.A), ("s", Visema.E) })
        {
            palco.Falar(som);
            Assert.True(Cores[v] == palco.Ver().Canto, $"/{som}/ devia mostrar {v}");
        }
        palco.Calar(400);
        Assert.Equal(Cores[Visema.Fechada], palco.Ver().Canto);
    }

    [Fact]
    public void NomesAmbiguosOuRepetidosPedemConfirmacao()
    {
        ArquivoDoLote[] Ler(params string[] nomes) => [.. MontagemDaBoca.Identificar(nomes)];
        Assert.All(Ler("lila_fechada_01.png", "lila_a_01.png", "lila_e_01.png"), l => Assert.True(l.Certo));
        Assert.Equal([Visema.A, Visema.Fechada], Ler("BocaA.png", "Silêncio.png").Select(l => l.Lugar!.Value));
        Assert.All(Ler("a.png", "boca a.png"), l => Assert.Equal((Visema.A, false), (l.Lugar!.Value, l.Certo)));
        Assert.False(Ler("gato e cachorro.png", "a.png")[0].Certo);
        Assert.False(Ler("a fechada.png")[0].Certo);
        Assert.Equal(new("retrato.png", null, false), Ler("retrato.png")[0]);
    }

    [Fact]
    public void UmArquivoRuimMostraOndeEstaENaoDerrubaOsOutros()
    {
        var p = Personagem.Novo("Lila");
        var m = new MontagemDaBoca(Estante, p);
        foreach (var v in MontagemDaBoca.Vogais) m.Por(v, Arquivo($"{v}.png", Cores[v]));
        File.WriteAllText(Path.Combine(_pasta, "ruim.png"), "não é png");
        m.Por(Visema.A, Path.Combine(_pasta, "ruim.png"));
        m.Por(Visema.E, Arquivo("vazia.png", 0));
        m.Por(Visema.I, Arquivo("grande.png", 0xFFFFFFFF, 80));
        m.Por(Visema.O, Path.Combine(_pasta, "sumiu.png"));
        Assert.Equal([Visema.A, Visema.E, Visema.I, Visema.O], m.Problemas().Keys.Order());
        Assert.Contains("transparente", m.Problemas()[Visema.E]);
        Assert.Contains("80 × 80", m.Problemas()[Visema.I]);
        // A prévia continua com as que servem.
        var parcial = m.Aplicar(p);
        Assert.Equal([Visema.Fechada, Visema.U, Visema.Desconhecido], parcial.Camadas[0].Boca.Keys.Order());
        foreach (var v in (Visema[])[Visema.A, Visema.E, Visema.I, Visema.O]) m.Por(v, Arquivo($"{v} certa.png", Cores[v]));
        Assert.Empty(m.Problemas());
        Assert.Empty(m.Faltam);
        var pronto = m.Aplicar(parcial);
        Assert.Equal((7, 6, 6), (pronto.Camadas[0].Boca.Count, pronto.Imagens.Length, pronto.Animacoes.Length));
        // Tirar uma avisa que falta, e não some com as outras.
        m.Tirar(Visema.U);
        Assert.Equal([Visema.U], m.Faltam.AsEnumerable());
        Assert.False(m.Aplicar(pronto).Camadas[0].Boca.ContainsKey(Visema.U));
        // O modo simples guarda as escolhas das vogais.
        m.EmVogais = false;
        Assert.Equal([MontagemDaBoca.Aberta], m.Faltam.AsEnumerable());
        m.EmVogais = true;
        Assert.Equal([Visema.U], m.Faltam.AsEnumerable());
    }

    [Fact]
    public void AbrirESalvarUmPersonagemAntigoNaoMudaAFala()
    {
        var antigo = Lila(vogais: false);
        Assert.Empty(antigo.Camadas[0].Boca);
        var m = new MontagemDaBoca(Estante, antigo);
        Assert.False(m.EmVogais || m.Mudou);
        Assert.Same(antigo, m.Aplicar(antigo));
        var comReacao = Com(antigo, Obrigado, out _);
        Assert.Equal(antigo.Camadas[0], comReacao.Camadas[0] with { Boca = antigo.Camadas[0].Boca, Movimentos = antigo.Camadas[0].Movimentos });
        Assert.False(comReacao.EmCamadas);
        using var palco = new Palco(Estante, comReacao);
        palco.Falar("a");
        Assert.Equal(Cores[MontagemDaBoca.Aberta], palco.Ver().Canto);
        // Trocar uma imagem só troca aquela.
        var vogais = Lila();
        m = new MontagemDaBoca(Estante, vogais);
        m.Por(Visema.O, Arquivo("outra.png", 0xFF123456));
        var trocada = m.Aplicar(vogais).Camadas[0];
        foreach (var v in MontagemDaBoca.Vogais.Remove(Visema.O)) Assert.Equal(vogais.Camadas[0].Boca[v], trocada.Boca[v]);
        Assert.NotEqual(vogais.Camadas[0].Boca[Visema.O], trocada.Boca[Visema.O]);
        // De vogais para simples e de volta não perde nada.
        m = new MontagemDaBoca(Estante, vogais) { EmVogais = false };
        var simples = m.Aplicar(vogais);
        Assert.Empty(simples.Camadas[0].Boca);
        m.EmVogais = true;
        Assert.Equal(vogais.Camadas[0].Boca, m.Aplicar(simples).Camadas[0].Boca);
    }

    // --- As reações ---

    [Fact]
    public void ObrigadoMostraOCoracaoPorTresSegundosEABocaContinua()
    {
        var p = Com(Lila(), Obrigado, out var r);
        _oficina.Criar(p);
        p = Estante.Abrir(p.Id, out _);
        Assert.Equal(3000, p.Expressoes.Achar(r.Id)!.DuracaoMs);
        using var palco = new Palco(Estante, p);
        palco.Dizer("obrigado");
        palco.Falar("a", 1000);
        Assert.Equal((Cores[Visema.A], Coracao), palco.Ver());
        palco.Falar("i", 1000);
        Assert.Equal((Cores[Visema.I], Coracao), palco.Ver());
        palco.Falar("o", 700);
        Assert.Equal((Cores[Visema.O], Coracao), palco.Ver());
        palco.Falar("u", 800); // 3,5 s: terminou, e a boca segue na fala de agora
        Assert.Equal((Cores[Visema.U], Cores[Visema.U]), palco.Ver());
        palco.Falar("a");
        Assert.Equal(Cores[Visema.A], palco.Ver().Meio);
    }

    [Fact]
    public void TchauFicaAteDizerVoltarOuTocarNoBotao()
    {
        var quadros = Enumerable.Range(1, 4).Select(i => new QuadroDaReacao(FiguraNoMeio($"aceno_0{i}.png", 0xFF000000 | (uint)(0x202020 * i)))).ToArray();
        var p = Com(Lila(), new() { Nome = "Aceno", Palavra = "tchau", Encerrar = "voltar", Segundos = 0, Quadros = [.. quadros], PorSegundo = 10 }, out var r);
        _oficina.Criar(p);
        p = Estante.Abrir(p.Id, out _);
        var lida = Reacoes.Ler(Estante, p, r);
        Assert.Equal((0, "voltar", 4, 10f), (lida.Segundos, lida.Encerrar, lida.Quadros.Length, lida.PorSegundo));
        using var palco = new Palco(Estante, p);
        palco.Dizer("tchau");
        var vistos = new HashSet<uint>();
        for (var i = 0; i < 40; i++)
        {
            palco.Calar(50);
            vistos.Add(palco.Ver().Meio);
        }
        Assert.Subset(vistos, Enumerable.Range(1, 4).Select(i => 0xFF000000 | (uint)(0x202020 * i)).ToHashSet());
        palco.Calar(60000);
        Assert.Equal(r.Id, palco.Modulo.Desenho().Expressao);
        palco.Dizer("voltar");
        palco.Calar(500);
        Assert.Equal((null, Cores[Visema.Fechada]), (palco.Modulo.Desenho().Expressao, palco.Ver().Meio));
        palco.Dizer("tchau");
        palco.Calar(500);
        Assert.NotEqual(Cores[Visema.Fechada], palco.Ver().Meio);
        palco.Modulo.Cancelar(); // o botão "Parar reação"
        palco.Calar(500);
        Assert.Equal(Cores[Visema.Fechada], palco.Ver().Meio);
    }

    [Fact]
    public void RepetirNoIntervaloNaoRecomecaENoMeioDaFraseNaoVale()
    {
        var p = Com(Lila(), Obrigado with { Intervalo = 5 }, out var r);
        using var palco = new Palco(Estante, p);
        palco.Dizer("obrigado", sozinha: false);
        Assert.Null(palco.Modulo.Desenho().Expressao);
        palco.Dizer("obrigado");
        palco.Calar(2000);
        palco.Dizer("obrigado"); // dentro dos 5 s: não estica os 3 s
        palco.Calar(1500);
        Assert.Null(palco.Modulo.Desenho().Expressao);
        palco.Calar(2000);
        palco.Dizer("obrigado");
        Assert.Equal(r.Id, palco.Modulo.Desenho().Expressao);
        // Sem a opção, vale no meio da frase, com a certeza pedida.
        p = Reacoes.Aplicar(Estante, p, ref r, Reacoes.Ler(Estante, p, r) with { Sozinha = false, Confianca = 0.7f });
        using var outro = new Palco(Estante, p);
        outro.Dizer("obrigado", sozinha: false, confianca: 0.6f);
        Assert.Null(outro.Modulo.Desenho().Expressao);
        outro.Dizer("obrigado", sozinha: false);
        Assert.Equal(r.Id, outro.Modulo.Desenho().Expressao);
    }

    [Fact]
    public void DuasReacoesNoMesmoLugarSeguemAPrioridade()
    {
        var p = Lila();
        OpcoesDaReacao Inteira(string palavra, uint cor, int prioridade) =>
            new() { Nome = palavra, Palavra = palavra, Lugar = LugarDaReacao.Inteiro, Prioridade = prioridade, Quadros = [new(Arquivo($"{palavra}.png", cor))], Segundos = 2, Intervalo = 0 };
        p = Com(p, Inteira("festa", 0xFF111122, 5), out _);
        p = Com(p, Inteira("sono", 0xFF333344, 0), out _);
        p = Com(p, Inteira("susto", 0xFF555566, 0), out _);
        using var palco = new Palco(Estante, p);
        void Conferir(uint cor, params string[] ditas)
        {
            foreach (var d in ditas)
            {
                palco.Dizer(d);
                palco.Falar("a", 300);
            }
            Assert.Equal(cor, palco.Ver().Canto); // a pose inteira esconde a fala
            palco.Falar("a", 2600);
            Assert.Equal(Cores[Visema.A], palco.Ver().Canto);
        }
        Conferir(0xFF111122, "festa", "sono");
        Conferir(0xFF111122, "sono", "festa");
        Conferir(0xFF555566, "sono", "susto");
        Conferir(0xFF333344, "susto", "sono");
    }

    [Fact]
    public void UmaPalavraJaUsadaNuncaERepetidaEmSilencio()
    {
        var p = ComandosProntos.Acrescentar(Lila());
        var pronto = p.Comandos.Single(c => c.Palavras[0] == "obrigado");
        var r = Nova();
        Assert.Equal(pronto.Id, Assert.Single(Reacoes.Conflitos(p, r, Obrigado with { Palavra = " Obrigado " })).Id);
        Assert.Throws<ErroDoPngTubeException>(() => Reacoes.Aplicar(Estante, p, ref r, Obrigado));
        // Editar a que já existe: a mesma expressão ganha o coração e mantém o movimento.
        var existente = Reacoes.Todas(p).Single(x => x.GatilhoId == pronto.Id);
        var lida = Reacoes.Ler(Estante, p, existente);
        Assert.Equal(("Sorriso", "obrigado", 0), (lida.Nome, lida.Palavra, lida.Quadros.Length));
        var editado = Reacoes.Aplicar(Estante, p, ref existente, lida with { Quadros = [new(FiguraNoMeio())] });
        Assert.Equal((p.Comandos.Length, p.Expressoes.Length), (editado.Comandos.Length, editado.Expressoes.Length));
        Assert.NotEmpty(editado.Expressoes.Achar(existente.Id)!.Movimentos);
        Assert.Single(editado.Expressoes.Achar(existente.Id)!.Trocas);
        // Ou, com a pessoa aceitando, a antiga fica desligada, não apagada.
        var trocado = Reacoes.Aplicar(Estante, p, ref r, Obrigado, desligarOutros: true);
        Assert.False(trocado.Comandos.Achar(pronto.Id)!.Ligado);
        Assert.Equal(r.GatilhoId, Assert.Single(trocado.Comandos, c => c.Ligado && c.Palavras[0] == "obrigado").Id);
        Assert.Empty(Reacoes.Conflitos(trocado, r, Obrigado));
        // Parecida só avisa. E duas reações podem terminar com a mesma palavra.
        Assert.Equal(("obrigada", "obrigado"), Reacoes.Parecida(p, Nova(), Obrigado with { Palavra = "obrigada" }));
        p = Com(p, Obrigado with { Palavra = "tchau", Encerrar = "voltar" }, out _);
        p = Com(p, Obrigado with { Palavra = "saudade", Encerrar = "voltar" }, out _);
        Assert.Equal(2, Reacoes.Conflitos(p, Nova(), Obrigado with { Palavra = "voltar" }).Count(c => c.Nome.StartsWith("Encerrar")));
        Assert.Throws<ErroDoPngTubeException>(() => Com(p, Obrigado with { Palavra = "festa", Encerrar = "Festa" }, out _));
    }

    [Fact]
    public void RemoverSoTiraAReacao()
    {
        var antes = Lila();
        var p = Com(Com(antes, Obrigado, out var a), Obrigado with { Nome = "Festa", Palavra = "festa", Encerrar = "chega", Quadros = [new(FiguraNoMeio("festa.png", 0xFF00FF77))] }, out var b);
        Assert.Equal(3, p.Camadas.Length);
        // Outro comando passa a mostrar a mesma expressão.
        p = p with { Comandos = p.Comandos.Add(new Comando { Id = "gritar", Nome = "Gritar", Gatilho = Gatilho.Volume, Limite = -8, Expressoes = [a.Id] }) };
        var sem = Reacoes.Remover(p, a);
        Assert.NotNull(sem.Expressoes.Achar(a.Id));
        Assert.Equal([a.Id], sem.Comandos.Achar("gritar")!.Expressoes.AsEnumerable());
        Assert.Null(sem.Comandos.Achar(a.GatilhoId));
        sem = Reacoes.Remover(sem, b);
        Assert.Equal([a.Id], sem.Expressoes.Select(e => e.Id));
        Assert.Equal("gritar", Assert.Single(sem.Comandos).Id);
        Assert.Equal(p.Imagens.Length, sem.Imagens.Length);
        Assert.Equal(antes.Camadas[0].Boca, sem.Camadas[0].Boca);
        Assert.All(p.Imagens, i => Assert.True(File.Exists(Estante.CaminhoDe(p.Id, i))));
        // Tirar uma reação que usa um comando pronto não apaga a expressão dele.
        var prontos = ComandosProntos.Acrescentar(antes);
        Assert.Equal(prontos.Expressoes.Length, Reacoes.Remover(prontos, Reacoes.Todas(prontos)[0]).Expressoes.Length);
        // Desligar guarda tudo.
        var desligada = Reacoes.Ligar(p, b, false);
        using var palco = new Palco(Estante, desligada);
        palco.Dizer("festa");
        Assert.Null(palco.Modulo.Desenho().Expressao);
        Assert.False(Reacoes.Ler(Estante, desligada, b).Ligada);
    }

    [Fact]
    public void EditarUmaReacaoMantemOsIdsENaoMexeNoQueEDeOutros()
    {
        var p = Com(Lila(), Obrigado, out var r);
        var antes = r;
        var lida = Reacoes.Ler(Estante, p, r);
        Assert.Equal(JsonSerializer.Serialize(p), JsonSerializer.Serialize(Reacoes.Aplicar(Estante, p, ref r, lida)));
        var nova = Reacoes.Aplicar(Estante, p, ref r, lida with { Palavra = "valeu", Segundos = 1.5f, X = 12, Escala = 0.5f });
        Assert.Equal((antes.Id, antes.GatilhoId, antes.CamadaExtraId), (r.Id, r.GatilhoId, r.CamadaExtraId));
        Assert.Equal((p.Expressoes.Length, p.Comandos.Length, p.Camadas.Length, p.Imagens.Length), (nova.Expressoes.Length, nova.Comandos.Length, nova.Camadas.Length, nova.Imagens.Length));
        Assert.Equal((12, 0.5f), (nova.Camadas[1].X, nova.Camadas[1].Escala));
        // A imagem da boca usada também em uma reação não muda junto com ela.
        var boca = p.Camadas[0].Boca[Visema.A];
        var comum = new ReacaoRapida { AnimacaoId = boca };
        var usa = Reacoes.Aplicar(Estante, p, ref comum, new() { Palavra = "festa", Lugar = LugarDaReacao.Inteiro, Quadros = [new(FiguraNoMeio())] });
        Assert.NotEqual(boca, comum.AnimacaoId);
        Assert.Equal(p.Animacoes.Achar(boca)!.Imagens.AsEnumerable(), usa.Animacoes.Achar(boca)!.Imagens);
        // Quadros de tamanhos diferentes são recusados pelo nome.
        var r2 = Nova();
        Assert.Contains("grande.png", Assert.Throws<ErroDoPngTubeException>(() =>
            Reacoes.Aplicar(Estante, p, ref r2, new() { Palavra = "festa", Quadros = [new(FiguraNoMeio()), new(Arquivo("grande.png", Coracao, 80))] })).Message);
    }

    [Fact]
    public async Task CancelarUmaEdicaoDeixaTudoComoEstava()
    {
        _oficina.Criar(Com(Lila(), Obrigado, out _));
        var salvo = _oficina.Atual!;
        var pasta = Path.Combine(Estante.Pasta, salvo.Id);
        Dictionary<string, string> Fotografar() => Directory.EnumerateFiles(pasta, "*", SearchOption.AllDirectories).ToDictionary(f => f, f => Convert.ToHexString(File.ReadAllBytes(f)));
        var antes = Fotografar();
        using (var e = new EdicaoDoPersonagem(_oficina, salvo))
        {
            e.Boca.Por(Visema.A, Arquivo("nova.png", 0xFF654321));
            e.AplicarBoca();
            var r = Nova();
            e.Oficina.Mudar(p => Reacoes.Aplicar(Estante, p, ref r, Obrigado with { Palavra = "festa", Quadros = [new(FiguraNoMeio("outra.png", 0xFF00FF77))] }));
            await e.Oficina.Carregado;
            Assert.True(e.Mudou);
            Assert.NotEqual(antes.Count, Fotografar().Count);
        }
        Assert.Equal(antes, Fotografar());
        Assert.Same(salvo, _oficina.Atual);
        // Salvando, o personagem em uso muda de uma vez e o desfazer volta.
        using (var e = new EdicaoDoPersonagem(_oficina, salvo))
        {
            e.Boca.Por(Visema.A, Arquivo("nova.png", 0xFF654321));
            e.Salvar("Lila nova");
        }
        Assert.Equal("Lila nova", Estante.Abrir(salvo.Id, out _).Nome);
        Assert.All(_oficina.Atual!.Imagens, i => Assert.True(File.Exists(Estante.CaminhoDe(salvo.Id, i))));
        _oficina.Desfazer();
        Assert.Equal(salvo, _oficina.Atual);
        // Um personagem novo cancelado não deixa pasta.
        var pastas = Directory.GetDirectories(Estante.Pasta).Length;
        using (var e = new EdicaoDoPersonagem(_oficina, null))
        {
            e.Boca.Por(Visema.A, Arquivo("nova.png", 0xFF654321));
            e.AplicarBoca();
            Assert.Equal(pastas + 1, Directory.GetDirectories(Estante.Pasta).Length);
        }
        Assert.Equal(pastas, Directory.GetDirectories(Estante.Pasta).Length);
    }

    [Fact]
    public async Task APreviaDeCadaPosicaoPassaPeloCaminhoDaVoz()
    {
        using var e = new EdicaoDoPersonagem(_oficina, null);
        foreach (var v in MontagemDaBoca.Vogais) e.Boca.Por(v, Arquivo($"{v}.png", Cores[v]));
        e.AplicarBoca();
        await e.Oficina.Carregado;
        foreach (var v in MontagemDaBoca.Vogais.Reverse())
        {
            e.Oficina.SimularBoca(v);
            Assert.Equal(v, e.Oficina.BocaParada);
            var certo = false;
            for (var i = 0; i < 300 && !certo; i++)
            {
                await Task.Delay(10);
                certo = e.Oficina.Modulo.Desenho().Boca == v;
            }
            Assert.True(certo, $"a boca devia estar em {v}");
        }
        e.Oficina.Simular(false);
        Assert.Null(e.Oficina.BocaParada);
        Assert.Null(_oficina.Atual); // nada foi salvo nem mostrado
        Assert.False(e.Oficina.Modulo.Saida().Ligada);
    }

    [Fact]
    public void UmArquivoEstragadoNaoTrazReacoesSoltas()
    {
        var p = Com(Lila(), Obrigado, out var r);
        Assert.Single(p.Corrigido().ReacoesRapidas);
        Assert.Empty((p with { Expressoes = [] }).Corrigido().ReacoesRapidas);
        Assert.Empty((p with { ReacoesRapidas = default }).Corrigido().ReacoesRapidas);
        Assert.Empty((p with { ReacoesRapidas = [null!, r with { GatilhoId = "../x" }, r with { Id = "" }] }).Corrigido().ReacoesRapidas);
        Assert.Single((p with { ReacoesRapidas = [r, r] }).Corrigido().ReacoesRapidas);
    }

    // --- A tecla e o botão ---

    [Fact]
    public async Task UmaReacaoPodeTerSoATecla()
    {
        const int F2 = 0x71;
        var semPalavra = Obrigado with { Palavra = "" };
        Assert.Contains("tecla", Assert.Throws<ErroDoPngTubeException>(() => Com(Lila(), semPalavra, out _)).Message);
        Assert.Contains("nome", Assert.Throws<ErroDoPngTubeException>(() => Com(Lila(), semPalavra with { Nome = "", Tecla = F2 }, out _)).Message);
        var p = Com(Lila(), semPalavra with { Tecla = F2 }, out var r);
        Assert.Empty(p.Comandos);
        Assert.Equal((F2, ""), (Reacoes.Ler(Estante, p, r).Tecla, Reacoes.Ler(Estante, p, r).Palavra));
        // Ganhar uma palavra depois e perdê-la de novo não deixa comando sobrando nem tira a tecla.
        var lida = Reacoes.Ler(Estante, p, r);
        var com = Reacoes.Aplicar(Estante, p, ref r, lida with { Palavra = "obrigado" });
        Assert.Equal(["obrigado"], Assert.Single(com.Comandos).Palavras.AsEnumerable());
        var sem = Reacoes.Aplicar(Estante, com, ref r, Reacoes.Ler(Estante, com, r) with { Palavra = "" });
        Assert.Empty(sem.Comandos);
        // Um comando que mostra mais coisas continua com as outras.
        var outra = new Expressao { Id = "outra", Nome = "Outra" };
        var junto = com with { Expressoes = com.Expressoes.Add(outra), Comandos = [com.Comandos[0] with { Expressoes = [r.Id, "outra"] }] };
        var resto = Assert.Single(Reacoes.Aplicar(Estante, junto, ref r, Reacoes.Ler(Estante, junto, r) with { Palavra = "" }).Comandos);
        Assert.Equal(["outra"], resto.Expressoes.AsEnumerable());
        Assert.Equal(["obrigado"], resto.Palavras.AsEnumerable());

        // Salva, abre e aperta.
        _oficina.Criar(sem);
        _oficina.Abrir(sem.Id);
        Assert.Equal([F2], Oficina.Teclas(_oficina.Atual).AsEnumerable());
        await _oficina.Carregado;
        async Task<AndamentoDaExpressao> Depois(bool valendo)
        {
            AndamentoDaExpressao a = default;
            // Logo depois de carregar, o módulo ainda não tem o andamento de ninguém.
            for (var i = 0; i < 100 && (!_oficina.Modulo.Andamentos().TryGetValue(r.Id, out a) || a.Valendo != valendo); i++) await Task.Delay(20);
            return a;
        }
        _oficina.Apertar(F2);
        Assert.True((await Depois(true)).DoBotao);
        _oficina.Apertar(F2);
        Assert.False((await Depois(false)).Valendo);
        _oficina.Apertar(F2);
        Assert.True((await Depois(true)).DoBotao);
        // Preferir que ela saia sozinha solta a que tinha ficado; daí em diante vale a duração.
        _oficina.Aplicar(new() { UsarPlaca = false, NoObs = false, ReacaoFica = false });
        Assert.False((await Depois(false)).Valendo);
        _oficina.Apertar(F2);
        Assert.False((await Depois(true)).DoBotao);
    }
}
