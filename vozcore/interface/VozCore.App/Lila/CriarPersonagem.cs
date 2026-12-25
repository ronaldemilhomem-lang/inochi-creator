using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

/// <summary>
/// Montar um personagem, ou mudar um já salvo: as bocas, as reações por voz e a prévia. Tudo
/// acontece em uma cópia; o personagem em uso só muda ao salvar.
/// </summary>
internal sealed class CriarPersonagem : Pagina
{
    private readonly Contexto _contexto;
    private readonly EdicaoDoPersonagem _edicao;
    private readonly PalavrasDoPerfil _palavras;
    private readonly Action _pronto;
    private readonly TextBox _nome = new() { MaxLength = 60, MinWidth = 220, MinHeight = 38 };
    private readonly RadioButton _vogais, _simples;
    private readonly UniformGrid _grade = new() { Columns = 3 };
    private readonly Dictionary<Visema, Posicao> _posicoes = [];
    private readonly StackPanel _reacoes = new();
    private readonly TextBlock _explicacao = Nota("", 13), _erro = Nota("", 14), _estado = Letra("", 16), _agora = Nota("", 13), _camadaNota = Nota("Este personagem é feito de partes. Aqui você troca só as imagens da boca; o resto fica no editor em camadas.", 13);
    private readonly Button _simular, _ouvir, _parar, _salvar;
    private readonly Previa _previa;
    private readonly ColumnDefinition _lado = new() { Width = new(310) };
    private DateTime _ultima;
    private bool _ocupada, _fechada, _ouvindo, _ligueiOMicrofone, _estavaPausado;
    private string _nomeNoComeco;

