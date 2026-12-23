using System.Windows;
using System.Windows.Automation.Peers;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;

namespace VozCore.App;

/// <summary>Procura o que uma pessoa não conseguiria ler, na tela ou com um leitor de tela.</summary>
internal static class Conferencia
{
    public static IEnumerable<string> Problemas(DependencyObject raiz)
    {
        for (var i = 0; i < VisualTreeHelper.GetChildrenCount(raiz); i++)
        {
            var filho = VisualTreeHelper.GetChild(raiz, i);
            if (filho is not UIElement { IsVisible: true } e) continue;
            // O Tab para aqui, então o leitor de tela precisa ter o que dizer.
            if (e is Control { Focusable: true, IsTabStop: true } c and not (ScrollViewer or Thumb or Window)
                && string.IsNullOrWhiteSpace(UIElementAutomationPeer.CreatePeerForElement(c)?.GetName()))
                yield return $"{c.GetType().Name} {c.Name} sem nome";
            if (e is TextBlock { Text.Length: > 0, TextTrimming: TextTrimming.None } t && LayoutInformation.GetLayoutClip(t) is { } corte
                && (corte.Bounds.Width < t.ActualWidth - 1 || corte.Bounds.Height < t.ActualHeight - 1))
                yield return $"texto cortado: “{t.Text}”";
            if (e is Icone or Button && LayoutInformation.GetLayoutClip((FrameworkElement)e) is { } borda
                && (borda.Bounds.Width < e.RenderSize.Width - 1 || borda.Bounds.Height < e.RenderSize.Height - 1))
                yield return $"{e.GetType().Name} {((FrameworkElement)e).Name} cortado, em {(e as Button)?.ToolTip ?? (VisualTreeHelper.GetParent(e) as FrameworkElement)?.TemplatedParent}";
            foreach (var p in Problemas(filho)) yield return p;
        }
    }
}
