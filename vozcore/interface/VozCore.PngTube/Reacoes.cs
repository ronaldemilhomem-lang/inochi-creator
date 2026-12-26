using System.Collections.Immutable;

namespace VozCore.PngTube;

/// <summary>
/// Junta o que forma uma reação por voz: a expressão, o comando que a chama, o que a encerra,
/// a animação e a camada só dela. Tudo continua aparecendo no editor completo.
/// </summary>
public sealed record ReacaoRapida : IComId
{
    /// <summary>O mesmo da expressão.</summary>
    public string Id { get; init; } = Personagem.NovoId();
    public string Nome { get; init; } = "";
    public string GatilhoId { get; init; } = Personagem.NovoId();
    public string CancelarId { get; init; } = Personagem.NovoId();
    public string AnimacaoId { get; init; } = Personagem.NovoId();
    /// <summary>Usada quando a reação aparece por cima do personagem.</summary>
    public string CamadaExtraId { get; init; } = Personagem.NovoId();
}

public enum LugarDaReacao { PorCima, Camada, Inteiro }

/// <param name="Imagem">O Id da que já está no personagem; nulo em um arquivo que ainda vai entrar.</param>
public sealed record QuadroDaReacao(string Arquivo, string? Imagem = null);

/// <summary>O que a pessoa escolhe em uma reação.</summary>
public sealed record OpcoesDaReacao
{
    public string Nome { get; init; } = "";
    /// <summary>Pode ficar vazia se houver <see cref="Tecla"/>.</summary>
    public string Palavra { get; init; } = "";
    /// <summary>A de <see cref="Expressao.Tecla"/>.</summary>
    public int Tecla { get; init; }
    /// <summary>Opcional: precisa ser dita depois da primeira.</summary>
    public string Segunda { get; init; } = "";
    /// <summary>Opcional: termina a reação antes da hora.</summary>
    public string Encerrar { get; init; } = "";
    /// <summary>Zero fica até ser cancelada.</summary>
    public float Segundos { get; init; } = 3;
    public float Intervalo { get; init; } = 3;
    public float Confianca { get; init; } = Comando.ConfiancaFacil;
    public bool Sozinha { get; init; } = true;
    public bool Ligada { get; init; } = true;
    public int Prioridade { get; init; }
    public LugarDaReacao Lugar { get; init; }
    /// <summary>Só em <see cref="LugarDaReacao.Camada"/>.</summary>
    public string? Camada { get; init; }
    public ImmutableArray<QuadroDaReacao> Quadros { get; init; } = [];
    public float PorSegundo { get; init; } = 8;
    public Repeticao Repeticao { get; init; }
    // Só por cima do personagem: a posição, em pontos da tela dele, e o tamanho.
    public float X { get; init; }
    public float Y { get; init; }
    public float Escala { get; init; } = 1;
}

public static class Reacoes
{
    public static string Limpa(string? palavra) => string.Join(' ', (palavra ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));

    private static bool Iguais(string a, string b) => string.Equals(Limpa(a), Limpa(b), StringComparison.CurrentCultureIgnoreCase);

    /// <summary>As reações, e também os comandos de voz prontos ou feitos no editor que mostram uma expressão só.</summary>
    public static ImmutableArray<ReacaoRapida> Todas(Personagem p)
    {
        var minhas = p.ReacoesRapidas.Select(r => r.GatilhoId).ToHashSet();
        return [.. p.ReacoesRapidas, .. p.Comandos.Where(c => !minhas.Contains(c.Id)).Select(c => Adotar(p, c)).OfType<ReacaoRapida>()];
    }

    /// <summary>Um comando que já existia visto como reação, sem mudar nada; nulo se ele faz mais do que isso.</summary>
    public static ReacaoRapida? Adotar(Personagem p, Comando c)
    {
        if (c.Gatilho != Gatilho.Palavra || c.Acao != AcaoDoComando.Ativar || c.Palavras.IsEmpty || c.Palavras.Length > 2 || c.Expressoes.Length != 1) return null;
        if (p.Expressoes.Achar(c.Expressoes[0]) is not { Parte: null } e || p.ReacoesRapidas.Any(r => r.Id == e.Id)) return null;
        return new ReacaoRapida { Id = e.Id, Nome = e.Nome, GatilhoId = c.Id, AnimacaoId = e.Trocas.Select(t => t.Silencio).FirstOrDefault(a => a is not null) ?? Personagem.NovoId() };
    }

