using VozCore.Nucleo;
using VozCore.PngTube;
using Xunit;

namespace VozCore.Testes;

/// <summary>A palavra escolhida dentro da expressão, os nomes que mudam e a gravação seguida.</summary>
public sealed class TestesDasPalavras : IDisposable
{
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore-palavras-").FullName;
    private string Personagens => Path.Combine(_pasta, "personagens");

    public void Dispose() => Directory.Delete(_pasta, true);

    private static Personagem Com(params string[] expressoes) => Personagem.Novo("Lila") with { Comandos = [], Expressoes = [.. expressoes.Select(e => new Expressao { Id = e, Nome = e.ToUpperInvariant() })] };

    // --- Escolher a palavra na expressão ---

    [Fact]
    public void EscolherAPalavraBastaParaElaChamarAExpressao()
    {
        var p = PalavrasDaExpressao.Ligar(Com("feliz"), "feliz", "  boa   noite ");
        var c = Assert.Single(PalavrasDaExpressao.De(p, "feliz"));
        Assert.Equal(["boa noite"], c.Palavras.AsEnumerable());
        Assert.True(c is { Ligado: true, SoSozinha: true, Gatilho: Gatilho.Palavra, Acao: AcaoDoComando.Ativar });
        Assert.Same(p, PalavrasDaExpressao.Ligar(p, "feliz", "Boa Noite")); // de novo não repete
        Assert.Equal(["boa noite"], Citados.Palavras(p, null).AsEnumerable());
    }

    [Fact]
    public void UmaExpressaoAceitaVariasPalavras()
    {
        var p = PalavrasDaExpressao.Ligar(PalavrasDaExpressao.Ligar(Com("feliz"), "feliz", "alegria"), "feliz", "felicidade");
        Assert.Equal(2, PalavrasDaExpressao.De(p, "feliz").Length);
        p = PalavrasDaExpressao.Tirar(p, "feliz", PalavrasDaExpressao.De(p, "feliz")[0].Id);
        Assert.Equal("felicidade", Assert.Single(p.Comandos).Palavras[0]);
    }

    [Fact]
    public void APalavraOcupadaSoMudaDeLugarComPermissao()
    {
        var p = PalavrasDaExpressao.Ligar(Com("feliz", "triste"), "feliz", "surpresa");
        Assert.Equal("FELIZ", PalavrasDaExpressao.Faz(p, PalavrasDaExpressao.Dono(p, "triste", "Surpresa")!));
        Assert.Contains("FELIZ", Assert.Throws<ErroDoPngTubeException>(() => PalavrasDaExpressao.Ligar(p, "triste", "surpresa")).Message);
        p = PalavrasDaExpressao.Ligar(p, "triste", "surpresa", desligarOutros: true);
        Assert.False(Assert.Single(PalavrasDaExpressao.De(p, "feliz")).Ligado); // fica guardado
        Assert.True(Assert.Single(PalavrasDaExpressao.De(p, "triste")).Ligado);
        Assert.Null(PalavrasDaExpressao.Dono(p, "triste", "surpresa"));
    }

    [Fact]
    public void ReligarDevolveAPalavraEDesligaQuemFicouComEla()
    {
        var p = PalavrasDaExpressao.Ligar(Com("feliz", "triste"), "feliz", "surpresa");
        p = PalavrasDaExpressao.Ligar(p, "triste", "surpresa", desligarOutros: true);
        var velho = PalavrasDaExpressao.De(p, "feliz")[0].Id;
        Assert.Equal("TRISTE", PalavrasDaExpressao.Faz(p, PalavrasDaExpressao.Repetido(p, velho)!));
        p = PalavrasDaExpressao.Religar(p, velho);
        Assert.True(PalavrasDaExpressao.De(p, "feliz")[0].Ligado);
        Assert.False(PalavrasDaExpressao.De(p, "triste")[0].Ligado);
        Assert.Null(PalavrasDaExpressao.Repetido(p, velho));
        // Uma combinação que só começa igual não briga com ela.
        p = p with { Comandos = p.Comandos.Add(new Comando { Id = "dupla", Palavras = ["surpresa", "boa"] }) };
        Assert.Null(PalavrasDaExpressao.Repetido(p, velho));
        Assert.Same(p, PalavrasDaExpressao.Religar(p, "nenhum"));
    }

    [Fact]
    public void APalavraQueEncerraNaoChama()
    {
        var p = PalavrasDaExpressao.Ligar(Com("feliz", "triste"), "feliz", "alegria");
        p = p with { Comandos = [p.Comandos[0] with { Encerrar = "chega" }] };
        Assert.Throws<ErroDoPngTubeException>(() => PalavrasDaExpressao.Ligar(p, "feliz", "chega"));
        Assert.Throws<ErroDoPngTubeException>(() => PalavrasDaExpressao.Ligar(p, "triste", "chega", desligarOutros: true));
    }

