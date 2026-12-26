using System.Collections.Immutable;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

// Personagem, identificação e imagens: corpo, bocas, olhos e partes.
internal sealed partial class EditorDaLila
{
    private Folha FolhaDoPersonagem() => Fazer("Personagem", "Escolha à esquerda o que quer mudar. Dá para ir e voltar em qualquer ordem: nada se perde, e o personagem em uso só muda quando você salvar.", c =>
    {
        if (_edicao.Recuperado) c.Por(Cartao("Recuperado", "Este é o trabalho que ficou por salvar da última vez. Confira e toque em Salvar.", Menta));
        foreach (var g in Raiz.Filhos) c.Por(Atalho(g.Chave, g.Nome, Resumir(g.Chave), g.Icone, g.Cor));
        c.Por(Letra("Outras ferramentas", 16).Com(0, 10, 0, 6))
            .Por(new WrapPanel { Children = { Pequeno("Editor avançado", "Abrir o editor completo, com movimentos, cor e todas as opções das camadas", () => _avancado("Personagem")) } })
            .Nota("O avançado tem movimentos, cor por cima, exportar e trazer de arquivo.");
    }, _ => $"{P.Camadas.Length}|{P.Imagens.Length}|{P.Animacoes.Length}|{P.Expressoes.Length}|{P.Comandos.Length}");

    private static Border Cartao(string titulo, string texto, string cor) => new() { CornerRadius = new(14), Background = Tinta(cor), Padding = new(12, 8, 12, 10), Margin = new(0, 0, 0, 10), Child = Pilha(Letra(titulo, 15), Nota(texto, 13)) };

    private Folha FolhaDaIdentificacao()
    {
        var figura = new Image { Stretch = Stretch.Uniform, Margin = new(4) };
        return Fazer("Identificação", "", c =>
        {
            c.Texto("Nome", p => p.Nome, (p, v) => p with { Nome = v });
            var descricao = new TextBox { MaxLength = 2000, AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, MinHeight = 84, VerticalContentAlignment = VerticalAlignment.Top, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, MaxHeight = 160 };
            AutomationProperties.SetName(descricao, "Descrição");
            descricao.TextChanged += (_, _) => { if (descricao.Text != P.Descricao) Oficina.Mudar(p => p with { Descricao = descricao.Text }, "Descrição"); };
            c.Por(new TextBlock { Text = "Descrição", FontSize = 13, Margin = new(0, 8, 0, 4) }).Junto(descricao, () => { if (descricao.Text != P.Descricao) descricao.Text = P.Descricao; }).Nota("Só para você: aparece na lista de personagens.");
            c.Titulo("Miniatura").Junto(new Border { Width = 150, Height = 150, CornerRadius = new(16), Background = Miniaturas.Xadrez, HorizontalAlignment = HorizontalAlignment.Left, Margin = new(0, 0, 0, 8), Child = figura },
                () => figura.Source = _b.Miniaturas.De(P.Rosto()))
                .Escolha("Imagem", p => [new(null, "A da boca fechada"), .. p.Imagens.Select(i => new Opcao(i.Id, i.Nome))], p => p.Miniatura, (p, v) => p with { Miniatura = v }).Dica("Representa o personagem nas listas.");
        }, p => p.Imagens.Length.ToString(System.Globalization.CultureInfo.InvariantCulture));
    }

    // --- Todas as imagens ---

    private string? _imagem;
    private int _paginaDasImagens;
    private const int PorPagina = 60;

