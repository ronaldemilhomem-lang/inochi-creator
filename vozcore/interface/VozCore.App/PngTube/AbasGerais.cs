using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using Microsoft.Win32;
using VozCore.Nucleo;
using VozCore.PngTube;

namespace VozCore.App.PngTube;

/// <summary>Uma aba com um formulário só, que rola.</summary>
internal abstract class AbaDeCampos : ScrollViewer
{
    protected AbaDeCampos()
    {
        VerticalScrollBarVisibility = ScrollBarVisibility.Auto;
        Focusable = false;
        Padding = new(0, 0, 10, 0);
    }
}

/// <summary>A biblioteca de personagens e o caminho curto: quatro imagens e pronto.</summary>
internal sealed class AbaPersonagem : Grid, IAba
{
    private readonly Bancada _b;
    private readonly ListBox _lista = new();
    private readonly TextBlock _vazio = new() { Style = Campos.Estilo("Fraco"), Text = "Nenhum personagem ainda.", Margin = new(4) };
    private readonly Campos _campos;
    private readonly FrameworkElement _comeco;
    private readonly ScrollViewer _direita = new() { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Padding = new(0, 0, 10, 0) };
    private readonly Button[] _doAberto;
    private bool _listando;
    private string _listada = "\0";

    public AbaPersonagem(Bancada b, Action<string> abrirAba)
    {
        _b = b;
        ColumnDefinitions.Add(new ColumnDefinition { Width = new(1, GridUnitType.Star), MinWidth = 150, MaxWidth = 230 });
        ColumnDefinitions.Add(new ColumnDefinition { Width = new(12) });
        ColumnDefinitions.Add(new ColumnDefinition { Width = new(2, GridUnitType.Star) });
        AutomationProperties.SetName(_lista, "Personagens");
        var acoes = new WrapPanel { Margin = new(3, 0, 0, 0) };
        _doAberto =
        [
            Bancada.BotaoDeIcone("IconeCopiar", "Duplicar o personagem", () => _b.Tentar(() =>
            {
                var p = _b.Oficina.Atual!;
                _b.Oficina.SalvarJa();
                Usar(_b.Oficina.Estante.Duplicar(p, NomeLivre(p.Nome)).Id);
            })),
            Bancada.BotaoDeIcone("IconeExportar", "Exportar para um arquivo", Exportar),
            Bancada.BotaoDeIcone("IconeExcluir", "Excluir o personagem", Excluir),
        ];
        foreach (var botao in (Button[])[Bancada.BotaoDeIcone("IconeMais", "Novo personagem", Novo), Bancada.BotaoDeIcone("IconeImportar", "Trazer de um arquivo", Trazer), .. _doAberto])
            acoes.Children.Add(Campos.Com(botao, new(0, 0, 6, 6)));
        var esquerda = new DockPanel();
        DockPanel.SetDock(acoes, Dock.Top);
        esquerda.Children.Add(acoes);
        esquerda.Children.Add(new Grid { Children = { _vazio, _lista } });
        Children.Add(esquerda);
        SetColumn(_direita, 2);
        Children.Add(_direita);
        _lista.SelectionChanged += (_, _) =>
        {
            if (!_listando && _lista.SelectedItem is ListBoxItem { Tag: string id } && id != _b.Oficina.Atual?.Id) _b.Tentar(() => Usar(id));
        };
        Bancada.ReceberArquivos(this, Receber);
        Background = Brushes.Transparent;

        // Com nada aberto, a pessoa escolhe por onde começar.
        var comeco = new StackPanel();
        comeco.Children.Add(new TextBlock { Text = "Seu personagem em três passos", Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, 0, 0, 8) });
        foreach (var t in (string[])["1. Escolha uma imagem PNG calada e uma falando.", "2. Fale: o microfone liga sozinho nesta tela. Na aba Palavras, escolha o que faz o rosto mudar.", "3. No OBS, use a fonte “Personagem do VozCore”."])
            comeco.Children.Add(new TextBlock { Text = t, Margin = new(0, 0, 0, 4) });
        var botoes = new WrapPanel { Margin = new(0, 12, 0, 0) };
        botoes.Children.Add(Botao("Usar minhas imagens", Novo, true));
        botoes.Children.Add(Botao("Ver um exemplo", () => CriarExemplo(false)));
        botoes.Children.Add(Botao("Ver um exemplo em camadas", () => CriarExemplo(true)));
        botoes.Children.Add(Botao("Trazer de um arquivo", Trazer));
        comeco.Children.Add(botoes);
        _comeco = comeco;

