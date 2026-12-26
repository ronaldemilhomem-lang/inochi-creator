using System.Globalization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using VozCore.App.Lila;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.PngTube;

/// <summary>
/// O campo Palavra-chave de uma expressão: escolhe entre as palavras cadastradas, cria uma
/// nova e grava a voz, sem passar pelos comandos.
/// </summary>
internal sealed class PalavrasNaExpressao : StackPanel
{
    private readonly Contexto _contexto;
    private readonly Oficina _oficina;
    private readonly PalavrasDoPerfil _perfil;
    private readonly string _expressao;
    private readonly Action? _antesDeGravar;
    private readonly StackPanel _linhas = new();
    private readonly ComboBox _escolher = new() { MinHeight = 36 };
    private readonly TextBox _nova = new() { MaxLength = 60, MinHeight = 36 };
    private readonly Button _criar;
    private readonly TextBlock _dizer = Nota("", 13);
    private CancellationTokenSource? _gravando;
    private string? _gravada, _forma;
    // O que a gravação diz, dentro do cartão da palavra: embaixo de tudo ficaria fora da vista.
    private (string Palavra, string Frase, string Cor)? _dito;
    private TextBlock? _noCartao;
    private long? _quem;
    private bool _lendo;

    /// <param name="antesDeGravar">Para o que atrapalharia a gravação, como a fala simulada.</param>
    public PalavrasNaExpressao(Contexto contexto, Oficina oficina, string expressao, Action? antesDeGravar = null)
    {
        (_contexto, _oficina, _expressao, _antesDeGravar) = (contexto, oficina, expressao, antesDeGravar);
        _perfil = new(contexto);
        AutomationProperties.SetName(_escolher, "Escolher uma palavra cadastrada");
        AutomationProperties.SetName(_nova, "Palavra nova");
        AutomationProperties.SetLiveSetting(_dizer, AutomationLiveSetting.Polite);
        _criar = Botao("Criar palavra", Criar, cor: Amarelo);
        _criar.Margin = new(8, 0, 0, 0);
        _escolher.SelectionChanged += (_, _) =>
        {
            if (_lendo || _escolher.SelectedItem is not Opcao { Id: { } palavra }) return;
            Ligar(palavra);
        };
        _nova.KeyDown += (_, e) =>
        {
            if (e.Key != Key.Enter) return;
            e.Handled = true;
            Criar();
        };
        var nova = new DockPanel();
        DockPanel.SetDock(_criar, Dock.Right);
        nova.Children.Add(_criar);
        nova.Children.Add(_nova);
        foreach (var e in new UIElement[] { _linhas, _escolher.Com(0, 2, 0, 8), Nota("Ou escreva uma nova. Palavras longas acertam mais.", 13).Com(0, 0, 0, 4), nova, _dizer.Com(0, 6, 0, 4) }) Children.Add(e);
        Loaded += (_, _) =>
        {
            contexto.PerfilMudou += AoMudarPerfil;
            Atualizar();
        };
        Unloaded += (_, _) =>
        {
            contexto.PerfilMudou -= AoMudarPerfil;
            _gravando?.Cancel();
        };
        Atualizar();
    }

    private void AoMudarPerfil() => Atualizar();

    public void Atualizar()
    {
        if (_oficina.Atual is not { } p || p.Expressoes.Achar(_expressao) is null) return;
        _perfil.Ler();
        if (_quem != _contexto.Sessao.Perfil?.Id) (_quem, _dito) = (_contexto.Sessao.Perfil?.Id, _gravada is null ? null : _dito);
        var minhas = PalavrasDaExpressao.De(p, _expressao);
        var forma = string.Join('|', minhas.Select(c => $"{c.Id},{c.Ligado},{c.SoSozinha},{c.Confianca},{string.Join('+', c.Palavras)}")) + $"|{_gravada}|{_contexto.Sessao.Perfil?.Id}|" + string.Join('|', _perfil.Itens.Select(i => $"{i.Texto}:{i.Amostras}"));
        if (forma != _forma)
        {
            _forma = forma;
            Refazer(_linhas, () =>
            {
                _noCartao = null;
                _linhas.Children.Clear();
                foreach (var c in minhas) _linhas.Children.Add(Linha(c));
                if (minhas.IsEmpty) _linhas.Children.Add(Nota("Nenhuma palavra chama esta expressão ainda.", 13).Com(0, 0, 0, 6));
            }, "Parar de gravar", ComVoz(_dito?.Palavra ?? ""));
        }
        var usadas = minhas.Where(c => c.Palavras.Length == 1).Select(c => c.Palavras[0]).ToHashSet(StringComparer.CurrentCultureIgnoreCase);
        Opcao[] opcoes = [new(null, _perfil.Itens.Count == 0 ? "Nenhuma palavra cadastrada ainda" : "Escolher uma palavra cadastrada…"),
            .. _perfil.Itens.Where(i => !usadas.Contains(i.Texto)).OrderBy(i => i.Texto, StringComparer.CurrentCultureIgnoreCase).Select(i => new Opcao(i.Texto, $"{i.Texto} ({Situacao(p, i)})"))];
        _lendo = true;
        if (!opcoes.SequenceEqual(_escolher.Items.Cast<Opcao>())) _escolher.ItemsSource = opcoes;
        _escolher.SelectedIndex = 0;
        _escolher.IsEnabled = opcoes.Length > 1;
        _lendo = false;
        _criar.IsEnabled = _gravando is null;
    }

