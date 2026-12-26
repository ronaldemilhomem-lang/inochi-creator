using System.Collections.Immutable;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

// Comandos de voz: a lista, as palavras, o treino, as ações e a ficha de cada comando.
internal sealed partial class EditorDaLila
{
    private IEnumerable<Comando> ComandosDaLista() => P.Comandos.Where(c => !Comandos.SoEncerra(P, c));

    private int? Gravacoes(string palavra) => _palavras.Achar(palavra)?.Amostras;

    private ImmutableArray<Aviso> AvisosDe(Comando c) => Avisos.De(P, Comandos.Inteiro(P, c), Gravacoes, _contexto.Sessao.Perfil?.Nome);

    private static string Chamada(Comando c) => c.Gatilho switch
    {
        Gatilho.Palavra => c.Palavras.IsEmpty ? "sem palavra ainda" : $"“{string.Join("”, depois “", c.Palavras)}”",
        var g => Nomes.Gatilhos[(int)g],
    };

    private string Faz(Comando c) => c.Acao switch
    {
        AcaoDoComando.Piscar => "pisca os olhos",
        AcaoDoComando.Cancelar when c.Expressoes.IsEmpty => "encerra tudo",
        _ => (c.Acao switch { AcaoDoComando.Cancelar => "encerra ", AcaoDoComando.Alternar => "liga e desliga ", _ => "mostra " }) + (c.Expressoes.IsEmpty ? "nada ainda" : string.Join(", ", c.Expressoes.Take(4).Select(e => P.Expressoes.Achar(e)?.Nome)) + (c.Expressoes.Length > 4 ? $" e mais {c.Expressoes.Length - 4}" : "")),
    };

    private void CriarComando(Comando modelo)
    {
        var id = Personagem.NovoId();
        Oficina.Mudar(p => p with
        {
            Comandos = p.Comandos.Add(modelo with { Id = id, Nome = Bancada.NomeLivre(modelo.Nome.Length > 0 ? modelo.Nome : "Comando", p.Comandos.Select(c => c.Nome)), Confianca = Comando.ConfiancaFacil, SoSozinha = true, IntervaloMs = 3000 }),
        });
        AbrirSecao("Palavra-chave");
        Navegar("comando:" + id);
    }

    private WrapPanel NovosComandos() => new()
    {
        Margin = new(0, 0, 0, 6),
        Children = { Pequeno("+ Novo comando", "Criar um comando de voz", () => CriarComando(new()), Amarelo), Pequeno("Reação rápida", "Imagem e palavra em uma janela só", ReacaoRapida) },
    };

    /// <summary>O jeito mais curto: a imagem e a palavra na mesma janela.</summary>
    private void ReacaoRapida()
    {
        if (P.Imagens.IsEmpty)
        {
            _erro.Text = "Escolha primeiro a imagem do personagem, em Corpo ou Bocas.";
            return;
        }
        Ouvir(false);
        PararTestes(true);
        _previa.Visibility = Visibility.Hidden; // o desenho entrega uma prévia de cada vez
        try
        {
            for (ReacaoRapida? abrir = null; ;)
            {
                var d = new DialogoDaReacao(Window.GetWindow(this)!, _contexto, Oficina, _palavras, abrir);
                d.ShowDialog();
                if (d.EditarOutra is null) break;
                abrir = d.EditarOutra;
            }
        }
        finally
        {
            _previa.Visibility = Visibility.Visible;
            _palavras.Ler();
            Montar(0);
        }
    }

    private Folha FolhaDosComandos() => Fazer("Comandos de voz", "Uma palavra sua mostra uma ou mais animações que já estão no personagem. Tudo é reconhecido no seu computador, com as gravações da sua voz.", c =>
    {
        c.Por(NovosComandos());
        foreach (var g in Galhos["comandos"].Filhos) c.Por(Atalho(g.Chave, g.Nome, Contar(g.Chave), g.Icone, g.Cor));
        ListarComandos(c);
    }, FormaDosComandos);

