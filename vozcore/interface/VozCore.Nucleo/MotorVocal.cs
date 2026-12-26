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

/// <summary>Uma palavra ou sílaba cadastrada que foi ouvida.</summary>
/// <param name="Id">O número dado no cadastro.</param>
/// <param name="Segunda">Outra palavra parecida que disputou o mesmo trecho.</param>
/// <param name="Isolada">Dita sozinha, entre dois silêncios.</param>
public readonly record struct PalavraOuvida(
    uint Id, ulong QuadroInicial, int DuracaoMs, float Confianca, uint? Segunda, bool Isolada = false);

[Flags]
public enum ProblemaDaGravacao { Nenhum = 0, SemVoz = 1, Curta = 2, Longa = 4, ComRuido = 8, Saturada = 16, Cortada = 32 }

/// <param name="Amostra">Características acústicas, sem o áudio; nulo se a gravação foi recusada.</param>
public sealed record Avaliacao(
    ProblemaDaGravacao Problemas, int InicioMs, int DuracaoMs, float VozDbfs, float AcimaDoRuidoDb, float[]? Amostra)
{
    /// <summary>Por que a amostra foi guardada sem entrar no modelo; vazio se entrou.</summary>
    public string Separada { get; init; } = "";
}

/// <summary>Medidas de 10 ms de áudio. Níveis em dBFS.</summary>
/// <param name="LatenciaMs">Da chegada do som ao fim da análise; nulo sem relógio do microfone.</param>
public readonly record struct Quadro(
    ulong Numero, float RmsDbfs, float PicoDbfs, Saturacao Saturacao, uint AmostrasInvalidas,
    bool Voz, bool Descontinuidade, float? LatenciaMs, Analise Analise, Fonema? FonemaAtual)
{
    /// <summary>
    /// O som provável de 70 ms atrás. Chega 100 ms antes de <see cref="FonemaAtual"/> e erra
    /// um pouco mais: é para a boca de um personagem, não para mostrar ou guardar.
    /// </summary>
    public Fonema? Palpite { get; init; }
    public float ConfiancaDoPalpite { get; init; }
}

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
        Fonema.PorCodigo(q->Fonema)) { Palpite = Fonema.PorCodigo(q->Palpite), ConfiancaDoPalpite = q->ConfiancaDoPalpite };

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

    /// <summary>Passa a procurar uma palavra, ou troca a que tinha o mesmo número.</summary>
    /// <param name="id">Diferente de zero.</param>
    /// <param name="pronuncia">Português comum, com variações separadas por vírgula; "/ʃ/" é um fonema direto.</param>
    /// <param name="amostras">Vindas de <see cref="Avaliar"/>; pode ser vazia.</param>
    public void CadastrarPalavra(uint id, string pronuncia, params IReadOnlyCollection<float[]> amostras)
    {
        var (dados, tamanhos) = Juntar(amostras);
        Conferir(Nativo.vz_cadastrar_palavra(_motor, id, pronuncia, dados, tamanhos, (uint)tamanhos.Length));
    }

    public void RemoverPalavra(uint id) => Conferir(Nativo.vz_remover_palavra(_motor, id));

    public void DefinirConfiancaDasPalavras(float minima) =>
        Conferir(Nativo.vz_definir_confianca_das_palavras(_motor, minima));

    public IReadOnlyList<PalavraOuvida> LerPalavras()
    {
        var saida = new List<PalavraOuvida>();
        Span<PalavraNativa> lote = stackalloc PalavraNativa[32];
        while (Nativo.vz_ler_palavras(_motor, lote, (uint)lote.Length, out var lidos) == Status.Ok)
        {
            foreach (var p in lote[..(int)lidos])
                saida.Add(new PalavraOuvida(p.Id, p.Inicio, (int)p.DuracaoMs, p.Confianca, p.Segunda == 0 ? null : p.Segunda, p.Isolada != 0));
        }
        return saida;
    }

    /// <summary>Copia o áudio de 16 kHz para a memória, até ser lido. Nada vai para o disco.</summary>
    public void Gravar(bool ligar) => Conferir(Nativo.vz_gravar(_motor, ligar ? 1u : 0u));

    /// <summary>Retira o que foi gravado. Chame ao menos uma vez por segundo durante a gravação.</summary>
    public float[] LerGravacao()
    {
        var saida = new List<float>();
        var lote = new float[4096];
        while (Nativo.vz_ler_gravacao(_motor, lote, (uint)lote.Length, out var lidos) == Status.Ok)
            saida.AddRange(lote.AsSpan(0, (int)lidos));
        return [.. saida];
    }

    /// <summary>Confere uma gravação de até 30 s e extrai a amostra.</summary>
    /// <param name="curta">Para um som ou uma sílaba, que duram menos que uma palavra.</param>
    public Avaliacao Avaliar(ReadOnlySpan<float> audio, bool curta)
    {
        var amostra = new float[(audio.Length / 160 + 16) * 13];
        Conferir(Nativo.vz_avaliar_gravacao(_motor, audio, (uint)audio.Length, curta ? 1u : 0u, out var q, amostra,
            (uint)amostra.Length, out var total));
        return new Avaliacao((ProblemaDaGravacao)q.Problemas, (int)q.InicioMs, (int)q.DuracaoMs, q.VozDbfs,
            q.AcimaDoRuidoDb, total == 0 ? null : amostra[..(int)total]);
    }

    /// <summary>
    /// Ajusta o modelo à voz dos exemplos, em uma fração de segundo. Parte sempre do modelo
    /// original; sem exemplos, volta a ele.
    /// </summary>
    public void Adaptar(IReadOnlyCollection<(string Pronuncia, float[] Amostra)> exemplos)
    {
        var (dados, tamanhos) = Juntar([.. exemplos.Select(e => e.Amostra)]);
        Conferir(Nativo.vz_adaptar(_motor, [.. exemplos.Select(e => e.Pronuncia)], dados, tamanhos, (uint)tamanhos.Length));
    }

    /// <summary>O modelo como está agora, para guardar e devolver com <see cref="UsarAdaptacao"/>.</summary>
    public float[] LerAdaptacao()
    {
        Conferir(Nativo.vz_ler_adaptacao(_motor, [], 0, out var total));
        var saida = new float[total];
        Conferir(Nativo.vz_ler_adaptacao(_motor, saida, total, out _));
        return saida;
    }

    /// <summary>Só vale para o mesmo arquivo de modelo.</summary>
    public void UsarAdaptacao(ReadOnlySpan<float> dados) =>
        Conferir(Nativo.vz_usar_adaptacao(_motor, dados, (uint)dados.Length));

    /// <summary>O quanto uma amostra soa como a pronúncia, de -8 a 0; nulo se ela não cabe na palavra.</summary>
    /// <param name="adaptacao">Vinda de <see cref="LerAdaptacao"/>; nula usa o modelo original.</param>
    public float? Conferir(string pronuncia, float[] amostra, float[]? adaptacao = null)
    {
        var status = Nativo.vz_conferir_amostra(_motor, adaptacao, (uint)(adaptacao?.Length ?? 0), pronuncia, amostra,
            (uint)amostra.Length, out var c);
        if (status == Status.SemDados) return null;
        Conferir(status);
        return c.Nota;
    }

    /// <summary>Perto de 1 para a mesma palavra dita pela mesma pessoa; infinito se as durações são muito diferentes.</summary>
    public float Comparar(float[] a, float[] b)
    {
        Conferir(Nativo.vz_comparar_amostras(_motor, a, (uint)a.Length, b, (uint)b.Length, out var distancia));
        return distancia;
    }

    private static (float[] Dados, uint[] Tamanhos) Juntar(IReadOnlyCollection<float[]> amostras) =>
        ([.. amostras.SelectMany(a => a)], [.. amostras.Select(a => (uint)a.Length)]);

    /// <summary>Como uma palavra escrita costuma soar, em alfabeto fonético; vazio se não houver letras.</summary>
    public static string Pronunciar(string palavra)
    {
        Span<byte> saida = stackalloc byte[1024];
        var status = Nativo.vz_pronunciar(palavra.Normalize(), saida, (uint)saida.Length);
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
            Status.SemDados => "Falta ligar a captura ou carregar o modelo de voz.",
            Status.Ocupado => "Encerre a captura antes de fazer isso.",
            Status.NaoDisponivel => "A captura de áudio só funciona no Windows.",
            Status.ErroDoSistema => "O Windows não liberou o serviço de áudio.",
            Status.ArquivoInvalido => "O arquivo do modelo de voz não existe ou está danificado.",
            _ => $"O motor devolveu o erro {(int)status}.",
        });
    }
}