    private Folha FolhaDasImagens() => Fazer("Imagens PNG", "Tudo o que já entrou no personagem. Trocar uma imagem aqui troca em todos os lugares que a usam. Aceita arquivos arrastados do Windows.", c =>
    {
        foreach (var g in Galhos["imagens"].Filhos) c.Por(Atalho(g.Chave, g.Nome, Resumir(g.Chave), g.Icone, g.Cor));
        c.Por(Letra("Biblioteca", 17).Com(0, 8, 0, 6)).Por(new WrapPanel
        {
            Children =
            {
                Pequeno("Importar várias", "Importar várias imagens PNG", () => { if (Bancada.EscolherImagens() is { } a) ReceberNaBiblioteca(a); }, Lilas),
                Pequeno("Importar uma", "Importar uma imagem PNG", () => { if (Bancada.EscolherImagens(false) is { } a) ReceberNaBiblioteca(a); }),
                Pequeno("Trocar pelo nome", "Trocar as imagens que têm o mesmo nome dos arquivos escolhidos", TrocarPeloNome),
                Pequeno("Conferir tudo", "Procurar arquivos com problema, repetidos ou fora do tamanho", ConferirImagens),
            },
        });
        _paginaDasImagens = Math.Clamp(_paginaDasImagens, 0, Math.Max(0, (P.Imagens.Length - 1) / PorPagina));
        var quadro = new WrapPanel();
        foreach (var i in P.Imagens.Skip(_paginaDasImagens * PorPagina).Take(PorPagina)) quadro.Children.Add(Figura(i, i.Id == _imagem, () => { _imagem = _imagem == i.Id ? null : i.Id; Montar(_rolagem.VerticalOffset); }));
        c.Por(P.Imagens.IsEmpty ? Nota("Nenhuma imagem ainda.") : quadro);
        if (P.Imagens.Length > PorPagina) c.Por(Paginas(_paginaDasImagens, P.Imagens.Length, PorPagina, n => { _paginaDasImagens = n; Montar(_rolagem.VerticalOffset); }));
        if (P.Imagens.Achar(_imagem) is not { } escolhida) return;
        c.Por(Letra(escolhida.Nome, 17).Com(0, 10, 0, 4)).Texto("Nome", p => p.Imagens.Achar(escolhida.Id)?.Nome ?? "", (p, v) => p with { Imagens = p.Imagens.Trocar(escolhida.Id, x => x with { Nome = v }) });
        var usos = P.UsosDaImagem(escolhida.Id);
        c.Nota($"{escolhida.Largura} × {escolhida.Altura} pontos{(escolhida.Transparente ? "" : ", sem fundo transparente")}. " + (usos.IsEmpty ? "Ninguém usa esta imagem." : $"Usada em: {string.Join(", ", usos.Take(6))}{(usos.Length > 6 ? $" e mais {usos.Length - 6}" : "")}."));
        c.Por(new WrapPanel
        {
            Children =
            {
                Pequeno("Ver", $"Ver {escolhida.Nome} grande", () => VerImagem(escolhida)),
                Pequeno("Trocar", $"Trocar o arquivo de {escolhida.Nome}", () => { if (Bancada.EscolherImagens(false) is { } a) _ = TrocarImagem(escolhida.Id, a[0]); }),
                Pequeno("Duplicar", $"Duplicar {escolhida.Nome}", () => Oficina.Mudar(p => p with { Imagens = p.Imagens.Duplicar(escolhida.Id, x => x with { Id = Personagem.NovoId(), Nome = Bancada.NomeLivre(x.Nome, p.Imagens.Select(i => i.Nome)) }) })),
                Pequeno("Antes", $"Pôr {escolhida.Nome} antes na lista", () => Levar(-1)), Pequeno("Depois", $"Pôr {escolhida.Nome} depois na lista", () => Levar(1)),
                Pequeno("Remover", $"Remover {escolhida.Nome} do personagem", () =>
                {
                    if (!usos.IsEmpty && !Dialogo.Confirmar(Window.GetWindow(this), $"Remover “{escolhida.Nome}”?", $"Ela sai também de: {string.Join(", ", usos.Take(6))}. Desfazer traz de volta.", "Remover")) return;
                    Oficina.Mudar(p => p.Sem(escolhida.Id));
                }),
            },
        });
        void Levar(int quanto) => Oficina.Mudar(p => p with { Imagens = p.Imagens.Mover(escolhida.Id, p.Imagens.IndexOf(p.Imagens.Achar(escolhida.Id)!) + quanto) });
    }, p => $"{_imagem}|{_paginaDasImagens}|{Boca.EmVogais}|{p.Camadas.Length}|" + string.Join(',', p.Imagens.Select(i => i.Id + i.Arquivo)));

    private static WrapPanel Paginas(int atual, int total, int por, Action<int> ir)
    {
        var ultima = (total - 1) / por;
        var antes = Pequeno("Anteriores", "Mostrar as anteriores", () => ir(atual - 1));
        var depois = Pequeno("Próximas", "Mostrar as próximas", () => ir(atual + 1));
        (antes.IsEnabled, depois.IsEnabled) = (atual > 0, atual < ultima);
        return new WrapPanel { Margin = new(0, 2, 0, 0), Children = { antes, depois, Nota($"{atual * por + 1} a {Math.Min(total, (atual + 1) * por)} de {total}", 13).Com(4, 6, 0, 0) } };
    }

    private Button Figura(ImagemPng i, bool escolhida, Action fazer)
    {
        var b = Botao(i.Nome, fazer);
        (b.Width, b.Padding, b.Margin, b.HorizontalContentAlignment, b.ToolTip) = (92, new(5), new(0, 0, 6, 6), HorizontalAlignment.Stretch, $"{i.Nome}, {i.Largura} × {i.Altura}");
        (b.Background, b.BorderBrush) = (Tinta(escolhida ? Amarelo : Branco), (Brush)Recurso(escolhida ? "Destaque" : "Borda"));
        b.Content = Pilha(new Border { Height = 66, CornerRadius = new(8), Background = Miniaturas.Xadrez, Child = new Image { Source = _b.Miniaturas.De(i), Margin = new(2) } },
            new TextBlock { Text = i.Nome, FontSize = 11, Margin = new(0, 3, 0, 0), TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis });
        return b;
    }

    private void VerImagem(ImagemPng i)
    {
        var area = SystemParameters.WorkArea;
        var fechar = Botao("Fechar", () => { }, true);
        fechar.IsCancel = true;
        var baixo = Fila(fechar);
        baixo.HorizontalAlignment = HorizontalAlignment.Center;
        var d = new DockPanel { Margin = new(16) };
        DockPanel.SetDock(baixo, Dock.Bottom);
        d.Children.Add(baixo.Com(0, 10, 0, 0));
        d.Children.Add(new Border { Background = Miniaturas.Xadrez, CornerRadius = new(12), Child = new Image { Source = Miniaturas.Ler(Oficina.Estante.CaminhoDe(P.Id, i), 1600), Stretch = Stretch.Uniform, StretchDirection = StretchDirection.DownOnly } });
        new Window
        {
            Title = $"{i.Nome}, {i.Largura} × {i.Altura} pontos", Owner = Window.GetWindow(this), WindowStartupLocation = WindowStartupLocation.CenterOwner, ShowInTaskbar = false,
            Width = Math.Min(760, area.Width - 20), Height = Math.Min(760, area.Height - 20), MinWidth = 320, MinHeight = 320, Background = (Brush)Recurso("Fundo"), Content = d,
        }.ShowDialog();
    }

