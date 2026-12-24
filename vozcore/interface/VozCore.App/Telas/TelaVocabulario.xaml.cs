using System.Windows;
using System.Windows.Controls;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaVocabulario : UserControl
{
    private readonly Contexto _contexto;
    private readonly Action<string> _abrir;
    private Item? _editando;

    private sealed record Linha(Item Item, string Detalhe, string Amostras);

    public TelaVocabulario(Contexto contexto, Action<string> abrir)
    {
        (_contexto, _abrir) = (contexto, abrir);
        InitializeComponent();
        _contexto.PerfilMudou += Carregar;
        Carregar();
        AoDigitar(this, null!);
    }

    private void Carregar()
    {
        var perfil = _contexto.Sessao.Perfil;
        if (_editando is not null && _editando.Perfil != perfil?.Id) Editar(null);
        Formulario.IsEnabled = perfil is not null;
        var itens = perfil is null ? [] : _contexto.Banco.Itens(perfil.Id)
            .Where(i => i.Tipo is TipoDeItem.Silaba or TipoDeItem.Palavra)
            .Select(i => new Linha(i, $"{Textos.Tipo(i.Tipo)}, soa como {Pronuncias(i.Pronuncia)}", Textos.Amostras(i.Amostras))).ToList();
        Itens.ItemsSource = itens;
        IrParaPerfis.Visibility = perfil is null ? Visibility.Visible : Visibility.Collapsed;
        Vazio.Text = perfil is null ? "Escolha ou crie um perfil em Perfis para montar o vocabulário."
            : itens.Count == 0 ? "Nada cadastrado ainda. Escreva a primeira palavra acima." : "";
    }

    private static string Pronuncias(string texto) =>
        string.Join(" ou ", texto.Split(',').Select(MotorVocal.Pronunciar).Where(p => p.Length > 0).Select(p => $"/{p.Replace(" ", "")}/"));

    private string Pronuncia => Formas.Text.Trim().Trim(',') is { Length: > 0 } outras ? $"{Texto.Text.Trim()}, {outras}" : Texto.Text.Trim();

    private void AoDigitar(object sender, TextChangedEventArgs e)
    {
        var som = Pronuncias(Pronuncia);
        Som.Text = som.Length > 0 ? $"Soa como {som}. Se não for assim, escreva do jeito que se fala." : "O som aparece aqui enquanto você escreve.";
    }

    private async void AoGuardar(object sender, RoutedEventArgs e)
    {
        if (_contexto.Sessao.Perfil is not { } perfil) return;
        try
        {
            var item = _editando is null
                ? _contexto.Banco.CriarItem(perfil.Id, Tipo.SelectedIndex == 0 ? TipoDeItem.Palavra : TipoDeItem.Silaba, Texto.Text, Pronuncia)
                : _contexto.Banco.EditarItem(_editando, Texto.Text, Pronuncia);
            // Os comandos do OBS continuam com a palavra que mudou de nome.
            if (_editando is { } antiga)
            {
                var obs = _contexto.Configuracao.Obs;
                if (obs.Acoes.Any(a => a.Vale(antiga)))
                    _contexto.MudarObs(obs with { Acoes = [.. obs.Acoes.Select(a => a.Vale(antiga) ? a with { Palavra = item.Texto } : a)] });
            }
            Editar(null);
            await _contexto.Atualizar(item);
            Texto.Focus();
        }
        catch (ErroDoBancoException erro)
        {
            Dialogo.Avisar(Window.GetWindow(this), "Não deu para cadastrar", erro.Message);
        }
    }

    private void Editar(Item? item)
    {
        _editando = item;
        Tipo.IsEnabled = item is null;
        Tipo.SelectedIndex = item?.Tipo == TipoDeItem.Silaba ? 1 : 0;
        Texto.Text = item?.Texto ?? "";
        Formas.Text = item is null || !item.Pronuncia.StartsWith(item.Texto + ",", StringComparison.Ordinal)
            ? item is not null && item.Pronuncia != item.Texto ? item.Pronuncia : ""
            : item.Pronuncia[(item.Texto.Length + 1)..].Trim();
        Guardar.Content = item is null ? "Cadastrar" : "Guardar";
        Desistir.Visibility = item is null ? Visibility.Collapsed : Visibility.Visible;
    }

    private static Item Do(object sender) => ((Linha)((FrameworkElement)sender).DataContext).Item;

    private void AoDesistir(object sender, RoutedEventArgs e) => Editar(null);

    private void AoEditar(object sender, RoutedEventArgs e)
    {
        Editar(Do(sender));
        Texto.Focus();
    }

    private void AoAbrirPerfis(object sender, RoutedEventArgs e) => _abrir("Perfis");
    private void AoTreinar(object sender, RoutedEventArgs e)
    {
        _contexto.ParaTreinar = Do(sender);
        _abrir("Treinamento");
    }

    private async void AoExcluir(object sender, RoutedEventArgs e)
    {
        var item = Do(sender);
        if (!Dialogo.Confirmar(Window.GetWindow(this), $"Excluir “{item.Texto}”?",
                item.Amostras == 0 ? "Ela deixa de ser reconhecida." : $"{Textos.Amostras(item.Amostras)} serão apagadas. Não dá para desfazer.", "Excluir")) return;
        if (_editando?.Id == item.Id) Editar(null);
        _contexto.Banco.ExcluirItem(item);
        await _contexto.Atualizar(item);
    }
}