    public static OpcoesDaReacao Ler(Estante estante, Personagem p, ReacaoRapida r)
    {
        var e = p.Expressoes.Achar(r.Id);
        if (e is null) return new();
        var c = p.Comandos.Achar(r.GatilhoId);
        var a = p.Animacoes.Achar(r.AnimacaoId);
        var extra = p.Camadas.Achar(r.CamadaExtraId);
        var troca = e.Trocas.FirstOrDefault(t => t.Silencio is not null && t.Silencio == r.AnimacaoId);
        var lugar = troca is null || troca.Camada == r.CamadaExtraId ? LugarDaReacao.PorCima : e.Trocas.Length > 1 || !p.EmCamadas ? LugarDaReacao.Inteiro : LugarDaReacao.Camada;
        return new()
        {
            Nome = e.Nome, Tecla = e.Tecla, Palavra = c?.Palavras.ElementAtOrDefault(0) ?? "", Segunda = c?.Palavras.ElementAtOrDefault(1) ?? "",
            Encerrar = c is null ? p.Comandos.Achar(r.CancelarId)?.Palavras.FirstOrDefault() ?? "" : Comandos.Encerra(p, c), Segundos = e.DuracaoMs / 1000, Prioridade = e.Prioridade,
            Intervalo = (c?.IntervaloMs ?? 3000) / 1000, Confianca = c?.Confianca ?? Comando.ConfiancaFacil, Sozinha = c?.SoSozinha ?? true, Ligada = c?.Ligado ?? true,
            Lugar = lugar, Camada = lugar == LugarDaReacao.Camada ? troca!.Camada : null, PorSegundo = a?.PorSegundo ?? 8, Repeticao = a?.Repeticao ?? default,
            Quadros = a is null ? [] : [.. a.Imagens.Select(i => p.Imagens.Achar(i)).OfType<ImagemPng>().Select(i => new QuadroDaReacao(estante.CaminhoDe(p.Id, i), i.Id))],
            X = extra?.X ?? 0, Y = extra?.Y ?? 0, Escala = extra?.Escala ?? 1,
        };
    }

    /// <summary>
    /// Os comandos ligados que já usam estas palavras. Duas reações podem ter a mesma palavra
    /// de encerrar; fora isso, uma palavra faz uma coisa só.
    /// </summary>
    public static ImmutableArray<Comando> Conflitos(Personagem p, ReacaoRapida r, OpcoesDaReacao o)
    {
        string[] chamar = [.. new[] { o.Palavra, o.Segunda }.Where(x => Limpa(x).Length > 0)];
        bool Bate(Comando c) => (c.Palavras.Length == chamar.Length && c.Palavras.Zip(chamar).All(x => Iguais(x.First, x.Second)))
            || (Limpa(o.Encerrar).Length > 0 && c.Acao != AcaoDoComando.Cancelar && c.Palavras.Length == 1 && Iguais(c.Palavras[0], o.Encerrar));
        return [.. p.Comandos.Where(c => c.Id != r.GatilhoId && c.Id != r.CancelarId && c.Ligado && c.Gatilho == Gatilho.Palavra && !c.Palavras.IsEmpty && Bate(c))];
    }

    /// <summary>Uma palavra deste personagem que soa perto de uma destas; nula se nenhuma.</summary>
    public static (string Minha, string Outra)? Parecida(Personagem p, ReacaoRapida r, OpcoesDaReacao o)
    {
        var minhas = new[] { o.Palavra, o.Segunda, o.Encerrar }.Select(Limpa).Where(x => x.Length > 0).ToList();
        var outras = p.Comandos.Where(c => c.Id != r.GatilhoId && c.Id != r.CancelarId && c.Gatilho == Gatilho.Palavra).SelectMany(c => c.Palavras).ToList();
        foreach (var m in minhas) if (Nucleo.Parecidas.Achar(m, outras.Concat(minhas)) is { } outra) return (m, outra);
        return null;
    }

