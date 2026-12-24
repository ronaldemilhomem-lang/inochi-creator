using System.Runtime.InteropServices;
using System.Text;
using VozCore.Nucleo;

namespace VozCore.PngTube;

public sealed class ErroDoPngTubeException(string mensagem, Exception? causa = null) : Exception(mensagem, causa);

/// <summary>O que o módulo visual entendeu da voz.</summary>
/// <param name="Ativa">Falso quando o microfone parou de mandar som.</param>
/// <param name="Silencio">A pausa depois da fala, segundo o motor.</param>
/// <param name="Som">O som de agora; vazio quando não há.</param>
/// <param name="SomConfirmado">O último som que o motor aceitou.</param>
/// <param name="Palavra">A última palavra ou frase cadastrada; nula se não houve.</param>
/// <param name="EsperaMs">Da entrega do evento até o uso.</param>
public sealed record EstadoDaVoz(
    long Quadros, long Fonemas, long Palavras, long Descartados, bool Ativa, bool Falando, bool Silencio, int FalaMs, int CaladoMs,
    float VolumeDbfs, float FrequenciaHz, float InclinacaoStS, Entonacao Entonacao, string Som, string SomConfirmado,
    float ConfiancaDoSom, string? Palavra, float ConfiancaDaPalavra, float EsperaMs, float MaiorEsperaMs);

/// <summary>
/// Liga o motor vocal ao módulo visual em C++. Recebe as mesmas leituras que vão para o
/// OBS: não abre o microfone e não reconhece nada. Cada leitura vira uma cópia para uma
/// fila, então o desenho nunca atrasa a análise.
/// </summary>
public sealed class ModuloVisual : IDestino, IDisposable
{
    private readonly IdentificadorDoModulo _modulo;
    private readonly Lock _travaDasPalavras = new();
    private readonly Dictionary<string, uint> _numeros = [];
    private readonly List<string> _palavras = [];
    private readonly Dictionary<string, byte[]> _sons = [];
    private EventoNativo[] _eventos = new EventoNativo[64];

