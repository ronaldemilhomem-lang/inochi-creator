using System.Windows;
using VozCore.Nucleo;

namespace VozCore.App;

public partial class JanelaPrincipal : Window
{
    public JanelaPrincipal()
    {
        InitializeComponent();
        try
        {
            using var motor = new MotorVocal(48000);
            EstadoDoMotor.Text = $"Motor {MotorVocal.Versao} carregado.";
            MotorPronto = true;
        }
        catch (Exception erro) when (erro is ErroDoMotorException or DllNotFoundException
                                         or BadImageFormatException or EntryPointNotFoundException)
        {
            EstadoDoMotor.Text = erro is ErroDoMotorException
                ? erro.Message
                : "Não foi possível carregar o motor (vozcore_motor.dll). Reinstale o VozCore.";
        }
    }

    public bool MotorPronto { get; }
}
