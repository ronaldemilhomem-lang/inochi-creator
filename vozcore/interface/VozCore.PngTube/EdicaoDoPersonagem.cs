namespace VozCore.PngTube;

/// <summary>
/// Criar ou mudar um personagem em uma cópia, com desenho à parte. O que está em uso, no
/// disco e no OBS, só muda em <see cref="Salvar"/>; fechar sem salvar desfaz as importações.
/// </summary>
public sealed class EdicaoDoPersonagem : IDisposable
{
    private readonly Oficina _emUso;
    private readonly HashSet<string> _arquivosDeAntes;
    private readonly Personagem _comeco;

    /// <param name="personagem">Nulo começa um novo.</param>
    public EdicaoDoPersonagem(Oficina emUso, Personagem? personagem)
    {
        _emUso = emUso;
        Novo = personagem is null;
        _comeco = personagem ?? Personagem.Novo("Meu personagem");
        _arquivosDeAntes = emUso.Estante.ArquivosDe(_comeco.Id);
        Boca = new MontagemDaBoca(emUso.Estante, _comeco);
        Oficina = emUso.Rascunho(_comeco);
    }

    public bool Novo { get; }
    public bool Salvo { get; private set; }
    public Oficina Oficina { get; }
    public MontagemDaBoca Boca { get; private set; }
    public Personagem Atual => Oficina.Atual!;
    public bool Mudou => Boca.Mudou || !ReferenceEquals(Atual, _comeco);

    /// <summary>Em um personagem de partes, outra camada passa a ser a da boca.</summary>
    public void TrocarCamada(string id) => Boca = new MontagemDaBoca(Oficina.Estante, Atual, id);

    /// <summary>Leva para a prévia as posições que já servem.</summary>
    public void AplicarBoca() => Oficina.Mudar(Boca.Aplicar);

    public void Salvar(string nome)
    {
        AplicarBoca();
        Oficina.Mudar(p => (p with { Nome = nome.Trim() is { Length: > 0 } n ? n : p.Nome }).Corrigido());
        _emUso.Confirmar(Atual);
        Salvo = true;
    }

    public void Dispose()
    {
        Oficina.Dispose();
        if (!Salvo) _emUso.Estante.Descartar(_comeco.Id, _arquivosDeAntes);
    }
}