        WrapPanel espacos = new(), bocas = new();
        Espaco E(string nome, string dica, Func<Camada, string?> ler, Func<Camada, string?, Camada> mudar)
        {
            var e = new Espaco(b, nome, dica, p => ler(p.Camadas[0]), (p, v) => p with { Camadas = p.Camadas.SetItem(0, mudar(p.Camadas[0], v)) });
            espacos.Children.Add(e);
            return e;
        }
        // As cinco vogais mudam mais o rosto. As outras ficam na aba Boca.
        Espaco Som(Visema v, string nome, string dica)
        {
            var e = new Espaco(b, nome, dica, p => p.Camadas[0].Boca.GetValueOrDefault(v),
                (p, a) => p with { Camadas = p.Camadas.SetItem(0, p.Camadas[0] with { Boca = a is null ? p.Camadas[0].Boca.Remove(v) : p.Camadas[0].Boca.SetItem(v, a) }) });
            bocas.Children.Add(e);
            return e;
        }
        Espaco[] todos =
        [
            E("Calado", "O que aparece no silêncio. Aceita várias imagens em sequência.", c => c.Silencio, (c, v) => c with { Silencio = v }),
            E("Falando", "O que aparece quando você fala.", c => c.Fala, (c, v) => c with { Fala = v }),
            E("Piscando", "Opcional. Aparece por um instante, de tempos em tempos.", c => c.Piscada, (c, v) => c with { Piscada = v }),
            Som(Visema.A, "Som A", "A boca bem aberta, como em casa."),
            Som(Visema.E, "Som E", "A boca meio aberta, como em mesa."),
            Som(Visema.I, "Som I", "A boca esticada, como em vida."),
            Som(Visema.O, "Som O", "A boca redonda, como em bola."),
            Som(Visema.U, "Som U", "A boca pequena e em bico, como em uva."),
        ];
        var simples = new StackPanel
        {
            Children =
            {
                new TextBlock { Text = "Imagens principais", Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, 16, 0, 6) },
                new TextBlock { Text = "Arraste um PNG para cada lugar, ou toque para escolher.", Style = Campos.Estilo("Fraco"), Margin = new(0, 0, 0, 6) }, espacos,
                new TextBlock { Text = "Uma boca para cada som", Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, 10, 0, 6) },
                new TextBlock { Text = "Opcional. Ponha a imagem do personagem falando cada vogal, e a boca troca sozinha com a sua voz. Um som vazio usa o mais parecido. O rosto feliz ou triste vai em Expressões.", Style = Campos.Estilo("Fraco"), Margin = new(0, 0, 0, 6) }, bocas,
                new WrapPanel { Children = { Botao("Mais formas de boca", () => abrirAba("Boca")), Botao("Expressões", () => abrirAba("Expressões")), Botao("Movimentos", () => abrirAba("Camadas")) } },
            },
        };
        var camadas = new StackPanel
        {
            Children =
            {
                new TextBlock { Text = "Personagem em camadas", Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, 16, 0, 6) },
                new TextBlock { Style = Campos.Estilo("Fraco"), Text = "As imagens de cada parte ficam na aba Camadas." }, Campos.Com(Botao("Abrir as camadas", () => abrirAba("Camadas")), new(0, 8, 0, 0)),
            },
        };
        _campos = new Campos(b.Oficina);
        _campos.Titulo("Personagem").Texto("Nome", p => p.Nome, (p, v) => p with { Nome = v })
            .Junto(simples, () =>
            {
                simples.Visibility = b.Oficina.Atual!.EmCamadas ? Visibility.Collapsed : Visibility.Visible;
                foreach (var e in todos) e.Atualizar();
            })
            .Junto(camadas, () => camadas.Visibility = b.Oficina.Atual!.EmCamadas ? Visibility.Visible : Visibility.Collapsed)
            .Titulo("Tamanho da tela do personagem")
            .Nota("O tamanho que vai para o OBS fica na aba Saída.")
            .Numero("Largura", 64, 2048, "px", p => p.Largura, (p, v) => p with { Largura = (int)v }, passo: 2).Dica("Espaço em que as imagens são montadas.")
            .Numero("Altura", 64, 2048, "px", p => p.Altura, (p, v) => p with { Altura = (int)v }, passo: 2).Dica("Aumente se a imagem estiver cortada em cima ou embaixo.")
            .Botoes(("Igual à maior imagem", () => b.Oficina.Mudar(p => p.Imagens.IsEmpty ? p : (p with { Largura = p.Imagens.Max(i => i.Largura), Altura = p.Imagens.Max(i => i.Altura) }).Corrigido())));
    }

    private static Button Botao(string texto, Action fazer, bool principal = false)
    {
        var b = new Button { Content = texto, Margin = new(0, 0, 8, 8) };
        if (principal) b.Style = Campos.Estilo("BotaoPrincipal");
        b.Click += (_, _) => fazer();
        return b;
    }

    private string NomeLivre(string nome) => Bancada.NomeLivre(nome, _b.Oficina.Estante.Listar().Select(r => r.Nome));

    private void Usar(string id)
    {
        _b.Oficina.Abrir(id);
        Guardar();
    }

    // O programa abre com o mesmo personagem da próxima vez.
    private void Guardar() => _b.Contexto.Mudar(_b.Contexto.Configuracao with { Personagem = _b.Contexto.Configuracao.Personagem with { Id = _b.Oficina.Atual?.Id } });

    public void Novo() => _b.Tentar(() =>
    {
        _b.Oficina.Criar(Personagem.Novo(NomeLivre("Meu personagem")));
        Guardar();
    });

    public void CriarExemplo(bool camadas) => _b.Tentar(() =>
    {
        _b.Oficina.Criar(Exemplo.Criar(_b.Oficina, NomeLivre(camadas ? "Exemplo em camadas" : "Exemplo"), camadas));
        Guardar();
    });

    private void Trazer()
    {
        var d = new OpenFileDialog { Title = "Trazer um personagem", Filter = $"Personagem do VozCore|*{Estante.Extensao}" };
        if (d.ShowDialog() == true) Trazer(d.FileName);
    }

    private async void Trazer(string arquivo)
    {
        try
        {
            var p = await Task.Run(() => _b.Oficina.Estante.Trazer(arquivo));
            Usar(p.Id);
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException or ErroDoBancoException or ObjectDisposedException)
        {
            Dialogo.Avisar(_b.Janela, "Não consegui trazer o personagem", erro.Message);
        }
    }

    private void Receber(string[] arquivos)
    {
        if (arquivos.FirstOrDefault(a => a.EndsWith(Estante.Extensao, StringComparison.OrdinalIgnoreCase)) is { } personagem)
        {
            Trazer(personagem);
            return;
        }
        if (_b.Oficina.Atual is null) Novo();
        _ = _b.Importar(arquivos, (p, novas) => Distribuir(p with { Imagens = p.Imagens.AddRange(novas) }, [.. novas]));
    }

    /// <summary>Imagens soltas de uma vez vão para os lugares vazios, pelo nome ou pela ordem.</summary>
    internal static Personagem Distribuir(Personagem p, List<ImagemPng> novas)
    {
        if (p.EmCamadas) return p;
        ImagemPng? Tirar(params string[] nomes)
        {
            var i = novas.FindIndex(x => nomes.Any(n => x.Nome.Contains(n, StringComparison.CurrentCultureIgnoreCase)));
            if (i < 0) return null;
            var achada = novas[i];
            novas.RemoveAt(i);
            return achada;
        }
        var piscada = Tirar("pisc", "blink", "olhos fechados");
        var fala = Tirar("falando", "fala", "aberta", "talk", "open");
        var calado = Tirar("calado", "silêncio", "silencio", "fechada", "idle", "closed") ?? Primeira();
        fala ??= Primeira();
        ImagemPng? Primeira()
        {
            if (novas.Count == 0) return null;
            var i = novas[0];
            novas.RemoveAt(0);
            return i;
        }
        var c = p.Camadas[0];
        string? A(ImagemPng? i)
        {
            if (i is null) return null;
            p = Espaco.ComAnimacaoDe(p, i.Id, out var id);
            return id;
        }
        c = c with { Silencio = c.Silencio ?? A(calado), Fala = c.Fala ?? A(fala), Piscada = c.Piscada ?? A(piscada) };
        return p with { Camadas = p.Camadas.SetItem(0, c) };
    }

    private void Exportar()
    {
        if (_b.Oficina.Atual is not { } p) return;
        var d = new SaveFileDialog { Title = "Exportar o personagem", Filter = $"Personagem do VozCore|*{Estante.Extensao}", FileName = string.Concat(p.Nome.Split(Path.GetInvalidFileNameChars())) + Estante.Extensao };
        if (d.ShowDialog() == true) _b.Tentar(() =>
        {
            _b.Oficina.Estante.Exportar(p, d.FileName);
            Dialogo.Avisar(_b.Janela, "Personagem exportado", $"“{p.Nome}” está em {Path.GetFileName(d.FileName)}, com as imagens dentro.");
        });
    }

    private void Excluir()
    {
        if (_b.Oficina.Atual is not { } p || !Dialogo.Confirmar(_b.Janela, $"Excluir “{p.Nome}”?", "O personagem e as cópias das imagens dele saem do VozCore. Os seus arquivos originais não são tocados. Isto não pode ser desfeito.", "Excluir")) return;
        _b.Tentar(() =>
        {
            _b.Oficina.Fechar();
            _b.Oficina.Estante.Excluir(p.Id);
            Guardar();
        });
    }

    public void Atualizar()
    {
        var atual = _b.Oficina.Atual;
        foreach (var botao in _doAberto) botao.IsEnabled = atual is not null;
        _direita.Content = atual is null ? _comeco : _campos;
        _campos.Atualizar();
        // Ler a pasta a cada letra digitada no nome seria demais.
        var chave = $"{atual?.Id}|{atual?.Nome}";
        if (chave == _listada) return;
        _listada = chave;
        _listando = true;
        _lista.Items.Clear();
        foreach (var r in _b.Oficina.Estante.Listar())
        {
            var nome = r.Id == atual?.Id ? atual.Nome : r.Nome;
            var linha = new ListBoxItem
            {
                Tag = r.Id, IsSelected = r.Id == atual?.Id, ToolTip = nome,
                Content = new StackPanel
                {
                    Children =
                    {
                        new TextBlock { Text = nome, FontSize = 13, TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis },
                        new TextBlock { Text = r.Imagens == 1 ? "1 imagem" : $"{r.Imagens} imagens", Style = Campos.Estilo("Fraco"), FontSize = 11 },
                    },
                },
            };
            AutomationProperties.SetName(linha, nome);
            _lista.Items.Add(linha);
        }
        _vazio.Visibility = _lista.Items.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        _lista.Visibility = _lista.Items.Count == 0 ? Visibility.Collapsed : Visibility.Visible;
        _listando = false;
    }
}

