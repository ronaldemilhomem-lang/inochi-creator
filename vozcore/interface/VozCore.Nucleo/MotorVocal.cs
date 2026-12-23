using System.Runtime.InteropServices;

namespace VozCore.Nucleo;

[Flags]
public enum Saturacao { Nenhuma = 0, NaEntrada = 1, NaSensibilidade = 2 }

public enum Filtro { Desligado = 0, Graves = 1, Ruido = 2 }

public enum EstadoDaCaptura { Parada = 0, Abrindo = 1, Ativa = 2, Pausada = 3, Reconectando = 4 }

public enum Som { Silencio = 0, Vozeado = 1, NaoVozeado = 2 }

public enum Entonacao { Indefinida = 0, Descendo = 1, Estavel = 2, Subindo = 3 }

/// <summary>Análise acústica de um quadro. Frequências em hertz; zero quando não se aplica.</summary>
/// <param name="Harmonicos">Nível dos oito primeiros harmônicos, em dB.</param>
/// <param name="Espectro">128 faixas de 62,5 Hz, em dB.</param>
/// <param name="InclinacaoStS">Variação do tom nos últimos 300 ms, em semitons por segundo.</param>
public sealed record Analise(
    float OndaMin, float OndaMax, float F0Hz, float Periodicidade, float HnrDb, IReadOnlyList<float> Formantes,
    IReadOnlyList<float> Harmonicos, float CentroideHz, float Corte85Hz, float Planura, float InclinacaoStS,
    Entonacao Entonacao, Som Som, int DuracaoMs, bool EmPausa, int UltimaPausaMs, IReadOnlyList<float> Espectro);

/// <summary>Um som da fala, não uma letra. O símbolo segue o alfabeto fonético internacional.</summary>
public sealed record Fonema(int Codigo, string Simbolo, string Classe)
{
    /// <summary>Todos os sons, na posição do seu código. O código 0 é silêncio.</summary>
    public static IReadOnlyList<Fonema> Todos { get; } = [.. Enumerable
        .Range(0, (int)Nativo.vz_total_de_fonemas())
        .Select(i => new Fonema(i, Marshal.PtrToStringUTF8(Nativo.vz_simbolo_do_fonema((uint)i))!,
            Marshal.PtrToStringUTF8(Nativo.vz_classe_do_fonema((uint)i))!))];

    internal static Fonema? PorCodigo(uint codigo) => codigo == 0 ? null : Todos[(int)codigo];
}

/// <summary>Um fonema que terminou.</summary>
/// <param name="Anterior">De qual som veio a transição; nulo se veio do silêncio.</param>
/// <param name="Confianca">Chance estimada de estar certo, de 0 a 1.</param>
/// <param name="Rejeitado">A confiança ficou abaixo do mínimo: trate como som desconhecido.</param>
public sealed record FonemaOuvido(
    Fonema Fonema, ulong QuadroInicial, int DuracaoMs, Fonema? Anterior, Fonema? Alternativa, float Confianca,
    bool Rejeitado);

/// <summary>Medidas de 10 ms de áudio. Níveis em dBFS.</summary>
/// <param name="LatenciaMs">Da chegada do som ao fim da análise; nulo sem relógio do microfone.</param>
public readonly record struct Quadro(
    ulong Numero, float RmsDbfs, float PicoDbfs, Saturacao Saturacao, uint AmostrasInvalidas,
    bool Voz, bool Descontinuidade, float? LatenciaMs, Analise Analise, Fonema? FonemaAtual);

public sealed record Microfone(string Id, string Nome, bool Padrao);

public readonly record struct Captura(
    EstadoDaCaptura Estado, int TaxaHz, int Canais, int Reconexoes, int UltimoErro, ulong Descontinuidades);

public sealed class ErroDoMotorException(string mensagem) : Exception(mensagem);

