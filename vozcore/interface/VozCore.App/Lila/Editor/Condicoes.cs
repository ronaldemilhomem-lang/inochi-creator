using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

// Condições: cada linha é um acontecimento, juntas por E ou por OU, com grupos dentro de grupos.
internal sealed partial class EditorDaLila
{
    private static readonly (TipoDeCondicao Tipo, string Nome)[] Tipos =
    [
        (TipoDeCondicao.Silencio, "Silêncio"), (TipoDeCondicao.Fala, "Fala"), (TipoDeCondicao.Vogal, "Vogal"), (TipoDeCondicao.Volume, "Volume do microfone"), (TipoDeCondicao.Palavra, "Palavra-chave"),
        (TipoDeCondicao.Intervalo, "De tempos em tempos"), (TipoDeCondicao.Aleatorio, "Tempo sorteado"), (TipoDeCondicao.Tecla, "Atalho do teclado"), (TipoDeCondicao.Manual, "Só à mão"),
        (TipoDeCondicao.Comecou, "Outra animação começou"), (TipoDeCondicao.Terminou, "Outra animação terminou"), (TipoDeCondicao.Valendo, "Outra animação na tela"),
    ];

    private static Condicao Inicial(TipoDeCondicao t) => t switch
    {
        TipoDeCondicao.Silencio => new() { Tipo = t, Ms = 2000 },
        TipoDeCondicao.Fala => new() { Tipo = t, Ms = 300 },
        TipoDeCondicao.Volume => new() { Tipo = t, Ms = 100 },
        TipoDeCondicao.Intervalo => new() { Tipo = t, Ms = 10000 },
        TipoDeCondicao.Aleatorio => new() { Tipo = t, Ms = 5000, AteMs = 15000 },
        TipoDeCondicao.Todas or TipoDeCondicao.Qualquer => new() { Tipo = t, Filhas = [Inicial(TipoDeCondicao.Silencio)] },
        _ => new() { Tipo = t },
    };

    /// <summary>Muda quando os campos de uma condição são outros.</summary>
    private static string Desenho(Condicao? c) => c is null ? "" : $"{(int)c.Tipo}({string.Join(' ', c.Filhas.Select(Desenho))})";

    // A de fora é sempre um grupo, para a pessoa poder juntar outra.
    private static Condicao Grupo(Condicao c) => c.Junta ? c : new() { Tipo = TipoDeCondicao.Todas, Filhas = [c] };

    /// <param name="nome">Para guardar o que a pessoa escolheu em cada lugar.</param>
    private void Condicionar(Campos<Personagem> c, string nome, Func<Personagem, Condicao?> ler, Func<Personagem, Condicao?, Personagem> mudar)
    {
        if (ler(P) is null)
        {
            c.Por(new WrapPanel { Margin = new(0, 0, 0, 4), Children = { Pequeno("+ Condição", "Acrescentar uma condição", () => Oficina.Mudar(p => mudar(p, new() { Tipo = TipoDeCondicao.Todas, Filhas = [Inicial(TipoDeCondicao.Silencio)] })), Azul) } });
            return;
        }
        Condicao Raiz(Personagem p) => Grupo(ler(p) ?? new());
        Junta(c, Raiz, (p, v) => mudar(p, v is null || v.Filhas.IsEmpty ? null : v), 0);
    }

