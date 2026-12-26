using System.Text.RegularExpressions;
using Xunit;

namespace VozCore.Testes;

/// <summary>Cores, ícones e estilos são procurados pelo nome só na hora do uso: um nome errado compila.</summary>
public partial class TestesDosRecursos
{
    [Fact]
    public void TodoRecursoPedidoPelasTelasExiste()
    {
        var pasta = new DirectoryInfo(AppContext.BaseDirectory);
        while (!File.Exists(Path.Combine(pasta.FullName, "VozCore.slnx"))) pasta = pasta.Parent ?? throw new InvalidOperationException("Não achei o código das telas.");
        string[] Ler(string tipo) => [.. Directory.GetFiles(Path.Combine(pasta.FullName, "VozCore.App"), tipo, SearchOption.AllDirectories)
            .Where(a => !a.Contains($"{Path.DirectorySeparatorChar}obj{Path.DirectorySeparatorChar}") && !a.Contains($"{Path.DirectorySeparatorChar}bin{Path.DirectorySeparatorChar}")).Select(File.ReadAllText)];
        var (telas, codigo) = (Ler("*.xaml"), Ler("*.cs"));
        var existem = telas.SelectMany(t => Chave().Matches(t)).Select(m => m.Groups[1].Value).ToHashSet();
        var pedidos = telas.SelectMany(t => NaTela().Matches(t)).Select(m => m.Groups[1].Value)
            .Concat(codigo.SelectMany(t => NoCodigo().Matches(t)).SelectMany(m => Texto().Matches(m.Value)).Select(m => m.Groups[1].Value)).ToHashSet();
        Assert.Contains("Destaque", pedidos);
        Assert.Contains("IconePausar", pedidos);
        Assert.Empty(pedidos.Except(existem));
    }

    [GeneratedRegex("x:Key=\"(\\w+)\"")]
    private static partial Regex Chave();

    [GeneratedRegex(@"\{(?:Static|Dynamic)Resource (\w+)\}")]
    private static partial Regex NaTela();

    [GeneratedRegex(@"\b(?:FindResource|Recurso|Estilo)\([^;\n]*?\)")]
    private static partial Regex NoCodigo();

    [GeneratedRegex("\"(\\w+)\"")]
    private static partial Regex Texto();
}