    private string Situacao(Personagem p, Item i) =>
        PalavrasDaExpressao.Dono(p, _expressao, i.Texto) is { } dono ? $"em uso em {PalavrasDaExpressao.Faz(p, dono)}"
        : i.Amostras == 0 ? "falta gravar" : i.Amostras < PalavrasDoPerfil.Sugeridas ? $"{i.Amostras} de {PalavrasDoPerfil.Sugeridas} gravações" : "voz gravada";

    private static string ComVoz(string palavra) => $"Gravar “{palavra}” com a sua voz";

    private Border Linha(Comando c)
    {
        var frase = string.Join("” e depois “", c.Palavras);
        var falta = c.Palavras.OrderBy(w => _perfil.Achar(w)?.Amostras ?? -1).First();
        var (situacao, cor) = _perfil.Treino(falta);
        if (c.Palavras.Length > 1) situacao = $"“{falta}”: {Textos.NoMeio(situacao)}";
        var estado = Nota(situacao, 13);
        estado.Foreground = (Brush)Recurso(cor);
        var agora = _gravada == falta;
        var gravar = Pequeno(agora ? "Parar" : "Gravar minha voz", agora ? "Parar de gravar" : ComVoz(falta), () => Gravar(falta), Menta);
        gravar.MinWidth = 136; // “Parar” é menor, e o Tirar não pode vir parar embaixo do ponteiro
        gravar.IsEnabled = agora || _gravada is null;
        var botoes = new WrapPanel { Margin = new(0, 6, 0, 0), Children = { gravar } };
        if (!c.Ligado) botoes.Children.Add(Pequeno("Ligar", $"Voltar a usar “{frase}”", () =>
        {
            if (PodeReligar(Window.GetWindow(this)!, _oficina.Atual!, c)) Tentar(p => PalavrasDaExpressao.Religar(p, c.Id));
        }, Amarelo));
        botoes.Children.Add(Pequeno("Tirar", $"“{frase}” deixa de chamar esta expressão", () => Tentar(p => PalavrasDaExpressao.Tirar(p, _expressao, c.Id))));
        var sozinha = new CheckBox { Content = new TextBlock { Text = "Só quando dita sozinha", FontSize = 13 }, IsChecked = c.SoSozinha, ToolTip = "Com uma pausa antes e depois. Quase não erra no meio da conversa." };
        AutomationProperties.SetName(sozinha, $"“{frase}” só quando dita sozinha");
        sozinha.Click += (_, _) => Tentar(p => p with { Comandos = p.Comandos.Trocar(c.Id, x => x with { SoSozinha = sozinha.IsChecked == true }) });
        var tudo = Pilha(Letra($"“{frase}”{(c.Ligado ? "" : ", desligada")}", 15), estado);
        if (_oficina.Atual is { } p && Parecidas.Achar(c.Palavras[0], p.Comandos.Where(o => o.Id != c.Id && o.Ligado && o.Gatilho == Gatilho.Palavra).SelectMany(o => o.Palavras)) is { } outra)
        {
            var aviso = Nota($"Soa parecido com “{outra}”. Uma pode ser ouvida no lugar da outra.", 13);
            aviso.Foreground = (Brush)Recurso("Amarelo");
            tudo.Children.Add(aviso);
        }
        if (c.Perfil.Length > 0) tudo.Children.Add(Nota($"Só com o perfil {c.Perfil}.", 13));
        tudo.Children.Add(botoes);
        // Embaixo dos botões: em cima, uma frase maior tiraria o Parar do lugar.
        if (_dito is { } dito && c.Palavras.Contains(dito.Palavra, StringComparer.CurrentCultureIgnoreCase))
        {
            _noCartao = Nota(dito.Frase, 14);
            (_noCartao.Foreground, _noCartao.FontWeight) = ((Brush)Recurso(dito.Cor), FontWeights.SemiBold);
            AutomationProperties.SetLiveSetting(_noCartao, AutomationLiveSetting.Polite);
            tudo.Children.Add(_noCartao);
        }
        tudo.Children.Add(sozinha);
        tudo.Children.Add(Certeza(c, frase));
        return new Border { CornerRadius = new(14), Background = Tinta("#FFFBEC"), Padding = new(12, 8, 12, 8), Margin = new(0, 0, 0, 6), Child = tudo };
    }