    private string Contar(string chave)
    {
        var comandos = ComandosDaLista().ToList();
        return chave switch
        {
            "palavras" => comandos.Count(c => !c.Palavras.IsEmpty) is var n && n == 1 ? "1 comando com palavra" : $"{n} comandos com palavra",
            "treinamento" => comandos.SelectMany(c => Avisos.Palavras(Comandos.Inteiro(P, c))).Distinct(StringComparer.CurrentCultureIgnoreCase).Count(p => (Gravacoes(p) ?? 0) < PalavrasDoPerfil.Sugeridas) is var f && f == 0 ? "Tudo treinado" : f == 1 ? "1 palavra precisa de gravações" : $"{f} palavras precisam de gravações",
            "acoes" => "Que animações cada comando mostra",
            _ => "Quando cada comando e cada animação valem",
        };
    }

    private string FormaDosComandos(Personagem p) => string.Join('\n', p.Comandos.Select(c => $"{c.Id}{c.Nome}{c.Ligado}{string.Join(' ', c.Palavras)}{c.Acao}{string.Join(',', c.Expressoes)}{c.Encerrar}")) + string.Join(',', p.Expressoes.Select(e => e.Nome));

    private void ListarComandos(Campos c, string? secao = null, Func<Comando, string>? detalhe = null)
    {
        c.Titulo("Seus comandos");
        foreach (var x in ComandosDaLista())
        {
            var avisos = AvisosDe(x);
            var ruim = x.Ligado && avisos.Any(a => a.Impede);
            var b = Atalho("comando:" + x.Id, x.Nome, (detalhe?.Invoke(x) ?? $"{Chamada(x)} {Faz(x)}") + (!x.Ligado ? ". Desligado." : ruim ? $". {avisos.First(a => a.Impede).Texto}" : ""), ruim ? "IconeAlerta" : "IconeMicrofone", ruim ? "#FFE0D6" : x.Ligado ? Amarelo : "#F1ECE6");
            if (secao is not null) b.PreviewMouseLeftButtonUp += (_, _) => AbrirSecao(secao);
            c.Por(b);
        }
        if (!ComandosDaLista().Any()) c.Nota("Nenhum comando ainda.");
    }

    private Folha FolhaDasPalavras() => Fazer("Palavras-chave", "O que você diz para chamar cada comando. Palavras longas, ditas com uma pausa antes e depois, erram menos.", c =>
    {
        c.Por(NovosComandos());
        var usadas = ComandosDaLista().Where(x => x.Ligado).SelectMany(x => Avisos.Palavras(Comandos.Inteiro(P, x))).Distinct(StringComparer.CurrentCultureIgnoreCase).ToList();
        var pares = usadas.Select((a, i) => (a, Parecidas.Achar(a, usadas.Skip(i + 1)))).Where(x => x.Item2 is not null).Take(5).ToList();
        if (pares.Count > 0) c.Por(Cartao("Palavras parecidas", string.Join("\n", pares.Select(x => $"“{x.a}” e “{x.Item2}” soam perto: uma pode ser ouvida no lugar da outra.")), Amarelo));
        ListarComandos(c, "Palavra-chave", x => Chamada(x) + (Comandos.Encerra(P, x) is { Length: > 0 } fim ? $", encerra com “{fim}”" : ""));
    }, FormaDosComandos);

    private Folha FolhaDasAcoes() => Fazer("Ações", "O que cada comando faz. Um comando pode mostrar várias animações, sem importar nada de novo.", c => ListarComandos(c, "Animações associadas", Faz), FormaDosComandos);

    // --- Treinamento ---

