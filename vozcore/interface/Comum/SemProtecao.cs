using VozCore.Nucleo;

/// <summary>Só para as provas, que usam um banco vazio e o apagam no fim.</summary>
internal sealed class SemProtecao : IProtecaoDaChave
{
    public byte[] Fechar(byte[] chave) => chave;
    public byte[] Abrir(byte[] fechada) => fechada;
}