    private async Task TrocarImagem(string id, string arquivo) => await _b.Importar([arquivo], (p, novas) => p.TrocarImagem(id, novas[0]));

    private void ReceberNaBiblioteca(string[] arquivos)
    {
        if (P.Imagens.IsEmpty) Receber(arquivos); // as primeiras costumam ser as bocas
        else _ = _b.Importar(arquivos);
    }

    private void TrocarPeloNome()
    {
        if (Bancada.EscolherImagens() is not { } arquivos) return;
        _ = _b.Importar(arquivos, (p, novas) =>
        {
            p = p.TrocarPeloNome(novas, out var semPar);
            if (!semPar.IsEmpty) _erro.Text = $"Sem par no personagem: {string.Join(", ", semPar.Take(5).Select(i => i.Nome))}.";
            return p;
        });
    }

    private async void ConferirImagens()
    {
        var (p, estante) = (P, Oficina.Estante);
        Mouse.OverrideCursor = Cursors.AppStarting;
        List<string> achados;
        try
        {
            achados = await Task.Run(() => Conferidas(p, estante));
        }
        finally
        {
            Mouse.OverrideCursor = null;
        }
        if (!_fechada) Dialogo.Avisar(Window.GetWindow(this), "Conferência das imagens", achados.Count == 0 ? $"As {p.Imagens.Length} imagens abrem e estão no tamanho certo." : string.Join("\n", achados.Take(12)) + (achados.Count > 12 ? $"\nE mais {achados.Count - 12}." : ""));
    }

    internal static List<string> Conferidas(Personagem p, Estante estante)
    {
        var achados = new List<string>();
        foreach (var i in p.Imagens)
        {
            try
            {
                var lida = ModuloVisual.Examinar(estante.CaminhoDe(p.Id, i));
                if (lida.Vazia) achados.Add($"{i.Nome}: é toda transparente.");
                else if ((lida.Largura, lida.Altura) != (i.Largura, i.Altura)) achados.Add($"{i.Nome}: o arquivo mudou de tamanho.");
            }
            catch (ErroDoPngTubeException erro)
            {
                achados.Add($"{i.Nome}: {erro.Message}");
            }
            if (p.UsosDaImagem(i.Id).IsEmpty) achados.Add($"{i.Nome}: ninguém usa.");
        }
        foreach (var a in p.Animacoes.Where(a => a.Imagens.Length > 1))
            if (a.Imagens.Select(id => p.Imagens.Achar(id)).OfType<ImagemPng>().Select(i => (i.Largura, i.Altura)).Distinct().Count() is > 1 and var n) achados.Add($"{a.Nome}: os quadros têm {n} tamanhos diferentes e podem pular.");
        return achados;
    }

    private void ReceberSoltos(string[] arquivos)
    {
        if (_aberta is "bocas" or "personagem" or "fala") Receber(arquivos);
        else if (_aberta == "partes") CriarPartes(arquivos);
        else if (_aberta is "expressoes" or "personalizadas") CriarAparicao(arquivos, _aberta == "personalizadas");
        else ReceberNaBiblioteca(arquivos);
    }

    // --- Corpo ---

    private Folha FolhaDoCorpo() => Fazer("Corpo", "", c =>
    {
        if (Corpo.CamadaDe(P) is { } corpo)
        {
            c.Nota("A imagem que fica parada por baixo da boca, dos olhos e das partes.");
            var espaco = new Espaco(_b, "Corpo", "A imagem do corpo, sem a boca", p => Corpo.CamadaDe(p)?.Silencio, (p, v) => p with { Camadas = p.Camadas.Trocar(corpo.Id, x => x with { Silencio = v }) }, 130);
            c.Junto(espaco, espaco.Atualizar);
            Lugar(c, corpo.Id);
            return;
        }
        c.Nota("Hoje cada imagem da boca é o personagem inteiro. É o jeito mais simples: uma imagem para cada boca, todas do mesmo tamanho.")
            .Nota("Se você desenhou o corpo separado da boca, ponha aqui a imagem do corpo sem a boca. As bocas passam a ficar por cima dele, e basta que elas tenham só a boca.")
            .Por(new WrapPanel { Margin = new(0, 6, 0, 0), Children = { Pequeno("Escolher a imagem do corpo", "Separar o corpo da boca", () =>
            {
                if (Bancada.EscolherImagens(false) is { } a) _ = _b.Importar(a, (p, novas) => Corpo.Por(p with { Imagens = p.Imagens.Add(novas[0]) }, novas[0].Id));
            }, Lilas) } });
    }, p => Corpo.CamadaDe(p)?.Id ?? "");

