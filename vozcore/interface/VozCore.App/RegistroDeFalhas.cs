using System.IO;
using VozCore.Nucleo;

namespace VozCore.App;

/// <summary>
/// Anota erros inesperados em falhas.txt, na pasta de dados, para a pessoa poder mandar.
/// Fica só neste computador e não leva voz nem palavras do vocabulário.
/// </summary>
internal sealed class RegistroDeFalhas(string pasta)
{
    private const int Maximo = 200_000;
    private string _anterior = "";

    public void Anotar(object erro)
    {
        // O tipo e o lugar bastam para achar a causa; a mensagem poderia ter o nome de um perfil.
        var texto = "";
        for (var e = erro as Exception; e is not null; e = e.InnerException) texto += $"{e.GetType().FullName}\r\n{e.StackTrace}\r\n";
        if (texto == _anterior) return;
        _anterior = texto;
        try
        {
            Directory.CreateDirectory(pasta);
            var arquivo = Path.Combine(pasta, "falhas.txt");
            if (File.Exists(arquivo) && new FileInfo(arquivo).Length > Maximo) File.Delete(arquivo);
            File.AppendAllText(arquivo, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss}  VozCore {MotorVocal.Versao}, Windows {Environment.OSVersion.Version}\r\n{texto}\r\n");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or DllNotFoundException or ErroDoMotorException)
        {
            // Sem onde anotar, não há mais o que fazer.
        }
    }
}