    [Fact]
    public void EntradasRuinsSaoRecusadas()
    {
        Assert.Throws<ErroDoPngTubeException>(() => PalavrasDaExpressao.Ligar(Com("feliz"), "feliz", "  "));
        Assert.Throws<ErroDoPngTubeException>(() => PalavrasDaExpressao.Ligar(Com("feliz"), "sumiu", "oi"));
        var p = Com("feliz");
        Assert.Same(p, PalavrasDaExpressao.Tirar(p, "feliz", "nenhum"));
    }

    [Fact]
    public void TirarDeUmComandoDeDuasExpressoesDeixaAOutra()
    {
        var p = PalavrasDaExpressao.Ligar(Com("feliz", "brilho"), "feliz", "festa");
        p = p with { Comandos = [p.Comandos[0] with { Expressoes = ["feliz", "brilho"] }] };
        p = PalavrasDaExpressao.Tirar(p, "feliz", p.Comandos[0].Id);
        Assert.Equal(["brilho"], Assert.Single(p.Comandos).Expressoes.AsEnumerable());
    }

    [Fact]
    public void ComandosQueNaoMostramAExpressaoNaoSaoDela()
    {
        var p = Com("feliz") with
        {
            Comandos = [new() { Id = "a", Palavras = ["um"], Acao = AcaoDoComando.Alternar, Expressoes = ["feliz"] }, new() { Id = "b", Palavras = ["dois"], Acao = AcaoDoComando.Piscar },
                new() { Id = "c", Palavras = ["três"], Expressoes = ["outra"] }, new() { Id = "d", Gatilho = Gatilho.Volume, Expressoes = ["feliz"] }],
        };
        Assert.Equal("a", Assert.Single(PalavrasDaExpressao.De(p, "feliz")).Id);
    }

    // --- Mudar nomes ---

    private static Condicao Quando(string palavra) => new() { Tipo = TipoDeCondicao.Palavra, Palavra = palavra };

    [Fact]
    public void MudarONomeDaPalavraMudaTudoQueACita()
    {
        var p = Com("feliz") with { Comandos = [new() { Id = "a", Palavras = ["Oi", "gente"], Encerrar = "OI", Condicao = Quando("oi"), Expressoes = ["feliz"] }, new() { Id = "b", Palavras = ["oitavo"] }] };
        p = p with { Expressoes = [p.Expressoes[0] with { Comecar = new() { Tipo = TipoDeCondicao.Todas, Filhas = [Quando("oi"), Quando("tchau")] }, Terminar = Quando("oi") }] };
        var novo = Citados.RenomearPalavra(p, "oi", "olá", "Ruty");
        Assert.Equal(["olá", "gente"], novo.Comandos[0].Palavras.AsEnumerable());
        Assert.Equal(("olá", "olá"), (novo.Comandos[0].Encerrar, novo.Comandos[0].Condicao!.Palavra));
        Assert.Equal(["oitavo"], novo.Comandos[1].Palavras.AsEnumerable());
        Assert.Equal(["olá", "tchau"], novo.Expressoes[0].Comecar!.Filhas.Select(f => f.Palavra));
        Assert.Equal("olá", novo.Expressoes[0].Terminar!.Palavra);
        Assert.Same(novo, Citados.RenomearPalavra(novo, "oi", "olá", "Ruty"));
    }

    [Fact]
    public void AMudancaDeUmPerfilNaoMexeNoComandoDeOutro()
    {
        var p = Com() with { Comandos = [new() { Id = "a", Palavras = ["oi"], Perfil = "Ana" }, new() { Id = "b", Palavras = ["oi"], Perfil = "ruty" }] };
        p = Citados.RenomearPalavra(p, "oi", "olá", "Ruty");
        Assert.Equal(["oi", "olá"], p.Comandos.Select(c => c.Palavras[0]));
        Assert.Equal(["olá"], Citados.Palavras(p, "Ruty").AsEnumerable());
        p = Citados.RenomearPerfil(p, "Ana", "Ana Clara");
        Assert.Equal(["Ana Clara", "ruty"], p.Comandos.Select(c => c.Perfil));
        Assert.Same(p, Citados.RenomearPerfil(p, "Ana", "Bia"));
    }