    /// <summary>
    /// Cria ou muda a reação. Não troca nada das outras, a não ser desligar os comandos que
    /// usam a mesma palavra, e só quando a pessoa aceitou em <paramref name="desligarOutros"/>.
    /// </summary>
    public static Personagem Aplicar(Estante estante, Personagem p, ref ReacaoRapida r, OpcoesDaReacao o, bool desligarOutros = false)
    {
        var (palavra, segunda, encerrar) = (Limpa(o.Palavra), Limpa(o.Segunda), Limpa(o.Encerrar));
        var nome = o.Nome.Trim() is { Length: > 0 } n ? n : palavra;
        if (palavra.Length == 0)
        {
            if (o.Tecla == 0) throw new ErroDoPngTubeException("Escreva a palavra que chama a reação, ou escolha uma tecla.");
            if (segunda.Length > 0) throw new ErroDoPngTubeException("Escreva também a primeira palavra.");
            if (nome.Length == 0) throw new ErroDoPngTubeException("Dê um nome à reação.");
        }
        if (encerrar.Length > 0 && (Iguais(encerrar, palavra) || Iguais(encerrar, segunda))) throw new ErroDoPngTubeException("Use outra palavra para encerrar: esta já chama a reação.");
        var conflitos = Conflitos(p, r, o);
        if (!conflitos.IsEmpty && !desligarOutros) throw new ErroDoPngTubeException($"A palavra já é usada em: {string.Join(", ", conflitos.Select(c => c.Nome))}.");
        var id = r.Id;
        var expressao = p.Expressoes.Achar(id);
        var antes = Ler(estante, p, r);
        if (o.Quadros.IsEmpty && (expressao is null || !antes.Quadros.IsEmpty || (expressao.Movimentos.IsEmpty && expressao.Cor.Length == 0))) throw new ErroDoPngTubeException("Escolha uma imagem PNG para a reação.");

        // As imagens novas.
        var ids = ImmutableArray.CreateBuilder<string>();
        var tela = (Math.Max(1, p.Largura), Math.Max(1, p.Altura));
        var primeira = o.Quadros.IsEmpty ? default : o.Quadros[0].Imagem is { } i0 && p.Imagens.Achar(i0) is { } ja ? (ja.Largura, ja.Altura) : Tamanho(o.Quadros[0].Arquivo);
        foreach (var q in o.Quadros)
        {
            if (q.Imagem is { } pronta && p.Imagens.Achar(pronta) is not null)
            {
                ids.Add(pronta);
                continue;
            }
            var arquivo = Path.GetFileName(q.Arquivo);
            if (Tamanho(q.Arquivo) is var t && t != primeira) throw new ErroDoPngTubeException($"{arquivo} tem {t.Item1} × {t.Item2} pontos, e a primeira tem {primeira.Item1} × {primeira.Item2}. Use quadros do mesmo tamanho.");
            var (novas, recusadas) = estante.Importar(p.Id, [q.Arquivo]);
            if (novas.IsEmpty) throw new ErroDoPngTubeException($"{arquivo}: {recusadas[0].Motivo}");
            p = p with { Imagens = p.Imagens.Add(Posicionar(p, novas[0], tela)) };
            ids.Add(novas[0].Id);
        }

        // Quem não mexeu nas imagens nem no lugar continua com o que a expressão já fazia.
        var trocas = expressao?.Trocas ?? [];
        if (!o.Quadros.IsEmpty)
        {
            var minha = r.AnimacaoId;
            var animacao = p.Animacoes.Achar(minha);
            var mudou = animacao is null || !animacao.Imagens.SequenceEqual(ids) || animacao.PorSegundo != o.PorSegundo || animacao.Repeticao != o.Repeticao;
            // Uma animação que outra parte do personagem usa não pode mudar junto.
            if (mudou && UsadaFora(p, id, minha)) r = r with { AnimacaoId = minha = Personagem.NovoId() };
            if (mudou)
            {
                var nova = (p.Animacoes.Achar(minha) ?? new Animacao { Id = minha }) with { Nome = nome, Imagens = ids.ToImmutable(), PorSegundo = o.PorSegundo, Repeticao = o.Repeticao };
                p = p with { Animacoes = p.Animacoes.Achar(minha) is null ? p.Animacoes.Add(nova) : p.Animacoes.Trocar(minha, _ => nova) };
            }
            if (expressao is null || antes.Quadros.IsEmpty || mudou || (o.Lugar, o.Camada) != (antes.Lugar, antes.Camada))
            {
                var principal = (p.Camadas.FirstOrDefault(c => !p.EDeReacao(c.Id)) ?? p.Camadas[0]).Id;
                var alvo = o.Lugar switch
                {
                    LugarDaReacao.PorCima => r.CamadaExtraId,
                    LugarDaReacao.Camada => p.Camadas.Achar(o.Camada)?.Id ?? throw new ErroDoPngTubeException("Escolha a camada em que a reação aparece."),
                    _ => principal,
                };
                if (o.Lugar == LugarDaReacao.PorCima && p.Camadas.Achar(alvo) is null)
                    p = p with { Camadas = p.Camadas.Add(new Camada { Id = alvo, Nome = nome, Tipo = TipoDeCamada.Efeitos, Vinculo = (p.Camadas.FirstOrDefault(c => c.Pai is null && !p.EDeReacao(c.Id)) ?? p.Camadas[0]).Id }) };
                trocas = [new Troca(alvo, minha, minha), .. o.Lugar == LugarDaReacao.Inteiro ? p.Camadas.Where(c => c.Id != alvo).Select(c => new Troca(c.Id, null)) : []];
            }
        }
        var extra = r.CamadaExtraId;
        if (o.Lugar == LugarDaReacao.PorCima) p = p with { Camadas = p.Camadas.Trocar(extra, c => c with { Nome = nome, X = o.X, Y = o.Y, Escala = o.Escala }) };

        expressao = (expressao ?? new Expressao { Id = id, Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver }) with { Nome = nome, DuracaoMs = o.Segundos * 1000, Prioridade = o.Prioridade, Trocas = trocas };
        var antiga = p.Comandos.Achar(r.GatilhoId);
        var chamada = (antiga ?? new Comando { Id = r.GatilhoId, Expressoes = [id] }) with
        {
            Palavras = segunda.Length > 0 ? [palavra, segunda] : [palavra], SoSozinha = o.Sozinha, Ligado = o.Ligada, IntervaloMs = o.Intervalo * 1000, Confianca = o.Confianca, Encerrar = "",
        };
        if (chamada.Nome.Length == 0 || chamada.Nome == antes.Nome) chamada = chamada with { Nome = nome };
        var fim = p.Comandos.Achar(r.CancelarId) ?? new Comando { Id = r.CancelarId, Acao = AcaoDoComando.Cancelar, Expressoes = [id], IntervaloMs = 500 };
        fim = fim with { Nome = $"Encerrar {nome}", Palavras = encerrar.Length > 0 ? [encerrar] : [], SoSozinha = o.Sozinha, Confianca = o.Confianca, Ligado = true, Expressoes = chamada.Expressoes };
        var comandos = Guardar(p.Comandos.Select(c => conflitos.Any(x => x.Id == c.Id) ? c with { Ligado = false } : c).ToImmutableArray(), chamada);
        // Só com a tecla não há o que ouvir. O comando fica se também mostra outra expressão.
        if (palavra.Length == 0) comandos = chamada.Expressoes.Any(e => e != id) ? comandos.Trocar(chamada.Id, _ => antiga! with { Expressoes = antiga.Expressoes.Remove(id) }) : comandos.Sem(chamada.Id);
        var entrada = r = r with { Nome = nome };
        return (Oficina.ComTecla(p with { Expressoes = Guardar(p.Expressoes, expressao) }, id, o.Tecla) with
        {
            Comandos = encerrar.Length > 0 ? Guardar(comandos, fim) : comandos.Sem(fim.Id),
            ReacoesRapidas = Guardar(p.ReacoesRapidas, entrada),
        }).Corrigido();
    }

