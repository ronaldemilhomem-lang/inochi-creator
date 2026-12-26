using System.IO;
using System.Runtime.CompilerServices;
using VozCore.Nucleo;
using VozCore.PngTube;

namespace VozCore.App;

/// <summary>
/// Liga e desliga o PNGTube. Só ao ligar as bibliotecas dele são carregadas; se faltarem ou
/// falharem, o VozCore continua igual.
/// </summary>
public sealed class ExpansaoPngTube(string pasta) : IDestino, IDisposable
{
    private volatile IDestino? _modulo;

    public string Nome => "PNGTube";
    public bool Ligada => _modulo is not null;
    /// <summary>Por que não está ligada, apesar de a pessoa ter pedido; nulo se está tudo bem.</summary>
    public string? Falha { get; private set; }

    /// <summary>O personagem em uso. Só chame com a expansão ligada.</summary>
    internal Oficina? Oficina
    {
        [MethodImpl(MethodImplOptions.NoInlining)]
        get => (Oficina?)_modulo;
    }

    public void Aplicar(bool ligar, OpcoesDoPersonagem opcoes)
    {
        if (ligar && Ligada) Mudar(opcoes);
        if (ligar == Ligada) return;
        Falha = null;
        if (!ligar)
        {
            Dispose();
            return;
        }
        try
        {
            _modulo = Criar(pasta, opcoes);
        }
        catch (Exception erro) when (erro is DllNotFoundException or BadImageFormatException or EntryPointNotFoundException or FileNotFoundException)
        {
            Falha = "Os arquivos do PNGTube estão faltando ou são de outra versão. Instale o VozCore de novo.";
        }
        catch (Exception erro)
        {
            Falha = erro.Message;
        }
    }

    // Separado para que a biblioteca só seja procurada quando este método roda.
    [MethodImpl(MethodImplOptions.NoInlining)]
    private static IDestino Criar(string pasta, OpcoesDoPersonagem opcoes) => new Oficina(pasta, opcoes);

    [MethodImpl(MethodImplOptions.NoInlining)]
    private void Mudar(OpcoesDoPersonagem opcoes) => Oficina!.Aplicar(opcoes);

    public void Publicar(Leitura leitura)
    {
        try
        {
            _modulo?.Publicar(leitura);
        }
        catch (Exception erro)
        {
            // Um erro aqui desliga só o personagem, nunca a análise ou o OBS.
            Dispose();
            Falha = erro.Message;
        }
    }

    public void Dispose()
    {
        var modulo = _modulo;
        _modulo = null;
        (modulo as IDisposable)?.Dispose();
    }
}
