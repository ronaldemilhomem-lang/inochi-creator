using System.Collections.Immutable;

namespace VozCore.PngTube;

/// <summary>
/// Expressões e comandos para começar sem montar tudo à mão. Funcionam com qualquer
/// personagem, só com movimento e cor; a pessoa pode pôr imagens próprias depois.
/// </summary>
public static class ComandosProntos
{
    /// <summary>Acrescenta os que faltam, pelo nome. Devolve o mesmo personagem se já tem todos.</summary>
    public static Personagem Acrescentar(Personagem p)
    {
        // Os movimentos vão nas camadas que não estão dentro de outra: elas levam o resto.
        var raizes = p.Camadas.Where(c => c.Pai is null).Select(c => c.Id).ToList();
        ImmutableArray<MovimentoDaCamada> Mover(params Movimento[] movimentos) => [.. raizes.SelectMany(c => movimentos.Select(m => new MovimentoDaCamada(c, m)))];
        // Com imagem de piscar, dormir fecha os olhos de verdade.
        var dormindo = p.Camadas.Where(c => c.Piscada is not null).Select(c => new Troca(c.Id, c.Piscada)).ToImmutableArray();
        (string Palavra, Expressao Expressao)[] prontos =
        [
            ("socorro", new()
            {
                Nome = "Pânico", Prioridade = 3, DuracaoMs = 2500, Cor = "#FF2030", ForcaDaCor = 0.2f,
                Movimentos = Mover(new Movimento { Gesto = Gesto.Tremor, Amplitude = 10, PeriodoMs = 80 }),
            }),
            ("vitória", new()
            {
                Nome = "Comemoração", Prioridade = 2, DuracaoMs = 3000, Cor = "#FFD030", ForcaDaCor = 0.15f,
                Movimentos = Mover(new() { Gesto = Gesto.Salto, Amplitude = 60, PeriodoMs = 450, Curva = Curva.Desacelera }, new() { Gesto = Gesto.Balanco, Amplitude = 4, PeriodoMs = 900 }),
            }),
            ("dormir", new()
            {
                Nome = "Dormindo", Prioridade = 1, DuracaoMs = 5000, Cor = "#000000", ForcaDaCor = 0.25f, EntradaMs = 600, SaidaMs = 400, Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver, NoLugar = false,
                Trocas = dormindo, Movimentos = Mover(new Movimento { Gesto = Gesto.Balanco, Amplitude = 3, PeriodoMs = 5000 }),
            }),
            ("obrigado", new()
            {
                Nome = "Sorriso", Prioridade = 1, DuracaoMs = 2000,
                Movimentos = Mover(new Movimento { Gesto = Gesto.Balanco, Amplitude = 5, PeriodoMs = 700 }),
            }),
            ("triste", new()
            {
                Nome = "Tristeza", Prioridade = 1, DuracaoMs = 4000, Cor = "#3060FF", ForcaDaCor = 0.25f, EntradaMs = 400, SaidaMs = 400,
                Movimentos = Mover(new Movimento { Gesto = Gesto.Respiracao, Amplitude = 3, PeriodoMs = 5000 }),
            }),
        ];
        foreach (var (palavra, modelo) in prontos)
        {
            if (p.Comandos.Any(c => c.Palavras.Contains(palavra, StringComparer.CurrentCultureIgnoreCase))) continue;
            var expressao = p.Expressoes.FirstOrDefault(e => string.Equals(e.Nome, modelo.Nome, StringComparison.CurrentCultureIgnoreCase));
            if (expressao is null)
            {
                expressao = modelo with { Id = Personagem.NovoId() };
                p = p with { Expressoes = p.Expressoes.Add(expressao) };
            }
            var nome = char.ToUpperInvariant(palavra[0]) + palavra[1..];
            p = p with { Comandos = p.Comandos.Add(new Comando { Id = Personagem.NovoId(), Nome = nome, Palavras = [palavra], Confianca = Comando.ConfiancaFacil, IntervaloMs = 3000, Expressoes = [expressao.Id] }) };
        }
        return p;
    }
}