/// <summary>
/// Acesso ao motor em C++. Os quadros devem ser lidos por uma única thread; os
/// ajustes podem ser feitos de qualquer uma.
/// </summary>
public sealed class MotorVocal : IDisposable
{
    private readonly IdentificadorMotor _motor;
    private readonly QuadroNativo[] _lote = new QuadroNativo[256];

    /// <param name="taxaHz">Taxa do áudio de <see cref="Alimentar"/>. A captura usa a do microfone.</param>
    public MotorVocal(int taxaHz = 16000)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(taxaHz);
        ConferirAbi();
        Conferir(Nativo.vz_criar((uint)taxaHz, out _motor));
    }

    public static string Versao
    {
        get
        {
            ConferirAbi();
            return Marshal.PtrToStringUTF8(Nativo.vz_versao()) ?? "";
        }
    }

    public ulong AmostrasDescartadas => Nativo.vz_amostras_descartadas(_motor);
    public ulong QuadrosDescartados => Nativo.vz_quadros_descartados(_motor);

    public void DefinirSensibilidade(float ganhoDb) => Conferir(Nativo.vz_definir_sensibilidade(_motor, ganhoDb));
    public void DefinirFiltro(Filtro filtro) => Conferir(Nativo.vz_definir_filtro(_motor, (uint)filtro));

    /// <param name="rigor">De 0, que aceita mais sons, a 3, o mais rigoroso.</param>
    public void DefinirRigorDaVoz(int rigor) => Conferir(Nativo.vz_definir_rigor_da_voz(_motor, (uint)rigor));

    /// <returns>Falso se a fila encheu e parte do áudio se perdeu.</returns>
    public bool Alimentar(ReadOnlySpan<float> amostras)
    {
        var status = Nativo.vz_alimentar(_motor, amostras, (uint)amostras.Length);
        if (status == Status.FilaCheia) return false;
        Conferir(status);
        return true;
    }

    public int Processar()
    {
        Conferir(Nativo.vz_processar(_motor, out var quadros));
        return (int)quadros;
    }

    public static unsafe IReadOnlyList<Microfone> ListarMicrofones()
    {
        ConferirAbi();
        var nativos = new MicrofoneNativo[32];
        Conferir(Nativo.vz_listar_microfones(nativos, (uint)nativos.Length, out var total));
        var lista = new List<Microfone>();
        for (var i = 0; i < Math.Min(total, (uint)nativos.Length); i++)
        {
            fixed (MicrofoneNativo* m = &nativos[i])
            {
                lista.Add(new Microfone(
                    Marshal.PtrToStringUTF8((nint)m->Id)!, Marshal.PtrToStringUTF8((nint)m->Nome)!, m->Padrao != 0));
            }
        }
        return lista;
    }

    /// <param name="idDoMicrofone">Nulo segue o microfone padrão do Windows.</param>
    public void IniciarCaptura(string? idDoMicrofone = null) =>
        Conferir(Nativo.vz_iniciar_captura(_motor, idDoMicrofone));

    /// <summary>Pausar solta o microfone.</summary>
    public void PausarCaptura(bool pausar) => Conferir(Nativo.vz_pausar_captura(_motor, pausar ? 1u : 0u));

    public void PararCaptura() => Conferir(Nativo.vz_parar_captura(_motor));

    public Captura EstadoDaCaptura()
    {
        Conferir(Nativo.vz_estado_da_captura(_motor, out var c));
        return new Captura((EstadoDaCaptura)c.Estado, (int)c.TaxaHz, (int)c.Canais, (int)c.Reconexoes,
            c.UltimoErro, c.Descontinuidades);
    }

    /// <summary>Retira os quadros prontos e os acrescenta a <paramref name="destino"/>.</summary>
    public unsafe int LerQuadros(ICollection<Quadro> destino)
    {
        var total = 0;
        while (true)
        {
            var status = Nativo.vz_ler_quadros(_motor, _lote, (uint)_lote.Length, out var lidos);
            if (status == Status.SemDados) return total;
            Conferir(status);
            fixed (QuadroNativo* inicio = _lote)
            {
                for (var q = inicio; q < inicio + lidos; q++) destino.Add(Converter(q));
            }
            total += (int)lidos;
        }
    }

    private static unsafe Quadro Converter(QuadroNativo* q) => new(
        q->Numero, q->RmsDbfs, q->PicoDbfs, (Saturacao)q->Saturacao, q->Invalidas, q->Voz != 0,
        q->Descontinuidade != 0, q->LatenciaMs < 0 ? null : q->LatenciaMs,
        new Analise(
            q->OndaMin, q->OndaMax, q->F0Hz, q->Periodicidade, q->HnrDb,
            new ReadOnlySpan<float>(q->FormanteHz, 3).ToArray(),
            new ReadOnlySpan<float>(q->HarmonicoDb, 8).ToArray(),
            q->CentroideHz, q->Corte85Hz, q->Planura, q->InclinacaoStS, (Entonacao)q->Entonacao, (Som)q->Som,
            (int)q->DuracaoMs, q->EmPausa != 0, (int)q->UltimaPausaMs,
            new ReadOnlySpan<float>(q->EspectroDb, QuadroNativo.Faixas).ToArray()),
        Fonema.PorCodigo(q->Fonema));

    /// <summary>Liga o reconhecimento de fonemas. Só com a captura desligada.</summary>
    public void CarregarModelo(string caminho) => Conferir(Nativo.vz_carregar_modelo(_motor, caminho));

    public void DefinirConfiancaMinima(float minima) => Conferir(Nativo.vz_definir_confianca_minima(_motor, minima));

    public IReadOnlyList<FonemaOuvido> LerFonemas()
    {
        var saida = new List<FonemaOuvido>();
        Span<FonemaNativo> lote = stackalloc FonemaNativo[64];
        while (Nativo.vz_ler_fonemas(_motor, lote, (uint)lote.Length, out var lidos) == Status.Ok)
        {
            foreach (var f in lote[..(int)lidos])
            {
                saida.Add(new FonemaOuvido(Fonema.Todos[(int)f.Codigo], f.Inicio, (int)f.DuracaoMs,
                    Fonema.PorCodigo(f.Anterior), Fonema.PorCodigo(f.Alternativa), f.Confianca, f.Rejeitado != 0));
            }
        }
        return saida;
    }

    /// <summary>Como uma palavra escrita costuma soar, em alfabeto fonético; vazio se não houver letras.</summary>
    public static string Pronunciar(string palavra)
    {
        Span<byte> saida = stackalloc byte[1024];
        var status = Nativo.vz_pronunciar(palavra, saida, (uint)saida.Length);
        if (status == Status.SemDados) return "";
        Conferir(status);
        return System.Text.Encoding.UTF8.GetString(saida[..saida.IndexOf((byte)0)]);
    }

    public void Dispose() => _motor.Dispose();

    private static void ConferirAbi()
    {
        var encontrada = Nativo.vz_versao_abi();
        if (encontrada != Nativo.VersaoAbi)
            throw new ErroDoMotorException(
                $"O motor usa a ABI {encontrada}, mas este programa precisa da {Nativo.VersaoAbi}.");
    }

    private static void Conferir(Status status)
    {
        if (status == Status.Ok) return;
        throw new ErroDoMotorException(status switch
        {
            Status.ArgumentoInvalido => "O motor recusou um valor inválido.",
            Status.SemMemoria => "Faltou memória para iniciar o motor.",
            Status.SemDados => "A captura não está ligada.",
            Status.Ocupado => "Encerre a captura antes de fazer isso.",
            Status.NaoDisponivel => "A captura de áudio só funciona no Windows.",
            Status.ErroDoSistema => "O Windows não liberou o serviço de áudio.",
            Status.ArquivoInvalido => "O arquivo do modelo de voz não existe ou está danificado.",
            _ => $"O motor devolveu o erro {(int)status}.",
        });
    }
}
