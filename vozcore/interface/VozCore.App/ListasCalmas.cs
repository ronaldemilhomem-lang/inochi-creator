using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace VozCore.App;

/// <summary>
/// Uma lista fechada não muda sozinha. No padrão do Windows, rolar a página com o ponteiro em
/// cima dela, ou passar por ela com as setas, já troca o que está escolhido.
/// </summary>
internal static class ListasCalmas
{
    public static void Ligar()
    {
        EventManager.RegisterClassHandler(typeof(ComboBox), UIElement.PreviewMouseWheelEvent, new MouseWheelEventHandler(AoRolar));
        EventManager.RegisterClassHandler(typeof(ComboBox), UIElement.PreviewKeyDownEvent, new KeyEventHandler(AoTeclar));
        EventManager.RegisterClassHandler(typeof(ComboBox), UIElement.PreviewTextInputEvent, new TextCompositionEventHandler(AoEscrever));
    }

    private static void AoRolar(object sender, MouseWheelEventArgs e)
    {
        if (sender is not ComboBox { IsDropDownOpen: false } lista) return;
        e.Handled = true;
        // Quem rola é a página.
        (VisualTreeHelper.GetParent(lista) as UIElement)?.RaiseEvent(new MouseWheelEventArgs(e.MouseDevice, e.Timestamp, e.Delta) { RoutedEvent = UIElement.MouseWheelEvent, Source = lista });
    }

    private static void AoTeclar(object sender, KeyEventArgs e)
    {
        if (sender is not ComboBox { IsDropDownOpen: false, IsEditable: false } lista || Keyboard.Modifiers != ModifierKeys.None) return;
        if (e.Key is not (Key.Up or Key.Down or Key.Left or Key.Right or Key.Home or Key.End or Key.PageUp or Key.PageDown)) return;
        e.Handled = lista.IsDropDownOpen = true;
    }

    // Aberta, a letra só leva até o item; quem escolhe é o Enter.
    private static void AoEscrever(object sender, TextCompositionEventArgs e)
    {
        if (sender is ComboBox { IsDropDownOpen: false, IsEditable: false } lista && !string.IsNullOrWhiteSpace(e.Text) && !char.IsControl(e.Text[0])) lista.IsDropDownOpen = true;
    }
}