/// <summary>Uma imagem para cada som, e como a boca reage.</summary>
internal sealed class AbaBoca(Bancada b) : AbaDeCampos, IAba
{
    private string? _camada, _forma;
    private bool _sons;
    private Campos? _campos;

    public void Atualizar()
    {
        if (b.Oficina.Atual is not { } p) return;
        if (p.Camadas.Achar(_camada) is null)
            _camada = (p.Camadas.FirstOrDefault(c => c.Boca.Count > 0) ?? p.Camadas.FirstOrDefault(c => c.Tipo == TipoDeCamada.Boca) ?? p.Camadas[0]).Id;
        var forma = $"{p.Id}|{_camada}|{_sons}|{p.EmCamadas}";
        if (forma != _forma)
        {
            _forma = forma;
            Content = _campos = Montar(p);
        }
        _campos!.Atualizar();
    }

    private Campos Montar(Personagem atual)
    {
        var c = new Campos(b.Oficina);
        var id = _camada!;
        c.Titulo("Uma boca para cada som").Nota("Preencha as que quiser. Um som sem imagem usa a mais parecida, e depois a “Aberta comum”.");
        if (atual.EmCamadas)
        {
            // Escolher a camada não muda o personagem, então não passa pelo desfazer.
            var escolha = new ComboBox { ItemsSource = atual.Camadas.Select(x => new Opcao(x.Id, x.Nome)).ToList(), Margin = new(0, 0, 0, 8), HorizontalAlignment = HorizontalAlignment.Left, MinWidth = 220 };
            escolha.SelectedIndex = atual.Camadas.IndexOf(atual.Camadas.Achar(id)!);
            AutomationProperties.SetName(escolha, "Camada da boca");
            escolha.SelectionChanged += (_, _) =>
            {
                _camada = (escolha.SelectedItem as Opcao)?.Id;
                Atualizar();
            };
            c.Por(new TextBlock { Text = "Camada da boca", FontSize = 13, Margin = new(0, 0, 0, 4) }).Por(escolha);
        }
        var fila = new WrapPanel();
        var espacos = Enum.GetValues<Visema>().Select(v => new Espaco(b, Nomes.Bocas[(int)v].Nome, $"Sons: {Nomes.Bocas[(int)v].Sons}", p => p.Camadas.Achar(id)?.Boca.GetValueOrDefault(v),
            (p, a) => p with { Camadas = p.Camadas.Trocar(id, x => x with { Boca = a is null ? x.Boca.Remove(v) : x.Boca.SetItem(v, a) }) }, 60)).ToList();
        foreach (var e in espacos) fila.Children.Add(e);
        c.Junto(fila, () => { foreach (var e in espacos) e.Atualizar(); })
            .Titulo("Como a boca reage")
            .Chave("Seguir os sons da fala", p => p.Boca.Fonemas, (p, v) => p with { Boca = p.Boca with { Fonemas = v } })
            .Nota("Desligado, a boca abre só pelo volume.")
            .Numero("Certeza mínima", 0, 90, "%", p => p.Boca.Confianca, (p, v) => p with { Boca = p.Boca with { Confianca = v } }, 100, dica: "Abaixo dela, a boca usa a “Aberta comum” em vez de arriscar um som.")
            .Numero("Firmeza", 0, 200, "ms", p => p.Boca.EstabilidadeMs, (p, v) => p with { Boca = p.Boca with { EstabilidadeMs = v } }, dica: "Quanto um som precisa durar para a boca mudar. Mais firme treme menos e atrasa mais.")
            .Numero("Duração mínima", 0, 300, "ms", p => p.Boca.DuracaoMinimaMs, (p, v) => p with { Boca = p.Boca with { DuracaoMinimaMs = v } }, dica: "O menor tempo que cada boca fica na tela.")
            .Numero("Suavizar", 0, 300, "ms", p => p.Boca.TransicaoMs, (p, v) => p with { Boca = p.Boca with { TransicaoMs = v } }, dica: "Mistura uma boca com a próxima.")
            .Numero("Volume mínimo", -90, -10, "dB", p => p.Boca.VolumeMinimoDb, (p, v) => p with { Boca = p.Boca with { VolumeMinimoDb = v } }, dica: "Abaixo dele a boca fecha. Suba só se ruídos baixos abrirem a boca.")
            .Botoes(("Voltar ao padrão", () => b.Oficina.Mudar(p => p with { Boca = new OpcoesDaBoca { Trocas = p.Boca.Trocas } })), (_sons ? "Esconder os sons" : "Ajustar som por som", () =>
            {
                _sons = !_sons;
                Atualizar();
            }));
        if (!_sons) return c;
        c.Titulo("Som por som").Nota("“Automático” escolhe pela forma dos lábios.");
        foreach (var som in Fonema.Todos.Select(f => f.Simbolo).Where(Sons.Preferidos.ContainsKey))
            c.Escolha(som, _ => [new("", "Automático"), .. Enum.GetValues<Visema>().Select(v => new Opcao(((int)v).ToString(CultureInfo.InvariantCulture), Nomes.Bocas[(int)v].Nome))],
                p => p.Boca.Trocas.TryGetValue(som, out var v) ? ((int)v).ToString(CultureInfo.InvariantCulture) : "",
                (p, v) => p with { Boca = p.Boca with { Trocas = v is { Length: > 0 } ? p.Boca.Trocas.SetItem(som, (Visema)int.Parse(v, CultureInfo.InvariantCulture)) : p.Boca.Trocas.Remove(som) } });
        return c;
    }
}

