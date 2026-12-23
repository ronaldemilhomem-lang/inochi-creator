namespace VozCore.Nucleo;

public enum EstadoDoPlugin { NaoInstalado, Desatualizado, Instalado }

/// <summary>
/// Coloca o plugin onde o OBS procura. A partir do OBS 33 cada plugin tem uma pasta
/// simples; antes, a DLL ficava em bin\64bit. Só um dos dois lugares pode ter a cópia.
/// </summary>
public sealed class PluginDoObs(string arquivo, string pastaDosPlugins)
{
    private const string Nome = "vozcore-obs";

    /// <summary>A pasta que vale para todos os OBS instalados neste computador.</summary>
    public static string PastaPadrao =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "obs-studio", "plugins");

    private string Pasta => Path.Combine(pastaDosPlugins, Nome);
    private string Novo => Path.Combine(Pasta, Nome + ".dll");
    private string Antigo => Path.Combine(Pasta, "bin", "64bit", Nome + ".dll");

    /// <summary>O plugin veio junto com este VozCore.</summary>
    public bool Disponivel => File.Exists(arquivo);

    public EstadoDoPlugin Estado(Version obs)
    {
        var lugar = Lugar(obs);
        if (!File.Exists(lugar)) return File.Exists(Novo) || File.Exists(Antigo) ? EstadoDoPlugin.Desatualizado : EstadoDoPlugin.NaoInstalado;
        return !Disponivel || File.ReadAllBytes(lugar).AsSpan().SequenceEqual(File.ReadAllBytes(arquivo)) ? EstadoDoPlugin.Instalado : EstadoDoPlugin.Desatualizado;
    }

    /// <exception cref="IOException">O OBS está aberto e usa o arquivo.</exception>
    /// <exception cref="UnauthorizedAccessException">A pasta exige um administrador.</exception>
    public void Instalar(Version obs)
    {
        var lugar = Lugar(obs);
        Directory.CreateDirectory(Path.GetDirectoryName(lugar)!);
        File.Copy(arquivo, lugar, true);
        var outro = lugar == Novo ? Antigo : Novo;
        if (File.Exists(outro)) File.Delete(outro);
    }

    public void Remover()
    {
        if (Directory.Exists(Pasta)) Directory.Delete(Pasta, true);
    }

    private string Lugar(Version obs) => obs.Major >= 33 ? Novo : Antigo;
}