    private Folha FolhaDoTreinamento() => Fazer("Treinamento", "O programa só ouve palavras gravadas com a sua voz. Cinco gravações de cada bastam para começar.", c =>
    {
        c.Por(Nota(_contexto.Sessao.Perfil is { } perfil ? $"Perfil de voz em uso: {perfil.Nome}." : "Nenhum perfil de voz em uso. Ao cadastrar uma palavra, eu crio um.", 13).Com(0, 0, 0, 8));
        var palavras = ComandosDaLista().SelectMany(x => Avisos.Palavras(Comandos.Inteiro(P, x))).Concat(P.Expressoes.SelectMany(e => new[] { e.Comecar, e.Terminar }).OfType<Condicao>().SelectMany(k => k.Partes).Where(k => k.Tipo == TipoDeCondicao.Palavra && k.Palavra.Length > 0).Select(k => k.Palavra))
            .Distinct(StringComparer.CurrentCultureIgnoreCase).OrderBy(x => Gravacoes(x) ?? -1).ThenBy(x => x, StringComparer.CurrentCultureIgnoreCase).ToList();
        if (palavras.Count == 0) c.Nota("Nenhum comando tem palavra ainda.");
        foreach (var palavra in palavras) c.Por(Treino(palavra));
        var ouvida = Nota("", 13);
        c.Titulo("O que o programa ouviu").Por(ouvida);
        _vivos.Add(() => ouvida.Text = PalavrasDoPerfil.Ouvida(_contexto, _painel));
    }, p => FormaDosComandos(p) + string.Join(',', _palavras.Itens.Select(i => $"{i.Texto}{i.Amostras}")));

    private string _gravada = "";

    /// <summary>Uma palavra com a situação dela e o botão de gravar.</summary>
    private Border Treino(string palavra)
    {
        var situacao = Nota("", 13);
        void Contar()
        {
            var (frase, cor) = _palavras.Treino(palavra);
            (situacao.Text, situacao.Foreground) = (frase, (Brush)Recurso(cor));
        }
        Contar();
        Button gravar = null!;
        gravar = Pequeno(_palavras.Tem(palavra) ? "Gravar" : "Cadastrar e gravar", $"Gravar “{palavra}” com a sua voz", () => Gravar(palavra, gravar, situacao), Menta);
        gravar.Margin = new(8, 0, 0, 0);
        gravar.VerticalAlignment = VerticalAlignment.Center;
        DockPanel.SetDock(gravar, Dock.Right);
        return new Border { CornerRadius = new(14), Background = Tinta("#FFFBEC"), Padding = new(12, 8, 12, 8), Margin = new(0, 0, 0, 6), Child = new DockPanel { Children = { gravar, Pilha(Letra($"“{palavra}”", 15), situacao) } } };
    }

    private async void Gravar(string palavra, Button botao, TextBlock situacao)
    {
        if (_gravando is not null)
        {
            // Um segundo toque no mesmo botão desiste; em outro, espera o primeiro acabar.
            if (_gravada == palavra) _gravando.Cancel();
            return;
        }
        Ouvir(false);
        PararTestes(true); // a fala simulada e o microfone ao mesmo tempo só confundem
        _gravada = palavra;
        using var cancelar = _gravando = new CancellationTokenSource();
        var estavaLigado = _contexto.Sessao.Ligada;
        var texto = (string)botao.Content;
        botao.Content = "Cancelar";
        (string Frase, string Cor) fim = ("", "Texto");
        void Dizer(string frase, string cor)
        {
            fim = (frase, cor);
            (situacao.Text, situacao.Foreground) = (frase, (Brush)Recurso(cor));
        }
        try
        {
            if (!_palavras.Tem(palavra) && await _palavras.Cadastrar([palavra]) is { } erro) Dizer(erro, "Vermelho");
            else if (_palavras.Achar(palavra) is { } item) await _contexto.GravarVarias(item, PalavrasDoPerfil.Sugeridas, cancelar.Token, Dizer);
        }
        finally
        {
            _gravando = null;
            if (!estavaLigado && _contexto.Sessao.Ligada) _contexto.Sessao.Encerrar();
            if (!_fechada)
            {
                _palavras.Ler();
                botao.Content = _palavras.Tem(palavra) ? "Gravar" : texto;
                situacao.Text = $"{fim.Frase} {_palavras.Treino(palavra).Frase}";
                _forma = _folha?.Forma() ?? _forma; // a contagem mudou, mas a frase precisa ficar à vista
                _folha?.Atualizar();
            }
        }
    }

    // --- A ficha de um comando ---

