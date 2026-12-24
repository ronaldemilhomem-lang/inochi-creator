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
/// Da palavra ao rosto em um lugar só: cadastra a frase no perfil, cria o comando e a
/// expressão, e grava a voz da pessoa. As telas completas continuam mostrando o mesmo.
/// </summary>
internal sealed class AbaPalavras : AbaDeCampos, IAba
{
    private const int Sugeridas = 5;
    private const string UmaImagem = "imagem", Normal = "normal";

    private readonly Bancada _b;
    private readonly TextBox _frase = new() { MaxLength = 60, MinWidth = 150, MinHeight = 40 };
    private readonly ComboBox _mostrar = new() { MinWidth = 170, MinHeight = 40 };
    private readonly TextBlock _aviso = Texto("Amarelo"), _ouvida = Texto("Texto");
    private readonly StackPanel _cartoes = new() { Margin = new(0, 6, 0, 0) };
    private readonly Button _faltam = new() { HorizontalAlignment = HorizontalAlignment.Left, Margin = new(0, 8, 0, 0) };
    private readonly Dictionary<string, (string Frase, string Cor)> _andamento = [];
    private readonly List<Action> _ler = [];
    private Dictionary<string, Item> _itens = new(StringComparer.CurrentCultureIgnoreCase);
    private CancellationTokenSource? _gravando;
    private string? _gravada, _forma;

