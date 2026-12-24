using System.ComponentModel;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaObs : UserControl, ITela
{
    private const string SemTexto = "Não escrever";
    private readonly Contexto _contexto;
    private readonly PluginDoObs _plugin = new(Path.Combine(AppContext.BaseDirectory, "obs", "vozcore-obs.dll"), PluginDoObs.PastaPadrao);
    private EstadoDoObs? _estado;
    private DateTime _ultima;
    private bool _pronta;

    public TelaObs(Contexto contexto)
    {
        _contexto = contexto;
        InitializeComponent();
        TipoDaAcao.SelectedIndex = 0;
        ListarPalavras();
        Mostrar();
        _contexto.PerfilMudou += ListarPalavras;
        _contexto.ConfiguracaoMudou += Mostrar;
    }

    private sealed record Linha(AcaoPorPalavra Acao, string Palavra, string Texto);

    // --- Estado ---

    public void Atualizar(Painel painel)
    {
        if (DateTime.Now - _ultima < TimeSpan.FromSeconds(1)) return;
        _ultima = DateTime.Now;
        var obs = ObsInstalado.Achar();
        Programa.Text = obs is null ? "Não encontrei o OBS Studio instalado neste computador." : $"OBS Studio {obs.Versao.ToString(3)} instalado.";
        AbrirObs.IsEnabled = obs is not null;
        var estado = obs is null ? EstadoDoPlugin.NaoInstalado : _plugin.Estado(obs.Versao);
        Plugin.Text = !_plugin.Disponivel ? "Esta cópia do VozCore veio sem o plugin." : estado switch
        {
            EstadoDoPlugin.Instalado => "Plugin instalado.",
            EstadoDoPlugin.Desatualizado => "O plugin instalado é de outra versão.",
            _ => "Plugin não instalado.",
        };
        Instalar.Content = estado == EstadoDoPlugin.Desatualizado ? "Atualizar o plugin" : "Instalar o plugin";
        Instalar.IsEnabled = _plugin.Disponivel && obs is not null;
        Instalar.Visibility = estado == EstadoDoPlugin.Instalado ? Visibility.Collapsed : Visibility.Visible;
        Remover.Visibility = estado == EstadoDoPlugin.NaoInstalado ? Visibility.Collapsed : Visibility.Visible;
        Conexao.Text = "Conexão: " + Textos.NoMeio(Textos.ConexaoLocal(_contexto)) + ".";
        EstadoDosComandos.Text = _contexto.Obs.Estado switch
        {
            EstadoDoObs.Conectado => $"Conectado ao OBS {_contexto.Obs.Versao}",
            EstadoDoObs.Procurando => "Procurando o OBS…",
            EstadoDoObs.SenhaErrada => "O OBS recusou a senha.",
            _ => "Desligado",
        };
        UltimoErro.Text = _contexto.Obs.UltimoErro;
        UltimoErro.Visibility = UltimoErro.Text.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        if (_estado == _contexto.Obs.Estado) return;
        _estado = _contexto.Obs.Estado;
        _ = ListarDoObs();
    }

    private void Mostrar()
    {
        _pronta = false;
        var o = _contexto.Configuracao.Obs;
        Enviar.IsChecked = o.EnviarDados;
        Atividade.IsChecked = o.Atividade;
        Volume.IsChecked = o.Volume;
        Frequencia.IsChecked = o.Frequencia;
        Entonacao.IsChecked = o.Entonacao;
        Fonemas.IsChecked = o.Fonemas;
        Palavras.IsChecked = o.Palavras;
        Dados.IsEnabled = o.EnviarDados;
        Comandos.IsChecked = o.Comandos;
        Porta.Text = o.Porta.ToString();
        Senha.Content = o.SenhaFechada is null ? "Definir senha" : "Trocar senha";
        Modelo.Text = o.ModeloDeTexto;
        if (FonteDeTexto.Items.Count == 0) EscolherTexto([]);
        MostrarAcoes();
        _pronta = true;
        AoEscolher(this, null);
    }

    private void MostrarAcoes()
    {
        var palavras = _contexto.Sessao.Perfil is { } p ? _contexto.Banco.Itens(p.Id).ToDictionary(i => i.Id) : [];
        Acoes.ItemsSource = _contexto.Configuracao.Obs.Acoes.Where(a => palavras.TryGetValue(a.Item, out var i) && a.Vale(i))
            .Select(a => new Linha(a, palavras[a.Item].Texto, Textos.Acao(a))).ToList();
    }

    private void ListarPalavras()
    {
        var antes = (Palavra.SelectedItem as Item)?.Id;
        var itens = _contexto.Sessao.Perfil is { } p
            ? _contexto.Banco.Itens(p.Id).Where(i => i.Tipo is TipoDeItem.Palavra or TipoDeItem.Silaba).ToList() : [];
        Palavra.ItemsSource = itens;
        Palavra.SelectedItem = itens.FirstOrDefault(i => i.Id == antes) ?? itens.FirstOrDefault();
        MostrarAcoes();
        AoEscolher(this, null);
    }

    // --- Listas que vêm do OBS ---

    private async Task ListarDoObs()
    {
        try
        {
            var conectado = _contexto.Obs.Estado == EstadoDoObs.Conectado;
            IReadOnlyList<string> cenas = conectado ? await _contexto.Obs.Cenas() : [], textos = conectado ? await _contexto.Obs.Entradas(true) : [];
            Cena.ItemsSource = cenas;
            Cena.SelectedIndex = 0;
            _pronta = false;
            EscolherTexto(textos);
            _pronta = true;
            await ListarFontes();
        }
        catch (ErroDoObsException)
        {
            // Ainda abrindo, ou acabou de fechar: a próxima mudança de estado lista de novo.
            _estado = null;
        }
        AoEscolher(this, null);
    }

    private void EscolherTexto(IReadOnlyList<string> textos)
    {
        var atual = _contexto.Configuracao.Obs.FonteDeTexto;
        List<string> lista = [SemTexto, .. textos];
        if (atual.Length > 0 && !lista.Contains(atual)) lista.Add(atual);
        FonteDeTexto.ItemsSource = lista;
        FonteDeTexto.SelectedItem = atual.Length > 0 ? atual : SemTexto;
    }

    private TipoDeAcao Tipo => (TipoDeAcao)TipoDaAcao.SelectedIndex;

    private async Task ListarFontes()
    {
        if (_contexto.Obs.Estado != EstadoDoObs.Conectado) Fonte.ItemsSource = null;
        else if (Tipo == TipoDeAcao.SilenciarOuAtivar) Fonte.ItemsSource = await _contexto.Obs.Entradas(false);
        else if (Tipo == TipoDeAcao.MostrarOuEsconder && Cena.SelectedItem is string cena) Fonte.ItemsSource = await _contexto.Obs.FontesDaCena(cena);
        Fonte.SelectedIndex = 0;
    }

    private async void AoEscolherCena(object sender, SelectionChangedEventArgs e)
    {
        try
        {
            await ListarFontes();
        }
        catch (ErroDoObsException)
        {
            Fonte.ItemsSource = null;
        }
        AoEscolher(this, null);
    }

    private void AoEscolherAcao(object sender, SelectionChangedEventArgs e)
    {
        if (CampoDaFonte is null) return;
        CampoDaCena.Visibility = Tipo is TipoDeAcao.TrocarCena or TipoDeAcao.MostrarOuEsconder ? Visibility.Visible : Visibility.Collapsed;
        CampoDaFonte.Visibility = Tipo is TipoDeAcao.MostrarOuEsconder or TipoDeAcao.SilenciarOuAtivar ? Visibility.Visible : Visibility.Collapsed;
        AoEscolherCena(sender, e);
    }

    private void AoEscolher(object sender, SelectionChangedEventArgs? e)
    {
        if (Ajuda is null) return;
        var falta = Palavra.SelectedItem is null ? "Cadastre uma palavra em Vocabulário para criar comandos."
            : CampoDaCena.Visibility == Visibility.Visible && Cena.SelectedItem is null || CampoDaFonte.Visibility == Visibility.Visible && Fonte.SelectedItem is null
                ? _contexto.Obs.Estado == EstadoDoObs.Conectado ? "Não há nada para escolher nesta cena." : "Conecte ao OBS para escolher a cena ou a fonte."
            : "";
        Adicionar.IsEnabled = falta.Length == 0;
        Ajuda.Text = falta.Length > 0 ? falta : "O reconhecimento pode errar. Prefira palavras longas que você não usa na conversa.";
    }

    // --- Mudanças ---

    private void AoMudar(object sender, RoutedEventArgs e)
    {
        if (!_pronta) return;
        var o = _contexto.Configuracao.Obs;
        _contexto.MudarObs(o with
        {
            EnviarDados = Enviar.IsChecked == true, Atividade = Atividade.IsChecked == true, Volume = Volume.IsChecked == true,
            Frequencia = Frequencia.IsChecked == true, Entonacao = Entonacao.IsChecked == true, Fonemas = Fonemas.IsChecked == true,
            Palavras = Palavras.IsChecked == true, Comandos = Comandos.IsChecked == true,
            Porta = int.TryParse(Porta.Text, out var porta) && porta is > 0 and < 65536 ? porta : o.Porta,
            FonteDeTexto = FonteDeTexto.SelectedItem is string f && f != SemTexto ? f : "",
            ModeloDeTexto = Modelo.Text,
        });
    }

    private void AoSairDoCampo(object sender, KeyboardFocusChangedEventArgs e) => AoMudar(sender, e);

    private void AoTeclar(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter) AoMudar(sender, e);
    }

    private void AoDefinirSenha(object sender, RoutedEventArgs e)
    {
        if (Dialogo.PedirSenha(Window.GetWindow(this), "Senha do WebSocket", "Cole a senha que aparece no OBS. Ela fica protegida pela sua conta do Windows.", false) is { } senha)
            _contexto.GuardarSenhaDoObs(senha);
    }

    private void AoAdicionar(object sender, RoutedEventArgs e)
    {
        if (Palavra.SelectedItem is not Item item) return;
        var nova = new AcaoPorPalavra(item.Id, Tipo,
            CampoDaCena.Visibility == Visibility.Visible ? (string)Cena.SelectedItem : "", CampoDaFonte.Visibility == Visibility.Visible ? (string)Fonte.SelectedItem : "", item.Texto);
        var o = _contexto.Configuracao.Obs;
        if (!o.Acoes.Contains(nova)) _contexto.MudarObs(o with { Acoes = [.. o.Acoes, nova] });
    }

    private void AoExcluir(object sender, RoutedEventArgs e)
    {
        var acao = ((Linha)((FrameworkElement)sender).DataContext).Acao;
        var o = _contexto.Configuracao.Obs;
        _contexto.MudarObs(o with { Acoes = [.. o.Acoes.Where(a => a != acao)] });
    }

    private async void AoTestar(object sender, RoutedEventArgs e)
    {
        var botao = (Button)sender;
        botao.Content = await _contexto.Obs.Fazer(((Linha)botao.DataContext).Acao) ? "Funcionou" : "Falhou";
        _ultima = default;
        await Task.Delay(1500);
        botao.Content = "Testar";
    }

    // --- Programa e plugin ---

    private void AoAbrirObs(object sender, RoutedEventArgs e) => Tentar("Não consegui abrir o OBS", () => ObsInstalado.Achar()?.Abrir());
    private void AoInstalar(object sender, RoutedEventArgs e) => Tentar("Não consegui instalar o plugin", () => _plugin.Instalar(ObsInstalado.Achar()!.Versao));
    private void AoRemover(object sender, RoutedEventArgs e) => Tentar("Não consegui remover o plugin", _plugin.Remover);

    private void Tentar(string titulo, Action acao)
    {
        try
        {
            acao();
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException or Win32Exception)
        {
            Dialogo.Avisar(Window.GetWindow(this), titulo, erro switch
            {
                // Uma DLL em uso dá "acesso negado" ao ser trocada.
                UnauthorizedAccessException or IOException => "Feche o OBS e tente de novo. Se continuar, abra o VozCore como administrador só para isto.",
                _ => erro.Message,
            });
        }
        _ultima = default;
    }
}
