using System.Collections.Concurrent;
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

public readonly record struct ImagemExaminada(int Largura, int Altura, bool Transparente, bool Vazia);

/// <summary>Como foi trocar o personagem.</summary>
/// <param name="Usadas">Imagens que o personagem mostra em algum momento.</param>
/// <param name="Lidas">As que precisaram ser lidas do disco.</param>
/// <param name="Falhas">As que não abriram; o resto do personagem funciona.</param>
/// <param name="Problema">O que houve com a primeira delas; vazio se tudo abriu.</param>
/// <param name="Bytes">Memória das imagens.</param>
/// <param name="Adiadas">As que passam do limite de memória e só são lidas pouco antes de aparecer.</param>
public sealed record Carga(int Usadas, int Lidas, int Falhas, string Problema, long Bytes, int Adiadas = 0);

public enum ModoDeDesenho { Automatico, Processador, PlacaImitada }

/// <param name="Largura">Zero usa o tamanho do personagem.</param>
/// <param name="MemoriaMb">Imagens guardadas além das que estão em uso.</param>
/// <param name="TelaLargura">A tela que o OBS vê, nas medidas do personagem, que cabe nela inteiro e no chão. Zero usa a dele.</param>
public sealed record OpcoesDeDesenho(int Largura = 0, int Altura = 0, int PorSegundo = 30, ModoDeDesenho Modo = ModoDeDesenho.Automatico, int MemoriaMb = 128, int TelaLargura = 0, int TelaAltura = 0);

/// <summary>O andamento do desenho.</summary>
/// <param name="Repetidos">Vezes em que nada mudou e não foi preciso desenhar.</param>
/// <param name="Atrasados">Instantes pulados por falta de tempo.</param>
/// <param name="Recuperacoes">Vezes em que a placa de vídeo falhou e o desenho recomeçou.</param>
/// <param name="Expressao">O Id da que manda agora; nulo se nenhuma.</param>
/// <param name="UltimoComando">O Id do último comando executado; nulo se nenhum.</param>
/// <param name="SemConfianca">Palavras de comandos ouvidas com pouca confiança.</param>
/// <param name="CedoDemais">Comandos repetidos antes do intervalo mínimo.</param>
/// <param name="SemCondicao">Palavras certas, em uma hora em que a condição do comando não valia.</param>
/// <param name="NoMeio">Palavras ouvidas no meio da fala, para comandos que só valem com ela sozinha.</param>
public sealed record EstadoDoDesenho(
    long Desenhados, long Repetidos, long Atrasados, long Bytes, float PorSegundo, float DesenhoMs, float MaiorDesenhoMs, bool UsaPlaca, string Placa,
    int Recuperacoes, Visema Boca, long TrocasDaBoca, string? Expressao, string? UltimoComando, long Comandos, long SemConfianca, long CedoDemais, long NoMeio, long SemCondicao = 0);

/// <summary>O andamento de uma expressão.</summary>
/// <param name="Comeca">A condição de começar está valendo.</param>
/// <param name="Termina">A condição de terminar está valendo.</param>
/// <param name="NaFila">Quantas vezes ainda vai tocar depois desta.</param>
/// <param name="DoBotao">Ficou por <see cref="ModuloVisual.Trocar"/>, até o botão ser apertado de novo.</param>
public readonly record struct AndamentoDaExpressao(bool Valendo, bool Comeca, bool Termina, int NaFila, bool DoBotao = false);

public enum MeioDaSaida { Nenhum, Memoria, Placa }

/// <summary>O caminho até o OBS.</summary>
/// <param name="OutroVozCore">Outro VozCore já está enviando, então este espera.</param>
/// <param name="Recebendo">Alguma fonte do OBS está mostrando o personagem.</param>
public sealed record EstadoDaSaida(bool Ligada, bool OutroVozCore, bool Recebendo, MeioDaSaida Meio, int Largura, int Altura, long Enviados);

