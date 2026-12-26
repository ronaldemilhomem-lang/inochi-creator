using System.Collections.Immutable;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using VozCore.Nucleo;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>
/// Da palavra ao rosto em um lugar só: escolhe quem fala, cadastra a frase no perfil, cria o
/// comando e a expressão, e grava a voz da pessoa. As telas completas continuam mostrando o mesmo.
/// </summary>
internal sealed class AbaPalavras : AbaDeCampos, IAba
{
    private const string UmaImagem = "imagem", Normal = "normal";

    private readonly Bancada _b;
    private readonly TextBox _frase = new() { MaxLength = 60, MinWidth = 150, Height = 44 };
    private readonly ComboBox _mostrar = new() { MinWidth = 170, Height = 44 };
    private readonly TextBlock _aviso = Texto("Amarelo"), _ouvida = Texto("Texto");
    private readonly StackPanel _cartoes = new() { Margin = new(0, 6, 0, 0) };
    private readonly Button _faltam = new() { HorizontalAlignment = HorizontalAlignment.Left, Margin = new(0, 8, 0, 0) };
    private readonly Dictionary<string, (string Frase, string Cor)> _andamento = [];
    private readonly List<Action> _ler = [];
    private readonly List<(Button Botao, string Expressao)> _testes = [];
    private long? _quem;
    private readonly PalavrasDoPerfil _perfil;
    private const int Sugeridas = PalavrasDoPerfil.Sugeridas;
    private CancellationTokenSource? _gravando;
    private string? _gravada, _forma;