    /// <summary>Posição, tamanho e transparência de uma camada.</summary>
    private void Lugar(Campos<Personagem> c, string id)
    {
        Camada C(Personagem p) => p.Camadas.Achar(id) ?? new();
        Personagem Com(Personagem p, Func<Camada, Camada> f) => p with { Camadas = p.Camadas.Trocar(id, f) };
        c.Titulo("Lugar")
            .Numero("Para o lado", -1000, 1000, "px", p => C(p).X, (p, v) => Com(p, x => x with { X = v }))
            .Numero("Para baixo", -1000, 1000, "px", p => C(p).Y, (p, v) => Com(p, x => x with { Y = v }))
            .Numero("Tamanho", 5, 300, "%", p => C(p).Escala, (p, v) => Com(p, x => x with { Escala = v }), 100)
            .Numero("Girar", -180, 180, "°", p => C(p).Rotacao, (p, v) => Com(p, x => x with { Rotacao = v }))
            .Numero("Opacidade", 0, 100, "%", p => C(p).Opacidade, (p, v) => Com(p, x => x with { Opacidade = v }), 100);
    }

    // --- Bocas ---

    private readonly Dictionary<Visema, Posicao> _posicoes = [];
    private RadioButton? _vogais, _simples;

    /// <summary>A montagem da boca. Quando outra parte do editor mexe no personagem, ela recomeça do que há agora.</summary>
    private MontagemDaBoca Boca
    {
        get
        {
            if (!_bocaVelha || _ocupada) return _edicao.Boca;
            _bocaVelha = false;
            // Um arquivo recusado continua à vista até a pessoa trocar.
            if (_edicao.Boca.Problemas().Count == 0) _edicao.RefazerBoca();
            return _edicao.Boca;
        }
    }

    private static RadioButton Modo(string nome, string dica)
    {
        var r = new RadioButton { Content = nome, ToolTip = dica, GroupName = "Bocas", Style = Campos.Estilo("Aba"), MinWidth = 92 };
        AutomationProperties.SetName(r, $"Modo {nome}");
        AutomationProperties.SetHelpText(r, dica);
        return r;
    }

    private Folha FolhaDasBocas()
    {
        var grade = new UniformGrid { Columns = 3 };
        var explicacao = Nota("", 13);
        _vogais = Modo("Vogais", "Seis imagens: a boca acompanha cada vogal.");
        _simples = Modo("Simples", "Duas imagens: fechada e aberta.");
        (Boca.EmVogais ? _vogais : _simples).IsChecked = true;
        _vogais.Checked += (_, _) => TrocarModo(true);
        _simples.Checked += (_, _) => TrocarModo(false);
        _posicoes.Clear();
        foreach (var v in MontagemDaBoca.Vogais.Add(MontagemDaBoca.Aberta)) _posicoes[v] = new Posicao(this, v);
        var varias = Pequeno("Escolher várias de uma vez", "Reconhece nomes como fechada.png, A.png ou boca_e.png, em qualquer ordem", () => { if (Bancada.EscolherImagens() is { } a) Receber(a); }, Lilas);
        void Ler()
        {
            var b = Boca;
            var formas = b.Formas;
            if (!grade.Children.Cast<Posicao>().SequenceEqual(formas.Select(v => _posicoes[v])))
            {
                grade.Children.Clear();
                foreach (var v in formas) grade.Children.Add(_posicoes[v]);
            }
            (b.EmVogais ? _vogais : _simples).IsChecked = true;
            explicacao.Text = (Corpo.CamadaDe(P) is not null ? "Cada PNG pode ter só a boca, sempre no mesmo lugar e do mesmo tamanho." : "Cada PNG é o personagem inteiro, na mesma posição e do mesmo tamanho, mudando só a boca. Tem só a boca recortada? Escolha antes a imagem do Corpo.")
                + (b.EmVogais ? " A do E também vale para os sons em dúvida." : "");
            var problemas = b.Problemas();
            foreach (var v in formas) _posicoes[v].Mostrar(b.Arquivo(v), problemas.GetValueOrDefault(v), QuadrosDaBoca(v));
        }
        var f = Fazer("Bocas", "", c =>
        {
            var modos = new WrapPanel { Margin = new(0, 6, 0, 8), Children = { _vogais, _simples } };
            c.Por(modos);
            if (P.EmCamadas) c.Escolha("Camada da boca", p => p.Camadas.Where(x => !p.EDeReacao(x.Id)).Select(x => new Opcao(x.Id, x.Nome)), _ => Boca.Camada, (p, id) =>
            {
                if (id is not null && id != Boca.Camada)
                {
                    _edicao.TrocarCamada(id);
                    Dispatcher.BeginInvoke(() => Montar(0));
                }
                return p;
            });
            c.Por(explicacao.Com(0, 0, 0, 10)).Junto(grade, Ler).Por(new WrapPanel { Children = { varias, Pequeno("Animar uma boca", "Usar vários quadros em uma boca", () => Navegar("fala")) } });
        }, p => $"{p.EmCamadas}{string.Join(',', p.EmCamadas ? p.Camadas.Select(x => x.Nome) : [])}");
        return f;
    }

    private int QuadrosDaBoca(Visema v) => P.Animacoes.Achar(AnimacaoDaBoca(v))?.Imagens.Length ?? 0;