    public AbaPalavras(Bancada b)
    {
        _b = b;
        AutomationProperties.SetName(_frase, "Quando eu disser");
        AutomationProperties.SetName(_mostrar, "O personagem mostra");
        var criar = new Button { Content = "Criar", Style = Campos.Estilo("BotaoPrincipal"), VerticalAlignment = VerticalAlignment.Bottom };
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
                new TextBlock { Text = "Fale uma palavra e o rosto muda", Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, 0, 0, 6) },
                new TextBlock { Text = "Escreva a palavra ou frase, escolha o que aparece e toque em Criar. Depois grave a sua voz. Palavras longas acertam mais.", Style = Campos.Estilo("Fraco"), Margin = new(0, 0, 0, 8) },
                new WrapPanel { Children = { Campo("Quando eu disser", _frase), Campo("O personagem mostra", _mostrar), Campos.Com(criar, new(0, 0, 8, 6)) } },
                _aviso, _ouvida, _faltam, _cartoes, prontas,
            },
        };
        b.Contexto.PerfilMudou += AoMudarPerfil;
        Unloaded += (_, _) => _gravando?.Cancel();
    }

    private static TextBlock Texto(string cor) => new() { FontSize = 13, TextWrapping = TextWrapping.Wrap, Margin = new(0, 4, 0, 0), Foreground = (Brush)Bancada.Recurso(cor) };
    private static StackPanel Campo(string nome, FrameworkElement campo) => new()
    {
        Margin = new(0, 0, 8, 6), Children = { new TextBlock { Text = nome, FontSize = 13, Margin = new(0, 0, 0, 4) }, campo },
    };

    // --- O que está valendo ---

    private void AoMudarPerfil()
    {
        _forma = null;
        if (IsVisible) Atualizar();
    }

    private static IEnumerable<Comando> DeVoz(Personagem p) => p.Comandos.Where(c => c.Gatilho == Gatilho.Palavra && !c.Palavras.IsEmpty);
    private List<string> Faltam() => _b.Oficina.Atual is not { } p ? [] : [.. DeVoz(p).SelectMany(c => c.Palavras).Distinct(StringComparer.CurrentCultureIgnoreCase).Where(t => !_itens.ContainsKey(t))];

    public void Atualizar()
    {
        if (_b.Oficina.Atual is not { } p) return;
        LerItens();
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
        var forma = $"{p.Id}|{string.Join('|', DeVoz(p).Select(c => $"{c.Id},{string.Join('+', c.Palavras)},{c.Acao},{c.Confianca},{Falta(p, p.Expressoes.Achar(c.Expressoes.FirstOrDefault()))},{string.Join('+', c.Expressoes)}"))}|{string.Join('|', p.Expressoes.Select(e => e.Id + e.Nome))}"
            + $"|{string.Join('|', _itens.Values.Select(i => $"{i.Id}:{i.Amostras}"))}|{_gravada}";
        if (forma != _forma)
        {
            _forma = forma;
            _ler.Clear();
            _cartoes.Children.Clear();
            foreach (var c in DeVoz(p)) _cartoes.Children.Add(Cartao(p, c));
        }
        foreach (var ler in _ler) ler();
        Passar();
    }

    private void LerItens()
    {
        try
        {
            var itens = _b.Contexto.Sessao.Perfil is { } perfil ? _b.Contexto.Banco.Itens(perfil.Id).Where(i => i.Tipo == TipoDeItem.Palavra) : [];
            _itens = new(StringComparer.CurrentCultureIgnoreCase);
            foreach (var i in itens) _itens[i.Texto] = i;
        }
        catch (ErroDoBancoException)
        {
            // A tela Perfis explica o que houve.
        }
    }

    public void Passar()
    {
        if (!_b.Contexto.Sessao.Ligada)
        {
            _ouvida.Text = "O microfone está desligado. As palavras só funcionam com ele ligado.";
            return;
        }
        if (_b.Painel?.UltimaOuvida is not { } u)
        {
            _ouvida.Text = "Nenhuma palavra ouvida ainda. Diga uma das suas.";
            return;
        }
        var certeza = $"“{u.Palavra.Texto}” às {u.Palavra.Hora:HH:mm:ss}, com {u.Palavra.Confianca:P0} de certeza";
        _ouvida.Text = u.Aceita || (u.Sozinha && u.Palavra.Confianca >= SessaoDeVoz.MinimaSozinha) ? $"Ouvi {certeza}."
            : $"Ouvi algo parecido com {certeza}: é pouco para valer. Grave mais a sua voz, ou diga com uma pausa antes e depois.";
    }

    private Border Cartao(Personagem p, Comando c)
    {
        var frase = string.Join("” e depois “", c.Palavras);
        var expressao = p.Expressoes.Achar(c.Expressoes.FirstOrDefault());
        var mostra = c.Acao == AcaoDoComando.Cancelar ? "volta ao rosto normal" : expressao is null ? "nada escolhido" : $"mostra {expressao.Nome}";
        var tudo = new StackPanel { Children = { new TextBlock { Text = $"“{frase}”: {mostra}", FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap } } };
        var item = c.Palavras.Length == 1 ? _itens.GetValueOrDefault(c.Palavras[0]) : null;
        var (situacao, cor) = c.Palavras.Any(t => !_itens.ContainsKey(t)) ? ("Não está no seu perfil de voz, então não será ouvida.", "Amarelo")
            : item is null ? ("Cada palavra é treinada na tela Treinamento.", "Texto")
            : item.Amostras == 0 ? ($"Falta gravar a sua voz. Grave {Sugeridas} vezes, ou o programa quase não vai reconhecer.", "Amarelo")
            : item.Amostras < Sugeridas ? ($"{item.Amostras} de {Sugeridas} gravações da sua voz.", "Texto") : ($"{item.Amostras} gravações da sua voz.", "Verde");
        tudo.Children.Add(Dito(situacao, cor));
        if (item is not null && MotorVocal.Pronunciar(item.Pronuncia.Split(',')[0]).Split(' ', StringSplitOptions.RemoveEmptyEntries).Length < 4)
            tudo.Children.Add(Dito("É curta: só vale dita sozinha, com uma pausa antes e depois.", "Texto"));
        if (Parecidas.Achar(c.Palavras[0], p.Comandos.Where(o => o.Id != c.Id && o.Gatilho == Gatilho.Palavra).SelectMany(o => o.Palavras)) is { } outra)
            tudo.Children.Add(Dito($"Soa parecido com “{outra}”. Uma pode ser ouvida no lugar da outra.", "Amarelo"));
        if (c.Acao != AcaoDoComando.Cancelar && Falta(p, expressao) is { } falta) tudo.Children.Add(Dito(falta, "Amarelo"));
        if (_andamento.TryGetValue(c.Palavras[0], out var a)) tudo.Children.Add(Dito(a.Frase, a.Cor));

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
                    Opcao[] fixas = [new("3000", "3 segundos"), new("5000", "5 segundos"), new("10000", "10 segundos"), new("0", "Até outra palavra")];
                    var atual = Duracao(q);
                    return fixas.Any(o => o.Id == atual) ? fixas : [.. fixas, new(atual, $"{(q.Expressoes.Achar(id)?.DuracaoMs ?? 0) / 1000:0.#} segundos")];
                },
                Duracao, (q, v) => q with { Expressoes = q.Expressoes.Trocar(id, e => e with { DuracaoMs = int.Parse(v!, System.Globalization.CultureInfo.InvariantCulture) }) });
            string Duracao(Personagem q) => $"{(int)(q.Expressoes.Achar(id)?.DuracaoMs ?? 0)}";
            tudo.Children.Add(tempo);
            _ler.Add(tempo.Atualizar);
        }

        var botoes = new WrapPanel { Margin = new(0, 6, 0, 0) };
        if (item is not null)
        {
            var agora = _gravada == item.Texto;
            var gravar = Botao(agora ? "Cancelar" : "Gravar a minha voz", $"Gravar a minha voz dizendo “{frase}”", () => Gravar(item));
            gravar.IsEnabled = agora || _gravada is null;
            botoes.Children.Add(gravar);
        }
        if (expressao is not null && c.Acao != AcaoDoComando.Cancelar)
            botoes.Children.Add(Botao("Testar", $"Mostrar {expressao.Nome} até tocar em Parar o teste", () => _b.Tentar(() => _b.Oficina.Testar(expressao.Id))));
        // Os comandos feitos antes da 0.10.1 pedem mais certeza do que uma voz pouco treinada alcança.
        if (c.Confianca > Comando.ConfiancaFacil)
            botoes.Children.Add(Botao("Aceitar mais fácil", $"Hoje exige {c.Confianca:P0} de certeza. Passa a aceitar com {Comando.ConfiancaFacil:P0}.",
                () => _b.Oficina.Mudar(q => q with { Comandos = q.Comandos.Trocar(c.Id, x => x with { Confianca = Comando.ConfiancaFacil }) })));
        botoes.Children.Add(Botao("Tirar", $"Tirar “{frase}” deste personagem", () => _b.Oficina.Mudar(q => q with { Comandos = q.Comandos.RemoveAll(x => x.Id == c.Id) })));
        tudo.Children.Add(botoes);
        return new Border { BorderBrush = (Brush)Bancada.Recurso("Borda"), BorderThickness = new(1), CornerRadius = new(8), Padding = new(12, 10, 12, 6), Margin = new(0, 0, 0, 8), Child = tudo };

        static TextBlock Dito(string texto, string cor) => new() { Text = texto, FontSize = 13, TextWrapping = TextWrapping.Wrap, Margin = new(0, 3, 0, 0), Foreground = (Brush)Bancada.Recurso(cor) };
        static Button Botao(string texto, string nome, Action fazer)
        {
            var b = new Button { Content = texto, Margin = new(0, 0, 6, 6), ToolTip = nome };
            AutomationProperties.SetName(b, nome);
            b.Click += (_, _) => fazer();
            return b;
        }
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
        if (DeVoz(p).Any(c => c.Palavras.Length == 1 && string.Equals(c.Palavras[0], frase, StringComparison.CurrentCultureIgnoreCase)))
        {
            _aviso.Text = $"“{frase}” já está na lista abaixo.";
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
        var c = _b.Contexto;
        try
        {
            if (c.Sessao.Perfil is null) await c.UsarPerfil(c.Banco.Perfis().FirstOrDefault() ?? c.Banco.CriarPerfil("Minha voz"));
            LerItens();
            foreach (var frase in frases.Where(f => !_itens.ContainsKey(f))) await c.Atualizar(c.Banco.CriarItem(c.Sessao.Perfil!.Id, TipoDeItem.Palavra, frase));
            return true;
        }
        catch (Exception erro) when (erro is ErroDoBancoException or ErroDoMotorException)
        {
            _aviso.Text = erro.Message;
            return false;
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
            await _b.Contexto.Gravar(item, cancelar.Token, (frase, cor) =>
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