    /// <param name="porSegundo">Zero só anda com <see cref="Avancar"/>, para testes repetíveis.</param>
    public ModuloVisual(int porSegundo = 30)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(porSegundo);
        ConferirAbi();
        Conferir(Nativo.vp_criar((uint)porSegundo, out _modulo));
    }

    public static string Versao
    {
        get
        {
            ConferirAbi();
            return Marshal.PtrToStringUTF8(Nativo.vp_versao()) ?? "";
        }
    }

    public string Nome => "PNGTube";

    public void Dispose() => _modulo.Dispose();

    /// <summary>
    /// Um número fixo para cada texto, enquanto o módulo existir. Vale o texto e não o número
    /// do banco, que muda de um perfil de voz para outro.
    /// </summary>
    internal uint Numero(string texto)
    {
        var chave = texto.Trim().Normalize().ToLowerInvariant();
        lock (_travaDasPalavras)
        {
            if (_numeros.TryGetValue(chave, out var n)) return n;
            _palavras.Add(texto.Trim());
            return _numeros[chave] = (uint)_palavras.Count;
        }
    }

    /// <summary>Chamado na thread de leitura do motor.</summary>
    public void Publicar(Leitura leitura)
    {
        var total = leitura.Quadros.Count + leitura.Fonemas.Count + leitura.Palavras.Count;
        if (total == 0) return;
        if (_eventos.Length < total) _eventos = new EventoNativo[total];
        var n = 0;
        foreach (var q in leitura.Quadros)
        {
            ref var e = ref Novo(n++, TipoDeEvento.Quadro);
            e.VolumeDbfs = q.RmsDbfs;
            e.FrequenciaHz = q.Analise.F0Hz;
            e.InclinacaoStS = q.Analise.InclinacaoStS;
            e.Entonacao = (uint)q.Analise.Entonacao;
            e.Voz = q.Voz ? 1u : 0u;
            e.Silencio = q.Analise.EmPausa ? 1u : 0u;
            if (q.FonemaAtual is { } f) Escrever(ref e, f.Simbolo);
        }
        foreach (var f in leitura.Fonemas)
        {
            ref var e = ref Novo(n++, TipoDeEvento.Fonema);
            e.Confianca = f.Confianca;
            e.Rejeitado = f.Rejeitado ? 1u : 0u;
            e.DuracaoMs = (uint)f.DuracaoMs;
            Escrever(ref e, f.Fonema.Simbolo);
        }
        foreach (var (p, item) in leitura.Palavras)
        {
            ref var e = ref Novo(n++, TipoDeEvento.Palavra);
            e.Palavra = Numero(item.Texto);
            e.Confianca = p.Confianca;
            e.DuracaoMs = (uint)p.DuracaoMs;
        }
        try
        {
            // Fila cheia não é erro: a perda é contada e a voz seguinte corrige o desenho.
            var status = Nativo.vp_publicar(_modulo, _eventos, (uint)n);
            if (status != Status.FilaCheia) Conferir(status);
        }
        catch (ObjectDisposedException)
        {
            // A expansão foi desligada no meio de uma leitura.
        }
    }

    private ref EventoNativo Novo(int i, TipoDeEvento tipo)
    {
        _eventos[i] = new EventoNativo { Tipo = tipo };
        return ref _eventos[i];
    }

    private unsafe void Escrever(ref EventoNativo e, string simbolo)
    {
        // São 36 sons: cada um é convertido uma vez só.
        if (!_sons.TryGetValue(simbolo, out var bytes)) _sons[simbolo] = bytes = Encoding.UTF8.GetBytes(simbolo);
        fixed (byte* som = e.Som) bytes.AsSpan(0, Math.Min(bytes.Length, EventoNativo.TamanhoDoSom - 1)).CopyTo(new Span<byte>(som, EventoNativo.TamanhoDoSom));
    }

    /// <summary>Só para um módulo criado com zero atualizações por segundo.</summary>
    public void Avancar(int ms) => Conferir(Nativo.vp_avancar(_modulo, (uint)ms));

    public unsafe EstadoDaVoz Voz()
    {
        Conferir(Nativo.vp_ler_voz(_modulo, out var v));
        string? palavra = null;
        lock (_travaDasPalavras) if (v.Palavra > 0 && v.Palavra <= _palavras.Count) palavra = _palavras[(int)v.Palavra - 1];
        return new EstadoDaVoz((long)v.Quadros, (long)v.Fonemas, (long)v.Palavras, (long)v.Descartados, v.Ativa != 0, v.Falando != 0,
            v.Silencio != 0, (int)v.FalaMs, (int)v.CaladoMs, v.VolumeDbfs, v.FrequenciaHz, v.InclinacaoStS, (Entonacao)v.Entonacao,
            Marshal.PtrToStringUTF8((nint)v.Som)!, Marshal.PtrToStringUTF8((nint)v.SomConfirmado)!, v.ConfiancaDoSom, palavra,
            v.ConfiancaDaPalavra, v.EsperaMs, v.MaiorEsperaMs);
    }

    private static void ConferirAbi()
    {
        var encontrada = Nativo.vp_versao_abi();
        if (encontrada != Nativo.VersaoAbi)
            throw new ErroDoPngTubeException($"O módulo PNGTube usa a ABI {encontrada}, mas este programa precisa da {Nativo.VersaoAbi}.");
    }

    private static void Conferir(Status status)
    {
        if (status == Status.Ok) return;
        throw new ErroDoPngTubeException(status switch
        {
            Status.ArgumentoInvalido => "O módulo PNGTube recusou um valor inválido.",
            Status.SemMemoria => "Faltou memória para o módulo PNGTube.",
            _ => "O módulo PNGTube encontrou um erro do sistema.",
        });
    }
}