    private DockPanel Certeza(Comando c, string frase)
    {
        var escolher = new ComboBox { MinWidth = 90, IsEditable = false };
        var atual = (int)Math.Round(c.Confianca * 100);
        foreach (var v in Enumerable.Range(1, 9).Select(i => i * 10).Append(atual).Distinct().Order()) escolher.Items.Add($"{v}%");
        escolher.SelectedItem = $"{atual}%";
        AutomationProperties.SetName(escolher, $"Certeza para aceitar “{frase}”");
        escolher.SelectionChanged += (_, _) =>
        {
            if (escolher.SelectedItem is string s && int.Parse(s.TrimEnd('%'), CultureInfo.InvariantCulture) is var v && v != atual)
                Tentar(p => p with { Comandos = p.Comandos.Trocar(c.Id, x => x with { Confianca = v / 100f }) });
        };
        var texto = new TextBlock { Text = "Certeza para aceitar", FontSize = 13, VerticalAlignment = VerticalAlignment.Center };
        var linha = new DockPanel { Margin = new(0, 6, 0, 4), ToolTip = "Mais baixa acha mais palavras e engana mais. Abaixo de 50%, deixe ligado “Só quando dita sozinha”." };
        DockPanel.SetDock(escolher, Dock.Right);
        linha.Children.Add(escolher);
        linha.Children.Add(texto);
        return linha;
    }

    private static Button Pequeno(string texto, string ajuda, Action fazer, string? cor = null)
    {
        var b = Botao(texto, fazer, cor: cor);
        (b.FontSize, b.Padding, b.MinHeight, b.Margin, b.ToolTip) = (13, new(10, 4, 10, 4), 30, new(0, 0, 6, 6), ajuda);
        AutomationProperties.SetName(b, ajuda);
        return b;
    }

    private void Dizer(string texto, string cor) => (_dizer.Text, _dizer.Foreground) = (texto, (Brush)Recurso(cor));

    private void DizerNoCartao(string palavra, string frase, string cor)
    {
        _dito = (palavra, frase, cor);
        if (_noCartao is null) _forma = null;
        else (_noCartao.Text, _noCartao.Foreground) = (frase, (Brush)Recurso(cor));
        if (_forma is null) Atualizar();
    }

    private bool Tentar(Func<Personagem, Personagem> mudar)
    {
        Dizer("", "Texto");
        try
        {
            _oficina.Mudar(mudar);
            return true;
        }
        catch (ErroDoPngTubeException erro)
        {
            Dizer(erro.Message, "Vermelho");
            return false;
        }
        finally
        {
            Atualizar();
        }
    }

    /// <summary>Se outro comando ficou com a palavra, pergunta antes de tirar dele.</summary>
    internal static bool PodeReligar(Window janela, Personagem p, Comando c) => PalavrasDaExpressao.Repetido(p, c.Id) is not { } outro
        || EscolhaDaPalavra.Perguntar(janela, string.Join(" ", c.Palavras), PalavrasDaExpressao.Faz(p, outro), false) == EscolhaDaPalavra.Resposta.Trocar;

    private bool Ligar(string palavra)
    {
        if (_oficina.Atual is not { } p) return false;
        var trocar = false;
        if (PalavrasDaExpressao.Dono(p, _expressao, palavra) is { Encerrar: var fim } dono && !string.Equals(fim, palavra, StringComparison.CurrentCultureIgnoreCase))
        {
            trocar = EscolhaDaPalavra.Perguntar(Window.GetWindow(this)!, palavra, PalavrasDaExpressao.Faz(p, dono), false) == EscolhaDaPalavra.Resposta.Trocar;
            if (!trocar)
            {
                Atualizar(); // a lista volta ao começo
                return false;
            }
        }
        return Tentar(q => PalavrasDaExpressao.Ligar(q, _expressao, palavra, trocar));
    }

    private async void Criar()
    {
        var palavra = Reacoes.Limpa(_nova.Text);
        if (palavra.Length == 0)
        {
            Dizer("Escreva primeiro a palavra.", "Amarelo");
            _nova.Focus();
            return;
        }
        if (!_criar.IsEnabled) return;
        _criar.IsEnabled = false;
        var erro = await _perfil.Cadastrar([palavra]);
        _criar.IsEnabled = true;
        if (erro is not null) Dizer(erro, "Vermelho");
        else if (Ligar(_perfil.Achar(palavra)?.Texto ?? palavra)) _nova.Text = "";
    }

    private async void Gravar(string palavra)
    {
        if (_gravando is not null)
        {
            _gravando.Cancel();
            return;
        }
        _antesDeGravar?.Invoke();
        using var cancelar = _gravando = new CancellationTokenSource();
        _gravada = palavra;
        (_dito, _noCartao) = (null, null);
        Dizer("", "Texto");
        void Falar(string frase, string cor) => DizerNoCartao(palavra, frase, cor);
        var estavaLigado = _contexto.Sessao.Ligada;
        try
        {
            if (await _perfil.Cadastrar([palavra]) is { } erro) Falar(erro, "Vermelho");
            else if (_perfil.Achar(palavra) is { } item)
            {
                Falar("Abrindo o microfone.", "Texto");
                await _contexto.GravarVarias(item, PalavrasDoPerfil.Sugeridas, cancelar.Token, Falar);
            }
        }
        finally
        {
            (_gravando, _gravada) = (null, null);
            if (!estavaLigado && _contexto.Sessao.Ligada) _contexto.Sessao.Encerrar();
            Atualizar();
        }
    }
}
