using System.Windows.Controls;
using VozCore.Nucleo;

namespace VozCore.App.Telas;

public partial class TelaSobre : UserControl
{
    public TelaSobre()
    {
        InitializeComponent();
        Versao.Text = "VozCore " + MotorVocal.Versao;
    }
}