    /// <summary>Tira a reação. Ficam as imagens, as palavras do perfil e o que outros comandos também usam.</summary>
    public static Personagem Remover(Personagem p, ReacaoRapida r)
    {
        var comandos = p.Comandos.Select(c => c.Id == r.GatilhoId || c.Id == r.CancelarId ? c with { Expressoes = c.Expressoes.Remove(r.Id) } : c)
            .Where(c => (c.Id != r.GatilhoId && c.Id != r.CancelarId) || !c.Expressoes.IsEmpty).ToImmutableArray();
        // Um comando pronto só perde a palavra; a expressão dele a pessoa pode usar em outro lugar.
        var minha = p.ReacoesRapidas.Any(x => x.Id == r.Id) && !comandos.Any(c => c.Expressoes.Contains(r.Id));
        return (p with
        {
            Comandos = comandos, ReacoesRapidas = p.ReacoesRapidas.Sem(r.Id),
            Expressoes = minha ? p.Expressoes.Sem(r.Id) : p.Expressoes,
            Camadas = minha && p.Camadas.Length > 1 && !p.Expressoes.Any(e => e.Id != r.Id && e.Trocas.Any(t => t.Camada == r.CamadaExtraId && t.Silencio is not null)) ? p.Camadas.Sem(r.CamadaExtraId) : p.Camadas,
        }).Corrigido();
    }

