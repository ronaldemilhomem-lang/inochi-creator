using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;

namespace VozCore.App;

/// <summary>Janelas pequenas de aviso, confirmação e pergunta.</summary>
public sealed class Dialogo : Window
{
    private Dialogo(Window? dono, string titulo, string texto, UIElement? campo, string sim, string? nao)
    {
        Title = titulo;
        Owner = dono is { IsVisible: true } ? dono : null;
        WindowStartupLocation = Owner is null ? WindowStartupLocation.CenterScreen : WindowStartupLocation.CenterOwner;
        ResizeMode = ResizeMode.NoResize;
        ShowInTaskbar = Owner is null;
        SizeToContent = SizeToContent.Height;
        Width = 440;
        FontFamily = new FontFamily("Segoe UI");
        FontSize = 14;
        Background = (Brush)FindResource("Fundo");
        var botoes = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new(0, 20, 0, 0) };
        if (nao is not null) botoes.Children.Add(new Button { Content = nao, IsCancel = true, MinWidth = 90, Margin = new(0, 0, 8, 0) });
        var ok = new Button { Content = sim, IsDefault = true, MinWidth = 90, Style = (Style)FindResource("BotaoPrincipal") };
        ok.Click += (_, _) => DialogResult = true;
        botoes.Children.Add(ok);
        var conteudo = new StackPanel { Margin = new(24) };
        conteudo.Children.Add(new TextBlock { Text = titulo, Style = (Style)FindResource("TituloDoCartao") });
        if (texto.Length > 0) conteudo.Children.Add(new TextBlock { Text = texto, Style = (Style)FindResource("Fraco"), Margin = new(0, 8, 0, 0) });
        if (campo is not null) conteudo.Children.Add(campo);
        conteudo.Children.Add(botoes);
        Content = conteudo;
        Loaded += (_, _) => (campo is Panel p ? p.Children.OfType<Control>().First() : campo ?? ok).Focus();
    }

    public static void Avisar(Window? dono, string titulo, string texto) => new Dialogo(dono, titulo, texto, null, "Entendi", null).ShowDialog();

    public static bool Confirmar(Window? dono, string titulo, string texto, string sim, string nao = "Cancelar") =>
        new Dialogo(dono, titulo, texto, null, sim, nao).ShowDialog() == true;

    /// <returns>Nulo se a pessoa cancelou.</returns>
    public static string? Perguntar(Window dono, string titulo, string texto, string inicial = "")
    {
        var campo = new TextBox { Text = inicial, Margin = new(0, 14, 0, 0), MaxLength = 100 };
        AutomationProperties.SetName(campo, titulo);
        campo.SelectAll();
        return new Dialogo(dono, titulo, texto, campo, "Continuar", "Cancelar").ShowDialog() == true ? campo.Text : null;
    }

    /// <param name="repetir">Pede duas vezes, para uma senha nova.</param>
    public static string? PedirSenha(Window dono, string titulo, string texto, bool repetir)
    {
        var campos = new StackPanel { Margin = new(0, 14, 0, 0) };
        var senha = new PasswordBox();
        AutomationProperties.SetName(senha, "Senha");
        campos.Children.Add(senha);
        var outra = new PasswordBox { Margin = new(0, 8, 0, 0) };
        AutomationProperties.SetName(outra, "Repita a senha");
        if (repetir)
        {
            campos.Children.Add(new TextBlock { Text = "Repita a senha", Margin = new(0, 10, 0, 0) });
            campos.Children.Add(outra);
        }
        if (new Dialogo(dono, titulo, texto, campos, "Continuar", "Cancelar").ShowDialog() != true) return null;
        if (!repetir || senha.Password == outra.Password) return senha.Password;
        Avisar(dono, "As senhas são diferentes", "Digite a mesma senha nos dois campos.");
        return null;
    }
}
