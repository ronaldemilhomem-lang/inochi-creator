using System.Collections.Immutable;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using VozCore.App.PngTube;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

/// <summary>
/// Criar ou mudar uma reação. O teste mostra a reação no personagem do rascunho; cancelar
/// devolve o rascunho como estava.
/// </summary>
internal sealed class DialogoDaReacao : Window
{
    private readonly Contexto _contexto;
    private readonly Oficina _oficina;
    private readonly PalavrasDoPerfil _palavras;
    private readonly Personagem _antes;
    private readonly ReacaoRapida _reacao;
    private readonly Campos<OpcoesDaReacao> _campos, _mais, _posicao, _sequencia;
    private readonly WrapPanel _quadros = new();
    private readonly TextBlock _erro = Nota("", 14), _avisos = Nota("", 13), _treino = Nota("", 13), _agora = Nota("", 13);
    private readonly Button _cadastrar, _gravar, _parar;
    private readonly ComboBox _doPerfil = new() { MinHeight = 36 };
    private readonly Previa _previa;
    private readonly DispatcherTimer _tempo = new() { Interval = TimeSpan.FromMilliseconds(33) };
    // Arrastar um controle muda o valor dezenas de vezes por segundo.
    private readonly DispatcherTimer _refazer = new() { Interval = TimeSpan.FromMilliseconds(150) };
    private OpcoesDaReacao _o;
    private CancellationTokenSource? _gravando;
    private bool _testando, _salvou;

