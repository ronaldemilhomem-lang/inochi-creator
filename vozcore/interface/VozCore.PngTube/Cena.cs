using System.Buffers;
using System.Text.Json;

namespace VozCore.PngTube;

/// <summary>Traduz o personagem do editor para o que o módulo em C++ anima: posições em listas no lugar de Ids.</summary>
internal static class Cena
{
    /// <param name="numeroDaPalavra">O número que <see cref="ModuloVisual"/> dá a cada texto.</param>
    /// <param name="comandos">Quais comandos entraram, na ordem do módulo.</param>
    public static byte[] Montar(Personagem p, string pastaDasImagens, Func<string, uint> numeroDaPalavra, out List<string> comandos)
    {
        var imagens = Posicoes(p.Imagens);
        var animacoes = Posicoes(p.Animacoes);
        var camadas = Posicoes(p.Camadas);
        var expressoes = Posicoes(p.Expressoes);
        int Onde(Dictionary<string, int> em, string? id) => id is not null && em.TryGetValue(id, out var i) ? i : -1;

        var saida = new ArrayBufferWriter<byte>();
        using var j = new Utf8JsonWriter(saida);
        j.WriteStartObject();
        j.WriteNumber("largura", p.Largura);
        j.WriteNumber("altura", p.Altura);

        j.WriteStartArray("imagens");
        foreach (var i in p.Imagens)
        {
            j.WriteStartObject();
            j.WriteString("arquivo", Path.Combine(pastaDasImagens, i.Arquivo));
            j.WriteNumber("largura", i.Largura);
            j.WriteNumber("altura", i.Altura);
            j.WriteNumber("alinharX", i.AlinharX);
            j.WriteNumber("alinharY", i.AlinharY);
            j.WriteNumber("x", i.X);
            j.WriteNumber("y", i.Y);
            j.WriteNumber("escala", i.Escala);
            j.WriteNumber("rotacao", i.Rotacao);
            j.WriteBoolean("espelhar", i.Espelhar);
            Cor(j, "tirarCor", i.TirarCor);
            j.WriteNumber("tolerancia", i.Tolerancia);
            j.WriteEndObject();
        }
        j.WriteEndArray();

        j.WriteStartArray("sequencias");
        foreach (var a in p.Animacoes)
        {
            j.WriteStartObject();
            Lista(j, "imagens", a.Imagens.Select(i => Onde(imagens, i)));
            j.WriteNumber("porSegundo", a.PorSegundo);
            j.WriteNumber("modo", (int)a.Repeticao);
            j.WriteNumber("vozNaVelocidade", a.VozNaVelocidade);
            j.WriteNumber("transicao", a.TransicaoMs);
            j.WriteNumber("curva", (int)a.Curva);
            j.WriteEndObject();
        }
        j.WriteEndArray();

        j.WriteStartArray("camadas");
        foreach (var c in p.Camadas)
        {
            j.WriteStartObject();
            j.WriteNumber("pai", Onde(camadas, c.Pai));
            j.WriteBoolean("visivel", c.Visivel);
            j.WriteNumber("opacidade", c.Opacidade);
            j.WriteNumber("x", c.X);
            j.WriteNumber("y", c.Y);
            j.WriteNumber("escala", c.Escala);
            j.WriteNumber("rotacao", c.Rotacao);
            j.WriteNumber("origemX", c.OrigemX);
            j.WriteNumber("origemY", c.OrigemY);
            j.WriteNumber("mascara", Onde(camadas, c.Mascara));
            j.WriteNumber("vinculo", Onde(camadas, c.Vinculo));
            j.WriteNumber("vinculoForca", c.ForcaDoVinculo);
            j.WriteNumber("vinculoAtraso", c.AtrasoDoVinculoMs);
            j.WriteNumber("silencio", Onde(animacoes, c.Silencio));
            j.WriteNumber("fala", Onde(animacoes, c.Fala));
            j.WriteNumber("piscada", Onde(animacoes, c.Piscada));
            j.WriteNumber("piscadaFalando", Onde(animacoes, c.PiscadaFalando));
            j.WriteNumber("piscadaDe", c.PiscadaDeMs);
            j.WriteNumber("piscadaAte", c.PiscadaAteMs);
            if (c.Boca.Count > 0) Lista(j, "boca", Enum.GetValues<Visema>().Select(v => Onde(animacoes, c.Boca.GetValueOrDefault(v))));
            j.WriteStartArray("movimentos");
            foreach (var m in c.Movimentos) Movimento(j, m);
            j.WriteEndArray();
            j.WriteEndObject();
        }
        j.WriteEndArray();

        j.WriteStartArray("expressoes");
        foreach (var e in p.Expressoes)
        {
            j.WriteStartObject();
            j.WriteNumber("prioridade", e.Prioridade);
            j.WriteNumber("duracao", e.DuracaoMs);
            j.WriteNumber("entradaMs", e.EntradaMs);
            j.WriteNumber("saidaMs", e.SaidaMs);
            j.WriteNumber("entrada", (int)e.Entrada);
            j.WriteNumber("saida", (int)e.Saida);
            j.WriteStartArray("trocas");
            foreach (var t in e.Trocas)
            {
                j.WriteStartObject();
                j.WriteNumber("camada", camadas[t.Camada]);
                j.WriteNumber("silencio", Onde(animacoes, t.Silencio));
                j.WriteNumber("fala", Onde(animacoes, t.Fala));
                j.WriteBoolean("manterBoca", t.ManterBoca);
                j.WriteEndObject();
            }
            j.WriteEndArray();
            j.WriteStartArray("movimentos");
            foreach (var m in e.Movimentos) Movimento(j, m.Movimento, camadas[m.Camada]);
            j.WriteEndArray();
            Cor(j, "cor", e.Cor);
            j.WriteNumber("corForca", e.ForcaDaCor);
            j.WriteEndObject();
        }
        j.WriteEndArray();

        comandos = [];
        j.WriteStartArray("comandos");
        foreach (var c in p.Comandos)
        {
            // Um comando pela metade, ainda sendo montado, não faz nada.
            if (!c.Ligado || (c.Gatilho == Gatilho.Palavra && c.Palavras.Length == 0)) continue;
            comandos.Add(c.Id);
            j.WriteStartObject();
            j.WriteNumber("gatilho", (int)c.Gatilho);
            Lista(j, "palavras", c.Palavras.Select(t => (int)numeroDaPalavra(t)));
            j.WriteNumber("janela", c.JanelaMs);
            j.WriteNumber("confianca", c.Confianca);
            j.WriteBoolean("sozinha", c.SoSozinha);
            j.WriteNumber("limite", c.Limite);
            j.WriteBoolean("acima", c.Acima);
            j.WriteNumber("durante", c.DuranteMs);
            j.WriteNumber("intervalo", c.IntervaloMs);
            j.WriteNumber("acao", (int)c.Acao);
            Lista(j, "expressoes", c.Expressoes.Select(e => expressoes[e]));
            j.WriteEndObject();
        }
        j.WriteEndArray();

        var b = p.Boca;
        var comImagem = p.Camadas.SelectMany(c => c.Boca.Keys).ToHashSet();
        j.WriteStartObject("boca");
        j.WriteBoolean("fonemas", b.Fonemas);
        j.WriteNumber("confianca", b.Confianca);
        j.WriteNumber("volumeMinimo", b.VolumeMinimoDb);
        j.WriteNumber("estabilidade", b.EstabilidadeMs);
        j.WriteNumber("duracaoMinima", b.DuracaoMinimaMs);
        j.WriteNumber("transicao", b.TransicaoMs);
        j.WriteStartArray("sons");
        foreach (var som in Sons.Preferidos.Keys)
        {
            j.WriteStartObject();
            j.WriteString("som", som);
            j.WriteNumber("visema", (int)Sons.Para(som, b, comImagem));
            j.WriteEndObject();
        }
        j.WriteEndArray();
        j.WriteEndObject();
        j.WriteEndObject();
        j.Flush();
        return saida.WrittenSpan.ToArray();
    }

