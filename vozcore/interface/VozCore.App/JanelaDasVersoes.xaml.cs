using System.Windows;
using System.Windows.Controls;
using VozCore.Nucleo;

namespace VozCore.App;

/// <summary>Compara os treinos guardados do perfil em uso e volta a um deles.</summary>
public partial class JanelaDasVersoes : Window
{
    private readonly Contexto _contexto;
    private int _pedido;

    private sealed record Linha(VersaoDoTreino Versao)
    {
        public string Titulo => $"{Versao.Criada:dd/MM/yyyy HH:mm}{(Versao.EmUso ? " (em uso)" : "")}";
        public string Detalhe => Textos.Amostras(Versao.Amostras.Count)
            + (Versao.Excluidas > 0 ? $", {Versao.Excluidas} já {(Versao.Excluidas == 1 ? "excluída" : "excluídas")}" : "");
    }

    public JanelaDasVersoes(Window dono, Contexto contexto)
    {
        (Owner, _contexto) = (dono, contexto);
        InitializeComponent();
        Carregar();
    }

    private void Carregar()
    {
        var linhas = _contexto.Sessao.Versoes().Select(v => new Linha(v)).ToList();
        Lista.ItemsSource = linhas;
        Lista.SelectedItem = linhas.FirstOrDefault(l => !l.Versao.EmUso) ?? linhas.FirstOrDefault();
        if (linhas.Count == 0) Mostrar(null);
    }

    private void Mostrar(VersaoDoTreino? versao)
    {
        Restaurar.IsEnabled = versao is { EmUso: false, Amostras.Count: > 0 };
        Aviso.Text = "";
        Itens.ItemsSource = null;
        Resumo.Text = versao is null ? "Ainda não há versões. Grave amostras para criar a primeira." : "Comparando.";
    }

    private async void AoEscolher(object sender, SelectionChangedEventArgs e)
    {
        if (Lista.SelectedItem is not Linha { Versao: var versao }) return;
        Mostrar(versao);
        var pedido = ++_pedido;
        try
        {
            var itens = await Task.Run(() => _contexto.Sessao.Comparar(versao));
            if (pedido != _pedido) return; // a pessoa já escolheu outra
            Itens.ItemsSource = itens;
            if (itens.Count == 0)
            {
                Resumo.Text = "Não há amostras para comparar.";
                return;
            }
            var (antes, depois) = (itens.Average(i => i.Antes), itens.Average(i => i.Depois));
            Resumo.Text = versao.EmUso ? $"Esta é a versão em uso, com nota {depois:0}."
                : Math.Abs(depois - antes) < 1 ? $"As duas empatam, com nota {depois:0}."
                : depois > antes ? $"O treino de agora está melhor: {depois:0} contra {antes:0}."
                : $"Esta versão era melhor: {antes:0} contra {depois:0} de agora.";
        }
        catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException)
        {
            Resumo.Text = erro.Message;
        }
    }

    private async void AoRestaurar(object sender, RoutedEventArgs e)
    {
        if (Lista.SelectedItem is not Linha { Versao: var versao }) return;
        Restaurar.IsEnabled = false;
        try
        {
            await _contexto.Restaurar(versao);
            Carregar();
            Aviso.Text = "Pronto. As amostras gravadas depois ficaram separadas, sem serem apagadas.";
        }
        catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException)
        {
            Aviso.Text = erro.Message;
            Restaurar.IsEnabled = true;
        }
    }
}