    private static readonly string[] Secoes = ["Nome", "Palavra-chave", "Perfil de voz", "Treinamento", "Condições", "Animações associadas", "Duração", "Encerramento", "Prioridade", "Teste"];
    private static readonly HashSet<string> Desdobradas = ["Nome", "Palavra-chave", "Animações associadas"];

    private static void AbrirSecao(string nome) => Desdobradas.Add(nome);

    private Folha FolhaDoComando(string id)
    {
        Comando C(Personagem p) => p.Comandos.Achar(id) ?? new();
        Personagem Com(Personagem p, Func<Comando, Comando> f) => p with { Comandos = p.Comandos.Trocar(id, f) };
        return Fazer(C(P).Nome, "", c =>
        {
            Avisar(c, () => C(P).Ligado ? AvisosDe(C(P)) : []);
            foreach (var nome in Secoes)
            {
                var dentro = new Campos(Oficina);
                var texto = Letra(nome, 15);
                var resumo = Nota("", 12);
                (resumo.TextWrapping, resumo.TextTrimming, resumo.VerticalAlignment) = (TextWrapping.NoWrap, TextTrimming.CharacterEllipsis, VerticalAlignment.Center);
                var seta = new Icone { Width = 14, Height = 14, Margin = new(0, 0, 8, 0) };
                DockPanel.SetDock(seta, Dock.Left);
                DockPanel.SetDock(texto, Dock.Left);
                var corpo = new Border { Padding = new(12, 4, 12, 8), Child = dentro };
                var cabeca = Botao(nome, () => { });
                void Mostrar()
                {
                    var aberta = Desdobradas.Contains(nome);
                    corpo.Mostrar(aberta);
                    seta.Desenho = Recurso(aberta ? "IconeDescer" : "IconeDepois");
                    AutomationProperties.SetHelpText(cabeca, aberta ? "Aberta" : "Fechada");
                    if (aberta && dentro.Children.Count == 0) MontarSecao(nome, dentro, id, C, Com);
                    if (aberta) dentro.Atualizar();
                }
                cabeca.Click += (_, _) =>
                {
                    if (!Desdobradas.Remove(nome)) Desdobradas.Add(nome);
                    Mostrar();
                };
                (cabeca.Content, cabeca.HorizontalContentAlignment, cabeca.Background, cabeca.BorderThickness, cabeca.Padding) = (new DockPanel { Children = { seta, texto, resumo.Com(10, 0, 0, 0) } }, HorizontalAlignment.Stretch, Brushes.Transparent, new(0), new(10, 6, 10, 6));
                c.Junto(new Border { CornerRadius = new(14), Background = Tinta("#FFFBEC"), BorderBrush = Tinta("#F0DCA8"), BorderThickness = new(1), Margin = new(0, 0, 0, 6), Child = Pilha(cabeca, corpo) }, () =>
                {
                    resumo.Text = ResumoDaSecao(nome, C(P));
                    if (Desdobradas.Contains(nome)) dentro.Atualizar();
                });
                Mostrar();
            }
            c.Por(new WrapPanel
            {
                Margin = new(0, 8, 0, 0),
                Children =
                {
                    Pequeno("Duplicar", "Duplicar este comando", () =>
                    {
                        var novo = Personagem.NovoId();
                        Oficina.Mudar(p => p with { Comandos = p.Comandos.Duplicar(id, x => Comandos.Inteiro(p, x) with { Id = novo, Nome = Bancada.NomeLivre(x.Nome, p.Comandos.Select(o => o.Nome)), Palavras = [] }) });
                        Navegar("comando:" + novo);
                    }),
                    Pequeno("Excluir", "Excluir este comando", () => Excluir(C(P).Nome, "As animações continuam no personagem, e as palavras gravadas continuam no seu perfil de voz.", p => Comandos.Excluir(p, id), "palavras")),
                },
            });
        }, p => C(p) is var x ? $"{x.Gatilho}|{x.Acao}|{Desenho(x.Condicao)}|{x.Palavras.Length > 1}|{x.DuracaoMs is null}{x.DuracaoMs > 0}|{x.Prioridade is null}|{string.Join(',', p.Expressoes.Select(e => e.Id + e.Nome))}" : "");
    }