/// <summary>Qualidade do desenho, OBS e o caminho para o áudio.</summary>
internal sealed class AbaSaida : AbaDeCampos, IAba
{
    private readonly Bancada _b;
    private readonly Action<string> _abrirTela;
    private readonly TextBlock _detalhe = new() { Style = Campos.Estilo("Fraco"), Margin = new(0, 0, 0, 6) }, _obs = new() { Margin = new(0, 0, 0, 6) }, _estadoDoPlugin = new() { Margin = new(0, 0, 0, 6) };
    private readonly Button _instalar = new() { HorizontalAlignment = HorizontalAlignment.Left, Margin = new(0, 0, 0, 8) };
    private Campos<OpcoesDoPersonagem>? _campos;
    private Qualidade? _forma;

    public AbaSaida(Bancada b, Action<string> abrirTela)
    {
        (_b, _abrirTela) = (b, abrirTela);
        _instalar.Click += (_, _) =>
        {
            b.Contexto.InstalarPlugin(b.Janela);
            Passar();
        };
        b.Contexto.ConfiguracaoMudou += Atualizar;
    }

    private OpcoesDoPersonagem Opcoes => _b.Contexto.Configuracao.Personagem;

    public void Atualizar()
    {
        if (_forma != Opcoes.Qualidade)
        {
            _forma = Opcoes.Qualidade;
            Content = _campos = Montar();
        }
        _campos!.Atualizar();
        var (l, a) = Oficina.Tamanho(_b.Oficina.Atual, Opcoes.Valores.Lado);
        _detalhe.Text = l == 0 ? $"Até {Opcoes.Valores.PorSegundo} desenhos por segundo." : $"{l} × {a} pontos, até {Opcoes.Valores.PorSegundo} desenhos por segundo.";
        Passar();
    }