    public AbaPalavras(Bancada b, Action perfis)
    {
        _b = b;
        _quem = b.Contexto.Sessao.Perfil?.Id;
        _perfil = new(b.Contexto);
        AutomationProperties.SetName(_frase, "Quando eu disser");
        AutomationProperties.SetName(_mostrar, "O personagem mostra");
        var criar = new Button { Content = "Criar", Style = Campos.Estilo("BotaoPrincipal"), Height = 44, VerticalAlignment = VerticalAlignment.Bottom };
        criar.Click += (_, _) => Criar();
        _frase.KeyDown += (_, e) =>
        {
            if (e.Key != Key.Enter) return;
            e.Handled = true;
            Criar();
        };
        _faltam.Click += (_, _) => Cadastrar(Faltam());
        var prontas = new Button { Content = "Acrescentar palavras prontas", HorizontalAlignment = HorizontalAlignment.Left, Margin = new(0, 8, 0, 0), ToolTip = "Socorro, vitória, dormir, obrigado e triste, já com movimento e cor." };
        prontas.Click += (_, _) =>
        {
            _b.Oficina.Mudar(ComandosProntos.Acrescentar);
            Cadastrar(Faltam());
        };
        Content = new StackPanel
        {
            Children =
            {
                new BarraDoPerfil(b.Contexto, perfis) { Margin = new(0, 0, 0, 10) },
                new TextBlock { Text = "Fale uma palavra e o rosto muda", Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, 0, 0, 6) },
                new TextBlock { Text = "Escreva a palavra ou frase, escolha o que aparece e toque em Criar. Depois grave a sua voz: um toque grava as cinco vezes. Palavras longas acertam mais.", Style = Campos.Estilo("Fraco"), Margin = new(0, 0, 0, 8) },
                new WrapPanel { Children = { Campo("Quando eu disser", _frase), Campo("O personagem mostra", _mostrar), Campos.Com(criar, new(0, 0, 8, 6)) } },
                _aviso, _ouvida, _faltam, _cartoes, prontas,
            },
        };
        Loaded += (_, _) => b.Contexto.PerfilMudou += AoMudarPerfil;
        Unloaded += (_, _) =>
        {
            b.Contexto.PerfilMudou -= AoMudarPerfil;
            _forma = null; // o perfil pode mudar enquanto a aba está fora da tela
            _gravando?.Cancel();
        };
    }

    private static TextBlock Texto(string cor) => new() { FontSize = 13, TextWrapping = TextWrapping.Wrap, Margin = new(0, 4, 0, 0), Foreground = (Brush)Bancada.Recurso(cor) };
    private static StackPanel Campo(string nome, FrameworkElement campo) => new()
    {
        Margin = new(0, 0, 8, 6), Children = { new TextBlock { Text = nome, FontSize = 13, Margin = new(0, 0, 0, 4) }, campo },
    };

    // --- O que está valendo ---

    private void AoMudarPerfil()
    {
        // O que foi dito sobre a gravação era da voz de quem saiu.
        if (_quem != _b.Contexto.Sessao.Perfil?.Id) _andamento.Clear();
        _quem = _b.Contexto.Sessao.Perfil?.Id;
        _forma = null;
        if (IsVisible) Atualizar();
    }

    private static IEnumerable<Comando> DeVoz(Personagem p) => p.Comandos.Where(c => c.Gatilho == Gatilho.Palavra && !c.Palavras.IsEmpty);
    private List<string> Faltam() => _b.Oficina.Atual is not { } p ? [] : [.. DeVoz(p).SelectMany(c => c.Palavras).Distinct(StringComparer.CurrentCultureIgnoreCase).Where(t => !_perfil.Tem(t))];

    public void Atualizar()
    {
        if (_b.Oficina.Atual is not { } p) return;
        _perfil.Ler();
        var opcoes = p.Expressoes.Select(e => new Opcao(e.Id, e.Nome)).ToList();
        if (!p.EmCamadas) opcoes.Insert(0, new(UmaImagem, "Uma imagem PNG…"));
        opcoes.Add(new(Normal, "Voltar ao rosto normal"));
        if (!opcoes.SequenceEqual(_mostrar.Items.Cast<Opcao>()))
        {
            var antes = (_mostrar.SelectedItem as Opcao)?.Id;
            _mostrar.ItemsSource = opcoes;
            _mostrar.SelectedItem = opcoes.Find(o => o.Id == antes) ?? opcoes[0];
        }
        var faltam = Faltam();
        _faltam.Visibility = faltam.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        _faltam.Content = faltam.Count == 1 ? $"Cadastrar “{faltam[0]}” no meu perfil" : $"Cadastrar {faltam.Count} palavras no meu perfil";
        var forma = $"{p.Id}|{string.Join('|', DeVoz(p).Select(c => $"{c.Id},{c.Ligado},{string.Join('+', c.Palavras)},{c.Acao},{c.Confianca},{Falta(p, p.Expressoes.Achar(c.Expressoes.FirstOrDefault()))},{string.Join('+', c.Expressoes)}"))}|{string.Join('|', p.Expressoes.Select(e => e.Id + e.Nome))}"
            + $"|{string.Join('|', _perfil.Itens.Select(i => $"{i.Id}:{i.EmUso}"))}|{_gravada}";
        if (forma != _forma)
        {
            _forma = forma;
            Lila.Visual.Refazer(_cartoes, () =>
            {
                _ler.Clear();
                _testes.Clear();
                _cartoes.Children.Clear();
                foreach (var c in DeVoz(p)) _cartoes.Children.Add(Cartao(p, c));
                MostrarSoltas(p);
            }, "Parar de gravar", ComVoz(_andamento.Keys.FirstOrDefault() ?? ""));
        }
        foreach (var ler in _ler) ler();
        Passar();
    }

    // Centenas de cartões travariam a janela.
    private const int MaximoDeSoltas = 60;

    /// <summary>As palavras do perfil que este personagem ainda não usa.</summary>
    private void MostrarSoltas(Personagem p)
    {
        var usadas = Citados.Palavras(p, _b.Contexto.Sessao.Perfil?.Nome).Concat(DeVoz(p).SelectMany(c => c.Palavras)).ToHashSet(StringComparer.CurrentCultureIgnoreCase);
        var soltas = _perfil.Itens.Where(i => !usadas.Contains(i.Texto)).OrderBy(i => i.Texto, StringComparer.CurrentCultureIgnoreCase).ToList();
        if (soltas.Count == 0) return;
        _cartoes.Children.Add(new TextBlock { Text = "Cadastradas, sem expressão", Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, 8, 0, 6) });
        foreach (var i in soltas.Take(MaximoDeSoltas)) _cartoes.Children.Add(Solta(p, i));
        if (soltas.Count > MaximoDeSoltas) _cartoes.Children.Add(new TextBlock { Text = $"E mais {soltas.Count - MaximoDeSoltas}. Todas estão na tela Vocabulário.", Style = Campos.Estilo("Fraco") });
    }

    private Border Solta(Personagem p, Item item)
    {
        var (situacao, cor) = _perfil.Treino(item.Texto);
        var tudo = new StackPanel { Children = { new TextBlock { Text = $"“{item.Texto}”", FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap }, Dito(situacao, cor) } };
        var botoes = new WrapPanel { Margin = new(0, 6, 0, 0), Children = { BotaoDeGravar(item, item.Texto) } };
        if (!p.Expressoes.IsEmpty)
        {
            var mostrar = new ComboBox { MinWidth = 170, Margin = new(0, 0, 6, 6), ItemsSource = (Opcao[])[new(null, "Mostrar uma expressão…"), .. p.Expressoes.Select(e => new Opcao(e.Id, e.Nome))], SelectedIndex = 0 };
            AutomationProperties.SetName(mostrar, $"O que “{item.Texto}” mostra");
            mostrar.SelectionChanged += (_, _) =>
            {
                if (mostrar.SelectedItem is Opcao { Id: { } id }) _b.Tentar(() => _b.Oficina.Mudar(q => PalavrasDaExpressao.Ligar(q, id, item.Texto)));
            };
            botoes.Children.Add(mostrar);
        }
        botoes.Children.Add(Botao("Mudar nome", $"Mudar o nome de “{item.Texto}”", () => Renomear(item)));
        botoes.Children.Add(Botao("Excluir", $"Excluir “{item.Texto}” do perfil, com as gravações", () => Excluir(item)));
        tudo.Children.Add(botoes);
        if (_andamento.TryGetValue(item.Texto, out var a)) tudo.Children.Add(Dito(a.Frase, a.Cor));
        return Moldura(tudo);
    }

    private static Border Moldura(UIElement conteudo) => new() { BorderBrush = (Brush)Bancada.Recurso("Borda"), BorderThickness = new(1), CornerRadius = new(8), Padding = new(12, 10, 12, 6), Margin = new(0, 0, 0, 8), Child = conteudo };

    private static TextBlock Dito(string texto, string cor) => new() { Text = texto, FontSize = 13, TextWrapping = TextWrapping.Wrap, Margin = new(0, 3, 0, 0), Foreground = (Brush)Bancada.Recurso(cor) };

    private static Button Botao(string texto, string nome, Action fazer)
    {
        var b = new Button { Content = texto, Margin = new(0, 0, 6, 6), ToolTip = nome };
        AutomationProperties.SetName(b, nome);
        b.Click += (_, _) => fazer();
        return b;
    }

    private static string ComVoz(string frase) => $"Gravar a minha voz dizendo “{frase}”";

    private Button BotaoDeGravar(Item item, string frase)
    {
        var agora = _gravada == item.Texto;
        var b = Botao(agora ? "Parar" : "Gravar a minha voz", agora ? "Parar de gravar" : ComVoz(frase), () => Gravar(item));
        b.MinWidth = 166; // “Parar” é menor, e o botão do lado não pode vir parar embaixo do ponteiro
        b.IsEnabled = agora || _gravada is null;
        return b;
    }

    public void Passar()
    {
        _ouvida.Text = PalavrasDoPerfil.Ouvida(_b.Contexto, _b.Painel);
        foreach (var (botao, expressao) in _testes) botao.Content = _b.Oficina.Testando == expressao ? "Parar o teste" : "Testar";
    }

    private Border Cartao(Personagem p, Comando c)
    {
        var frase = string.Join("” e depois “", c.Palavras);
        var expressao = p.Expressoes.Achar(c.Expressoes.FirstOrDefault());
        var mostra = c.Acao == AcaoDoComando.Cancelar ? "volta ao rosto normal" : expressao is null ? "nada escolhido" : $"{(c.Acao == AcaoDoComando.Alternar ? "liga e desliga" : "mostra")} {expressao.Nome}";
        var tudo = new StackPanel { Children = { new TextBlock { Text = $"“{frase}”{(c.Ligado ? "" : ", desligada")}: {mostra}", FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap } } };
        var item = c.Palavras.Length == 1 ? _perfil.Achar(c.Palavras[0]) : null;
        var (situacao, cor) = c.Palavras.Any(t => !_perfil.Tem(t)) ? ("Não está no seu perfil de voz, então não será ouvida.", "Amarelo")
            : item is null ? ("Cada palavra é treinada na tela Treinamento.", "Texto")
            : item.EmUso == 0 ? ($"Falta gravar a sua voz. Grave {Sugeridas} vezes, ou o programa quase não vai reconhecer.", "Amarelo")
            : item.EmUso < Sugeridas ? ($"{item.EmUso} de {Sugeridas} gravações da sua voz.", "Texto") : ($"{item.EmUso} gravações da sua voz.", "Verde");
        tudo.Children.Add(Dito(situacao, cor));
        if (!c.Ligado) tudo.Children.Add(Dito("Desligada: dizer a palavra não faz isto.", "Amarelo"));
        if (item is not null && MotorVocal.Pronunciar(item.Pronuncia.Split(',')[0]).Split(' ', StringSplitOptions.RemoveEmptyEntries).Length < 4)
            tudo.Children.Add(Dito("É curta: só vale dita sozinha, com uma pausa antes e depois.", "Texto"));
        if (Parecidas.Achar(c.Palavras[0], p.Comandos.Where(o => o.Id != c.Id && o.Ligado && o.Gatilho == Gatilho.Palavra).SelectMany(o => o.Palavras)) is { } outra)
            tudo.Children.Add(Dito($"Soa parecido com “{outra}”. Uma pode ser ouvida no lugar da outra.", "Amarelo"));
        if (c.Acao != AcaoDoComando.Cancelar && Falta(p, expressao) is { } falta) tudo.Children.Add(Dito(falta, "Amarelo"));

        if (expressao is null && c.Acao != AcaoDoComando.Cancelar && !p.Expressoes.IsEmpty)
        {
            var qual = new Campos(_b.Oficina);
            qual.Escolha("Mostrar", q => [new("", "Escolha um rosto"), .. q.Expressoes.Select(e => new Opcao(e.Id, e.Nome))], _ => "",
                (q, v) => v is not { Length: > 0 } ? q : q with { Comandos = q.Comandos.Trocar(c.Id, x => x with { Expressoes = [v] }) });
            tudo.Children.Add(qual);
            _ler.Add(qual.Atualizar);
        }
        // Em uma imagem só, dá para trocar as figuras aqui mesmo.
        if (expressao is not null && c.Acao != AcaoDoComando.Cancelar)
        {
            var id = expressao.Id;
            if (!p.EmCamadas)
            {
                Troca? T(Personagem q) => q.Expressoes.Achar(id)?.Trocas.FirstOrDefault(t => t.Camada == q.Camadas[0].Id);
                Personagem Com(Personagem q, Func<Troca, Troca> f) => q with
                {
                    Expressoes = q.Expressoes.Trocar(id, e => e with { Trocas = [.. e.Trocas.Where(t => t.Camada != q.Camadas[0].Id), f(T(q) ?? new Troca(q.Camadas[0].Id, null))] }),
                };
                Espaco[] espacos =
                [
                    new(_b, "Calado", "A imagem desta palavra.", q => T(q)?.Silencio, (q, v) => Com(q, t => t with { Silencio = v }), 56),
                    new(_b, "Falando", "Opcional. Com duas ou mais imagens, a boca se mexe.", q => T(q)?.Fala, (q, v) => Com(q, t => t with { Fala = v }), 56),
                ];
                var fila = new WrapPanel { Margin = new(0, 6, 0, 0) };
                foreach (var e in espacos) fila.Children.Add(e);
                tudo.Children.Add(fila);
                _ler.Add(() => { foreach (var e in espacos) e.Atualizar(); });
            }
            var tempo = new Campos(_b.Oficina);
            tempo.Escolha("Fica por", q =>
                {
                    Opcao[] fixas = [new("3000", "3 segundos"), new("5000", "5 segundos"), new("10000", "10 segundos"), new("0", "Até eu desligar")];
                    var atual = Duracao(q);
                    return fixas.Any(o => o.Id == atual) ? fixas : [.. fixas, new(atual, $"{(q.Expressoes.Achar(id)?.DuracaoMs ?? 0) / 1000:0.#} segundos")];
                },
                Duracao, (q, v) => Aparicoes.ComFim(q, id, e => e with { DuracaoMs = int.Parse(v!, System.Globalization.CultureInfo.InvariantCulture) }));
            string Duracao(Personagem q) => $"{(int)(q.Expressoes.Achar(id)?.DuracaoMs ?? 0)}";
            tudo.Children.Add(tempo);
            _ler.Add(tempo.Atualizar);
        }

        var botoes = new WrapPanel { Margin = new(0, 6, 0, 0) };
        if (item is not null)
        {
            botoes.Children.Add(BotaoDeGravar(item, frase));
            botoes.Children.Add(Botao("Mudar nome", $"Mudar o nome de “{frase}”", () => Renomear(item)));
        }
        if (expressao is not null && c.Acao != AcaoDoComando.Cancelar)
        {
            var testar = Botao("Testar", $"Mostrar {expressao.Nome} até tocar de novo", () => _b.Tentar(() =>
            {
                _b.Oficina.Testar(_b.Oficina.Testando == expressao.Id ? null : expressao.Id);
                Passar();
            }));
            testar.MinWidth = 116;
            _testes.Add((testar, expressao.Id));
            botoes.Children.Add(testar);
        }
        if (!c.Ligado) botoes.Children.Add(Botao("Ligar", $"Voltar a usar “{frase}”", () =>
        {
            if (_b.Oficina.Atual is { } q && PalavrasNaExpressao.PodeReligar(_b.Janela!, q, c)) _b.Oficina.Mudar(x => PalavrasDaExpressao.Religar(x, c.Id));
        }));
        // Os comandos feitos antes da 0.10.1 pedem mais certeza do que uma voz pouco treinada alcança.
        if (c.Confianca > Comando.ConfiancaFacil)
            botoes.Children.Add(Botao("Aceitar mais fácil", $"Hoje exige {c.Confianca:P0} de certeza. Passa a aceitar com {Comando.ConfiancaFacil:P0}.",
                () => _b.Oficina.Mudar(q => q with { Comandos = q.Comandos.Trocar(c.Id, x => x with { Confianca = Comando.ConfiancaFacil }) })));
        botoes.Children.Add(Botao("Tirar", $"Tirar “{frase}” deste personagem", () => _b.Oficina.Mudar(q => Comandos.Excluir(q, c.Id))));
        tudo.Children.Add(botoes);
        // Embaixo dos botões: em cima, a frase tiraria o Parar do lugar.
        if (_andamento.TryGetValue(c.Palavras[0], out var a)) tudo.Children.Add(Dito(a.Frase, a.Cor));
        return Moldura(tudo);
    }

    /// <summary>Por que ouvir a palavra não mudaria nada na tela; nulo se está tudo certo.</summary>
    private static string? Falta(Personagem p, Expressao? e) => e is null ? "Falta escolher o que aparece."
        : e.Trocas.IsEmpty && e.Movimentos.IsEmpty && e.Cor.Length == 0 ? "Falta a imagem: ponha uma em Calado, ou o rosto não muda."
        : !p.EmCamadas && e.Trocas.Any(t => t.Silencio is null && t.Fala is null) ? "Falta a imagem: sem ela, o personagem some." : null;

    // --- O que a pessoa faz ---

    private async void Criar()
    {
        if (_b.Oficina.Atual is not { } p) return;
        _aviso.Text = "";
        var frase = string.Join(' ', _frase.Text.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        if (frase.Length == 0)
        {
            _aviso.Text = "Escreva primeiro a palavra ou frase.";
            _frase.Focus();
            return;
        }
        if (DeVoz(p).Where(c => c.Palavras.Length == 1 && string.Equals(c.Palavras[0], frase, StringComparison.CurrentCultureIgnoreCase)).ToList() is { Count: > 0 } iguais)
        {
            _aviso.Text = iguais.Any(c => c.Ligado) ? $"“{frase}” já está na lista abaixo." : $"“{frase}” já está na lista abaixo, desligada. Toque em Ligar para usar de novo.";
            return;
        }
        if (p.Comandos.FirstOrDefault(c => c.Ligado && string.Equals(Comandos.Encerra(p, c), frase, StringComparison.CurrentCultureIgnoreCase)) is { } fim)
        {
            _aviso.Text = $"“{frase}” já encerra “{PalavrasDaExpressao.Faz(p, fim)}”. Use outra palavra.";
            return;
        }
        var mostrar = (_mostrar.SelectedItem as Opcao)?.Id;
        var arquivos = mostrar == UmaImagem ? Bancada.EscolherImagens() : null;
        if (mostrar == UmaImagem && arquivos is null) return;
        if (!await NoPerfil([frase]) || _b.Oficina.Atual?.Id != p.Id) return;
        var comando = new Comando
        {
            Id = Personagem.NovoId(), Nome = frase, Palavras = [frase], Confianca = Comando.ConfiancaFacil, Acao = mostrar == Normal ? AcaoDoComando.Cancelar : AcaoDoComando.Ativar,
            Expressoes = mostrar is null or Normal or UmaImagem ? [] : [mostrar],
        };
        if (arquivos is null) _b.Oficina.Mudar(q => q with { Comandos = q.Comandos.Add(comando) });
        else
            await _b.ImportarAnimacao(frase, arquivos, (q, animacao) =>
            {
                var e = new Expressao
                {
                    Id = Personagem.NovoId(), Nome = Bancada.NomeLivre(frase, q.Expressoes.Select(x => x.Nome)), DuracaoMs = 5000,
                    Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver, Trocas = [new Troca(q.Camadas[0].Id, animacao)],
                };
                return q with { Expressoes = q.Expressoes.Add(e), Comandos = q.Comandos.Add(comando with { Expressoes = [e.Id] }) };
            });
        _frase.Text = "";
    }

    private async void Cadastrar(List<string> frases) => await NoPerfil(frases);

    /// <summary>Garante um perfil em uso com estas palavras. O reconhecimento continua sendo só o do VozCore.</summary>
    private async Task<bool> NoPerfil(List<string> frases)
    {
        if (await _perfil.Cadastrar(frases) is not { } erro) return true;
        _aviso.Text = erro;
        return false;
    }

    private async void Renomear(Item item)
    {
        if (Dialogo.Perguntar(_b.Janela, "Mudar o nome da palavra", "As expressões que ela chama acompanham, e as gravações continuam. Para dizer outra coisa, crie uma palavra nova.", item.Texto) is not { } nome) return;
        _aviso.Text = "";
        try
        {
            // As outras formas de dizer continuam; só a primeira era a própria palavra.
            var formas = item.Pronuncia.StartsWith(item.Texto + ",", StringComparison.Ordinal) ? nome.Trim() + item.Pronuncia[item.Texto.Length..] : item.Pronuncia == item.Texto ? null : item.Pronuncia;
            _aviso.Text = await _b.Contexto.RenomearPalavra(item, nome, formas);
        }
        catch (Exception erro) when (erro is ErroDoBancoException or ErroDoMotorException)
        {
            _aviso.Text = erro.Message;
        }
        Atualizar();
    }

    private async void Excluir(Item item)
    {
        if (!Dialogo.Confirmar(_b.Janela, $"Excluir “{item.Texto}”?", item.Amostras == 0 ? "Ela deixa de ser reconhecida." : $"{Textos.Amostras(item.Amostras)} serão apagadas. Não dá para desfazer.", "Excluir")) return;
        try
        {
            _b.Contexto.Banco.ExcluirItem(item);
            await _b.Contexto.Atualizar(item);
        }
        catch (Exception erro) when (erro is ErroDoBancoException or ErroDoMotorException)
        {
            _aviso.Text = erro.Message;
        }
    }

    private async void Gravar(Item item)
    {
        if (_gravando is not null)
        {
            _gravando.Cancel();
            return;
        }
        using var cancelar = _gravando = new CancellationTokenSource();
        _gravada = item.Texto;
        try
        {
            await _b.Contexto.GravarVarias(item, Sugeridas, cancelar.Token, (frase, cor) =>
            {
                _andamento.Clear();
                _andamento[item.Texto] = (frase, cor);
                _forma = null;
                Atualizar();
            });
        }
        finally
        {
            (_gravando, _gravada, _forma) = (null, null, null);
            Atualizar();
        }
    }
}