    private string? AnimacaoDaBoca(Visema v)
    {
        var c = P.Camadas.Achar(Boca.Camada) ?? MontagemDaBoca.CamadaDaBoca(P);
        return v switch { Visema.Fechada => c.Silencio ?? c.Boca.GetValueOrDefault(v), MontagemDaBoca.Aberta => c.Fala ?? c.Boca.GetValueOrDefault(v), _ => c.Boca.GetValueOrDefault(v) };
    }

    private void TrocarModo(bool vogais)
    {
        if (Boca.EmVogais == vogais) return;
        Boca.EmVogais = vogais;
        Oficina.Simular(false);
        _ = AplicarBoca();
    }

    private Task PorBocas(params (Visema Lugar, string Arquivo)[] imagens) => AplicarBoca(() =>
    {
        foreach (var (v, arquivo) in imagens) _edicao.Boca.Por(v, arquivo);
    });

    /// <summary>Lê e copia as imagens em outra thread, e só então mostra.</summary>
    private async Task AplicarBoca(Action? antes = null)
    {
        if (_ocupada) return;
        var boca = Boca;
        (_ocupada, _erro.Text) = (true, "");
        Mouse.OverrideCursor = Cursors.AppStarting;
        // O que a pessoa mudasse agora se perderia quando as imagens chegassem.
        var foco = Keyboard.FocusedElement;
        _rolagem.IsEnabled = false;
        try
        {
            var p = P;
            var novo = await Task.Run(() =>
            {
                antes?.Invoke();
                return boca.Aplicar(p);
            });
            if (_fechada) return;
            _pelaBoca = true;
            Oficina.Mudar(_ => novo);
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException or ObjectDisposedException)
        {
            _erro.Text = erro.Message;
        }
        finally
        {
            (_ocupada, _pelaBoca) = (false, false);
            _rolagem.IsEnabled = true;
            Mouse.OverrideCursor = null;
            if (_fechada) _b.Fechar(_edicao.Dispose);
            else
            {
                if (Keyboard.FocusedElement is null or Window) foco?.Focus();
                _folha?.Atualizar();
                MostrarSituacao();
            }
        }
    }

    /// <summary>Arquivos escolhidos ou arrastados de uma vez.</summary>
    private void Receber(string[] caminhos)
    {
        var arquivos = caminhos.SelectMany(c => Directory.Exists(c) ? Directory.GetFiles(c, "*.png") : [c]).Where(c => c.EndsWith(".png", StringComparison.OrdinalIgnoreCase)).ToList();
        if (arquivos.Count == 0)
        {
            _erro.Text = "Escolha imagens PNG.";
            return;
        }
        if (arquivos.Count > 60)
        {
            _erro.Text = "São imagens demais para as bocas. Para uma sequência, use Animações.";
            return;
        }
        var lidos = MontagemDaBoca.Identificar(arquivos);
        IEnumerable<ArquivoDoLote> usar = lidos;
        if (lidos.Any(l => !l.Certo || !Boca.Formas.Contains(l.Lugar!.Value)))
        {
            var d = new DialogoDoLote(Window.GetWindow(this)!, lidos, Boca.Formas);
            if (d.ShowDialog() != true) return;
            usar = d.Escolhidos;
        }
        var imagens = usar.Select(l => (l.Lugar!.Value, l.Arquivo)).ToArray();
        if (imagens.Length == 0) return;
        if (_aberta != "bocas") Navegar("bocas");
        _ = PorBocas(imagens);
    }

    /// <summary>O que falta na boca antes de salvar. Falso se a pessoa precisa mudar algo.</summary>
    private bool BocaPronta()
    {
        if (!Boca.Mudou && !_edicao.Novo) return true;
        if (P.Imagens.IsEmpty)
        {
            Navegar("bocas");
            _erro.Text = "Escolha pelo menos a imagem do personagem de boca fechada.";
            return false;
        }
        // Um arquivo pode ter sumido ou mudado desde que foi escolhido.
        if (Boca.Problemas() is { Count: > 0 } ruins)
        {
            Navegar("bocas");
            _erro.Text = $"Troque ou tire a imagem com problema: {string.Join(", ", ruins.Keys.Select(MontagemDaBoca.Nome))}. As outras continuam escolhidas.";
            _posicoes[ruins.Keys.First()].BringIntoView();
            return false;
        }
        if (Boca.Faltam is not { IsEmpty: false } faltam) return true;
        var nomes = string.Join(", ", faltam.Select(MontagemDaBoca.Nome));
        if (Corpo.CamadaDe(P) is null && faltam.Contains(Visema.Fechada))
        {
            Navegar("bocas");
            _erro.Text = $"Falta escolher: {nomes}.";
            return false;
        }
        // Um personagem sem fala também é um personagem: a pessoa decide.
        return Dialogo.Confirmar(Window.GetWindow(this), "Faltam bocas", $"Faltam estas imagens: {nomes}. Sem elas, a boca fica parada nesses sons. Você pode salvar assim e completar depois.", "Salvar assim", "Completar") || Voltar();
        bool Voltar()
        {
            Navegar("bocas");
            return false;
        }
    }

    /// <summary>Uma das posições da boca.</summary>
    private sealed class Posicao : Border
    {
        private readonly Image _figura = new() { Stretch = Stretch.Uniform, Margin = new(3) };
        private readonly TextBlock _problema = Nota("", 12), _quadros = Nota("", 11);
        private readonly Button _trocar, _testar, _tirar;
        private (string?, DateTime) _mostrada;