    public static Personagem Ligar(Personagem p, ReacaoRapida r, bool ligar) => p with { Comandos = p.Comandos.Trocar(r.GatilhoId, c => c with { Ligado = ligar }) };

    private static ImmutableArray<T> Guardar<T>(ImmutableArray<T> lista, T item) where T : class, IComId
    {
        if (lista.Achar(item.Id) is not null) return lista.Trocar(item.Id, _ => item);
        if (lista.Length >= Personagem.MaximoDeItens) throw new ErroDoPngTubeException($"Um personagem tem no máximo {Personagem.MaximoDeItens} reações, comandos ou imagens.");
        return lista.Add(item);
    }

    private static (int, int) Tamanho(string arquivo)
    {
        try
        {
            var i = ModuloVisual.Examinar(arquivo);
            return (i.Largura, i.Altura);
        }
        catch (ErroDoPngTubeException erro)
        {
            throw new ErroDoPngTubeException($"{Path.GetFileName(arquivo)}: {(File.Exists(arquivo) ? erro.Message : "o arquivo não está mais no lugar.")}", erro);
        }
    }

    private static bool UsadaFora(Personagem p, string expressao, string animacao) =>
        p.Expressoes.Any(e => e.Id != expressao && e.Trocas.Any(t => t.Silencio == animacao || t.Fala == animacao))
        || p.Camadas.Any(c => c.Silencio == animacao || c.Fala == animacao || c.Piscada == animacao || c.PiscadaFalando == animacao || c.Boca.ContainsValue(animacao));

    /// <summary>
    /// Do tamanho do desenho inteiro, cai no mesmo lugar dele. Uma figura menor, como um
    /// coração, fica no meio, na mesma proporção do personagem.
    /// </summary>
    internal static ImagemPng Posicionar(Personagem p, ImagemPng nova, (int L, int A) tela)
    {
        var principal = p.Imagens.Achar(p.Animacoes.Achar(MontagemDaBoca.CamadaDaBoca(p).Silencio)?.Imagens.FirstOrDefault()) ?? p.Imagens.FirstOrDefault();
        if (principal is null || (principal.Largura, principal.Altura) == (nova.Largura, nova.Altura) || Math.Abs((float)nova.Largura / nova.Altura - (float)tela.L / tela.A) < 0.01f && nova.Largura >= tela.L)
            return MontagemDaBoca.Encaixar(p, nova, principal is null ? [] : [principal]);
        return nova with { AlinharY = 0.5f, Escala = Math.Min(principal.Escala, Math.Min((float)tela.L / nova.Largura, (float)tela.A / nova.Altura)) };
    }
}