    /// <param name="editar">Nulo começa um personagem novo.</param>
    public CriarPersonagem(Contexto contexto, Personagem? editar, Action cancelar, Action pronto, Action camadas)
    {
        (_contexto, _pronto) = (contexto, pronto);
        _palavras = new(contexto);
        var emUso = contexto.PngTube.Oficina!;
        _edicao = new EdicaoDoPersonagem(emUso, editar);
        _nome.Text = _nomeNoComeco = editar?.Nome ?? Bancada.NomeLivre("Meu personagem", emUso.Estante.Listar().Select(r => r.Nome));
        AutomationProperties.SetName(_nome, "Nome do personagem");
        MinHeight = 380;

        _vogais = Modo("Vogais", "Seis imagens: a boca acompanha cada vogal.", true);
        _simples = Modo("Simples", "Duas imagens: fechada e aberta.", false);
        (_edicao.Boca.EmVogais ? _vogais : _simples).IsChecked = true;
        _vogais.Checked += (_, _) => TrocarModo(true);
        _simples.Checked += (_, _) => TrocarModo(false);
        foreach (var v in MontagemDaBoca.Vogais.Add(MontagemDaBoca.Aberta)) _posicoes[v] = new Posicao(this, v);
        var varias = Botao("Escolher várias de uma vez", () =>
        {
            if (Bancada.EscolherImagens() is { } arquivos) Receber(arquivos);
        }, cor: Lilas);
        varias.ToolTip = "Reconhece nomes como fechada.png, A.png ou boca_e.png, em qualquer ordem.";
        _erro.Foreground = (Brush)Recurso("Vermelho");
        AutomationProperties.SetLiveSetting(_erro, AutomationLiveSetting.Polite);

        var linhaDoNome = Fila(new StackPanel { Children = { Nota("Nome", 13).Com(0, 0, 0, 4), _nome } }.Com(0, 0, 14, 8),
            new StackPanel { Children = { Nota("Bocas", 13).Com(0, 0, 0, 4), new StackPanel { Orientation = Orientation.Horizontal, Children = { _vogais, _simples } } } }.Com(0, 0, 14, 8));
        if (_edicao.Atual.EmCamadas) linhaDoNome.Children.Add(EscolhaDaCamada());
        var conteudo = Pilha(linhaDoNome, _explicacao.Com(0, 2, 0, 10), _camadaNota.Com(0, 0, 0, 10), _grade, Fila(varias, Botao("Montar em camadas", camadas)).Com(0, 4, 0, 0),
            Letra("Reações por voz", 21).Com(0, 16, 0, 4),
            Nota("Uma imagem, ou várias em sequência, que aparece quando você diz uma palavra. O programa só ouve palavras gravadas com a sua voz, e ainda erra algumas: palavras longas e ditas com uma pausa acertam mais.", 13).Com(0, 0, 0, 10),
            _reacoes, Botao("+ Adicionar reação", () => AbrirReacao(null), cor: Amarelo).Com(0, 4, 0, 0));
        ((Button)conteudo.Children[^1]).HorizontalAlignment = HorizontalAlignment.Left;
        _camadaNota.Mostrar(_edicao.Atual.EmCamadas);
        var esquerda = new DockPanel();
        var titulo = Titulo(editar is null ? "Criar personagem" : "Editar personagem", 25).Com(0, 0, 0, 10);
        DockPanel.SetDock(titulo, Dock.Top);
        esquerda.Children.Add(titulo);
        esquerda.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Padding = new(0, 0, 10, 0), Content = conteudo });

        _previa = new Previa { Oficina = _edicao.Oficina };
        AutomationProperties.SetName(_previa, "Prévia do personagem");
        _simular = Botao("Simular fala", () =>
        {
            if (_ouvindo) Ouvir(false);
            _edicao.Oficina.Simular(!_edicao.Oficina.Simulando);
        }, cor: Pessego);
        _ouvir = Botao("Testar com o microfone", () => Ouvir(!_ouvindo), cor: Menta);
        _parar = Botao("Parar reação", () => Tentar(() => _edicao.Oficina.Modulo.Cancelar()));
        _salvar = Botao("Salvar personagem", Salvar, true);
        var embaixo = Pilha(_estado.Com(0, 8, 0, 0), _agora.Com(0, 2, 0, 8), Fila(_simular, _parar, _ouvir), _erro.Com(0, 0, 0, 6), Fila(_salvar, Botao("Cancelar", cancelar)));
        var direita = new DockPanel();
        DockPanel.SetDock(embaixo, Dock.Bottom);
        direita.Children.Add(embaixo);
        direita.Children.Add(new Border { CornerRadius = new(12), ClipToBounds = true, Child = _previa, MinHeight = 90 });

        var grade = new Grid();
        grade.ColumnDefinitions.Add(new ColumnDefinition());
        grade.ColumnDefinitions.Add(new ColumnDefinition { Width = new(12) });
        grade.ColumnDefinitions.Add(_lado);
        grade.Children.Add(Quadro("#F7ECFE", esquerda, 16));
        var quadro = Quadro(Branco, direita, 14);
        Grid.SetColumn(quadro, 2);
        grade.Children.Add(quadro);
        Content = grade;
        SizeChanged += (_, e) => _lado.Width = new(e.NewSize.Width < 1000 ? 300 : 340);
        Bancada.ReceberArquivos(this, Receber);
        Background = Brushes.Transparent;
        _contexto.PerfilMudou += MostrarReacoes;
        Montar();
    }

    private Oficina Oficina => _edicao.Oficina;
    private MontagemDaBoca Boca => _edicao.Boca;

    private static RadioButton Modo(string nome, string dica, bool primeiro)
    {
        var r = new RadioButton { Content = nome, ToolTip = dica, GroupName = "Bocas", Style = Campos.Estilo("Aba"), MinWidth = 92, Margin = new(0, 0, primeiro ? 6 : 0, 0) };
        AutomationProperties.SetName(r, $"Modo {nome}");
        AutomationProperties.SetHelpText(r, dica);
        return r;
    }

    private StackPanel EscolhaDaCamada()
    {
        var c = new ComboBox { MinWidth = 160, MinHeight = 38, ItemsSource = _edicao.Atual.Camadas.Where(x => !_edicao.Atual.EDeReacao(x.Id)).Select(x => new Opcao(x.Id, x.Nome)).ToList() };
        c.SelectedItem = c.Items.Cast<Opcao>().FirstOrDefault(o => o.Id == Boca.Camada);
        AutomationProperties.SetName(c, "Camada da boca");
        c.SelectionChanged += (_, _) =>
        {
            if (c.SelectedItem is not Opcao { Id: { } id } || id == Boca.Camada) return;
            _edicao.TrocarCamada(id);
            (Boca.EmVogais ? _vogais : _simples).IsChecked = true;
            Montar();
        };
        return new() { Children = { Nota("Camada da boca", 13).Com(0, 0, 0, 4), c } };
    }

    // --- As bocas ---

    private void Montar()
    {
        _grade.Children.Clear();
        foreach (var v in Boca.Formas) _grade.Children.Add(_posicoes[v]);
        _explicacao.Text = "Cada PNG é o personagem inteiro, sempre na mesma posição e do mesmo tamanho, mudando só a boca. "
            + (Boca.EmVogais ? "A imagem do E também vale para os sons em dúvida. " : "") + "Tem só a boca recortada? Use “Montar em camadas”.";
        var problemas = Boca.Problemas();
        foreach (var v in Boca.Formas) _posicoes[v].Mostrar(Boca.Arquivo(v), problemas.GetValueOrDefault(v));
        MostrarReacoes();
    }

    private void TrocarModo(bool vogais)
    {
        if (Boca.EmVogais == vogais) return;
        Boca.EmVogais = vogais;
        Oficina.Simular(false);
        _ = Aplicar();
    }

    private Task Por(params (Visema Lugar, string Arquivo)[] imagens) => Aplicar(() =>
    {
        foreach (var (v, arquivo) in imagens) Boca.Por(v, arquivo);
    });

    /// <summary>Lê e copia as imagens em outra thread, e só então mostra.</summary>
    private async Task Aplicar(Action? antes = null)
    {
        if (_ocupada) return;
        (_ocupada, _erro.Text) = (true, "");
        Mouse.OverrideCursor = Cursors.AppStarting;
        try
        {
            var p = _edicao.Atual;
            var novo = await Task.Run(() =>
            {
                antes?.Invoke();
                return Boca.Aplicar(p);
            });
            if (_fechada) return;
            Oficina.Mudar(_ => novo);
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException or ObjectDisposedException)
        {
            _erro.Text = erro.Message;
        }
        finally
        {
            _ocupada = false;
            Mouse.OverrideCursor = null;
            if (_fechada) _edicao.Dispose();
            else Montar();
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
            _erro.Text = "São imagens demais para as bocas. Escolha só as do personagem falando.";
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
        if (imagens.Length > 0) _ = Por(imagens);
    }

    /// <summary>Uma das posições da boca.</summary>
    private sealed class Posicao : Border
    {
        private readonly Image _imagem = new() { Stretch = Stretch.Uniform, Margin = new(3) };
        private readonly TextBlock _problema = Nota("", 12);
        private readonly Button _trocar, _testar, _tirar;
        private readonly Border _quadro;
        private (string?, DateTime) _mostrada;

        public Posicao(CriarPersonagem pagina, Visema v)
        {
            var nome = MontagemDaBoca.Nome(v);
            (CornerRadius, Padding, Margin, Background, BorderThickness, VerticalAlignment) = (new(14), new(8), new(0, 0, 8, 8), Brushes.White, new(2), VerticalAlignment.Stretch);
            _quadro = new Border { Height = 92, CornerRadius = new(8), Background = Miniaturas.Xadrez, Child = _imagem };
            void Escolher()
            {
                if (Bancada.EscolherImagens(false) is [var arquivo]) _ = pagina.Por((v, arquivo));
            }
            Button Pequeno(string texto, string ajuda, Action fazer)
            {
                var b = Botao(texto, fazer);
                (b.FontSize, b.Padding, b.MinHeight, b.Margin, b.ToolTip) = (13, new(8, 4, 8, 4), 30, new(0, 0, 4, 4), ajuda);
                AutomationProperties.SetName(b, ajuda);
                return b;
            }
            _trocar = Pequeno("Escolher", $"Escolher a imagem de {nome}", Escolher);
            _testar = Pequeno("Testar", $"Mostrar a boca {nome} na prévia", () =>
            {
                if (pagina._ouvindo) pagina.Ouvir(false);
                if (pagina.Oficina.BocaParada == v) pagina.Oficina.Simular(false);
                else pagina.Oficina.SimularBoca(v);
            });
            _tirar = Pequeno("Tirar", $"Tirar a imagem de {nome}", () => _ = pagina.Aplicar(() => pagina.Boca.Tirar(v)));
            _problema.Foreground = (Brush)Recurso("Vermelho");
            var exemplo = v switch { Visema.Fechada => "silêncio, p, b, m", MontagemDaBoca.Aberta => "quando fala", Visema.A => "como em casa", Visema.E => "como em mesa", Visema.I => "como em vida", Visema.O => "como em bola", _ => "como em uva" };
            Child = Pilha(Letra(nome, 17), Nota(exemplo, 12).Com(0, 0, 0, 4), _quadro, _problema.Com(0, 4, 0, 0), new WrapPanel { Margin = new(0, 6, 0, 0), Children = { _trocar, _testar, _tirar } });
            Bancada.ReceberArquivos(this, arquivos =>
            {
                if (arquivos.Length == 1 && !Directory.Exists(arquivos[0])) _ = pagina.Por((v, arquivos[0]));
                else pagina.Receber(arquivos);
            });
            // Clicar na figura também escolhe; pelo teclado, o botão faz o mesmo.
            _quadro.Cursor = Cursors.Hand;
            _quadro.MouseLeftButtonUp += (_, _) => Escolher();
        }

        public void Mostrar(string? arquivo, string? problema)
        {
            var versao = (arquivo, arquivo is null ? default : File.GetLastWriteTimeUtc(arquivo));
            if (versao != _mostrada) _imagem.Source = arquivo is null ? null : Miniaturas.Ler(arquivo, 180);
            _mostrada = versao;
            _problema.Text = problema is null ? "" : arquivo is null ? problema : $"{Path.GetFileName(arquivo)}: {problema}";
            _problema.Visibility = problema is null ? Visibility.Collapsed : Visibility.Visible;
            BorderBrush = problema is null ? Tinta(arquivo is null ? "#E3CDF2" : "#C9A0E6") : (Brush)Recurso("Vermelho");
            _trocar.Content = arquivo is null ? "Escolher" : "Trocar";
            _testar.Visibility = arquivo is null || problema is not null ? Visibility.Collapsed : Visibility.Visible;
            _tirar.Visibility = arquivo is null ? Visibility.Collapsed : Visibility.Visible;
        }

        public void Marcar(bool ativa) => Background = ativa ? Tinta(Amarelo) : Brushes.White;
    }

    // --- As reações ---

    private void MostrarReacoes()
    {
        if (_fechada) return;
        _palavras.Ler();
        _reacoes.Children.Clear();
        var p = _edicao.Atual;
        foreach (var r in Reacoes.Todas(p)) _reacoes.Children.Add(Linha(p, r));
        if (_reacoes.Children.Count == 0) _reacoes.Children.Add(Nota("Nenhuma ainda.").Com(0, 0, 0, 6));
    }

    private Border Linha(Personagem p, ReacaoRapida r)
    {
        var o = Reacoes.Ler(Oficina.Estante, p, r);
        var figura = new Border { Width = 56, Height = 56, CornerRadius = new(8), Background = Miniaturas.Xadrez, Margin = new(0, 0, 10, 0), Child = new Image { Source = o.Quadros.IsEmpty ? null : Miniaturas.SemSobra(Miniaturas.Ler(o.Quadros[0].Arquivo, 256)), Margin = new(2) } };
        var palavras = o.Palavra.Length == 0 ? "sem palavra" : $"“{o.Palavra}{(o.Segunda.Length > 0 ? $"”, depois “{o.Segunda}" : "")}”";
        var fim = o.Segundos == 0 ? o.Encerrar.Length > 0 ? $"até dizer “{o.Encerrar}”" : "até você cancelar" : $"{o.Segundos:0.#} s";
        var (treino, cor) = !o.Ligada ? ("Desligada.", "TextoFraco") : o.Palavra.Length == 0 ? ("Falta a palavra.", "Amarelo")
            : new[] { o.Palavra, o.Segunda, o.Encerrar }.Where(x => x.Length > 0).Select(x => (Palavra: x, T: _palavras.Treino(x))).OrderBy(x => x.T.Cor switch { "Amarelo" => 0, "Texto" => 1, _ => 2 }).Select(x => ($"“{x.Palavra}”: {Textos.NoMeio(x.T.Frase)}", x.T.Cor)).First();
        var situacao = Nota(treino, 13);
        situacao.Foreground = (Brush)Recurso(cor);
        var nome = Letra(o.Nome, 16);
        var ligada = new CheckBox { Content = new TextBlock { Text = "Ligada", FontSize = 13 }, IsChecked = o.Ligada, VerticalAlignment = VerticalAlignment.Center };
        AutomationProperties.SetName(ligada, $"{o.Nome} ligada");
        ligada.Click += (_, _) =>
        {
            var ligar = ligada.IsChecked == true;
            // Ligar de novo não pode criar duas reações para a mesma palavra.
            if (ligar && Reacoes.Conflitos(p, r, o) is { IsEmpty: false } outros)
            {
                Dialogo.Avisar(Window.GetWindow(this), "Esta palavra já está em uso", $"{palavras} chama {outros[0].Nome}. Desligue aquela ou mude a palavra de uma das duas.");
                ligada.IsChecked = false;
                return;
            }
            Oficina.Mudar(q => Reacoes.Ligar(q, r, ligar));
            MostrarReacoes();
        };
        Button Com(string texto, string ajuda, Action fazer)
        {
            var b = Botao(texto, fazer);
            (b.FontSize, b.Padding, b.MinHeight, b.ToolTip) = (13, new(10, 4, 10, 4), 32, ajuda);
            AutomationProperties.SetName(b, ajuda);
            return b;
        }
        var testar = Com("Testar", $"Mostrar {o.Nome} na prévia, sem precisar da voz", () => Tentar(() => Oficina.Modulo.Ativar(r.Id)));
        var dados = Pilha(nome, Nota($"{palavras}, {fim}", 13), situacao, new WrapPanel
        {
            Margin = new(0, 6, 0, 0),
            Children =
            {
                testar.Com(0, 0, 6, 4), Com("Editar", $"Editar {o.Nome}", () => AbrirReacao(r)).Com(0, 0, 6, 4),
                Com("Excluir", $"Excluir {o.Nome}", () =>
                {
                    if (!Dialogo.Confirmar(Window.GetWindow(this), $"Excluir “{o.Nome}”?", "A reação sai deste personagem. As imagens dela, as palavras gravadas no seu perfil e os outros comandos continuam.", "Excluir")) return;
                    Oficina.Mudar(q => Reacoes.Remover(q, r));
                    MostrarReacoes();
                }).Com(0, 0, 12, 4), ligada,
            },
        });
        var d = new DockPanel();
        DockPanel.SetDock(figura, Dock.Left);
        figura.VerticalAlignment = VerticalAlignment.Top;
        d.Children.Add(figura);
        d.Children.Add(dados);
        return new Border { CornerRadius = new(14), Background = Brushes.White, BorderBrush = Tinta("#F0DCA8"), BorderThickness = new(1), Padding = new(10), Margin = new(0, 0, 0, 8), Child = d };
    }

    private void AbrirReacao(ReacaoRapida? r)
    {
        if (_ocupada) return;
        if (_edicao.Atual.Imagens.IsEmpty)
        {
            _erro.Text = "Escolha primeiro pelo menos uma imagem do personagem.";
            return;
        }
        Ouvir(false);
        Oficina.Simular(false);
        Tentar(() => Oficina.Modulo.Cancelar());
        _previa.Visibility = Visibility.Hidden; // o desenho entrega uma prévia de cada vez
        try
        {
            for (var abrir = r; ;)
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
            MostrarReacoes();
        }
    }

    // --- Prévia e microfone ---

    private void Publicar(Leitura leitura) => Oficina.Publicar(leitura);

    /// <summary>Liga a prévia à voz de verdade. Ao terminar, o microfone volta a ficar como estava.</summary>
    private async void Ouvir(bool ouvir)
    {
        if (ouvir == _ouvindo) return;
        var sessao = _contexto.Sessao;
        _ouvindo = ouvir;
        if (ouvir)
        {
            Oficina.Simular(false);
            _estavaPausado = sessao.Ligada && _pausado;
            _ligueiOMicrofone = !sessao.Ligada;
            sessao.Leu += Publicar;
            try
            {
                if (_ligueiOMicrofone) await Task.Run(() => sessao.Iniciar(_contexto.Configuracao.Microfone));
                else if (_estavaPausado) sessao.Pausar(false);
                if (!_ouvindo) Devolver(); // a pessoa desistiu enquanto ele abria
            }
            catch (ErroDoMotorException erro)
            {
                _ligueiOMicrofone = false;
                _erro.Text = erro.Message;
                Ouvir(false);
            }
            return;
        }
        sessao.Leu -= Publicar;
        Devolver();
    }

    private void Devolver()
    {
        if (_ligueiOMicrofone && _contexto.Sessao.Ligada)
        {
            _contexto.Sessao.Encerrar();
            _ligueiOMicrofone = false;
        }
        else if (_estavaPausado && _contexto.Sessao.Ligada) _contexto.Sessao.Pausar(true);
        _estavaPausado = false;
    }

    private bool _pausado;

    public override void Atualizar(Painel painel)
    {
        if (_fechada) return;
        _pausado = painel.Captura.Estado == EstadoDaCaptura.Pausada;
        _previa.Atualizar();
        if (DateTime.Now - _ultima < TimeSpan.FromMilliseconds(100)) return;
        _ultima = DateTime.Now;
        var d = Oficina.Modulo.Desenho();
        var parada = Oficina.BocaParada;
        var viva = Oficina.Simulando || (_ouvindo && _contexto.Sessao.Ligada);
        _estado.Text = parada is { } v ? $"Testando a boca {MontagemDaBoca.Nome(v)}" : Oficina.Simulando ? "Fala simulada, sem microfone" : _ouvindo ? _contexto.Sessao.Ligada ? "Sua voz, pelo microfone" : "Abrindo o microfone" : "Prévia parada";
        var reacao = _edicao.Atual.Expressoes.Achar(d.Expressao)?.Nome;
        _agora.Text = (viva ? $"Boca agora: {Nomes.Bocas[(int)d.Boca].Nome}" : "Teste cada boca, simule ou fale.") + (reacao is null ? "" : $". Reação: {reacao}");
        foreach (var (forma, lugar) in _posicoes) lugar.Marcar(viva && forma == d.Boca);
        Rotular(_simular, Oficina.Simulando ? "Parar a prévia" : "Simular fala");
        Rotular(_ouvir, _ouvindo ? "Parar o teste de voz" : "Testar com o microfone");
        _parar.Mostrar(reacao is not null);
        _salvar.IsEnabled = !_ocupada;
        if (Oficina.Aviso is { } aviso && _erro.Text.Length == 0) _erro.Text = aviso;
    }

    private void Tentar(Action fazer)
    {
        try
        {
            fazer();
        }
        catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException or ErroDoBancoException or ObjectDisposedException)
        {
            _erro.Text = erro.Message;
        }
    }

    // --- Salvar e sair ---

    private async void Salvar()
    {
        if (_ocupada) return;
        _erro.Text = "";
        if (Boca.Mudou || _edicao.Novo)
        {
            // Um arquivo pode ter sumido ou mudado desde que foi escolhido.
            Montar();
            if (Boca.Problemas() is { Count: > 0 } ruins)
            {
                _erro.Text = $"Troque ou tire a imagem com problema: {string.Join(", ", ruins.Keys.Select(MontagemDaBoca.Nome))}. As outras continuam escolhidas.";
                _posicoes[ruins.Keys.First()].BringIntoView();
                return;
            }
            if (Boca.Faltam is { IsEmpty: false } faltam)
            {
                var nomes = string.Join(", ", faltam.Select(MontagemDaBoca.Nome));
                if (!Boca.EmVogais || faltam.Contains(Visema.Fechada) || faltam.Length == Boca.Formas.Length - 1)
                {
                    _erro.Text = $"Falta escolher: {nomes}.";
                    return;
                }
                if (!Dialogo.Confirmar(Window.GetWindow(this), "Faltam bocas", $"Faltam estas imagens: {nomes}. Você pode completar agora, ou usar o modo Simples, com a boca fechada e uma aberta.", "Usar o modo Simples", "Completar")) return;
                if (Boca.Arquivo(MontagemDaBoca.Aberta) is null)
                {
                    var aberta = MontagemDaBoca.Vogais.Skip(1).Select(v => Boca.Arquivo(v)).First(a => a is not null)!;
                    await Por((MontagemDaBoca.Aberta, aberta));
                }
                _simples.IsChecked = true;
                return; // a pessoa vê como ficou antes de salvar
            }
        }
        Ouvir(false);
        Tentar(() =>
        {
            _edicao.Salvar(_nome.Text);
            _contexto.Mudar(_contexto.Configuracao with { Personagem = _contexto.Configuracao.Personagem with { Id = _edicao.Atual.Id } });
            _pronto();
        });
    }

    private bool PorSalvar => !_edicao.Salvo && (_edicao.Mudou || _nome.Text != _nomeNoComeco);

    public override bool PodeSair() => _fechada || !PorSalvar || Dialogo.Confirmar(Window.GetWindow(this), "Sair sem salvar?",
        _edicao.Novo ? "Este personagem ainda não foi salvo." : "As mudanças desta tela serão descartadas. O personagem salvo continua como estava.", "Sair sem salvar", "Continuar editando");

    public override void Fechar()
    {
        if (_fechada) return;
        Ouvir(false);
        _contexto.PerfilMudou -= MostrarReacoes;
        _previa.Parar();
        _fechada = true;
        if (!_ocupada) _edicao.Dispose();
    }

    // --- Para a conferência automática das telas ---

    internal Task Preencher(params (Visema, string)[] imagens) => Por(imagens);
    internal EdicaoDoPersonagem Edicao => _edicao;
    internal PalavrasDoPerfil Palavras => _palavras;
    internal void Redesenhar() => Montar();
}