        public Posicao(EditorDaLila pagina, Visema v)
        {
            var nome = MontagemDaBoca.Nome(v);
            (CornerRadius, Padding, Margin, Background, BorderThickness) = (new(14), new(8), new(0, 0, 8, 8), Brushes.White, new(2));
            var quadro = new Border { Height = 84, CornerRadius = new(8), Background = Miniaturas.Xadrez, Child = _figura };
            void Escolher()
            {
                if (Bancada.EscolherImagens(false) is [var arquivo]) _ = pagina.PorBocas((v, arquivo));
            }
            Button Curto(string texto, string ajuda, Action fazer)
            {
                var b = Pequeno(texto, ajuda, fazer);
                (b.Padding, b.Margin) = (new(7, 3, 7, 3), new(0, 0, 4, 4));
                return b;
            }
            _trocar = Curto("Escolher", $"Escolher a imagem de {nome}", Escolher);
            _testar = Curto("Testar", $"Mostrar a boca {nome} na prévia", () => pagina.TestarBoca(v));
            _tirar = Curto("Tirar", $"Tirar a imagem de {nome}", () => _ = pagina.AplicarBoca(() => pagina._edicao.Boca.Tirar(v)));
            _problema.Foreground = (Brush)Recurso("Vermelho");
            var exemplo = v switch { Visema.Fechada => "silêncio, p, b, m", MontagemDaBoca.Aberta => "quando fala", Visema.A => "como em casa", Visema.E => "como em mesa", Visema.I => "como em vida", Visema.O => "como em bola", _ => "como em uva" };
            Child = Pilha(Letra(nome, 16), Nota(exemplo, 12).Com(0, 0, 0, 4), quadro, _quadros.Com(0, 3, 0, 0), _problema.Com(0, 4, 0, 0), new WrapPanel { Margin = new(0, 6, 0, 0), Children = { _trocar, _testar, _tirar } });
            Bancada.ReceberArquivos(this, arquivos =>
            {
                if (arquivos.Length == 1 && !Directory.Exists(arquivos[0])) _ = pagina.PorBocas((v, arquivos[0]));
                else pagina.Receber(arquivos);
            });
            // Clicar na figura também escolhe; pelo teclado, o botão faz o mesmo.
            quadro.Cursor = Cursors.Hand;
            quadro.MouseLeftButtonUp += (_, _) => Escolher();
        }

        public void Mostrar(string? arquivo, string? problema, int quadros)
        {
            var versao = (arquivo, arquivo is null ? default : File.GetLastWriteTimeUtc(arquivo));
            if (versao != _mostrada) _figura.Source = arquivo is null ? null : Miniaturas.Ler(arquivo, 180);
            _mostrada = versao;
            _problema.Text = problema is null ? "" : arquivo is null ? problema : $"{Path.GetFileName(arquivo)}: {problema}";
            _problema.Mostrar(problema is not null);
            _quadros.Text = quadros > 1 ? $"{quadros} quadros" : "";
            _quadros.Mostrar(quadros > 1);
            BorderBrush = problema is null ? Tinta(arquivo is null ? "#E3CDF2" : "#C9A0E6") : (Brush)Recurso("Vermelho");
            _trocar.Content = arquivo is null ? "Escolher" : "Trocar";
            _testar.Mostrar(arquivo is not null && problema is null);
            _tirar.Mostrar(arquivo is not null);
        }

        public void Marcar(bool ativa) => Background = ativa ? Tinta(Amarelo) : Brushes.White;
    }

    // --- Olhos ---

    private Folha FolhaDosOlhos()
    {
        var figuras = new Dictionary<PosicaoDosOlhos, Image>();
        var testes = new Dictionary<PosicaoDosOlhos, (Button Trocar, Button Tirar)>();
        return Fazer("Olhos", "Os olhos ficam em uma camada só deles. Se o PNG tem só os olhos, eles piscam enquanto a boca fala. Se tem o personagem inteiro, a piscada e a fala se revezam: na piscada a fala some, e volta quando ela acaba ou quando você falar.", c =>
        {
            var grade = new UniformGrid { Columns = 3 };
            foreach (var (onde, nome, dica) in new[] { (PosicaoDosOlhos.Abertos, "Abertos", "opcional, se o corpo já tem"), (PosicaoDosOlhos.Semi, "Semiabertos", "a passagem, opcional"), (PosicaoDosOlhos.Fechados, "Fechados", "o meio da piscada") })
            {
                var figura = figuras[onde] = new Image { Margin = new(3) };
                void Escolher()
                {
                    if (Bancada.EscolherImagens(false) is { } a) _ = PorOlhos(onde, a[0]);
                }
                var trocar = Pequeno("Escolher", $"Escolher a imagem dos olhos {nome.ToLower(System.Globalization.CultureInfo.CurrentCulture)}", Escolher);
                var tirar = Pequeno("Tirar", $"Tirar a imagem dos olhos {nome.ToLower(System.Globalization.CultureInfo.CurrentCulture)}", () => Oficina.Mudar(p => Olhos.Por(p, onde, null)));
                testes[onde] = (trocar, tirar);
                var cartao = new Border { CornerRadius = new(14), Padding = new(8), Margin = new(0, 0, 8, 8), Background = Brushes.White, BorderThickness = new(2), BorderBrush = Tinta("#C9A0E6"),
                    Child = Pilha(Letra(nome, 16), Nota(dica, 12).Com(0, 0, 0, 4), new Border { Height = 84, CornerRadius = new(8), Background = Miniaturas.Xadrez, Child = figura }, new WrapPanel { Margin = new(0, 6, 0, 0), Children = { trocar, tirar } }) };
                Bancada.ReceberArquivos(cartao, a => _ = PorOlhos(onde, a[0]));
                grade.Children.Add(cartao);
            }
            c.Junto(grade, () =>
            {
                var camada = Olhos.CamadaDe(P);
                foreach (var (onde, figura) in figuras)
                {
                    var imagem = camada is null ? null : P.Imagens.Achar(Olhos.Imagem(P, camada, onde));
                    figura.Source = _b.Miniaturas.De(imagem);
                    testes[onde].Trocar.Content = imagem is null ? "Escolher" : "Trocar";
                    testes[onde].Tirar.Mostrar(imagem is not null);
                }
            });
            if (Olhos.CamadaDe(P) is { } olhos)
            {
                c.Por(new WrapPanel { Children = { Pequeno("Piscar agora", "Ver a piscada na prévia", () => Tentar(() => Oficina.Modulo.Piscar()), Menta), Pequeno("Ajustar a piscada", "Ritmo, duração e quadros da piscada", () => Navegar("piscadas")) } });
                Lugar(c, olhos.Id);
            }
            else c.Nota("Seu personagem é uma imagem inteira por boca e pisca trocando tudo? Isso continua em Animações, Piscadas.");
        }, p => Olhos.CamadaDe(p)?.Id ?? "");
    }