    private void Junta(Campos<Personagem> c, Func<Personagem, Condicao> ler, Func<Personagem, Condicao?, Personagem> mudar, int fundo)
    {
        var grupo = ler(P);
        if (grupo.Filhas.Length > 1 || fundo > 0)
            c.Escolha("Precisa de", _ => [new("0", "Todas estas (E)"), new("1", "Qualquer uma destas (OU)")], p => ler(p).Tipo == TipoDeCondicao.Qualquer ? "1" : "0", (p, v) => mudar(p, ler(p) with { Tipo = v == "1" ? TipoDeCondicao.Qualquer : TipoDeCondicao.Todas }));
        for (var i = 0; i < grupo.Filhas.Length; i++)
        {
            var n = i;
            Condicao F(Personagem p) => ler(p).Filhas is var f && n < f.Length ? f[n] : new() { Tipo = grupo.Filhas[n].Tipo };
            Personagem Por(Personagem p, Condicao? v) => ler(p) is var g && n >= g.Filhas.Length ? p : mudar(p, g with { Filhas = v is null || (v.Junta && v.Filhas.IsEmpty) ? g.Filhas.RemoveAt(n) : g.Filhas.SetItem(n, v) });
            var dentro = new Campos(Oficina);
            Uma(dentro, F, Por, fundo + 1);
            c.Junto(new Border { Background = Tinta(fundo % 2 == 0 ? "#EAF7FF" : "#F7FCFF"), CornerRadius = new(12), Padding = new(10, 6, 10, 6), Margin = new(0, 0, 0, 6), Child = dentro }, dentro.Atualizar);
        }
        var acoes = new WrapPanel();
        if (grupo.Filhas.Length < Condicao.MaximoDeFilhas)
        {
            acoes.Children.Add(Pequeno("+ Condição", "Acrescentar uma condição a este grupo", () => Oficina.Mudar(p => ler(p) is var g ? mudar(p, g with { Filhas = g.Filhas.Add(Inicial(TipoDeCondicao.Fala)) }) : p), Azul));
            if (fundo + 1 < Condicao.Fundo) acoes.Children.Add(Pequeno("+ Grupo", "Acrescentar um grupo dentro deste, para juntar E com OU", () => Oficina.Mudar(p => ler(p) is var g ? mudar(p, g with { Filhas = g.Filhas.Add(Inicial(g.Tipo == TipoDeCondicao.Todas ? TipoDeCondicao.Qualquer : TipoDeCondicao.Todas)) }) : p)));
        }
        c.Por(acoes);
    }

