using System.Collections.Immutable;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>Os movimentos de uma camada ou de uma expressão: modelos prontos e ajuste de cada um.</summary>
internal static class Movimentos
{
    /// <summary>Pontos de partida que a pessoa ajusta depois.</summary>
    public static readonly (string Nome, Movimento Movimento)[] Modelos =
    [
        ("Respirar", new() { Gesto = Gesto.Respiracao, Amplitude = 2, PeriodoMs = 3600 }),
        ("Balançar", new() { Gesto = Gesto.Balanco, Amplitude = 2, PeriodoMs = 4000 }),
        ("Flutuar", new() { Gesto = Gesto.Flutuacao, Amplitude = 12, PeriodoMs = 4200 }),
        ("Pular ao falar", new() { Gesto = Gesto.Salto, Quando = Quando.AoComecarAFalar, Amplitude = 30, PeriodoMs = 320, Curva = Curva.Desacelera }),
        ("Tremer falando", new() { Gesto = Gesto.Tremor, Quando = Quando.Falando, Amplitude = 4, PeriodoMs = 90, VozNaAmplitude = 0.7f }),
        ("Impacto", new() { Gesto = Gesto.Impacto, Quando = Quando.AoComecarAFalar, Amplitude = 8, PeriodoMs = 300 }),
        ("Reagir ao volume", new() { Gesto = Gesto.Volume, Quando = Quando.Falando, Amplitude = 6, PeriodoMs = 200, VozNaAmplitude = 1 }),
    ];

    /// <summary>Muda quando os campos precisam ser montados de novo.</summary>
    public static string Forma(IEnumerable<Movimento> v) => string.Join(',', v.Select(m => (int)m.Gesto));

    public static Campos<Personagem> ComMovimentos(this Campos<Personagem> c, Func<Personagem, ImmutableArray<Movimento>> ler, Func<Personagem, ImmutableArray<Movimento>, Personagem> mudar, Bancada b)
    {
        var oficina = b.Oficina;
        c.Titulo("Movimentos").Nota("Toque em um modelo para acrescentar. Movimentos diferentes se somam.");
        c.Botoes([.. Modelos.Select(m => (m.Nome, (Action)(() => oficina.Mudar(p => mudar(p, ler(p).Add(m.Movimento))))))]);
        var meus = new WrapPanel();
        c.Junto(meus, () =>
        {
            var guardados = oficina.Modelos.Lista;
            if (meus.Tag is ImmutableArray<ModeloDeMovimento> antes && antes == guardados) return;
            meus.Tag = guardados;
            meus.Children.Clear();
            foreach (var m in guardados)
            {
                var usar = new Button { Content = m.Nome, Margin = new(0, 0, 2, 6), ToolTip = "Seu modelo" };
                usar.Click += (_, _) => oficina.Mudar(p => mudar(p, ler(p).AddRange(m.Movimentos)));
                meus.Children.Add(usar);
                meus.Children.Add(Campos.Com(Bancada.BotaoDeIcone("IconeFechar", $"Apagar o modelo {m.Nome}", () => b.Tentar(() =>
                {
                    oficina.Modelos.Excluir(m.Nome);
                    c.Atualizar();
                })), new(0, 0, 8, 6)));
            }
        });
        var movimentos = ler(oficina.Atual!);
        for (var i = 0; i < movimentos.Length; i++) Um(i, movimentos[i].Gesto);
        if (movimentos.Length > 0)
            c.Botoes(("Guardar estes movimentos como modelo", () =>
            {
                if (Dialogo.Perguntar(b.Janela, "Guardar como modelo", "Os movimentos desta lista ficam juntos em um botão, em todos os personagens.") is { } nome)
                    b.Tentar(() => oficina.Modelos.Guardar(nome, ler(oficina.Atual!)));
                c.Atualizar();
            }));
        return c;

        void Um(int i, Gesto gesto)
        {
            // Outra parte do editor pode ter tirado movimentos antes de esta ser montada de novo.
            Movimento Ler(Personagem p) => ler(p) is var v && i < v.Length ? v[i] : new Movimento { Gesto = gesto };
            Personagem Com(Personagem p, Func<Movimento, Movimento> f) => ler(p) is var v && i < v.Length ? mudar(p, v.SetItem(i, f(v[i]))) : p;
            var dentro = new Campos(oficina);
            var unidade = Nomes.Unidade(gesto);
            var maximo = unidade switch { "%" => 40, "°" => 45, _ => 200 };
            dentro.Titulo($"{i + 1}. {Nomes.Gestos[(int)gesto]}")
                .Escolha("Quando", p => Ler(p).Quando, (p, v) => Com(p, m => m with { Quando = v }), Nomes.Quando).Dica("Em que momento ele acontece.")
                .Numero("Força", 0, maximo, unidade, p => Ler(p).Amplitude, (p, v) => Com(p, m => m with { Amplitude = v }), passo: 0.5).Dica("O tamanho do movimento.")
                .Numero("Duração", 30, 10000, "ms", p => Ler(p).PeriodoMs, (p, v) => Com(p, m => m with { PeriodoMs = v }), passo: 10, dica: "Quanto dura cada ida e volta.")
                .Numero("Voz na força", 0, 100, "%", p => Ler(p).VozNaAmplitude, (p, v) => Com(p, m => m with { VozNaAmplitude = v }), 100, dica: "Quanto a voz mais alta aumenta o movimento.")
                .Numero("Voz na rapidez", 0, 100, "%", p => Ler(p).VozNaVelocidade, (p, v) => Com(p, m => m with { VozNaVelocidade = v }), 100).Dica("Quanto a voz mais alta acelera o movimento.")
                .Escolha("Curva", p => Ler(p).Curva, (p, v) => Com(p, m => m with { Curva = v }), Nomes.Curvas).Dica("O jeito de ir e voltar.")
                .Botoes(("Tirar este movimento", () => oficina.Mudar(p => i < ler(p).Length ? mudar(p, ler(p).RemoveAt(i)) : p)));
            c.Junto(new Border { Background = (Brush)Bancada.Recurso("Fosso"), CornerRadius = new(8), Padding = new(12, 10, 12, 6), Margin = new(0, 8, 0, 0), Child = dentro }, dentro.Atualizar);
        }
    }
}