    private Task PorOlhos(PosicaoDosOlhos onde, string arquivo)
    {
        if (!P.Imagens.IsEmpty) return _b.Importar([arquivo], (p, novas) => Olhos.Por(p with { Imagens = p.Imagens.Add(novas[0]) }, onde, novas[0].Id));
        _erro.Text = "Escolha primeiro a imagem do personagem, em Corpo ou Bocas.";
        return Task.CompletedTask;
    }

    // --- Partes ---

    private Folha FolhaDasPartes() => Fazer("Partes adicionais", "Cabelo, braços, roupas, orelhas, acessórios e o que mais você quiser separar. As de cima da lista ficam na frente. Cada uma pode ter as próprias animações, e aparecer com uma tecla ou palavra-chave.", c =>
    {
        c.Por(new WrapPanel { Margin = new(0, 0, 0, 4), Children = { Pequeno("+ Adicionar partes", "Escolher uma ou mais imagens, cada uma vira uma parte", () => { if (Bancada.EscolherImagens() is { } a) CriarPartes(a); }, Lilas) } });
        foreach (var x in Partes.Todas(P).Reverse())
        {
            var figura = Miniaturas.SemSobra(_b.Miniaturas.DaAnimacao(x.Silencio ?? x.Fala));
            var linha = new DockPanel { Margin = new(0, 0, 0, 0) };
            var acoes = new StackPanel { Orientation = Orientation.Horizontal, Margin = new(6, 0, 0, 8), Children = { Icone("IconeSubir", $"Pôr {x.Nome} mais para a frente", () => LevarParte(x.Id, 1)), Icone("IconeDescer", $"Pôr {x.Nome} mais para trás", () => LevarParte(x.Id, -1)).Com(4, 0, 0, 0) } };
            DockPanel.SetDock(acoes, Dock.Right);
            linha.Children.Add(acoes);
            linha.Children.Add(Atalho("parte:" + x.Id, x.Nome, Nomes.Camadas[(int)x.Tipo] + (x.Visivel ? "" : ", escondida") + Ativada(x.Id), "IconePartes", Lilas, figura));
            c.Por(linha);
        }
    }, p => string.Join('\n', p.Camadas.Select(x => $"{x.Id}{x.Nome}{x.Tipo}{x.Visivel}{Ativada(x.Id)}{p.Animacoes.Achar(x.Silencio ?? x.Fala)?.Imagens.FirstOrDefault()}")));

    private string Ativada(string parte) => Partes.AtivacaoDe(P, parte) is not { } e ? ""
        : string.Join("", PalavrasDaExpressao.De(P, e.Id).Take(2).Select(c => $", “{string.Join(" ", c.Palavras)}”").Prepend(e.Tecla > 0 ? ", tecla " + TeclasDoPersonagem.Nome(e.Tecla) : ", com ativação"));

    /// <summary>Troca de lugar com a camada vizinha, que pode ser o corpo ou a boca.</summary>
    private void LevarParte(string id, int quanto) => Oficina.Mudar(p => p.Camadas.IndexOf(p.Camadas.Achar(id)!) + quanto is var para && para >= 0 && para < p.Camadas.Length ? p with { Camadas = p.Camadas.Mover(id, para) } : p);

    private void CriarPartes(string[] arquivos)
    {
        if (P.Imagens.IsEmpty)
        {
            _erro.Text = "Escolha primeiro a imagem do personagem, em Corpo ou Bocas.";
            return;
        }
        _ = _b.Importar(arquivos.Order(StringComparer.CurrentCultureIgnoreCase), (p, novas) =>
        {
            p = p with { Imagens = p.Imagens.AddRange(novas) };
            foreach (var i in novas) p = Partes.Criar(p, Bancada.NomeLivre(i.Nome, p.Camadas.Select(x => x.Nome)), AbaCamadas.TipoPeloNome(i.Nome), [i.Id], out _);
            return p.Corrigido();
        });
    }