    private string ResumoDaSecao(string secao, Comando c) => secao switch
    {
        "Nome" => c.Nome + (c.Ligado ? "" : ", desligado"),
        "Palavra-chave" => Chamada(c),
        "Perfil de voz" => c.Perfil.Length == 0 ? "qualquer um" : c.Perfil,
        "Treinamento" => Avisos.Palavras(Comandos.Inteiro(P, c)).ToList() is var p && p.Count == 0 ? "sem palavra ainda" : p.Count(x => (Gravacoes(x) ?? 0) < PalavrasDoPerfil.Sugeridas) is var f && f == 0 ? "treinado" : f == 1 ? "falta 1 palavra" : $"faltam {f} palavras",
        "Condições" => c.Condicao is null ? "sempre vale" : Dizer(P, c.Condicao),
        "Animações associadas" => Faz(c),
        "Duração" => c.DuracaoMs is not { } d ? "a de cada animação" : d > 0 ? Segundos(d) : "até encerrar",
        "Encerramento" => Comandos.Encerra(P, c) is { Length: > 0 } e ? $"“{e}”" : "sem palavra para encerrar",
        "Prioridade" => c.Prioridade is { } n ? n.ToString(System.Globalization.CultureInfo.CurrentCulture) : "a de cada animação",
        _ => "simulado ou com a sua voz",
    };

