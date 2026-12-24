using VozCore.Nucleo;
using Xunit;

namespace VozCore.Testes;

/// <summary>Sons gerados por fórmula passam pelo motor de verdade, no lugar do microfone.</summary>
public sealed class TestesDaSessao : IDisposable
{
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore").FullName;
    private readonly BancoDeVoz _banco;
    private readonly SessaoDeVoz _sessao;

    public TestesDaSessao()
    {
        _banco = new(Path.Combine(_pasta, "perfis.db"), new TestesDosPerfis.ProtecaoDeTeste(3));
        _sessao = new(_banco, Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
    }

    public void Dispose()
    {
        _sessao.Dispose();
        _banco.Dispose();
        Directory.Delete(_pasta, true);
    }

    [Fact]
    public async Task GravaUmaAmostraEParaQuandoAPessoaSeCala()
    {
        var lidos = 0;
        _sessao.Leu += l => lidos += l.Quadros.Count;
        Assert.Throws<InvalidOperationException>(() => { _ = _sessao.Gravar(default); });
        var perfil = _banco.CriarPerfil("Ana");
        _sessao.UsarPerfil(perfil);
        var item = _banco.CriarItem(perfil.Id, TipoDeItem.Vogal, "a");
        _sessao.Reproduzir([.. TestesDosPerfis.Som(140), .. new float[16000]]);
        var audio = await _sessao.Gravar(default).WaitAsync(TimeSpan.FromSeconds(10));
        // 0,5 s de silêncio, 0,5 s de som, a folga do detector e 0,6 s calado.
        Assert.InRange(audio.Length, 1.5 * 16000, 2.1 * 16000);
        Assert.Equal(ProblemaDaGravacao.Nenhum, _sessao.Adicionar(item, audio).Problemas);
        _sessao.Atualizar(item);
        Assert.Single(_banco.Amostras(item.Id));

        var painel = new Painel();
        _sessao.Copiar(painel);
        Assert.InRange(painel.Total, 100, 250);
        Assert.True(painel.Voz[90] && !painel.Voz[20]);
        Assert.Equal(140f, painel.F0Hz[80], 3f);
        Assert.Null(painel.LatenciaMs);
        _sessao.Encerrar();
        Assert.False(_sessao.Ligada);
        Assert.InRange(lidos, 100, 250);
    }

    [Fact]
    public async Task DepoisDeUmErroDaParaLigarDeNovo()
    {
        var falhou = new TaskCompletionSource<Exception>(TaskCreationOptions.RunContinuationsAsynchronously);
        _sessao.Falhou += falhou.SetResult;
        var quebrar = true;
        _sessao.Leu += _ => { if (quebrar) throw new InvalidDataException("erro de propósito"); };
        _sessao.Reproduzir(new float[160000]);
        Assert.IsType<InvalidDataException>(await falhou.Task.WaitAsync(TimeSpan.FromSeconds(5)));
        Assert.False(_sessao.Ligada);
        quebrar = false;
        _sessao.Reproduzir(new float[8000]);
        Assert.True(_sessao.Ligada);
    }

    [Theory]
    [InlineData(1)] // curta demais para o modelo
    [InlineData(40)]
    public void UmItemEstragadoNaoImpedeOPerfilDeAbrir(int quadros)
    {
        var perfil = _banco.CriarPerfil("Ana");
        var bom = _banco.CriarItem(perfil.Id, TipoDeItem.Palavra, "computador");
        var ruim = _banco.CriarItem(perfil.Id, TipoDeItem.Palavra, "tartaruga");
        // O que um arquivo importado ou danificado pode trazer.
        _banco.GuardarAmostra(ruim, new Avaliacao(0, 0, 100, -20, 30, [.. Enumerable.Repeat(1e30f, quadros * 13)]), []);
        _sessao.UsarPerfil(perfil);
        Assert.Equal(perfil.Id, _sessao.Perfil?.Id);
        _sessao.UsarPerfil(perfil); // o que ficou guardado também precisa abrir
        _sessao.Atualizar(bom);
        Assert.Contains("tartaruga", _sessao.Aviso);
    }

    [Fact]
    public async Task EncerrarCancelaAGravacao()
    {
        _sessao.Reproduzir(new float[160000]);
        var gravacao = _sessao.Gravar(default);
        Assert.Throws<InvalidOperationException>(() => { _ = _sessao.Gravar(default); });
        _sessao.Encerrar();
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => gravacao);
        _sessao.Encerrar();
    }