    /// <param name="reacao">Nula cria uma nova.</param>
    public DialogoDaReacao(Window dono, Contexto contexto, Oficina oficina, PalavrasDoPerfil palavras, ReacaoRapida? reacao)
    {
        (_contexto, _oficina, _palavras, _antes) = (contexto, oficina, palavras, oficina.Atual!);
        _reacao = reacao ?? new();
        _o = reacao is null ? new() { Lugar = LugarDaReacao.Inteiro } : Reacoes.Ler(oficina.Estante, _antes, reacao);
        Title = "Reação por voz";
        Owner = dono;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        ShowInTaskbar = false;
        var area = SystemParameters.WorkArea;
        (Width, Height, MinWidth, MinHeight) = (Math.Min(940, area.Width - 20), Math.Min(690, area.Height - 20), 620, 380);
        (FontFamily, FontSize, Background) = (new("Segoe UI"), 14, Tinta("#FFF8E4"));

        Campos<OpcoesDaReacao> Formulario() => new(() => _o, (f, nome) => Mudar(f(_o)));
        var partes = _antes.Camadas.Where(c => !_antes.EDeReacao(c.Id)).ToList();
        _campos = Formulario();
        _campos.Texto("Nome", o => o.Nome, (o, v) => o with { Nome = v }).Dica("Só para você reconhecer na lista. Vazio, usa a palavra.");
        _campos.Titulo("O que aparece").Nota("Um PNG, ou vários do mesmo tamanho para virar uma animação. Eles tocam nesta ordem.").Por(_quadros);
        _sequencia = Formulario();
        _sequencia.Numero("Velocidade", 1, 30, "/s", o => o.PorSegundo, (o, v) => o with { PorSegundo = Math.Clamp(v, 0.1f, 60) }).Dica("Imagens por segundo.")
            .Escolha("Repetição", o => o.Repeticao, (o, v) => o with { Repeticao = v }, Nomes.Repeticoes);
        _campos.Por(_sequencia);
        _campos.Escolha("Onde", o => o.Lugar, (o, v) => o with { Lugar = v, Camada = v == LugarDaReacao.Camada ? o.Camada ?? partes[^1].Id : null }, "Por cima do personagem", "No lugar de uma parte", "No lugar do personagem inteiro")
            .Aviso(o => o.Lugar switch
            {
                LugarDaReacao.PorCima => "O personagem continua aparecendo atrás. Bom para um coração, uma gota ou outro efeito pequeno.",
                LugarDaReacao.Inteiro => "Enquanto durar, o personagem some e fica só esta imagem. A boca não acompanha a fala.",
                _ => "A parte escolhida para de mudar com a fala enquanto a reação durar. As outras continuam.",
            });
        var camada = Formulario();
        camada.Escolha("Parte", _ => partes.Select(c => new Opcao(c.Id, c.Nome)), o => o.Camada, (o, v) => o with { Camada = v });
        _posicao = Formulario();
        _posicao.Numero("Tamanho", 10, 300, "%", o => o.Escala, (o, v) => o with { Escala = Math.Clamp(v, 0.01f, 50) }, 100)
            .Numero("Para o lado", -_antes.Largura / 2, _antes.Largura / 2, "px", o => o.X, (o, v) => o with { X = v })
            .Numero("Para baixo", -_antes.Altura / 2, _antes.Altura / 2, "px", o => o.Y, (o, v) => o with { Y = v }).Dica("Use se a imagem não tem o mesmo tamanho do personagem.");
        _campos.Junto(camada, () =>
        {
            camada.Mostrar(_o.Lugar == LugarDaReacao.Camada);
            camada.Atualizar();
        }).Junto(_posicao, () =>
        {
            _posicao.Mostrar(_o.Lugar != LugarDaReacao.Camada);
            _posicao.Atualizar();
        });

        AutomationProperties.SetName(_doPerfil, "Palavras do meu perfil");
        _doPerfil.SelectionChanged += (_, _) =>
        {
            if (_doPerfil.SelectedItem is not Opcao { Id: { } palavra }) return;
            _doPerfil.SelectedIndex = 0;
            Mudar(_o with { Palavra = palavra });
        };
        _cadastrar = Botao("Cadastrar no meu perfil", Cadastrar, cor: Amarelo);
        _gravar = Botao("Gravar a minha voz", Gravar, cor: Menta);
        _campos.Titulo("Quando aparece").Texto("Palavra", o => o.Palavra, (o, v) => o with { Palavra = v }).Dica("Diga assim para chamar a reação. Palavras longas acertam mais.")
            .Por(_doPerfil).Por(_treino.Com(0, 6, 0, 6)).Por(Fila(_cadastrar, _gravar)).Por(_avisos);
        _avisos.Foreground = (Brush)Recurso("Amarelo");
        _campos.Chave("Só quando dita sozinha", o => o.Sozinha, (o, v) => o with { Sozinha = v }).Dica("Com uma pausa antes e depois. Quase não erra no meio da conversa.");

        var tecla = new TeclaDaReacao("chamar a reação", t => { if (TeclaDaReacao.PodeUsar(this, contexto, _antes, _reacao.Id, t)) Mudar(_o with { Tecla = t }); }) { HorizontalAlignment = HorizontalAlignment.Left };
        _campos.Titulo("Tecla").Junto(tecla, () => tecla.Mostrar(_o.Tecla)).Aviso(o => TeclaDaReacao.Aviso(contexto, _antes, o.Tecla))
            .Dica("Opcional. Troca para esta reação e, de novo, volta ao normal, mesmo com outro programa na frente. Com uma tecla, a palavra pode ficar vazia.");

        _campos.Titulo("Por quanto tempo").Chave("Até eu cancelar", o => o.Segundos == 0, (o, v) => o with { Segundos = v ? 0 : 3 });
        var tempo = Formulario();
        tempo.Numero("Duração", 0.5, 30, "s", o => o.Segundos == 0 ? 3 : o.Segundos, (o, v) => o with { Segundos = Math.Clamp(v, 0.1f, 3600) }, passo: 0.5);
        _campos.Junto(tempo, () =>
        {
            tempo.Mostrar(_o.Segundos > 0);
            tempo.Atualizar();
        }).Texto("Para encerrar", o => o.Encerrar, (o, v) => o with { Encerrar = v }).Dica("Opcional. Outra palavra, que termina a reação antes. O botão Parar reação, no estúdio, faz o mesmo.");

        _mais = Formulario();
        _mais.Texto("Segunda palavra", o => o.Segunda, (o, v) => o with { Segunda = v }).Dica("Opcional. A reação só aparece se ela vier logo depois da primeira.")
            .Numero("Esperar", 0, 60, "s", o => o.Intervalo, (o, v) => o with { Intervalo = Math.Clamp(v, 0, 3600) }, passo: 0.5).Dica("Tempo mínimo até a palavra valer de novo. Repetir antes disso não recomeça a reação.")
            .Numero("Certeza", 10, 95, "%", o => o.Confianca, (o, v) => o with { Confianca = Math.Clamp(v, SessaoDeVoz.MinimaPossivel, 1) }, 100).Dica("Quanto o programa precisa ter certeza. Mais baixa acha mais palavras e engana mais. Abaixo de 50%, deixe ligado “Só quando dita sozinha”.")
            .Numero("Prioridade", -10, 10, "", o => o.Prioridade, (o, v) => o with { Prioridade = (int)Math.Clamp(v, -100, 100) }).Dica("Quando duas reações usam o mesmo lugar, vale a maior. No empate, a mais recente.");
        _mais.Mostrar(false);
        Button mais = null!;
        mais = Botao("Mais opções", () =>
        {
            _mais.Mostrar(!_mais.IsVisible);
            Rotular(mais, _mais.Visibility == Visibility.Visible ? "Menos opções" : "Mais opções");
        });
        mais.HorizontalAlignment = HorizontalAlignment.Left;
        _campos.Por(mais.Com(0, 14, 0, 8)).Junto(_mais, _mais.Atualizar);

        _previa = new Previa { Oficina = oficina, MinHeight = 100 };
        AutomationProperties.SetName(_previa, "Prévia da reação");
        _erro.Foreground = (Brush)Recurso("Vermelho");
        AutomationProperties.SetLiveSetting(_erro, AutomationLiveSetting.Polite);
        _parar = Botao("Parar", Parar);
        var salvar = Botao("Salvar reação", Salvar, true);
        var cancelar = Botao("Cancelar", () => { });
        cancelar.IsCancel = true;
        var embaixo = Pilha(_agora.Com(0, 8, 0, 6), Fila(Botao("Testar", Testar, cor: Pessego), _parar), _erro.Com(0, 0, 0, 8), Fila(salvar, cancelar));
        var direita = new DockPanel();
        DockPanel.SetDock(embaixo, Dock.Bottom);
        direita.Children.Add(embaixo);
        direita.Children.Add(new Border { CornerRadius = new(12), ClipToBounds = true, Child = _previa });
        var esquerda = new DockPanel();
        var titulo = Titulo(reacao is null ? "Adicionar reação" : "Editar reação", 24).Com(0, 0, 0, 10);
        DockPanel.SetDock(titulo, Dock.Top);
        esquerda.Children.Add(titulo);
        esquerda.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Padding = new(0, 0, 12, 0), Content = _campos });
        var grade = new Grid { Margin = new(18) };
        grade.ColumnDefinitions.Add(new ColumnDefinition());
        grade.ColumnDefinitions.Add(new ColumnDefinition { Width = new(14) });
        grade.ColumnDefinitions.Add(new ColumnDefinition { Width = new(Width < 800 ? 230 : 320) });
        grade.Children.Add(esquerda);
        Grid.SetColumn(direita, 2);
        grade.Children.Add(direita);
        Content = new Border { Background = Background, Child = grade };
        Bancada.ReceberArquivos(this, Acrescentar);

        _tempo.Tick += (_, _) => Passar();
        _refazer.Tick += (_, _) =>
        {
            _refazer.Stop();
            if (_testando) Testar();
        };
        Loaded += (_, _) => _tempo.Start();
        Closed += (_, _) => Encerrar();
        MostrarQuadros();
        Atualizar();
    }

    /// <summary>A pessoa preferiu mudar a reação que já usa a palavra.</summary>
    public ReacaoRapida? EditarOutra { get; private set; }

    private void Mudar(OpcoesDaReacao nova)
    {
        if (nova == _o) return;
        var desenho = nova with { Palavra = _o.Palavra, Segunda = _o.Segunda, Encerrar = _o.Encerrar, Nome = _o.Nome, Tecla = _o.Tecla } != _o;
        _o = nova;
        Atualizar();
        if (_testando && desenho) _refazer.Start();
    }

    private void Atualizar()
    {
        _campos.Atualizar();
        _sequencia.Atualizar();
        _sequencia.Mostrar(_o.Quadros.Length > 1);
        Opcao[] lista = [new(null, "Escolher uma palavra do meu perfil…"), .. _palavras.Itens.OrderBy(i => i.Texto, StringComparer.CurrentCultureIgnoreCase).Select(i => new Opcao(i.Texto, i.Texto))];
        if (!lista.SequenceEqual(_doPerfil.Items.Cast<Opcao>()))
        {
            _doPerfil.ItemsSource = lista;
            _doPerfil.SelectedIndex = 0;
        }
        _doPerfil.Mostrar(lista.Length > 1);
        MostrarTreino();
        var avisos = new List<string>();
        var conflitos = Reacoes.Conflitos(_antes, _reacao, _o);
        if (!conflitos.IsEmpty) avisos.Add($"Esta palavra já é usada em “{conflitos[0].Nome}”.");
        else if (Reacoes.Limpa(_o.Palavra).Length > 0 && Reacoes.Parecida(_antes, _reacao, _o) is { } par) avisos.Add($"“{par.Minha}” soa parecido com “{par.Outra}”. Uma pode ser ouvida no lugar da outra.");
        _avisos.Text = string.Join("\n", avisos);
        _avisos.Mostrar(avisos.Count > 0);
    }

    // --- As imagens ---

    private void Acrescentar(string[] arquivos)
    {
        _erro.Text = "";
        var quadros = _o.Quadros.ToBuilder();
        foreach (var a in arquivos.SelectMany(c => Directory.Exists(c) ? Directory.GetFiles(c, "*.png") : [c]).Order(StringComparer.CurrentCultureIgnoreCase))
        {
            if (quadros.Count >= Personagem.MaximoDeItens)
            {
                _erro.Text = $"Uma reação aceita até {Personagem.MaximoDeItens} imagens.";
                break;
            }
            try
            {
                if (ModuloVisual.Examinar(a).Vazia) throw new ErroDoPngTubeException("é toda transparente.");
                quadros.Add(new QuadroDaReacao(a));
            }
            catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException)
            {
                _erro.Text = $"{Path.GetFileName(a)}: {erro.Message} As outras imagens continuam.";
            }
        }
        Trocar(quadros.ToImmutable());
    }

    private void Trocar(ImmutableArray<QuadroDaReacao> quadros)
    {
        var foco = _quadros.IsKeyboardFocusWithin;
        _o = _o with { Quadros = quadros };
        MostrarQuadros();
        Atualizar();
        if (foco) (_quadros.Children.OfType<Button>().LastOrDefault())?.Focus();
        if (_testando) Testar();
    }

    private void MostrarQuadros()
    {
        _quadros.Children.Clear();
        // Muitas miniaturas travariam a janela, e ninguém confere centenas uma a uma.
        const int Vistas = 48;
        for (var i = 0; i < Math.Min(_o.Quadros.Length, Vistas); i++)
        {
            var (n, quadro) = (i, _o.Quadros[i]);
            void Andar(int quanto)
            {
                var para = n + quanto;
                if (para >= 0 && para < _o.Quadros.Length) Trocar(_o.Quadros.RemoveAt(n).Insert(para, quadro));
            }
            Button B(string texto, string ajuda, Action fazer, bool pode = true)
            {
                var b = Botao(texto, fazer);
                (b.FontSize, b.Padding, b.MinHeight, b.IsEnabled, b.ToolTip, b.MinWidth) = (12, new(6, 1, 6, 1), 24, pode, ajuda, 26);
                AutomationProperties.SetName(b, ajuda);
                return b;
            }
            var numero = $"a imagem {i + 1}";
            _quadros.Children.Add(new StackPanel
            {
                Width = 88, Margin = new(0, 0, 8, 8),
                Children =
                {
                    new Border { Height = 72, CornerRadius = new(8), Background = Miniaturas.Xadrez, ToolTip = Path.GetFileName(quadro.Arquivo), Child = new Image { Source = Miniaturas.Ler(quadro.Arquivo, 96), Margin = new(2) } },
                    new StackPanel
                    {
                        Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Margin = new(0, 4, 0, 0),
                        Children = { B("‹", $"Pôr {numero} antes", () => Andar(-1), i > 0), B("×", $"Tirar {numero}", () => Trocar(_o.Quadros.RemoveAt(n))), B("›", $"Pôr {numero} depois", () => Andar(1), i < _o.Quadros.Length - 1) },
                    },
                },
            });
        }
        if (_o.Quadros.Length > Vistas) _quadros.Children.Add(Nota($"E mais {_o.Quadros.Length - Vistas}.").Com(0, 28, 10, 0));
        var mais = Botao(_o.Quadros.IsEmpty ? "Escolher PNG" : "+ Mais imagens", () =>
        {
            if (Bancada.EscolherImagens() is { } arquivos) Acrescentar(arquivos);
        }, cor: Lilas);
        mais.VerticalAlignment = VerticalAlignment.Top;
        _quadros.Children.Add(mais.Com(0, _o.Quadros.IsEmpty ? 0 : 18, 0, 8));
    }

    // --- Teste ---

    /// <summary>O rascunho com a reação do jeito que está na tela, mesmo sem palavra ainda.</summary>
    private Personagem Montar(bool desligarOutros, out ReacaoRapida r)
    {
        r = _reacao;
        var o = _o;
        if (!_salvando)
        {
            // Só para ver: a palavra pode estar vazia ou repetida.
            if (Reacoes.Limpa(o.Palavra).Length == 0) o = o with { Palavra = "teste" };
            o = o with { Encerrar = "" };
            desligarOutros = true;
        }
        return Reacoes.Aplicar(_oficina.Estante, _antes, ref r, o, desligarOutros);
    }

    private bool _salvando;

    internal async void Testar()
    {
        _erro.Text = "";
        if (!Tentar(() =>
        {
            var p = Montar(true, out _);
            _oficina.Mudar(_ => p);
        })) return;
        _testando = true;
        await _oficina.Carregado;
        if (!_testando) return;
        Tentar(() =>
        {
            // Segura na tela enquanto a pessoa ajusta; a fala simulada mostra se a boca continua.
            _oficina.Testar(_reacao.Id);
            _oficina.Simular(true);
        });
    }

    private void Parar()
    {
        _testando = false;
        Tentar(() =>
        {
            _oficina.Testar(null);
            _oficina.Simular(false);
            _oficina.Modulo.Cancelar();
        });
    }

    private void Passar()
    {
        _previa.Atualizar();
        _parar.IsEnabled = _testando;
        _agora.Text = _testando ? "Reação de teste com fala simulada. Fica até tocar em Parar." : "Toque em Testar para ver no personagem. Não precisa da voz.";
    }

    private bool Tentar(Action fazer)
    {
        try
        {
            fazer();
            return true;
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException or ObjectDisposedException)
        {
            _erro.Text = erro.Message;
            return false;
        }
    }

    // --- A palavra no perfil de voz ---

    private IEnumerable<string> Ditas => new[] { _o.Palavra, _o.Segunda, _o.Encerrar }.Select(Reacoes.Limpa).Where(x => x.Length > 0).Distinct(StringComparer.CurrentCultureIgnoreCase);

    /// <summary>A primeira que ainda precisa de gravações; sem nenhuma, a primeira de todas.</summary>
    private Item? PorGravar => Ditas.Select(_palavras.Achar).OfType<Item>().OrderBy(i => i.EmUso >= PalavrasDoPerfil.Sugeridas).FirstOrDefault();

    private void MostrarTreino()
    {
        if (_gravando is not null) return;
        var fora = Ditas.Where(x => !_palavras.Tem(x)).ToList();
        _cadastrar.Mostrar(fora.Count > 0);
        Rotular(_cadastrar, fora.Count == 1 ? $"Cadastrar “{fora[0]}” no meu perfil" : "Cadastrar as palavras no meu perfil");
        _gravar.Mostrar(PorGravar is not null);
        if (PorGravar is { } i) Rotular(_gravar, $"Gravar “{i.Texto}” ({i.EmUso} de {PalavrasDoPerfil.Sugeridas})");
        var (frase, cor) = Ditas.Any() ? string.Join("\n", Ditas.Select(x => $"“{x}”: {Textos.NoMeio(_palavras.Treino(x).Frase)}")) is var t && Ditas.Any(x => _palavras.Treino(x).Cor == "Amarelo") ? (t, "Amarelo") : (t, "Texto") : (_o.Tecla > 0 ? "Sem palavra: só a tecla e o botão do estúdio chamam a reação." : "Escreva uma palavra, ou escolha uma do seu perfil.", "TextoFraco");
        (_treino.Text, _treino.Foreground) = (frase, (Brush)Recurso(cor));
    }

    private async void Cadastrar()
    {
        _cadastrar.IsEnabled = false;
        var erro = await _palavras.Cadastrar(Ditas.ToList());
        _cadastrar.IsEnabled = true;
        _erro.Text = erro ?? "";
        Atualizar();
    }

    private async void Gravar()
    {
        if (_gravando is not null)
        {
            _gravando.Cancel();
            return;
        }
        if (PorGravar is not { } item) return;
        // A fala simulada e o microfone ao mesmo tempo só confundem.
        Parar();
        var estavaLigado = _contexto.Sessao.Ligada;
        using var cancelar = _gravando = new CancellationTokenSource();
        Rotular(_gravar, "Cancelar a gravação");
        (string Frase, string Cor) fim = ("", "Texto");
        try
        {
            await _contexto.GravarVarias(item, PalavrasDoPerfil.Sugeridas, cancelar.Token, (frase, cor) => (_treino.Text, _treino.Foreground) = ((fim = (frase, cor)).Frase, (Brush)Recurso(cor)));
        }
        finally
        {
            _gravando = null;
            if (!estavaLigado && _contexto.Sessao.Ligada) _contexto.Sessao.Encerrar();
            _palavras.Ler();
            Atualizar();
            _treino.Text = $"{fim.Frase}\n{_treino.Text}";
        }
    }

    // --- Salvar ---

    private void Salvar()
    {
        _erro.Text = "";
        var desligar = false;
        if (Reacoes.Limpa(_o.Palavra).Length > 0 && Reacoes.Conflitos(_antes, _reacao, _o) is { IsEmpty: false } conflitos)
        {
            var existente = Reacoes.Todas(_antes).FirstOrDefault(r => r.GatilhoId == conflitos[0].Id);
            switch (EscolhaDaPalavra.Perguntar(this, Reacoes.Limpa(_o.Palavra), conflitos[0].Nome, existente is not null))
            {
                case EscolhaDaPalavra.Resposta.Editar:
                    EditarOutra = existente;
                    DialogResult = false;
                    return;
                case EscolhaDaPalavra.Resposta.Trocar: desligar = true; break;
                default: return;
            }
        }
        _testando = false;
        _salvando = true;
        try
        {
            if (!Tentar(() =>
            {
                var p = Montar(desligar, out _);
                _oficina.Mudar(_ => p);
            })) return;
            _salvou = true;
            DialogResult = true;
        }
        finally
        {
            _salvando = false;
        }
    }

    private void Encerrar()
    {
        _tempo.Stop();
        _refazer.Stop();
        _gravando?.Cancel();
        Parar();
        _previa.Parar();
        if (!_salvou && !ReferenceEquals(_oficina.Atual, _antes)) _oficina.Mudar(_ => _antes);
    }
}