    private void MontarSecao(string secao, Campos c, string id, Func<Personagem, Comando> ler, Func<Personagem, Func<Comando, Comando>, Personagem> com)
    {
        var x = ler(P);
        switch (secao)
        {
            case "Nome":
                c.Texto("Nome", p => ler(p).Nome, (p, v) => com(p, k => k with { Nome = v })).Chave("Ligado", p => ler(p).Ligado, (p, v) => com(p, k => k with { Ligado = v }));
                break;
            case "Palavra-chave":
                if (x.Gatilho != Gatilho.Palavra)
                {
                    c.Nota($"Este comando é chamado por: {Nomes.Gatilhos[(int)x.Gatilho]}. Os limites dele ficam no editor avançado.")
                        .Botoes(("Abrir no editor avançado", () => _avancado("Comandos")), ("Chamar por palavra", () => Oficina.Mudar(p => com(p, k => k with { Gatilho = Gatilho.Palavra }))));
                    break;
                }
                c.Texto("Palavra", p => ler(p).Palavras.ElementAtOrDefault(0) ?? "", (p, v) => com(p, k => k with { Palavras = Juntas(v, k.Palavras.Skip(1)) })).Dica("Ou uma frase curta. Diga assim para chamar o comando.")
                    .Escolha("Do meu perfil", _ => [new(null, "Escolher…"), .. _palavras.Itens.OrderBy(i => i.Texto, StringComparer.CurrentCultureIgnoreCase).Select(i => new Opcao(i.Texto, i.Texto))], _ => null, (p, v) => v is null ? p : com(p, k => k with { Palavras = Juntas(v, k.Palavras.Skip(1)) }))
                    .Texto("Depois dela", p => ler(p).Palavras.ElementAtOrDefault(1) ?? "", (p, v) => com(p, k => k.Palavras.IsEmpty ? k : k with { Palavras = Juntas(k.Palavras[0], k.Palavras.Length > 2 ? [v, .. k.Palavras.Skip(2)] : [v]) })).Dica("Opcional: uma segunda palavra, dita logo em seguida.");
                if (x.Palavras.Length > 1) c.Numero("Até dizer", 0.2, 10, "s", p => ler(p).JanelaMs, (p, v) => com(p, k => k with { JanelaMs = v }), 0.001, 0.1).Dica("O maior tempo entre uma palavra e a outra.");
                c.Chave("Só quando dita sozinha", p => ler(p).SoSozinha, (p, v) => com(p, k => k with { SoSozinha = v })).Dica("Com uma pausa antes e depois. Quase não erra no meio da conversa.")
                    .Numero("Certeza", 10, 95, "%", p => ler(p).Confianca, (p, v) => com(p, k => k with { Confianca = Math.Clamp(v, SessaoDeVoz.MinimaPossivel, 1) }), 100).Dica("Quanto o programa precisa ter certeza. Mais baixa acha mais palavras e engana mais. Abaixo de 50%, deixe ligado “Só quando dita sozinha”.");
                break;
            case "Perfil de voz":
                c.Escolha("Vale com", p =>
                {
                    List<Opcao> lista = [new("", "Qualquer perfil"), .. Perfis().Select(n => new Opcao(n, n))];
                    if (ler(p).Perfil is { Length: > 0 } meu && !lista.Exists(o => o.Id == meu)) lista.Add(new(meu, $"{meu} (não existe mais)"));
                    return lista;
                }, p => ler(p).Perfil, (p, v) => com(p, k => k with { Perfil = v ?? "" })).Dica($"Em uso agora: {_contexto.Sessao.Perfil?.Nome ?? "nenhum"}.");
                break;
            case "Treinamento":
                var palavras = new StackPanel();
                var antes = "";
                c.Junto(palavras, () =>
                {
                    var minhas = Avisos.Palavras(Comandos.Inteiro(P, ler(P))).ToList();
                    if (string.Join('|', minhas) is var agora && agora == antes && _gravando is null) return;
                    if (_gravando is not null) return;
                    antes = agora;
                    palavras.Children.Clear();
                    foreach (var w in minhas) palavras.Children.Add(Treino(w));
                    if (minhas.Count == 0) palavras.Children.Add(Nota("Escreva primeiro a palavra-chave.", 13));
                });
                break;
            case "Condições":
                c.Nota("Além da palavra, isto precisa valer na hora. Vazio, o comando vale sempre.");
                Condicionar(c, "comando:" + id, p => ler(p).Condicao, (p, v) => com(p, k => k with { Condicao = v }));
                c.Numero("Descanso", 0, 60, "s", p => ler(p).IntervaloMs, (p, v) => com(p, k => k with { IntervaloMs = v }), 0.001, 0.5).Dica("Tempo mínimo até o comando valer de novo.");
                break;
            case "Animações associadas":
                c.Escolha("O que faz", p => ler(p).Acao, (p, v) => com(p, k => k with { Acao = v }), Nomes.Acoes);
                if (x.Acao == AcaoDoComando.Piscar) break;
                if (x.Acao == AcaoDoComando.Cancelar) c.Nota("Sem nenhuma escolhida, encerra todas.");
                foreach (var e in P.Expressoes.OrderByDescending(e => x.Expressoes.Contains(e.Id)).Take(200))
                {
                    var eu = e.Id;
                    c.Chave(e.Nome, p => ler(p).Expressoes.Contains(eu), (p, v) => com(p, k => k with { Expressoes = v ? k.Expressoes.Contains(eu) ? k.Expressoes : k.Expressoes.Add(eu) : k.Expressoes.Remove(eu) }));
                }
                if (P.Expressoes.IsEmpty) c.Nota("O personagem ainda não tem expressões nem animações personalizadas.");
                c.Por(new WrapPanel { Margin = new(0, 6, 0, 0), Children = { Pequeno("+ Animação nova", "Criar uma animação com imagens novas e já associar a este comando", () =>
                {
                    if (Bancada.EscolherImagens() is { } arquivos) CriarAparicao(arquivos, true, nova => Oficina.Mudar(p => com(p, k => k with { Expressoes = k.Expressoes.Add(nova) })));
                }, Menta) } });
                break;
            case "Duração":
                c.Escolha("Fica", _ => [new("dela", "O tempo de cada animação"), new("tempo", "Um tempo deste comando"), new("nunca", "Até encerrar")], p => ler(p).DuracaoMs is not { } d ? "dela" : d > 0 ? "tempo" : "nunca",
                    (p, v) => com(p, k => k with { DuracaoMs = v == "dela" ? null : v == "nunca" ? 0 : k.DuracaoMs > 0 ? k.DuracaoMs : 3000 }));
                if (x.DuracaoMs > 0) c.Numero("Tempo", 0.1, 30, "s", p => ler(p).DuracaoMs ?? 3000, (p, v) => com(p, k => k with { DuracaoMs = Math.Max(50, v) }), 0.001, 0.1);
                break;
            case "Encerramento":
                c.Texto("Palavra", p => Comandos.Encerra(p, ler(p)), (p, v) => Comandos.ComEncerrar(p, id, v)).Dica("Opcional. Dizer esta palavra termina o que o comando mostrou.")
                    .Nota("O botão Parar reação, no estúdio, e a condição de término de cada animação também encerram.");
                break;
            case "Prioridade":
                c.Chave("Prioridade só deste comando", p => ler(p).Prioridade is not null, (p, v) => com(p, k => k with { Prioridade = v ? 0 : null })).Dica("Desligada, vale a prioridade de cada animação.");
                if (x.Prioridade is not null) c.Numero("Prioridade", -10, 10, "", p => ler(p).Prioridade ?? 0, (p, v) => com(p, k => k with { Prioridade = (int)Math.Clamp(v, -100, 100) })).Dica("Quando duas usam o mesmo lugar, vale a maior.");
                break;
            case "Teste":
                var resultado = Nota("", 13);
                resultado.Foreground = (Brush)Recurso("Texto");
                AutomationProperties.SetLiveSetting(resultado, AutomationLiveSetting.Polite);
                c.Por(new WrapPanel
                {
                    Children =
                    {
                        Pequeno("Teste simulado", "Fazer de conta que a palavra foi ouvida, sem o microfone", async () => resultado.Text = await Simular(ler(P)), Amarelo),
                        Pequeno("Com a minha voz", "Ligar o microfone e dizer a palavra de verdade", () => Ouvir(true), Menta),
                        Pequeno("Parar tudo", "Parar o teste", () => PararTestes(true)),
                    },
                }).Por(resultado);
                var ouvida = Nota("", 12);
                c.Por(ouvida.Com(0, 6, 0, 0));
                _vivos.Add(() => ouvida.Text = _ouvindo ? PalavrasDoPerfil.Ouvida(_contexto, _painel) : "O teste simulado confere o comando e as animações. Só o teste com a sua voz mostra se a palavra é reconhecida.");
                break;
        }
    }

