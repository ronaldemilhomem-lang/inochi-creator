using System.Diagnostics;
using System.IO;
using Microsoft.Win32;

namespace VozCore.App;

/// <summary>O OBS Studio instalado neste Windows.</summary>
public sealed record ObsInstalado(string Programa, Version Versao)
{
    private static ObsInstalado? _achado;
    private static DateTime _quando;

    /// <returns>Nulo se não está instalado. O resultado vale por 5 s, porque as telas perguntam sempre.</returns>
    public static ObsInstalado? Achar()
    {
        if (DateTime.Now - _quando < TimeSpan.FromSeconds(5)) return _achado;
        _quando = DateTime.Now;
        using var raiz = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry32);
        using var chave = raiz.OpenSubKey(@"SOFTWARE\OBS Studio");
        var pasta = chave?.GetValue(null) as string ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "obs-studio");
        var programa = Path.Combine(pasta, "bin", "64bit", "obs64.exe");
        if (!File.Exists(programa)) return _achado = null;
        var v = FileVersionInfo.GetVersionInfo(programa);
        return _achado = new(programa, new(v.FileMajorPart, v.FileMinorPart, v.FileBuildPart));
    }

    // O OBS só acha os próprios arquivos se começar na pasta dele.
    public void Abrir() => Process.Start(new ProcessStartInfo(Programa) { WorkingDirectory = Path.GetDirectoryName(Programa)!, UseShellExecute = true })?.Dispose();
}
