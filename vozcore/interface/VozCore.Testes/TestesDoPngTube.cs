using VozCore.Nucleo;
using VozCore.PngTube;
using Xunit;

namespace VozCore.Testes;

/// <summary>O motor e o módulo visual de verdade, com sons gerados por fórmula no lugar do microfone.</summary>
public sealed class TestesDoPngTube : IDisposable
{
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore").FullName;
    private readonly BancoDeVoz _banco;
    private readonly SessaoDeVoz _sessao;

    public TestesDoPngTube()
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

    private static Quadro Q(bool voz, float volume, float f0, Entonacao entonacao, Fonema? som, bool pausa = false) => new(
        0, volume, volume, Saturacao.Nenhuma, 0, voz, false, null,
        new Analise(0, 0, f0, 0, 0, [], [], 0, 0, 0, 12.5f, entonacao, voz ? Som.Vozeado : Som.Silencio, 0, pausa, 0, []), null) { Palpite = som, ConfiancaDoPalpite = 0.8f };

    [Fact]
    public void TodosOsEventosDoMotorAtravessamAFronteira()
    {
        using var modulo = new ModuloVisual(0);
        // O som mais comprido em bytes precisa caber.
        foreach (var som in Fonema.Todos.Skip(1))
        {
            modulo.Publicar(new Leitura([Q(true, -21.5f, 182, Entonacao.Subindo, som)],
                [new FonemaOuvido(som, 0, 80, null, null, 0.75f, false)], []));
            modulo.Avancar(10);
            Assert.Equal((som.Simbolo, som.Simbolo), (modulo.Voz().Som, modulo.Voz().SomConfirmado));
        }
        var item = new Item(41, 1, TipoDeItem.Palavra, "Bom dia", "Bom dia", 0);
        modulo.Publicar(new Leitura([], [new FonemaOuvido(Fonema.Todos[1], 0, 80, null, null, 0.2f, true)], [(new PalavraOuvida(41, 0, 500, 0.9f, null), item)]));
        modulo.Avancar(0);
        var v = modulo.Voz();
        Assert.True(v is { Ativa: true, Falando: true, Silencio: false, Entonacao: Entonacao.Subindo, Palavra: "Bom dia", Palavras: 1 });
        Assert.Equal((-21.5f, 182f, 12.5f, 0.75f, 0.9f), (v.VolumeDbfs, v.FrequenciaHz, v.InclinacaoStS, v.ConfiancaDoSom, v.ConfiancaDaPalavra));
        Assert.Equal(Fonema.Todos[^1].Simbolo, v.SomConfirmado); // o rejeitado não entrou
        modulo.Publicar(new Leitura([Q(false, -70, 0, Entonacao.Indefinida, null, true)], [], []));
        modulo.Avancar(10);
        Assert.True(modulo.Voz() is { Falando: false, Silencio: true, Som: "" });
    }

    [Fact]
    public async Task OPersonagemRecebeTudoOQueAAnaliseLeSemSegundaCaptura()
    {
        using var modulo = new ModuloVisual(60);
        var lidos = 0;
        var destinos = new Distribuidor([modulo]);
        _sessao.Leu += l =>
        {
            lidos += l.Quadros.Count;
            destinos.Publicar(l, out var falhas);
            Assert.Empty(falhas);
        };
        _sessao.Reproduzir([.. TestesDosPerfis.Som(140), .. new float[8000]]);
        var falou = false;
        // Em uma thread própria: com os outros testes rodando junto, a comum pode demorar mais que a fala.
        await Task.Factory.StartNew(() =>
        {
            while (_sessao.Ligada)
            {
                falou |= modulo.Voz() is { Falando: true, FrequenciaHz: > 130 and < 150 };
                Thread.Sleep(10);
            }
        }, TaskCreationOptions.LongRunning);
        await Task.Delay(100);
        var v = modulo.Voz();
        Assert.True(falou);
        Assert.True(lidos > 100);
        Assert.Equal((lidos, 0), (v.Quadros, v.Descartados));
        await Task.Delay(600);
        Assert.False(modulo.Voz().Ativa);
    }

    [Fact]
    public void PalavraValePeloTextoENaoPeloPerfil()
    {
        using var modulo = new ModuloVisual(0);
        Assert.Equal(modulo.Numero("Vitória"), modulo.Numero(" vitória "));
        Assert.NotEqual(modulo.Numero("Vitória"), modulo.Numero("Socorro"));
    }

    [Fact]
    public async Task DesligarNoMeioDaLeituraNaoDerrubaAAnalise()
    {
        var modulo = new ModuloVisual(60);
        var leitura = new Leitura([Q(true, -20, 140, Entonacao.Estavel, null)], [], []);
        var publicando = Task.Run(() => { for (var i = 0; i < 20000; i++) modulo.Publicar(leitura); });
        await Task.Delay(2);
        modulo.Dispose();
        await publicando;
        modulo.Publicar(leitura);
    }
}
