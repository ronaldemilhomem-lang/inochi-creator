using System.IO;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaPerfis : UserControl
{
    private const string Filtro = "Perfil do VozCore (*.vozperfil)|*.vozperfil";
    private readonly Contexto _contexto;

    private sealed record Linha(Perfil Perfil, bool EmUso, string Resumo)
    {
        public bool PodeUsar => !EmUso;
        public string Acao => EmUso ? "Em uso" : "Usar";
    }

    public TelaPerfis(Contexto contexto)
    {
        _contexto = contexto;
        InitializeComponent();
        _contexto.PerfilMudou += Carregar;
        Carregar();
    }

    private Window Janela => Window.GetWindow(this);

    private void Carregar()
    {
        var linhas = _contexto.Banco.Perfis().Select(p =>
        {
            var itens = _contexto.Banco.Itens(p.Id);
            return new Linha(p, p.Id == _contexto.Sessao.Perfil?.Id,
                $"{(itens.Count == 1 ? "1 item" : $"{itens.Count} itens")}, {Textos.Amostras(itens.Sum(i => i.Amostras))}");
        }).ToList();
        Lista.ItemsSource = linhas;
        Vazio.Visibility = linhas.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private static Linha Da(object sender) => (Linha)((FrameworkElement)sender).DataContext;

    /// <summary>Mostra o motivo quando algo não dá certo e sempre recarrega a lista.</summary>
    private async Task Tentar(string titulo, Func<Task> acao)
    {
        try
        {
            await acao();
        }
        catch (Exception erro) when (erro is ErroDoBancoException or IOException or UnauthorizedAccessException)
        {
            Dialogo.Avisar(Janela, titulo, erro.Message);
        }
        Carregar();
    }

    private async void AoCriar(object sender, RoutedEventArgs e)
    {
        if (Dialogo.Perguntar(Janela, "Novo perfil", "Como se chama este perfil?") is not { } nome) return;
        await Tentar("Não deu para criar o perfil", () => _contexto.UsarPerfil(_contexto.Banco.CriarPerfil(nome)));
    }

    private async void AoUsar(object sender, RoutedEventArgs e) =>
        await Tentar("Não deu para trocar de perfil", () => _contexto.UsarPerfil(Da(sender).Perfil));

    private async void AoRenomear(object sender, RoutedEventArgs e)
    {
        var linha = Da(sender);
        if (Dialogo.Perguntar(Janela, "Mudar o nome do perfil", "", linha.Perfil.Nome) is not { } nome) return;
        await Tentar("Não deu para mudar o nome", async () =>
        {
            if (await _contexto.RenomearPerfil(linha.Perfil, nome) is { Length: > 0 } falhas) Dialogo.Avisar(Janela, "Falta atualizar um personagem", falhas);
        });
    }

    private async void AoAutorizar(object sender, RoutedEventArgs e)
    {
        var linha = Da(sender);
        var guardar = ((CheckBox)sender).IsChecked == true;
        if (!guardar && !Dialogo.Confirmar(Janela, "Apagar as gravações originais?",
                "As gravações deste perfil serão apagadas agora. As amostras continuam valendo.", "Apagar"))
        {
            Carregar();
            return;
        }
        await Tentar("Não deu para mudar a autorização", () => Mudar(linha, () => _contexto.Banco.AutorizarAudio(linha.Perfil.Id, guardar)));
    }

    /// <summary>Se o perfil está em uso, a sessão precisa conhecer a mudança.</summary>
    private Task Mudar(Linha linha, Action acao)
    {
        acao();
        return linha.EmUso ? _contexto.UsarPerfil(_contexto.Banco.Perfis().Single(p => p.Id == linha.Perfil.Id)) : Task.CompletedTask;
    }

    private async void AoExcluir(object sender, RoutedEventArgs e)
    {
        var linha = Da(sender);
        if (!Dialogo.Confirmar(Janela, $"Excluir o perfil “{linha.Perfil.Nome}”?",
                $"{linha.Resumo} serão apagados. Não dá para desfazer. Exporte antes, se quiser guardar uma cópia.", "Excluir")) return;
        await Tentar("Não deu para excluir o perfil", async () =>
        {
            if (linha.EmUso) await _contexto.UsarPerfil(null);
            _contexto.Banco.ExcluirPerfil(linha.Perfil.Id);
        });
    }

    private async void AoExportar(object sender, RoutedEventArgs e)
    {
        var perfil = Da(sender).Perfil;
        var comAudio = perfil.GuardaAudio && Dialogo.Confirmar(Janela, "Incluir as gravações originais?",
            "Com elas, quem tiver o arquivo e a senha poderá ouvir a sua voz. Cancelar exporta sem as gravações.", "Incluir");
        if (Dialogo.PedirSenha(Janela, "Senha do arquivo", "Ela será pedida para importar o perfil. Use pelo menos 8 caracteres. Sem a senha, ninguém recupera o arquivo.", true)
            is not { } senha) return;
        var salvar = new SaveFileDialog
        {
            Filter = Filtro, FileName = string.Concat(perfil.Nome.Split(Path.GetInvalidFileNameChars())) + ".vozperfil",
        };
        if (senha.Length >= 8 && salvar.ShowDialog(Janela) != true) return;
        await Tentar("Não deu para exportar", async () =>
        {
            var dados = await Task.Run(() => _contexto.Banco.Exportar(perfil.Id, senha, comAudio));
            await File.WriteAllBytesAsync(salvar.FileName, dados);
        });
    }

    private async void AoImportar(object sender, RoutedEventArgs e)
    {
        var abrir = new OpenFileDialog { Filter = Filtro };
        if (abrir.ShowDialog(Janela) != true) return;
        if (Dialogo.PedirSenha(Janela, "Senha do arquivo", "A senha escolhida quando o perfil foi exportado.", false) is not { } senha) return;
        await Tentar("Não deu para importar", async () =>
        {
            if (new FileInfo(abrir.FileName).Length > BancoDeVoz.MaximoDaImportacao) throw new ErroDoBancoException("O arquivo é grande demais para ser um perfil do VozCore.");
            var dados = await File.ReadAllBytesAsync(abrir.FileName);
            await _contexto.UsarPerfil(await Task.Run(() => _contexto.Banco.Importar(dados, senha, false)));
        });
    }
}