    public void Passar()
    {
        var obs = ObsInstalado.Achar();
        var plugin = _b.Contexto.EstadoDoPlugin();
        _estadoDoPlugin.Text = obs is null ? "Não encontrei o OBS Studio neste computador." : !_b.Contexto.TemPlugin ? "Esta cópia do VozCore veio sem o plugin do OBS." : plugin switch
        {
            EstadoDoPlugin.Instalado => "O plugin do OBS está instalado e é desta versão.",
            EstadoDoPlugin.Desatualizado => "O plugin do OBS é de outra versão do VozCore, e o personagem pode não aparecer. Feche o OBS e toque em Atualizar.",
            _ => "Falta instalar o plugin do OBS. Feche o OBS e toque em Instalar.",
        };
        _instalar.Content = plugin == EstadoDoPlugin.Desatualizado ? "Atualizar o plugin do OBS" : "Instalar o plugin do OBS";
        _instalar.Visibility = obs is null || !_b.Contexto.TemPlugin || plugin == EstadoDoPlugin.Instalado ? Visibility.Collapsed : Visibility.Visible;
        var s = _b.Oficina.Modulo.Saida();
        _obs.Text = !Opcoes.NoObs ? "Desligado."
            : s.OutroVozCore ? "Outro VozCore aberto já está enviando o personagem dele."
            : !s.Ligada ? "O Windows não deixou criar o envio. Vou tentar de novo."
            : s.Recebendo ? $"O OBS está mostrando o personagem, {(s.Meio == MeioDaSaida.Placa ? "direto pela placa de vídeo" : "pela memória")}."
            : obs is null ? "" : "Pronto. No OBS, em Fontes, toque no sinal de mais e escolha “Personagem do VozCore”.";
        _obs.Visibility = _obs.Text.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private Campos<OpcoesDoPersonagem> Montar()
    {
        var c = new Campos<OpcoesDoPersonagem>(() => Opcoes, (f, _) => _b.Tentar(() => _b.Contexto.Mudar(_b.Contexto.Configuracao with { Personagem = f(Opcoes) })));
        foreach (var t in (FrameworkElement[])[_detalhe, _obs, _estadoDoPlugin, _instalar]) (t.Parent as Panel)?.Children.Remove(t);
        c.Titulo("Qualidade").Escolha("Modo", o => o.Qualidade, (o, v) => o with { Qualidade = v }, "Econômico", "Equilibrado", "Qualidade máxima", "Personalizado").Por(_detalhe)
            .Nota("O Equilibrado é o indicado para notebooks. Se o vídeo engasgar com o OBS aberto, use o Econômico.");
        if (_forma == Qualidade.Personalizada)
            c.Numero("Maior lado", 128, 2048, "px", o => o.Lado, (o, v) => o with { Lado = Math.Clamp((int)v, 128, 4096) }, passo: 2).Dica("Mais pontos ficam mais nítidos e gastam mais.")
                .Escolha("Por segundo", _ => [new("15", "15"), new("30", "30"), new("60", "60")], o => $"{o.PorSegundo}", (o, v) => o with { PorSegundo = int.Parse(v!, CultureInfo.InvariantCulture) }).Dica("Mais desenhos ficam mais suaves e gastam mais.");
        return c.Chave("Desenhar com a placa de vídeo", o => o.UsarPlaca, (o, v) => o with { UsarPlaca = v })
            .Nota("Se a placa falhar, o VozCore passa sozinho para o processador.")
            .Titulo("OBS")
            .Chave("Enviar o personagem ao OBS", o => o.NoObs, (o, v) => o with { NoObs = v }).Dica("Desligado, o OBS não mostra o personagem.")
            .Por(_estadoDoPlugin).Por(_instalar).Por(_obs)
            .Nota("A boca aparece cerca de 0,1 s depois da voz. Para acertar no OBS, abra Editar, Propriedades de áudio avançadas, e ponha 100 ms de atraso no microfone.")
            .Botoes(("Abrir a Integração OBS", () => _abrirTela("Integração OBS")))
            .Titulo("Áudio")
            .Nota("O personagem ouve o mesmo microfone do VozCore.")
            .Chave("Ligar o microfone sozinho nesta tela", o => o.LigarMicrofone, (o, v) => o with { LigarMicrofone = v }).Dica("Desligado, use o botão Ligar o microfone, embaixo do personagem.")
            .Botoes(("Escolher o microfone", () => _abrirTela("Configurações")));
    }
}

/// <summary>Consumo e tempos medidos agora, neste computador.</summary>
internal sealed class AbaDesempenho(Bancada b) : AbaDeCampos, IAba
{
    private readonly StackPanel _tudo = new();
    private readonly Dictionary<string, TextBlock> _valores = [];
    private readonly Medidor _medidor = new();
    private MedidorDaPlaca? _placa;
    private DateTime _ultima;