/// <summary>
/// Liga o motor vocal ao módulo visual em C++. Recebe as mesmas leituras que vão para o
/// OBS: não abre o microfone e não reconhece nada. Cada leitura vira uma cópia para uma
/// fila, então o desenho nunca atrasa a análise.
/// </summary>
public sealed class ModuloVisual : IDestino, IDisposable
{
    private readonly IdentificadorDoModulo _modulo;
    private readonly Lock _publicando = new();
    private readonly Lock _travaDasPalavras = new();
    private readonly Dictionary<string, uint> _numeros = [];
    private readonly List<string> _palavras = [];
    private readonly Dictionary<string, byte[]> _sons = [];
    private EventoNativo[] _eventos = new EventoNativo[64];
    private Personagem? _personagem;
    private IReadOnlyList<string> _comandos = [];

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
        var chave = Reacoes.Limpa(texto).Normalize().ToLowerInvariant();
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
        var total = leitura.Quadros.Count + leitura.Fonemas.Count + leitura.Palavras.Count + leitura.Quase.Count;
        if (total == 0) return;
        // A fila aceita um de cada vez: o motor ou a fala simulada do editor.
        lock (_publicando) Publicar(leitura, total);
    }

    private void Publicar(Leitura leitura, int total)
    {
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
            e.Confianca = q.ConfiancaDoPalpite;
            if (q.Palpite is { } f) Escrever(ref e, f.Simbolo);
        }
        foreach (var f in leitura.Fonemas)
        {
            ref var e = ref Novo(n++, TipoDeEvento.Fonema);
            e.Confianca = f.Confianca;
            e.Rejeitado = f.Rejeitado ? 1u : 0u;
            e.DuracaoMs = (uint)f.DuracaoMs;
            Escrever(ref e, f.Fonema.Simbolo);
        }
        foreach (var (p, item, fraca) in leitura.Palavras.Select(x => (x.Palavra, x.Item, false)).Concat(leitura.Quase.Select(x => (x.Palavra, x.Item, true))))
        {
            ref var e = ref Novo(n++, TipoDeEvento.Palavra);
            e.Palavra = Numero(item.Texto);
            e.Silencio = p.Isolada ? 1u : 0u;
            e.Confianca = p.Confianca;
            e.Rejeitado = fraca && !p.Isolada ? 1u : 0u;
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

    // --- Personagem. Estes métodos são para uma thread só, a da janela. ---

    /// <summary>Confere um PNG por inteiro. Lança <see cref="ErroDoPngTubeException"/> com o motivo se ele não serve.</summary>
    public static ImagemExaminada Examinar(string caminho)
    {
        ConferirAbi();
        Conferir(Nativo.vp_examinar_imagem(caminho, out var i));
        return new((int)i.Largura, (int)i.Altura, i.Transparente != 0, i.Vazia != 0);
    }

    // O nome de cada arquivo vem do conteúdo dele: o que se mediu uma vez não muda.
    private static readonly ConcurrentDictionary<string, (float X, float Y, float W, float H)?> Medidas = new();

    /// <summary>Largura e altura do que não é transparente em um PNG; nulo se ele não abre.</summary>
    public static (float W, float H)? ParteQueAparece(string caminho) => Desenhado(caminho) is var (_, _, w, h) ? (w, h) : null;

    /// <summary>Onde está, dentro de um PNG, o que não é transparente; nulo se ele não abre.</summary>
    public static (float X, float Y, float W, float H)? Desenhado(string caminho) => Medidas.TryGetValue(caminho, out var m) ? m
        : Nativo.vp_examinar_imagem(caminho, out var i) == 0 ? Medidas[caminho] = (i.X, i.Y, i.W, i.H) : null;

    /// <summary>O nome do perfil de voz em uso, para os comandos que só valem com um deles. Vale a partir da próxima carga.</summary>
    public string? Perfil { get; set; }

    /// <summary>Troca o personagem; nulo tira. As imagens são lidas antes de a função voltar, e o desenho não para enquanto isso.</summary>
    /// <param name="desenho">Muda junto: até o novo estar pronto, o anterior continua do tamanho dele.</param>
    public Carga Carregar(Personagem? personagem, string pastaDasImagens = "", OpcoesDeDesenho? desenho = null)
    {
        List<string> comandos = [];
        var json = personagem is null ? null : Cena.Montar(personagem, pastaDasImagens, Numero, out comandos, Perfil, i => ParteQueAparece(Path.Combine(pastaDasImagens, i.Arquivo)));
        CargaNativa c;
        if (desenho is null) Conferir(Nativo.vp_carregar(_modulo, json, (uint)(json?.Length ?? 0), out c));
        else Conferir(Nativo.vp_carregar_com_desenho(_modulo, json, (uint)(json?.Length ?? 0), Do(desenho), out c));
        _personagem = personagem;
        _comandos = comandos;
        var problema = c.Falhas == 0 ? "" : $"“{personagem!.Imagens[(int)c.PrimeiraFalha].Nome}”: {Textos.De((Status)c.Motivo)}";
        return new Carga((int)c.Usadas, (int)c.Lidas, (int)c.Falhas, problema, (long)c.Bytes, (int)c.Adiadas);
    }

    public void DefinirDesenho(OpcoesDeDesenho o) => Conferir(Nativo.vp_definir_desenho(_modulo, Do(o)));

    private static DesenhoNativo Do(OpcoesDeDesenho o) => new()
    {
        Largura = (uint)o.Largura, Altura = (uint)o.Altura, PorSegundo = (uint)o.PorSegundo, Modo = (uint)o.Modo, MemoriaMb = (uint)o.MemoriaMb,
        TelaLargura = (uint)o.TelaLargura, TelaAltura = (uint)o.TelaAltura,
    };

    /// <summary>Congela as animações. A voz continua sendo ouvida.</summary>
    public void Pausar(bool pausar) => Conferir(Nativo.vp_pausar(_modulo, pausar ? 1u : 0u));

    /// <summary>Executa um comando à mão, sem conferir a confiança nem o intervalo.</summary>
    public void Executar(string idDoComando)
    {
        if (_comandos.ToList().IndexOf(idDoComando) is >= 0 and var i) Conferir(Nativo.vp_executar_comando(_modulo, (uint)i));
    }

    public void Ativar(string idDaExpressao)
    {
        if (Posicao(idDaExpressao) is >= 0 and var i) Conferir(Nativo.vp_ativar_expressao(_modulo, (uint)i));
    }

    /// <summary>Mostra a expressão sem contar a duração, na frente das outras; nulo solta.</summary>
    public void Segurar(string? idDaExpressao) => Conferir(Nativo.vp_segurar_expressao(_modulo, idDaExpressao is null ? -1 : Posicao(idDaExpressao)));

    /// <summary>
    /// O botão de uma expressão: ela toma o lugar da do outro botão e fica até ser apertada de
    /// novo. O que a voz chama ainda aparece, e no fim esta volta. Nulo só solta.
    /// </summary>
    public void Trocar(string? idDaExpressao) => Conferir(Nativo.vp_trocar_expressao(_modulo, idDaExpressao is null ? -1 : Posicao(idDaExpressao)));

    /// <summary>Nulo cancela todas.</summary>
    public void Cancelar(string? idDaExpressao = null)
    {
        var i = idDaExpressao is null ? -1 : Posicao(idDaExpressao);
        if (idDaExpressao is null || i >= 0) Conferir(Nativo.vp_cancelar_expressao(_modulo, i));
    }

    /// <summary>Avisa que uma tecla de <see cref="Condicao.Tecla"/> foi apertada.</summary>
    public void Apertar(int tecla) => Conferir(Nativo.vp_apertar_tecla(_modulo, (uint)tecla));

    /// <summary>Pisca uma vez, mesmo onde a piscada automática está desligada.</summary>
    public void Piscar() => Conferir(Nativo.vp_piscar(_modulo));

    /// <summary>Entrega uma palavra como se o motor a tivesse ouvido, para testar os comandos sem o microfone.</summary>
    public void Dizer(string palavra, bool sozinha = true, float confianca = 1)
    {
        lock (_publicando)
        {
            ref var e = ref Novo(0, TipoDeEvento.Palavra);
            e.Palavra = Numero(palavra);
            e.Silencio = sozinha ? 1u : 0u;
            e.Confianca = confianca;
            Conferir(Nativo.vp_publicar(_modulo, _eventos, 1));
        }
    }

    /// <summary>O andamento de cada expressão, pelo Id.</summary>
    public IReadOnlyDictionary<string, AndamentoDaExpressao> Andamentos()
    {
        if (_personagem is not { } p) return new Dictionary<string, AndamentoDaExpressao>();
        var marcas = new uint[p.Expressoes.Length];
        var n = (uint)marcas.Length;
        Conferir(Nativo.vp_ler_expressoes(_modulo, marcas, ref n));
        // O módulo ainda pode estar com o personagem de antes.
        return p.Expressoes.Zip(marcas.Take((int)n)).ToDictionary(x => x.First.Id, x => new AndamentoDaExpressao((x.Second & 1) != 0, (x.Second & 2) != 0, (x.Second & 4) != 0, (int)(x.Second >> 8 & 255), (x.Second & 8) != 0));
    }

    private int Posicao(string id) => _personagem?.Expressoes.ToList().FindIndex(e => e.Id == id) ?? -1;

    /// <summary>Pede cópias do desenho neste tamanho. Com zero, nada é copiado nem desenhado para a janela.</summary>
    public void PedirPrevia(int largura, int altura) => Conferir(Nativo.vp_pedir_previa(_modulo, (uint)largura, (uint)altura));

    /// <summary>Copia a prévia mais nova, em BGRA com a cor já multiplicada pelo alfa. Falso se não há outra desde <paramref name="numero"/>.</summary>
    public bool LerPrevia(nint pontos, int bytes, out int largura, out int altura, ref ulong numero)
    {
        var status = Nativo.vp_ler_previa(_modulo, pontos, (uint)bytes, out var l, out var a, ref numero);
        (largura, altura) = ((int)l, (int)a);
        // O tamanho acabou de mudar e o espaço ainda é o de antes: a próxima serve.
        if (status is Status.SemDados or Status.ArgumentoInvalido) return false;
        Conferir(status);
        return true;
    }

    /// <summary>O nome que o plugin do OBS procura.</summary>
    public const string NomeDaSaida = "VozCorePersonagem";

    /// <summary>Entrega o personagem ao plugin do OBS. Enquanto nenhuma cena o mostra, nada é desenhado para ele.</summary>
    /// <param name="nome">Nulo desliga.</param>
    public void DefinirSaida(string? nome = NomeDaSaida) => Conferir(Nativo.vp_definir_saida(_modulo, nome));

    public EstadoDaSaida Saida()
    {
        Conferir(Nativo.vp_ler_saida(_modulo, out var s));
        return new(s.Ligada != 0, s.Ocupada != 0, s.Recebendo != 0, (MeioDaSaida)s.Meio, (int)s.Largura, (int)s.Altura, (long)s.Enviados);
    }

    public unsafe EstadoDoDesenho Desenho()
    {
        Conferir(Nativo.vp_ler_estado(_modulo, out var e));
        return new((long)e.Desenhados, (long)e.Repetidos, (long)e.Atrasados, (long)e.Bytes, e.PorSegundo, e.DesenhoMs, e.MaiorDesenhoMs, e.UsaGpu != 0,
            Marshal.PtrToStringUTF8((nint)e.Placa)!, (int)e.Recuperacoes, (Visema)e.Visema, (long)e.TrocasDaBoca,
            _personagem is { } p && e.Expressao >= 0 && e.Expressao < p.Expressoes.Length ? p.Expressoes[e.Expressao].Id : null,
            e.UltimoComando >= 0 && e.UltimoComando < _comandos.Count ? _comandos[e.UltimoComando] : null, (long)e.Comandos, (long)e.SemConfianca, (long)e.CedoDemais, (long)e.NoMeio, (long)e.SemCondicao);
    }

    private static void ConferirAbi()
    {
        var encontrada = Nativo.vp_versao_abi();
        if (encontrada != Nativo.VersaoAbi)
            throw new ErroDoPngTubeException($"O módulo PNGTube usa a ABI {encontrada}, mas este programa precisa da {Nativo.VersaoAbi}.");
    }

    private static void Conferir(Status status)
    {
        if (status != Status.Ok) throw new ErroDoPngTubeException(Textos.De(status));
    }
}

internal static class Textos
{
    public const string Grande = "Passa do limite de 8192 pontos por lado, 40 milhões de pontos ou 64 MB.";

    public static string De(Status status) => status switch
    {
        Status.ArgumentoInvalido => "O módulo PNGTube recusou um valor inválido.",
        Status.SemMemoria => "Faltou memória para o módulo PNGTube.",
        Status.CenaInvalida => "O módulo PNGTube não entendeu este personagem.",
        Status.NaoAbre => "O arquivo sumiu ou não pode ser lido.",
        Status.NaoEPng => "Não é uma imagem PNG, apesar do nome.",
        Status.GrandeDemais => Grande,
        Status.Danificada => "O PNG está cortado ou danificado.",
        _ => "O módulo PNGTube encontrou um erro do sistema.",
    };
}