    // A segunda vazia sai da lista, para o comando não esperar por ela.
    private static ImmutableArray<string> Juntas(string primeira, IEnumerable<string> resto) => primeira.Length == 0 && !resto.Any() ? [] : [primeira, .. resto.Where(r => r.Length > 0)];

    private List<string> Perfis()
    {
        try
        {
            return [.. _contexto.Banco.Perfis().Select(p => p.Nome)];
        }
        catch (ErroDoBancoException)
        {
            return [];
        }
    }

    /// <summary>Diz a palavra à prévia e conta o que aconteceu.</summary>
    internal async Task<string> Simular(Comando c)
    {
        if (c.Gatilho != Gatilho.Palavra || c.Palavras.IsEmpty) return "Escreva primeiro a palavra-chave.";
        if (!c.Ligado) return "O comando está desligado.";
        Ouvir(false);
        await Oficina.Carregado;
        var antes = Oficina.Modulo.Desenho();
        await Dizer(c.Palavras, c.SoSozinha);
        await Task.Delay(150);
        if (_fechada) return "";
        var d = Oficina.Modulo.Desenho();
        if (d.Comandos > antes.Comandos) return P.Comandos.Achar(d.UltimoComando) is { } feito && feito.Id != c.Id ? $"Quem respondeu foi “{feito.Nome}”: ele usa a mesma palavra." : $"Teste simulado: funcionou, {Faz(c)}.";
        if (d.SemCondicao > antes.SemCondicao) return $"A palavra chegou, mas a condição não valia agora: {Dizer(P, c.Condicao)}.";
        if (d.CedoDemais > antes.CedoDemais) return "A palavra chegou cedo demais: o descanso do comando ainda não acabou.";
        return c.Perfil.Length > 0 && !string.Equals(c.Perfil, Oficina.Perfil, StringComparison.CurrentCultureIgnoreCase) ? $"Não respondeu: ele só vale com o perfil “{c.Perfil}”." : "Não respondeu. Confira os avisos no alto.";
    }
}