    private static Dictionary<string, int> Posicoes<T>(IEnumerable<T> itens) where T : IComId => itens.Select((x, i) => (x.Id, i)).ToDictionary(x => x.Id, x => x.i);

    private static void Movimento(Utf8JsonWriter j, Movimento m, int camada = -1)
    {
        j.WriteStartObject();
        if (camada >= 0) j.WriteNumber("camada", camada);
        j.WriteNumber("gesto", (int)m.Gesto);
        j.WriteNumber("quando", (int)m.Quando);
        j.WriteNumber("amplitude", m.Amplitude);
        j.WriteNumber("periodo", m.PeriodoMs);
        j.WriteNumber("vozNaAmplitude", m.VozNaAmplitude);
        j.WriteNumber("vozNaVelocidade", m.VozNaVelocidade);
        j.WriteNumber("curva", (int)m.Curva);
        j.WriteEndObject();
    }

    private static void Lista(Utf8JsonWriter j, string nome, IEnumerable<int> valores)
    {
        j.WriteStartArray(nome);
        foreach (var v in valores) j.WriteNumberValue(v);
        j.WriteEndArray();
    }

    private static void Cor(Utf8JsonWriter j, string nome, string cor)
    {
        if (cor.Length == 7) Lista(j, nome, Convert.FromHexString(cor[1..]).Select(b => (int)b));
    }
}