    [Fact]
    public void PainelCopiaSoONovoSemPerderNada()
    {
        var (origem, copia) = (new Painel(), new Painel());
        var espectro = new float[128];
        for (var i = 0; i < 2500; i++)
        {
            espectro[0] = i;
            origem.Acrescentar(new Quadro((ulong)i, i, 0, 0, 0, true, false, null, new Analise(-i, i, i, 0, 0, [], [], 0, 0, 0, 0,
                0, 0, 0, false, 0, espectro), null));
            if (i % 7 == 0 || i is > 1000 and < 1100) origem.CopiarPara(copia);
        }
        origem.CopiarPara(copia);
        Assert.Equal(origem.Total, copia.Total);
        Assert.Equal(origem.OndaMax, copia.OndaMax);
        Assert.Equal(origem.Espectro, copia.Espectro);
        Assert.Equal(2499f, copia.RmsDbfs[copia.Posicao(0)]);
        Assert.Equal(1500f, copia.RmsDbfs[copia.Posicao(999)]);
        origem.Limpar();
        origem.CopiarPara(copia);
        Assert.Equal(0, copia.Preenchidos);
    }

    private static string Json(Configuracao c) => System.Text.Json.JsonSerializer.Serialize(c);

    [Fact]
    public void ConfiguracaoEstragadaVoltaAoPadrao()
    {
        var arquivo = Path.Combine(_pasta, "config", "configuracao.json");
        Assert.Equal(Json(new()), Json(Configuracao.Ler(arquivo)));
        var c = new Configuracao { Microfone = "x", SensibilidadeDb = 6, Perfil = 3, Obs = new() { Acoes = [new(4, TipoDeAcao.TrocarCena, "Jogo")] } };
        c.Guardar(arquivo);
        c.Guardar(arquivo);
        Assert.Equal(Json(c), Json(Configuracao.Ler(arquivo)));
        File.WriteAllText(arquivo, """{"SensibilidadeDb": 900, "AtualizacoesPorSegundo": 0, "Filtro": 77}""");
        Assert.Equal((40f, 5, Filtro.Graves), (Configuracao.Ler(arquivo).SensibilidadeDb,
            Configuracao.Ler(arquivo).AtualizacoesPorSegundo, Configuracao.Ler(arquivo).Filtro));
        File.WriteAllText(arquivo, "{");
        Assert.Equal(Json(new()), Json(Configuracao.Ler(arquivo)));
    }

    [Fact]
    public void ORitmoAutomaticoBaixaNoApertoENaoFicaIndoEVoltando()
    {
        var r = new RitmoAutomatico(4);
        Assert.Equal((30, false), (r.Desenhos, r.Leve));
        for (var i = 0; i < 3; i++) Assert.False(r.Medir(95, 20, 30)); // um pico curto não muda nada
        Assert.False(r.Medir(50, 20, 30));
        for (var i = 0; i < 8; i++) r.Medir(95, 20, r.Desenhos);
        Assert.Equal((10, true), (r.Desenhos, r.Leve));
        for (var i = 0; i < 100; i++) Assert.False(r.Medir(70, 20, 10)); // meio-termo: fica como está

        // Folga só no modo leve: sobe, aperta, desce, e cada nova tentativa demora mais.
        var mudancas = 0;
        for (var i = 0; i < 3600; i++) mudancas += r.Medir(r.Leve ? 40 : 95, 20, r.Desenhos) ? 1 : 0;
        Assert.InRange(mudancas, 2, 24);
        for (var i = 0; i < 1300; i++) r.Medir(20, 10, r.Desenhos);
        Assert.Equal(30, r.Desenhos);
        for (var i = 0; i < 4; i++) r.Medir(20, 10, 5); // a janela não acompanha
        Assert.Equal(15, r.Desenhos);
        Assert.True(new RitmoAutomatico(2).Leve);
    }
}