    private void Uma(Campos c, Func<Personagem, Condicao> ler, Func<Personagem, Condicao?, Personagem> mudar, int fundo)
    {
        var x = ler(P);
        Personagem Com(Personagem p, Func<Condicao, Condicao> f) => mudar(p, f(ler(p)));
        var tirar = Pequeno("Tirar", "Tirar esta condição", () => Oficina.Mudar(p => mudar(p, null)));
        (tirar.HorizontalAlignment, tirar.Margin) = (HorizontalAlignment.Right, new(0, 2, 0, 0));
        if (x.Junta)
        {
            c.Por(Letra("Grupo", 14));
            Junta(c, ler, mudar, fundo);
            c.Por(tirar);
            return;
        }
        c.Escolha("Quando", _ => Tipos.Select(t => new Opcao(t.Tipo.ToString(), t.Nome)), p => ler(p).Tipo.ToString(), (p, v) => Enum.Parse<TipoDeCondicao>(v!) is var t && t != ler(p).Tipo ? mudar(p, Inicial(t)) : p);
        switch (x.Tipo)
        {
            case TipoDeCondicao.Silencio: c.Numero("Há pelo menos", 0, 30, "s", p => ler(p).Ms, (p, v) => Com(p, k => k with { Ms = v }), 0.001, 0.1); break;
            case TipoDeCondicao.Fala: c.Numero("Há pelo menos", 0, 30, "s", p => ler(p).Ms, (p, v) => Com(p, k => k with { Ms = v }), 0.001, 0.1); break;
            case TipoDeCondicao.Vogal: c.Escolha("Qual", _ => "AEIOU".Select(v => new Opcao(v.ToString(), v.ToString())), p => ler(p).Vogal.ToString(), (p, v) => Com(p, k => k with { Vogal = Enum.Parse<Visema>(v!) })); break;
            case TipoDeCondicao.Volume:
                c.Escolha("Está", _ => [new("1", "Acima de"), new("0", "Abaixo de")], p => ler(p).Acima ? "1" : "0", (p, v) => Com(p, k => k with { Acima = v == "1" }))
                    .Numero("Volume", -70, 0, "dB", p => ler(p).VolumeDb, (p, v) => Com(p, k => k with { VolumeDb = v })).Numero("Durante", 0, 3000, "ms", p => ler(p).Ms, (p, v) => Com(p, k => k with { Ms = v }), passo: 10);
                var agora = Nota("", 12);
                c.Por(agora);
                _vivos.Add(() => agora.Text = _painel is { Preenchidos: > 0 } v && _contexto.Sessao.Ligada ? $"Agora o microfone está em {v.Ultimo.RmsDbfs:0} dB." : "Ligue o microfone na prévia para ver o seu volume aqui.");
                break;
            case TipoDeCondicao.Palavra:
                c.Texto("Palavra", p => ler(p).Palavra, (p, v) => Com(p, k => k with { Palavra = v })).Escolha("Do meu perfil", _ => [new(null, "Escolher…"), .. _palavras.Itens.Select(i => new Opcao(i.Texto, i.Texto))], _ => null, (p, v) => v is null ? p : Com(p, k => k with { Palavra = v }))
                    .Chave("Só quando dita sozinha", p => ler(p).SoSozinha, (p, v) => Com(p, k => k with { SoSozinha = v }));
                break;
            case TipoDeCondicao.Intervalo: c.Numero("A cada", 1, 300, "s", p => ler(p).Ms, (p, v) => Com(p, k => k with { Ms = Math.Max(100, v) }), 0.001, 0.5); break;
            case TipoDeCondicao.Aleatorio:
                c.Numero("Entre", 1, 300, "s", p => ler(p).Ms, (p, v) => Com(p, k => k with { Ms = Math.Max(100, v), AteMs = Math.Max(v, k.AteMs) }), 0.001, 0.5).Numero("e", 1, 300, "s", p => ler(p).AteMs, (p, v) => Com(p, k => k with { AteMs = Math.Max(v, k.Ms) }), 0.001, 0.5);
                break;
            case TipoDeCondicao.Tecla:
                var escolha = new EscolhaDeTecla("Tecla da condição", t => Oficina.Mudar(p => Com(p, k => k with { Tecla = t })));
                (escolha.HorizontalAlignment, escolha.Margin) = (HorizontalAlignment.Left, new(0, 4, 0, 4));
                c.Junto(escolha, () => escolha.Mostrar(ler(P).Tecla)).Aviso(p => TeclasDoPersonagem.DeEscrever(ler(p).Tecla) ? "Esta tecla também escreve: a animação vai aparecer enquanto você digita. Prefira F1 a F12 ou junte Ctrl ou Alt." : "")
                    .Nota("Vale mesmo com o jogo ou o OBS na frente, e o outro programa também recebe a tecla.");
                break;
            case TipoDeCondicao.Manual: c.Nota("Só pelos botões do estúdio e pelos comandos de voz."); break;
            case TipoDeCondicao.Comecou or TipoDeCondicao.Terminou or TipoDeCondicao.Valendo:
                c.Escolha("Qual", p => Nomes.Lista(p.Expressoes, e => e.Nome, "Escolha…"), p => ler(p).Expressao, (p, v) => Com(p, k => k with { Expressao = v }));
                break;
        }
        if (x.Tipo is not TipoDeCondicao.Manual) c.Chave("Ao contrário: vale quando isto não acontece", p => ler(p).Negar, (p, v) => Com(p, k => k with { Negar = v }));
        if (x.Tipo is TipoDeCondicao.Palavra or TipoDeCondicao.Tecla or TipoDeCondicao.Comecou or TipoDeCondicao.Terminou) c.Numero("Fica valendo", 0, 10, "s", p => ler(p).MemoriaMs, (p, v) => Com(p, k => k with { MemoriaMs = v }), 0.001, 0.1).Dica("Por quanto tempo conta junto com as outras condições do grupo.");
        c.Por(tirar);
    }

