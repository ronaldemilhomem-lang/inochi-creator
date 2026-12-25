using System.Globalization;
using System.Windows.Controls;
using VozCore.App.PngTube;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

// Suavização e configurações.
internal sealed partial class EditorDaLila
{
    /// <summary>Como a animação entra e sai. Aparece junto dos quadros e no grupo Suavização.</summary>
    private void Suavizar(Campos<Personagem> c, string id)
    {
        Animacao A(Personagem p) => p.Animacoes.Achar(id) ?? new();
        c.Titulo("Suavização").Escolha("Passagem", p => A(p).Suavizacao, (p, v) => Com(p, id, a => a with
        {
            Suavizacao = v,
            // Começa com um quadro de cada lado, para a pessoa ver do que se trata.
            QuadrosDeEntrada = v == Suavizacao.Quadros && a.QuadrosDeEntrada + a.QuadrosDeSaida == 0 && a.Imagens.Length > 2 ? 1 : a.QuadrosDeEntrada,
            QuadrosDeSaida = v == Suavizacao.Quadros && a.QuadrosDeEntrada + a.QuadrosDeSaida == 0 && a.Imagens.Length > 2 ? 1 : a.QuadrosDeSaida,
        }), Nomes.Suavizacoes).Dica(A(P).Suavizacao switch
        {
            Suavizacao.Instantanea => "A imagem nova toma o lugar da antiga na hora.",
            Suavizacao.Quadros => "Os primeiros quadros tocam só ao entrar, e os últimos só ao sair.",
            Suavizacao.Propria => "Outra animação toca antes desta, e outra depois.",
            _ => "Mistura com a imagem anterior ao começar.",
        });
        var maximo = Math.Max(1, A(P).Imagens.Length);
        if (A(P).Suavizacao == Suavizacao.Quadros)
            c.Numero("De entrada", 0, maximo, "", p => A(p).QuadrosDeEntrada, (p, v) => Com(p, id, a => a with { QuadrosDeEntrada = (int)v }).Corrigido()).Dica("Quantos quadros do começo.")
                .Numero("De saída", 0, maximo, "", p => A(p).QuadrosDeSaida, (p, v) => Com(p, id, a => a with { QuadrosDeSaida = (int)v }).Corrigido()).Dica("Quantos quadros do fim.");
        if (A(P).Suavizacao == Suavizacao.Propria)
        {
            c.Escolha("Entra com", p => Nomes.Lista([.. p.Animacoes.Where(a => a.Id != id)], a => a.Nome, "Nenhuma"), p => A(p).EntradaId, (p, v) => Com(p, id, a => a with { EntradaId = v }))
                .Escolha("Sai com", p => Nomes.Lista([.. p.Animacoes.Where(a => a.Id != id)], a => a.Nome, "Nenhuma"), p => A(p).SaidaId, (p, v) => Com(p, id, a => a with { SaidaId = v }))
                .Por(new WrapPanel
                {
                    Children =
                    {
                        Pequeno("Escolher imagens da entrada", "Criar a animação de entrada com imagens novas", () => Nova("entrada", (a, novo) => a with { EntradaId = novo })),
                        Pequeno("Escolher imagens da saída", "Criar a animação de saída com imagens novas", () => Nova("saída", (a, novo) => a with { SaidaId = novo })),
                    },
                });
            void Nova(string nome, Func<Animacao, string, Animacao> usar)
            {
                if (Bancada.EscolherImagens() is { } arquivos) _ = _b.ImportarAnimacao($"{A(P).Nome}, {nome}", arquivos.Order(OrdemDosArquivos.Unica), (p, novo) => Com(p, id, a => usar(a, novo)));
            }
        }
        if (A(P).Suavizacao != Suavizacao.Instantanea)
            c.Numero("Dissolver em", 0, 1000, "ms", p => A(p).TransicaoMs, (p, v) => Com(p, id, a => a with { TransicaoMs = v }), passo: 10).Dica(A(P).Suavizacao == Suavizacao.Mistura ? "Zero troca na hora." : "Opcional, junto com os quadros.")
                .Escolha("Curva", p => A(p).Curva, (p, v) => Com(p, id, a => a with { Curva = v }), Nomes.Curvas);
    }

    private string? _animacaoVista;

    private Animacao? AnimacaoVista(Personagem p) => p.Animacoes.Achar(_animacaoVista) ?? p.Animacoes.FirstOrDefault(a => a.Imagens.Length > 1) ?? p.Animacoes.FirstOrDefault();

