namespace VozCore.Nucleo;

/// <summary>
/// Escolhe quanto desenhar conforme a folga do computador. Só mexe no desenho: a análise
/// da voz e o OBS nunca são reduzidos.
/// </summary>
public sealed class RitmoAutomatico
{
    private static readonly (int Desenhos, bool Leve)[] Niveis = [(10, true), (15, false), (30, false)];
    private const int SegundosParaBaixar = 4, SegundosParaSubir = 30, MaiorEspera = 600;

    private int _nivel, _apertado, _folgado;
    private int _espera = SegundosParaSubir;
    private bool _subiu;

    /// <param name="nucleos">Núcleos lógicos. Com dois ou menos, começa leve.</param>
    public RitmoAutomatico(int nucleos) => _nivel = nucleos <= 2 ? 0 : Niveis.Length - 1;

    public int Desenhos => Niveis[_nivel].Desenhos;
    public bool Leve => Niveis[_nivel].Leve;

    /// <summary>Chame uma vez por segundo.</summary>
    /// <param name="computador">Uso do computador inteiro, de 0 a 100, com todos os programas.</param>
    /// <param name="programa">Uso deste programa, em porcentagem de um núcleo.</param>
    /// <param name="desenhados">Quantos desenhos a janela conseguiu fazer neste segundo.</param>
    /// <returns>Verdadeiro se o ritmo mudou.</returns>
    public bool Medir(double computador, double programa, int desenhados)
    {
        var apertado = computador > 85 || programa > 60 || desenhados < 0.6 * Desenhos;
        // Entre um limite e outro nada muda, para a tela não ficar indo e voltando.
        var folgado = computador < 60 && programa < 30 && desenhados > 0.8 * Desenhos;
        _apertado = apertado ? _apertado + 1 : 0;
        _folgado = folgado ? _folgado + 1 : 0;
        if (_apertado >= SegundosParaBaixar && _nivel > 0)
        {
            // Subiu e não aguentou: espera cada vez mais antes de tentar de novo.
            _espera = _subiu ? Math.Min(2 * _espera, MaiorEspera) : _espera;
            (_nivel, _apertado, _folgado, _subiu) = (_nivel - 1, 0, 0, false);
            return true;
        }
        if (_folgado >= _espera && _nivel < Niveis.Length - 1)
        {
            (_nivel, _folgado, _subiu) = (_nivel + 1, 0, true);
            return true;
        }
        return false;
    }
}