    /// <summary>A condição em uma frase.</summary>
    internal static string Dizer(Personagem p, Condicao? c)
    {
        if (c is null) return "";
        string E(string? id) => $"“{p.Expressoes.Achar(id)?.Nome ?? "?"}”";
        if (c.Junta)
        {
            var partes = c.Filhas.Select(f => Dizer(p, f) is var t && f.Junta && f.Filhas.Length > 1 ? $"({t})" : t).ToList();
            var junto = string.Join(c.Tipo == TipoDeCondicao.Todas ? " e " : " ou ", partes);
            return c.Negar ? $"não ({junto})" : junto;
        }
        var texto = c.Tipo switch
        {
            TipoDeCondicao.Silencio => $"{Segundos(c.Ms)} de silêncio", TipoDeCondicao.Fala => $"{Segundos(c.Ms)} de fala", TipoDeCondicao.Vogal => $"vogal {c.Vogal}",
            TipoDeCondicao.Volume => $"volume {(c.Acima ? "acima" : "abaixo")} de {c.VolumeDb:0} dB", TipoDeCondicao.Palavra => c.Palavra.Length == 0 ? "uma palavra por escolher" : $"dizer “{c.Palavra}”",
            TipoDeCondicao.Intervalo => $"a cada {Segundos(c.Ms)}", TipoDeCondicao.Aleatorio => $"entre {Segundos(c.Ms)} e {Segundos(c.AteMs)}", TipoDeCondicao.Tecla => c.Tecla == 0 ? "uma tecla por escolher" : $"tecla {TeclasDoPersonagem.Nome(c.Tecla)}",
            TipoDeCondicao.Comecou => $"{E(c.Expressao)} começar", TipoDeCondicao.Terminou => $"{E(c.Expressao)} terminar", TipoDeCondicao.Valendo => $"{E(c.Expressao)} na tela", _ => "à mão",
        };
        return c.Negar ? $"não {texto}" : texto;
    }

    // --- O grupo Condições: todas em um lugar só ---

    private Folha FolhaDasCondicoes() => Fazer("Condições", "Uma animação pode começar, continuar e terminar por silêncio, fala, vogal, volume, palavra, tempo, tecla ou por outra animação. Toque em uma para mudar.", c =>
    {
        var tem = false;
        foreach (var e in P.Expressoes.Where(e => e.Comecar is not null || e.Terminar is not null))
        {
            tem = true;
            var frase = string.Join(". ", new[] { e.Comecar is null ? "" : $"Começa: {Dizer(P, e.Comecar)}", e.Terminar is null ? "" : $"Termina: {Dizer(P, e.Terminar)}" }.Where(t => t.Length > 0));
            c.Por(Atalho("expressao:" + e.Id, e.Nome, frase, "IconeRamo", Azul));
        }
        foreach (var x in ComandosDaLista().Where(x => x.Condicao is not null))
        {
            tem = true;
            var b = Atalho("comando:" + x.Id, x.Nome, $"O comando só vale com: {Dizer(P, x.Condicao)}", "IconeMicrofone", Amarelo);
            b.Click += (_, _) => AbrirSecao("Condições");
            c.Por(b);
        }
        if (!tem) c.Nota("Nenhuma condição ainda.");
        c.Titulo("Acrescentar a").Escolha("Animação", p => Nomes.Lista(p.Expressoes, e => e.Nome, "Escolha…"), _ => null, (p, v) => { if (v is not null) Dispatcher.BeginInvoke(() => Navegar("expressao:" + v)); return p; })
            .Escolha("Comando", p => [new(null, "Escolha…"), .. ComandosDaLista().Select(x => new Opcao(x.Id, x.Nome))], _ => null, (p, v) => { if (v is not null) Dispatcher.BeginInvoke(() => { AbrirSecao("Condições"); Navegar("comando:" + v); }); return p; });
    }, p => string.Join('|', p.Expressoes.Select(e => e.Nome + Dizer(p, e.Comecar) + Dizer(p, e.Terminar))) + string.Join('|', p.Comandos.Select(x => x.Nome + Dizer(p, x.Condicao))));
}