    /// <summary>Onde a animação aparece, para testar no lugar certo.</summary>
    private static string CamadaDe(Personagem p, string animacao) =>
        p.Camadas.FirstOrDefault(c => c.Silencio == animacao || c.Fala == animacao || c.Piscada == animacao || c.PiscadaFalando == animacao || c.Boca.ContainsValue(animacao))?.Id
        ?? p.Expressoes.SelectMany(e => e.Trocas).FirstOrDefault(t => t.Silencio == animacao || t.Fala == animacao)?.Camada ?? p.Camadas[0].Id;

    private void EscolherAnimacao(Campos<Personagem> c)
    {
        c.Escolha("Animação", p => p.Animacoes.Select(a => new Opcao(a.Id, a.Imagens.Length > 1 ? $"{a.Nome} ({a.Imagens.Length} quadros)" : a.Nome)), p => AnimacaoVista(p)?.Id, (p, v) =>
        {
            if (v is not null && v != AnimacaoVista(p)?.Id)
            {
                _animacaoVista = v;
                Dispatcher.BeginInvoke(() => Montar(_rolagem.VerticalOffset));
            }
            return p;
        });
        if (AnimacaoVista(P) is not { } a) return;
        c.Por(new WrapPanel { Children = { Pequeno("Ver a passagem", "Mostrar a entrada, um pouco do meio e a saída", () => Tentar(() =>
        {
            var tempo = Tocada.De(P, a).TempoAteSair(a);
            Oficina.Experimentar(a.Id, CamadaDe(P, a.Id), Math.Clamp(tempo, 600, 4000));
        }), Menta) } });
    }

    private Folha FolhaDasTransicoes() => Fazer("Transições", "Se você desenhou quadros intermediários, eles valem primeiro. Dissolver é opcional.", c =>
    {
        c.Titulo("Boca").Numero("Passagem", 0, 200, "ms", p => p.Boca.TransicaoMs, (p, v) => p with { Boca = p.Boca with { TransicaoMs = v } }).Dica("Entre uma boca e outra. Zero troca na hora. O programa nunca deixa a passagem segurar a fala: ela é encurtada para no máximo 60 ms.")
            .Numero("Firmeza", 0, 200, "ms", p => p.Boca.EstabilidadeMs, (p, v) => p with { Boca = p.Boca with { EstabilidadeMs = v } }).Dica("Quanto um som precisa durar para a boca mudar. Maior treme menos e atrasa mais.");
        if (AnimacaoVista(P) is not { } a) return;
        c.Titulo("Cada animação");
        EscolherAnimacao(c);
        Suavizar(c, a.Id);
    }, p => $"{AnimacaoVista(p)?.Id}|{Forma(p, AnimacaoVista(p)?.Id)}|{p.Animacoes.Length}");

    private Folha FolhaDaPassagem(bool entrada) => Fazer(entrada ? "Entrada" : "Saída", entrada ? "Como cada expressão ou animação aparece, e quais quadros tocam só no começo." : "Como cada uma vai embora, e quais quadros tocam só no fim.", c =>
    {
        if (P.Expressoes.Achar(_expressaoVista) is null) _expressaoVista = P.Expressoes.FirstOrDefault()?.Id;
        if (_expressaoVista is { } e)
        {
            c.Titulo("Efeito").Escolha("Expressão", p => Nomes.Lista(p.Expressoes, x => x.Nome, null), _ => _expressaoVista, (p, v) =>
            {
                if (v is not null && v != _expressaoVista)
                {
                    _expressaoVista = v;
                    Dispatcher.BeginInvoke(() => Montar(_rolagem.VerticalOffset));
                }
                return p;
            });
            Efeitos(c, e, entrada);
            c.Por(new WrapPanel { Children = { Pequeno("Testar", "Mostrar a expressão com a entrada e a saída", () => Tentar(() => { PararTestes(); Oficina.Modulo.Ativar(e); }), Menta) } });
        }
        if (AnimacaoVista(P) is not { } a) return;
        c.Titulo("Quadros");
        EscolherAnimacao(c);
        Suavizar(c, a.Id);
    }, p => $"{_expressaoVista}|{p.Expressoes.Length}|{AnimacaoVista(p)?.Id}|{Forma(p, AnimacaoVista(p)?.Id)}|{p.Animacoes.Length}");

    private string? _expressaoVista;

    // --- Configurações ---