    private static string FormaDaAtivacao(Personagem p, string id) => Partes.AtivacaoDe(p, id) is not { } e ? ""
        : $"{Partes.Modo(p, id)}{e.Id}{e.DuracaoMs > 0}{e.DuracaoPelaAnimacao}{e.EnquantoValer}{e.Entrada != Efeito.Nenhum}{e.Saida != Efeito.Nenhum}{Forma(p, e.Trocas.Select(t => t.Silencio).FirstOrDefault())}";

    private Folha FolhaDaParte(string id)
    {
        Camada C(Personagem p) => p.Camadas.Achar(id) ?? new();
        Personagem Com(Personagem p, Func<Camada, Camada> f) => p with { Camadas = p.Camadas.Trocar(id, f) };
        return Fazer(C(P).Nome, "", c =>
        {
            c.Texto("Nome", p => C(p).Nome, (p, v) => Com(p, x => x with { Nome = v }))
                .Escolha("O que é", p => C(p).Tipo, (p, v) => Com(p, x => x with { Tipo = v }), Nomes.Camadas).Dica("Só para organizar. Não muda o desenho.")
                .Chave("Visível", p => C(p).Visivel, (p, v) => Com(p, x => x with { Visivel = v }))
                .Por(new WrapPanel
                {
                    Margin = new(0, 4, 0, 0),
                    Children =
                    {
                        Pequeno("Duplicar", "Duplicar esta parte", () =>
                        {
                            var novo = "";
                            Oficina.Mudar(p => Partes.Duplicar(p, id, Bancada.NomeLivre(C(p).Nome, p.Camadas.Select(o => o.Nome)), out novo));
                            Navegar("parte:" + novo);
                        }),
                        Pequeno("Excluir", "Excluir esta parte", () => Excluir(C(P).Nome, "A parte sai do personagem. As imagens dela continuam na biblioteca.", p => p.Sem(id), "partes")),
                    },
                });
            c.Titulo("Ativação").Escolha("Aparece", p => Partes.Modo(p, id), (p, v) => Partes.Ativar(p, id, v), "Sempre", "Só quando eu ativar", "Sempre, e muda quando eu ativar").Dica("Você ativa com uma tecla, uma palavra-chave ou o botão do estúdio.");
            var ativacao = Partes.AtivacaoDe(P, id);
            if (ativacao is not null)
            {
                c.Por(new WrapPanel
                {
                    Children =
                    {
                        Pequeno("Testar", "Ligar ou desligar na prévia", () => Tentar(() => Oficina.Acionar(ativacao.Id)), Menta),
                    },
                });
                Chamar(c, ativacao.Id);
                Durar(c, ativacao.Id);
                if (Partes.Modo(P, id) == ModoDaParte.MudaAtivada && ativacao.Trocas.Select(t => t.Silencio).FirstOrDefault() is { } outra) Quadros(c, outra, id, "Quadros, ativada");
            }
            c.Titulo("Imagem e animação").Escolha("Quando muda", _ => [new("nao", "Sempre a mesma"), new("sim", "Outra enquanto fala")], p => C(p).Fala is null ? "nao" : "sim",
                (p, v) => v == "sim" && C(p).Fala is null ? Com(p, x => x with { Fala = x.Silencio }) : v == "nao" ? Com(p, x => x with { Fala = null }) : p);
            var calada = new Espaco(_b, C(P).Fala is null ? "Imagem" : "Calada", "O que aparece no silêncio", p => C(p).Silencio, (p, v) => Com(p, x => x with { Silencio = v }));
            var falando = new Espaco(_b, "Falando", "O que aparece durante a fala", p => C(p).Fala, (p, v) => Com(p, x => x with { Fala = v }));
            falando.Mostrar(C(P).Fala is not null);
            c.Junto(new WrapPanel { Margin = new(0, 6, 0, 0), Children = { calada, falando } }, () => { calada.Atualizar(); falando.Atualizar(); });
            c.Escolha("Acompanha", p => Nomes.Lista([.. p.Camadas.Where(o => o.Id != id)], o => o.Nome, "Nenhuma"), p => C(p).Pai, (p, v) => Com(p, x => x with { Pai = v }).Corrigido()).Dica("Anda, gira e respira junto com a outra parte.");
            Lugar(c, id);
            if (C(P).Silencio is { } a) Quadros(c, a, id, C(P).Fala is null ? "Quadros" : "Quadros, calada");
            if (C(P).Fala is { } f && f != C(P).Silencio) Quadros(c, f, id, "Quadros, falando");
            c.ComMovimentos(p => C(p).Movimentos, (p, v) => Com(p, x => x with { Movimentos = v }), _b);
        }, p => $"{FormaDaAtivacao(p, id)}|{C(p).Silencio}|{C(p).Fala}|{Movimentos.Forma(C(p).Movimentos)}|{Forma(p, C(p).Silencio)}|{Forma(p, C(p).Fala)}|{string.Join(',', p.Camadas.Select(x => x.Nome))}");
    }
}
