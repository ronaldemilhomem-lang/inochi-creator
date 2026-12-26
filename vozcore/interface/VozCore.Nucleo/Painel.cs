namespace VozCore.Nucleo;

public sealed record PalavraNoHistorico(DateTime Hora, string Texto, TipoDeItem Tipo, float Confianca, int DuracaoMs, string? Parecida);

/// <summary>
/// Os últimos segundos da voz, em anéis de tamanho fixo. A sessão escreve em um e a
/// interface recebe uma cópia, então desenhar nunca atrasa a leitura do motor.
/// </summary>
public sealed class Painel
{
    /// <summary>Dez segundos, em quadros de 10 ms.</summary>
    public const int Quadros = 1000;
    public const int Faixas = 128;
    private const int MaximoDeFonemas = 64, MaximoDePalavras = 500;

    public float[] OndaMin { get; } = new float[Quadros];
    public float[] OndaMax { get; } = new float[Quadros];
    public float[] RmsDbfs { get; } = new float[Quadros];
    public float[] F0Hz { get; } = new float[Quadros];
    public bool[] Voz { get; } = new bool[Quadros];
    /// <summary>Em dB; <see cref="Faixas"/> valores por quadro, do grave ao agudo.</summary>
    public float[] Espectro { get; } = new float[Quadros * Faixas];

    /// <summary>Quantos quadros já passaram. O mais novo está em <c>(Total - 1) % Quadros</c>.</summary>
    public long Total { get; private set; }
    public Quadro Ultimo { get; private set; }
    /// <summary>Do mais antigo ao mais novo; não inclui os rejeitados.</summary>
    public List<FonemaOuvido> Fonemas { get; } = [];
    public List<PalavraNoHistorico> Palavras { get; } = [];
    public long TotalDePalavras { get; private set; }
    private const float MinimaParaMostrar = 0.3f;
    /// <summary>A última palavra parecida com alguma do perfil, mesmo sem certeza bastante para valer.</summary>
    public (PalavraNoHistorico Palavra, bool Aceita, bool Sozinha)? UltimaOuvida { get; private set; }
    /// <summary>As que foram para <see cref="Leitura.Quase"/>.</summary>
    public long TotalDeQuase { get; private set; }
    /// <summary>Da chegada do som ao fim da análise, média do último segundo; nulo sem microfone.</summary>
    public float? LatenciaMs { get; private set; }
    /// <summary>Centro do espectro nos últimos segundos de voz vibrada; zero se ainda não houve.</summary>
    public float CentroideDaVoz { get; private set; }
    private int _quadrosDeVoz;
    private int _versao; // muda a cada Limpar
    public int Descontinuidades { get; private set; }
    public Captura Captura { get; internal set; }

    /// <summary>Quantos quadros há para mostrar.</summary>
    public int Preenchidos => (int)Math.Min(Total, Quadros);

    /// <summary>Posição no anel do quadro que passou há <paramref name="idade"/> quadros; 0 é o mais novo.</summary>
    public int Posicao(int idade) => (int)((Total - 1 - idade) % Quadros);

    internal void Acrescentar(Quadro q)
    {
        var i = (int)(Total++ % Quadros);
        OndaMin[i] = q.Analise.OndaMin;
        OndaMax[i] = q.Analise.OndaMax;
        RmsDbfs[i] = q.RmsDbfs;
        F0Hz[i] = q.Analise.F0Hz;
        Voz[i] = q.Voz;
        for (var f = 0; f < Faixas; f++) Espectro[i * Faixas + f] = q.Analise.Espectro[f];
        if (q.Voz && q.Analise.Som == Som.Vozeado)
        {
            // Média simples no começo; depois de 5 s de voz, os mais antigos perdem peso.
            _quadrosDeVoz = Math.Min(_quadrosDeVoz + 1, 500);
            CentroideDaVoz += (q.Analise.CentroideHz - CentroideDaVoz) / _quadrosDeVoz;
        }
        if (q.LatenciaMs is { } l) LatenciaMs = LatenciaMs is { } m ? m + (l - m) / 100 : l;
        else LatenciaMs = null;
        if (q.Descontinuidade) Descontinuidades++;
        Ultimo = q;
    }

    internal void Acrescentar(FonemaOuvido f)
    {
        if (f.Rejeitado) return;
        if (Fonemas.Count == MaximoDeFonemas) Fonemas.RemoveAt(0);
        Fonemas.Add(f);
    }

    internal void Acrescentar(PalavraNoHistorico p, bool aceita, bool sozinha)
    {
        // No meio da fala, palpites muito fracos aparecem o tempo todo e esconderiam o que importa.
        if (aceita || sozinha || p.Confianca >= MinimaParaMostrar) UltimaOuvida = (p, aceita, sozinha);
        if (!aceita)
        {
            if (p.Confianca >= SessaoDeVoz.MinimaPossivel) TotalDeQuase++;
            return;
        }
        if (Palavras.Count == MaximoDePalavras) Palavras.RemoveAt(0);
        Palavras.Add(p);
        TotalDePalavras++;
    }

    internal void Limpar()
    {
        _versao++;
        Total = 0;
        (CentroideDaVoz, _quadrosDeVoz) = (0, 0);
        Ultimo = default;
        LatenciaMs = null;
        Descontinuidades = 0;
        UltimaOuvida = null;
        Fonemas.Clear();
        Palavras.Clear();
    }

    internal void CopiarPara(Painel destino)
    {
        // Só os quadros novos: a tela chama isto dezenas de vezes por segundo.
        var novos = _versao != destino._versao ? Preenchidos : (int)Math.Min(Total - destino.Total, Preenchidos);
        for (var idade = novos - 1; idade >= 0; idade--)
        {
            var i = Posicao(idade);
            destino.OndaMin[i] = OndaMin[i];
            destino.OndaMax[i] = OndaMax[i];
            destino.RmsDbfs[i] = RmsDbfs[i];
            destino.F0Hz[i] = F0Hz[i];
            destino.Voz[i] = Voz[i];
            Array.Copy(Espectro, i * Faixas, destino.Espectro, i * Faixas, Faixas);
        }
        (destino.Total, destino.Ultimo, destino.LatenciaMs) = (Total, Ultimo, LatenciaMs);
        (destino.Descontinuidades, destino.Captura) = (Descontinuidades, Captura);
        destino._versao = _versao;
        (destino.UltimaOuvida, destino.TotalDeQuase) = (UltimaOuvida, TotalDeQuase);
        destino.CentroideDaVoz = CentroideDaVoz;
        destino.Fonemas.Clear();
        destino.Fonemas.AddRange(Fonemas);
        if (destino.TotalDePalavras != TotalDePalavras || destino.Palavras.Count != Palavras.Count)
        {
            destino.Palavras.Clear();
            destino.Palavras.AddRange(Palavras);
            destino.TotalDePalavras = TotalDePalavras;
        }
    }
}