/// <summary>A palavra já chama outra coisa: a pessoa decide, nada é trocado em silêncio.</summary>
internal sealed class EscolhaDaPalavra : Window
{
    public enum Resposta { OutraPalavra, Editar, Trocar }

    private Resposta _resposta;

    private EscolhaDaPalavra(Window dono, string palavra, string outra, bool daParaEditar)
    {
        Title = "Esta palavra já está em uso";
        Owner = dono;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        (ResizeMode, ShowInTaskbar, SizeToContent, Width) = (ResizeMode.NoResize, false, SizeToContent.Height, 470);
        (FontFamily, FontSize, Background) = (new("Segoe UI"), 14, (Brush)Recurso("Fundo"));
        Button Opcao(string nome, Resposta r, bool forte = false) => Botao(nome, () =>
        {
            _resposta = r;
            DialogResult = true;
        }, forte);
        var itens = Pilha(Titulo("Esta palavra já está em uso", 21), Nota($"“{palavra}” já chama “{outra}”. Uma palavra faz uma coisa só.").Com(0, 6, 0, 14), Opcao("Escolher outra palavra", Resposta.OutraPalavra, true).Com(0, 0, 0, 8));
        if (daParaEditar) itens.Children.Add(Opcao($"Editar “{outra}”", Resposta.Editar).Com(0, 0, 0, 8));
        itens.Children.Add(Opcao($"Usar aqui e desligar “{outra}”", Resposta.Trocar));
        itens.Margin = new(22);
        Content = itens;
    }

    public static Resposta Perguntar(Window dono, string palavra, string outra, bool daParaEditar)
    {
        var d = new EscolhaDaPalavra(dono, palavra, outra, daParaEditar);
        return d.ShowDialog() == true ? d._resposta : Resposta.OutraPalavra;
    }
}