    public void Atualizar()
    {
        Content = _tudo;
        Passar();
    }

    public void Passar()
    {
        if (DateTime.Now - _ultima < TimeSpan.FromSeconds(1)) return;
        _ultima = DateTime.Now;
        _medidor.Medir();
        var placa = (_placa ??= new MedidorDaPlaca()).Medir();
        var d = b.Oficina.Modulo.Desenho();
        var v = b.Oficina.Modulo.Voz();
        Titulo("Consumo do VozCore inteiro");
        Linha("Processador", $"{_medidor.CpuPorCento:0.0}%");
        Linha("Placa de vídeo", placa is { } g ? $"{g:0.0}%" : "o Windows não informou");
        Linha("Memória", $"{_medidor.MemoriaMb:0} MB");
        Linha("Imagens do personagem", $"{d.Bytes / 1048576.0:0.0} MB");
        Titulo("Desenho do personagem");
        Linha("Desenha com", d.UsaPlaca ? d.Placa : "o processador");
        Linha("Por segundo", $"{d.PorSegundo:0}");
        Linha("Tempo de cada desenho", $"{d.DesenhoMs:0.0} ms, o maior {d.MaiorDesenhoMs:0.0} ms");
        Linha("Sem mudança, não redesenhados", $"{d.Repetidos}");
        Linha("Pulados por falta de tempo", $"{d.Atrasados}");
        Linha("Falhas da placa recuperadas", $"{d.Recuperacoes}");
        Titulo("Voz e comandos");
        Linha("Da análise ao personagem", $"{v.EsperaMs:0.0} ms, o maior {v.MaiorEsperaMs:0.0} ms");
        Linha("Comandos feitos", $"{d.Comandos}");
        Linha("Palavras com pouca certeza", $"{d.SemConfianca}");
        Linha("Repetidos cedo demais", $"{d.CedoDemais}");
        Linha("No meio da conversa, sem efeito", $"{d.NoMeio}");
    }

    private void Titulo(string texto)
    {
        if (!_valores.TryAdd(texto, null!)) return;
        _tudo.Children.Add(new TextBlock { Text = texto, Style = Campos.Estilo("TituloDoCartao"), Margin = new(0, _tudo.Children.Count == 0 ? 0 : 14, 0, 4) });
    }

    private void Linha(string nome, string valor)
    {
        if (!_valores.TryGetValue(nome, out var t))
        {
            var g = new Grid { Margin = new(0, 2, 0, 2) };
            g.ColumnDefinitions.Add(new ColumnDefinition());
            g.ColumnDefinitions.Add(new ColumnDefinition());
            g.Children.Add(new TextBlock { Text = nome, Style = Campos.Estilo("Fraco") });
            Grid.SetColumn(t = _valores[nome] = new TextBlock { FontSize = 13 }, 1);
            g.Children.Add(t);
            _tudo.Children.Add(g);
        }
        t.Text = valor;
    }
}