    private Folha FolhaDasPrioridades() => Fazer("Prioridades", "Quando duas animações querem o mesmo lugar, aparece a de número maior. No empate, a mais nova.", c =>
    {
        foreach (var e in P.Expressoes.OrderByDescending(e => e.Prioridade).ThenBy(e => e.Nome, StringComparer.CurrentCultureIgnoreCase).Take(200))
        {
            var id = e.Id;
            var dentro = new Campos(Oficina);
            dentro.Por(Letra(e.Nome, 15)).Numero("Prioridade", -10, 10, "", p => p.Expressoes.Achar(id)?.Prioridade ?? 0, (p, v) => p with { Expressoes = p.Expressoes.Trocar(id, x => x with { Prioridade = (int)Math.Clamp(v, -100, 100) }) })
                .Escolha("Chamar de novo", p => p.Expressoes.Achar(id)?.SeJa ?? default, (p, v) => p with { Expressoes = p.Expressoes.Trocar(id, x => x with { SeJa = v }) }, Nomes.SeJa);
            c.Junto(new Border { CornerRadius = new(14), Background = Tinta("#FFF6F4"), Padding = new(12, 6, 12, 6), Margin = new(0, 0, 0, 8), Child = dentro }, dentro.Atualizar);
        }
        if (P.Expressoes.IsEmpty) c.Nota("Ainda não há expressões nem animações personalizadas.");
        var proprias = ComandosDaLista().Where(x => x.Prioridade is not null).ToList();
        if (proprias.Count == 0) return;
        c.Titulo("Comandos com prioridade própria");
        foreach (var x in proprias) c.Por(Atalho("comando:" + x.Id, x.Nome, $"Prioridade {x.Prioridade}", "IconeMicrofone", Amarelo));
    }, p => string.Join(',', p.Expressoes.Select(e => e.Id + e.Nome)) + string.Join(',', p.Comandos.Select(x => x.Prioridade)));

    private Folha FolhaDoDesempenho()
    {
        var medidas = Nota("", 13);
        return Fazer("Desempenho", "As imagens são lidas quando fazem falta. As que ninguém está mostrando saem da memória sozinhas.", c =>
        {
            c.Por(medidas.Com(0, 0, 0, 10));
            var opcoes = new Campos<OpcoesDoPersonagem>(() => _contexto.Configuracao.Personagem, (f, _) =>
            {
                _contexto.Mudar(_contexto.Configuracao with { Personagem = f(_contexto.Configuracao.Personagem) });
                _folha?.Atualizar();
            });
            opcoes.Titulo("No estúdio e no OBS").Escolha("Modo", _ => [new("Economico", "Econômico"), new("Equilibrado", "Equilibrado"), new("Maxima", "Qualidade máxima"), new("Personalizada", "Personalizado")], o => o.Qualidade.ToString(), (o, v) => o with { Qualidade = Enum.Parse<Qualidade>(v!) })
                .Dica("Em um notebook simples, Econômico. Vale para todos os personagens. Medidas e ajustes finos ficam no editor avançado.");
            c.Junto(opcoes, opcoes.Atualizar);
            c.Titulo("Limpeza").Por(new WrapPanel
            {
                Children =
                {
                    Pequeno("Tirar o que ninguém usa", "Remover as imagens e animações que nada usa", TirarSobras),
                    Pequeno("Abrir as medidas", "Processador, memória e placa de vídeo, no editor avançado", () => _avancado("Desempenho")),
                },
            });
        }, null, () =>
        {
            var d = Oficina.Modulo.Desenho();
            var carga = Oficina.Carga;
            medidas.Text = string.Create(CultureInfo.CurrentCulture, $"{P.Imagens.Length} imagens, {P.Animacoes.Length} animações. Nesta prévia: {d.Bytes / 1048576.0:0.0} MB de imagens na memória, {d.PorSegundo:0} quadros por segundo, {d.DesenhoMs:0.0} ms por desenho")
                + (carga is { Adiadas: > 0 } ? $". {carga.Adiadas} imagens esperam para ser lidas só quando fizerem falta." : ".");
        });
    }

    private void TirarSobras()
    {
        var (antes, depois) = (P, Sobras.Tirar(P));
        var (i, a) = (antes.Imagens.Length - depois.Imagens.Length, antes.Animacoes.Length - depois.Animacoes.Length);
        if (i + a == 0) Dialogo.Avisar(System.Windows.Window.GetWindow(this), "Nada sobrando", "Todas as imagens e animações têm uso.");
        else if (Dialogo.Confirmar(System.Windows.Window.GetWindow(this), "Tirar o que ninguém usa?", $"Saem {i} {(i == 1 ? "imagem" : "imagens")} e {a} {(a == 1 ? "animação" : "animações")} que nada mostra. Desfazer traz de volta.", "Tirar")) Oficina.Mudar(_ => depois);
    }
}
