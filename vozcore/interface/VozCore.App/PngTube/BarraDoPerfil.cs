using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using VozCore.Nucleo;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.PngTube;

/// <summary>Quem está falando: troca o perfil de voz ou cria outro sem sair da tela.</summary>
internal sealed class BarraDoPerfil : StackPanel
{
    private readonly Contexto _contexto;
    private readonly ComboBox _quem = new() { MinWidth = 170, MinHeight = 36, Margin = new(0, 0, 8, 6) };
    private readonly Button _novo;
    private bool _lendo;

    /// <param name="mais">Abre a tela com tudo sobre os perfis; nulo não mostra o botão.</param>
    public BarraDoPerfil(Contexto contexto, Action? mais = null)
    {
        _contexto = contexto;
        AutomationProperties.SetName(_quem, "Quem está falando");
        _novo = Botao("Novo perfil", Novo);
        _novo.ToolTip = "Para outra pessoa, ou para outro microfone";
        var fila = new WrapPanel { Children = { _quem, _novo.Com(0, 0, 8, 6) } };
        if (mais is not null) fila.Children.Add(Botao("Mais sobre perfis", mais).Com(0, 0, 0, 6));
        Children.Add(new TextBlock { Text = "Quem está falando", FontSize = 13, Margin = new(0, 0, 0, 4) });
        Children.Add(fila);
        _quem.SelectionChanged += (_, _) =>
        {
            if (!_lendo && _quem.SelectedItem is Opcao { Id: { } id } && Perfis().FirstOrDefault(p => p.Id.ToString() == id) is { } perfil) Usar(() => perfil);
        };
        Loaded += (_, _) =>
        {
            contexto.PerfilMudou += Ler;
            Ler();
        };
        Unloaded += (_, _) => contexto.PerfilMudou -= Ler;
        Ler();
    }

    private IReadOnlyList<Perfil> Perfis()
    {
        try
        {
            return _contexto.Banco.Perfis();
        }
        catch (ErroDoBancoException)
        {
            return []; // a tela Perfis explica o que houve
        }
    }

    private void Ler()
    {
        _lendo = true;
        var perfis = Perfis().Select(p => new Opcao(p.Id.ToString(), p.Nome)).ToList();
        var atual = _contexto.Sessao.Perfil?.Id.ToString();
        if (atual is null) perfis.Insert(0, new(null, perfis.Count == 0 ? "Nenhum perfil ainda" : "Escolha quem fala"));
        if (!perfis.SequenceEqual(_quem.Items.Cast<Opcao>())) _quem.ItemsSource = perfis;
        _quem.SelectedItem = perfis.Find(p => p.Id == atual);
        _lendo = false;
    }

    private void Novo()
    {
        if (Dialogo.Perguntar(Window.GetWindow(this)!, "Novo perfil", "Como se chama quem vai falar? As palavras do personagem já entram na lista, faltando só a voz.") is { } nome)
            Usar(() => _contexto.Banco.CriarPerfil(nome));
    }

    private async void Usar(Func<Perfil> qual)
    {
        IsEnabled = false;
        try
        {
            await _contexto.UsarPerfil(qual());
        }
        catch (Exception erro) when (erro is ErroDoBancoException or ErroDoMotorException)
        {
            Dialogo.Avisar(Window.GetWindow(this), "Não deu para trocar de perfil", erro.Message);
        }
        finally
        {
            IsEnabled = true;
            Ler();
        }
    }
}