    [Fact]
    public void ONomeNovoChegaATodosOsPersonagensEDesfazerNaoTrazOVelho()
    {
        var estante = new Estante(Personagens);
        Personagem Um(string nome) => PalavrasDaExpressao.Ligar(Com("feliz") with { Id = Personagem.NovoId(), Nome = nome }, "feliz", "oi");
        var (outro, sem) = (Um("Outro"), Com("feliz") with { Id = Personagem.NovoId(), Nome = "Sem palavras" });
        estante.Salvar(outro);
        estante.Salvar(sem);
        estante.SalvarRascunho(outro with { Nome = "Outro, por salvar" });
        var ruim = Um("Estragado");
        estante.Salvar(ruim);
        var arquivo = Directory.GetFiles(Personagens, "*", SearchOption.AllDirectories).First(a => a.Contains(ruim.Id) && a.EndsWith(".json", StringComparison.Ordinal));
        using (var oficina = new Oficina(Personagens, new() { UsarPlaca = false, NoObs = false }))
        {
            var emUso = Um("Em uso");
            oficina.Estante.Salvar(emUso);
            oficina.Abrir(emUso.Id);
            oficina.Mudar(p => p with { Nome = "Mudei" });
            foreach (var a in Directory.GetFiles(Path.GetDirectoryName(arquivo)!, "*.json*", SearchOption.AllDirectories)) File.WriteAllText(a, "{");
            var falhas = oficina.MudarEmTodos(p => Citados.RenomearPalavra(p, "oi", "olá", null));
            Assert.True(falhas.Count <= 1); // o estragado pode nem aparecer na lista
            Assert.Equal(("Mudei", "olá"), (oficina.Atual!.Nome, oficina.Atual.Comandos[0].Palavras[0]));
            oficina.Desfazer();
            Assert.Equal(("Em uso", "olá"), (oficina.Atual!.Nome, oficina.Atual.Comandos[0].Palavras[0]));
        }
        Assert.Equal("olá", estante.Abrir(outro.Id, out _).Comandos[0].Palavras[0]);
        Assert.Empty(estante.Abrir(sem.Id, out _).Comandos);
        var r = Assert.Single(estante.Rascunhos());
        Assert.Equal(("Outro, por salvar", "olá"), (r.Personagem.Nome, r.Personagem.Comandos[0].Palavras[0]));
    }

    // --- Gravar uma depois da outra ---

    private static readonly Avaliacao Boa = new(default, 0, 500, -20, 30, new float[1]), Ruim = Boa with { Amostra = null }, Separada = Boa with { Separada = "Diferente das outras." };

    private static async Task<(GravacaoSeguida.Resultado R, List<GravacaoSeguida.Passo> Passos, List<float[]> Audios)> Gravar(int boas, params Avaliacao[] notas)
    {
        var (passos, audios, fila) = (new List<GravacaoSeguida.Passo>(), new List<float[]>(), new Queue<Avaliacao>(notas));
        var r = await GravacaoSeguida.Fazer(boas, 5, () =>
        {
            audios.Add([1f, 2f]);
            return Task.FromResult(audios[^1]);
        }, _ => Task.FromResult(fila.Dequeue()), passos.Add);
        Assert.Empty(fila);
        return (r, passos, audios);
    }

    [Fact]
    public async Task UmToqueGravaAteCompletarESoContaAsBoas()
    {
        var (r, passos, audios) = await Gravar(2, Boa, Ruim, Separada, Boa, Ruim, Boa);
        Assert.Equal(new(3, null), r);
        Assert.Equal([3, 4, 4, 4, 5, 5], passos.Select(p => p.Numero));
        Assert.All(passos, p => Assert.Equal(5, p.Meta));
        Assert.Same(Separada, passos[3].Anterior);
        Assert.All(audios, a => Assert.All(a, x => Assert.Equal(0, x))); // a voz não fica na memória
    }

    [Fact]
    public async Task QuemJaTemTodasGravaMaisUma() => Assert.Equal(1, (await Gravar(5, Boa)).R.Guardadas);

    [Fact]
    public async Task TresRuinsSeguidasParam()
    {
        var (r, _, _) = await Gravar(0, Boa, Ruim, Ruim, Separada);
        Assert.Equal(new(1, Separada), r);
    }

    [Fact]
    public async Task PararNoMeioNaoPerdeAsFeitas()
    {
        var guardadas = 0;
        await Assert.ThrowsAsync<TaskCanceledException>(() => GravacaoSeguida.Fazer(0, 5, () => guardadas == 2 ? Task.FromCanceled<float[]>(new(true)) : Task.FromResult(new float[1]),
            _ => Task.FromResult(Boa).ContinueWith(t => { guardadas++; return t.Result; }, TaskScheduler.Default), _ => { }));
        Assert.Equal(2, guardadas);
    }
}
