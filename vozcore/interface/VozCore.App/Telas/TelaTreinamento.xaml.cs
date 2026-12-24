using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaTreinamento : UserControl, ITela
{
    private const int Sugeridas = 5;
    private readonly Contexto _contexto;
    private readonly Action<string> _abrir;
    private CancellationTokenSource? _gravando;
    private Item? _item;

    private sealed record Linha(Item Item)
    {
        public string Texto => Item.Texto;
        public string Tipo => Textos.Tipo(Item.Tipo);
        public string Amostras => Textos.Amostras(Item.Amostras);
    }

    private sealed record LinhaDaAmostra(long Id, string Resumo, bool EmUso, string Motivo)
    {
        public Visibility MostrarMotivo => EmUso ? Visibility.Collapsed : Visibility.Visible;
        public string Acao => EmUso ? "Separar" : "Usar";
        public string Explicacao => EmUso ? "Deixar de usar no treino, sem apagar" : "Usar no treino mesmo assim";
    }

    public TelaTreinamento(Contexto contexto, Action<string> abrir)
    {
        (_contexto, _abrir) = (contexto, abrir);
        InitializeComponent();
        foreach (var f in Fonema.Todos.Skip(1).OrderBy(f => !f.Classe.StartsWith("vogal", StringComparison.Ordinal)))
            Sons.Items.Add(new ComboBoxItem { Content = $"/{f.Simbolo}/   {Exemplo(f.Simbolo)} ({f.Classe})", Tag = f });
        Sons.SelectedIndex = 0;
        _contexto.PerfilMudou += Carregar;
        Unloaded += (_, _) => _gravando?.Cancel(); // saiu da tela
        Loaded += (_, _) =>
        {
            if (_contexto.ParaTreinar is not { } pedido) return;
            _contexto.ParaTreinar = null;
            Itens.SelectedItem = Itens.Items.Cast<Linha>().FirstOrDefault(l => l.Item.Id == pedido.Id) ?? Itens.SelectedItem;
            Itens.ScrollIntoView(Itens.SelectedItem);
        };
        Carregar();
    }

    public void Atualizar(Painel p) => Onda.Mostrar(p);

    private void Carregar()
    {
        var perfil = _contexto.Sessao.Perfil;
        Explicacao.Text = perfil is null ? "" :
            $"Perfil: {perfil.Nome}. Grave cada item cerca de {Sugeridas} vezes, do jeito que você fala. O reconhecimento melhora a cada amostra.";
        VerVersoes.Visibility = perfil is null ? Visibility.Collapsed : Visibility.Visible;
        var linhas = perfil is null ? [] : _contexto.Banco.Itens(perfil.Id).Select(i => new Linha(i)).ToList();
        Itens.ItemsSource = linhas;
        Itens.SelectedItem = linhas.FirstOrDefault(l => l.Item.Id == _item?.Id) ?? linhas.FirstOrDefault();
        if (linhas.Count == 0) MostrarItem(null);
    }

    private void AoEscolher(object sender, SelectionChangedEventArgs e)
    {
        if (Itens.SelectedItem is Linha l) MostrarItem(l.Item);
    }

    private void MostrarItem(Item? item)
    {
        if (item?.Id != _item?.Id)
        {
            _gravando?.Cancel();
            Resultado.Text = "";
        }
        _item = item;
        var perfil = _contexto.Sessao.Perfil;
        Vazio.Text = perfil is null ? "Escolha ou crie um perfil em Perfis para começar a treinar." :
            "Acrescente um som ao lado, ou sílabas e palavras em Vocabulário, e grave as amostras aqui.";
        Vazio.Visibility = item is null ? Visibility.Visible : Visibility.Collapsed;
        IrParaPerfis.Visibility = perfil is null ? Visibility.Visible : Visibility.Collapsed;
        Estudio.Visibility = item is null ? Visibility.Collapsed : Visibility.Visible;
        if (item is null || perfil is null) return;
        var som = item.Tipo is TipoDeItem.Vogal or TipoDeItem.Fonema;
        Instrucao.Text = som ? $"Diga só este som, como em {Exemplo(item.Texto)}" : "Diga em voz normal";
        Alvo.Text = som ? $"/{item.Texto}/" : item.Texto;
        var amostras = _contexto.Banco.Amostras(item.Id);
        var separadas = amostras.Count(a => !a.EmUso);
        TituloDasAmostras.Text = Textos.Amostras(amostras.Count) + (separadas > 0 ? $", {separadas} fora do treino" : "");
        Amostras.ItemsSource = amostras.Reverse().Select(a => new LinhaDaAmostra(a.Id,
            $"{a.DuracaoMs / 1000.0:0.00} s, voz {a.AcimaDoRuidoDb:0} dB acima do ruído{(a.TemAudio ? ", com a gravação" : "")}", a.EmUso, a.Motivo)).ToList();
        SobreOAudio.Text = perfil.GuardaAudio
            ? "As gravações originais ficam guardadas e cifradas neste computador, como você autorizou em Perfis."
            : "A gravação é descartada depois de analisada. Ficam só as características do som.";
        MostrarBotao();
    }

    private void MostrarBotao()
    {
        Gravar.Content = _gravando is not null ? "Cancelar" : _contexto.Sessao.Ligada ? "Gravar uma amostra" : "Ligar o microfone e gravar";
        Gravar.IsEnabled = true;
    }

    private void Dizer(string texto, string cor = "Texto")
    {
        Resultado.Text = texto;
        Resultado.Foreground = (Brush)FindResource(cor);
    }

    private async void AoGravar(object sender, RoutedEventArgs e)
    {
        if (_gravando is not null)
        {
            _gravando.Cancel();
            return;
        }
        var item = _item!;
        using var cancelar = _gravando = new CancellationTokenSource();
        try
        {
            if (!_contexto.Sessao.Ligada) _contexto.Iniciar();
            MostrarBotao();
            Dizer("Ouvindo. Fale e espere um instante em silêncio.");
            var audio = await _contexto.Sessao.Gravar(cancelar.Token);
            Dizer("Conferindo a gravação.");
            var avaliacao = await Task.Run(() => _contexto.Sessao.Adicionar(item, audio));
            Array.Clear(audio);
            if (avaliacao.Amostra is null)
            {
                Dizer(Textos.Problema(avaliacao.Problemas), "Amarelo");
                return;
            }
            await _contexto.Atualizar(item);
            if (avaliacao.Separada.Length == 0) Dizer("Amostra guardada.", "Verde");
            else Dizer($"{avaliacao.Separada} Ela ficou fora do treino. Grave de novo ou clique em Usar, se estiver certa.", "Amarelo");
        }
        catch (OperationCanceledException)
        {
            Dizer("Gravação cancelada.");
        }
        catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException or InvalidOperationException)
        {
            Dizer(erro.Message, "Vermelho");
        }
        finally
        {
            _gravando = null;
            MostrarBotao();
        }
    }

    private async void AoAcrescentar(object sender, RoutedEventArgs e)
    {
        if (_contexto.Sessao.Perfil is not { } perfil)
        {
            _abrir("Perfis");
            return;
        }
        var f = (Fonema)((ComboBoxItem)Sons.SelectedItem).Tag;
        try
        {
            _item = _contexto.Banco.CriarItem(perfil.Id,
                f.Classe.StartsWith("vogal", StringComparison.Ordinal) ? TipoDeItem.Vogal : TipoDeItem.Fonema, f.Simbolo);
            await _contexto.Atualizar(_item);
        }
        catch (ErroDoBancoException erro)
        {
            Dialogo.Avisar(Window.GetWindow(this), "Não deu para acrescentar", erro.Message);
        }
    }

    private async void AoSeparar(object sender, RoutedEventArgs e)
    {
        var item = _item!;
        var linha = (LinhaDaAmostra)((Button)sender).Tag;
        try
        {
            _contexto.Sessao.Separar(item, linha.Id, linha.EmUso);
            await _contexto.Atualizar(item);
            Dizer(linha.EmUso ? "Amostra fora do treino." : "Amostra em uso no treino.");
        }
        catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException)
        {
            Dizer(erro.Message, "Vermelho");
        }
    }

    private void AoVerVersoes(object sender, RoutedEventArgs e) => new JanelaDasVersoes(Window.GetWindow(this), _contexto).ShowDialog();

    private async void AoExcluirAmostra(object sender, RoutedEventArgs e)
    {
        var item = _item!;
        try
        {
            _contexto.Banco.ExcluirAmostra(item, (long)((Button)sender).Tag);
            await _contexto.Atualizar(item);
            Dizer("Amostra excluída.");
        }
        catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException)
        {
            Dizer(erro.Message, "Vermelho");
        }
    }

    private void AoAbrirPerfis(object sender, RoutedEventArgs e) => _abrir("Perfis");
    private void AoAbrirVocabulario(object sender, RoutedEventArgs e) => _abrir("Vocabulário");

    private static string Exemplo(string simbolo) => simbolo switch
    {
        "a" => "casa", "ɐ" => "cama", "e" => "vê", "ɛ" => "pé", "i" => "vida", "o" => "avô", "ɔ" => "avó", "u" => "lua",
        "ɐ̃" => "mãe", "ẽ" => "pente", "ĩ" => "sim", "õ" => "bom", "ũ" => "mundo",
        "p" => "pato", "b" => "bola", "t" => "tatu", "d" => "dado", "k" => "casa", "ɡ" or "g" => "gato",
        "tʃ" => "tia", "dʒ" => "dia", "f" => "faca", "v" => "vaca", "s" => "sapo", "z" => "zebra",
        "ʃ" => "chuva", "ʒ" => "janela", "h" or "x" or "ʁ" or "χ" => "rato", "ɾ" => "caro", "l" => "lata", "ʎ" => "filho",
        "m" => "mala", "n" => "nata", "ɲ" => "ninho", "j" => "pai", "w" => "mau", "j̃" => "mãe", "w̃" => "mão",
        _ => simbolo,
    };
}
