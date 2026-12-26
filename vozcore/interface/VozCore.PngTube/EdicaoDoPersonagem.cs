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
    /// <param name="novo">Ainda não está no disco, mesmo que já tenha nome.</param>
    /// <param name="recuperado">Continua uma edição que não chegou a ser salva.</param>
    public EdicaoDoPersonagem(Oficina emUso, Personagem? personagem, Rascunho? recuperado = null, bool novo = false)
    {
        _emUso = emUso;
        Novo = recuperado?.Novo ?? (novo || personagem is null);
        Recuperado = recuperado is not null;
        _comeco = recuperado?.Personagem ?? personagem ?? Personagem.Novo("Meu personagem");
        _arquivosDeAntes = emUso.Estante.ArquivosDe(_comeco.Id);
        Boca = new MontagemDaBoca(emUso.Estante, _comeco);
        Oficina = emUso.Rascunho(_comeco, true);
    }

    public bool Novo { get; }
    public bool Recuperado { get; }
    public bool Salvo { get; private set; }
    public Oficina Oficina { get; }
    public MontagemDaBoca Boca { get; private set; }
    public Personagem Atual => Oficina.Atual!;
    public bool Mudou => Recuperado || Boca.Mudou || !ReferenceEquals(Atual, _comeco);

    /// <summary>Em um personagem de partes, outra camada passa a ser a da boca.</summary>
    public void TrocarCamada(string id) => Boca = new MontagemDaBoca(Oficina.Estante, Atual, id);

    /// <summary>Desfazer e refazer mudam as imagens por baixo da montagem: ela recomeça do que há agora.</summary>
    public void RefazerBoca()
    {
        var vogais = Boca.EmVogais;
        Boca = new MontagemDaBoca(Oficina.Estante, Atual, Atual.Camadas.Achar(Boca.Camada)?.Id);
        // Em um personagem novo, só com a boca fechada, ainda não dá para saber o modo pelas imagens.
        if (Novo && vogais) Boca.EmVogais = true;
    }

    /// <summary>Leva para a prévia as posições que já servem.</summary>
    public void AplicarBoca() => Oficina.Mudar(Boca.Aplicar);

    public void Salvar(string nome)
    {
        AplicarBoca();
        Oficina.Mudar(p => (p with { Nome = nome.Trim() is { Length: > 0 } n ? n : p.Nome }).Corrigido());
        _emUso.Confirmar(Atual);
        Salvo = true;
    }

    /// <summary>Grava e continua editando.</summary>
    public void Guardar(string nome)
    {
        Salvar(nome);
        Oficina.EsquecerRascunho();
        _guardado = Atual;
        RefazerBoca();
    }

    private Personagem? _guardado;
    /// <summary>Há mudanças depois da última vez em que foi salvo.</summary>
    public bool PorSalvar => _guardado is { } g ? Boca.Mudou || !ReferenceEquals(Atual, g) : Mudou;

    public void Dispose()
    {
        Oficina.Dispose();
        // As imagens de uma edição recuperada que o personagem salvo não usa saem quando ele for aberto.
        if (!Salvo && !Recuperado) _emUso.Estante.Descartar(_comeco.Id, _arquivosDeAntes);
        else _emUso.Estante.EsquecerRascunho(_comeco.Id);
    }
}
