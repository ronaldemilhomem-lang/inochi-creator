using System.Collections.Immutable;

namespace VozCore.PngTube;

/// <summary>O corpo separado da boca: uma imagem parada por baixo das partes que mudam.</summary>
public static class Corpo
{
    public static Camada? CamadaDe(Personagem p) => p.Camadas.FirstOrDefault(c => c.Tipo == TipoDeCamada.Corpo && !p.EDeReacao(c.Id));

    /// <summary>Põe a imagem do corpo. Na primeira vez, o que havia passa a ser só a boca, por cima e acompanhando o corpo.</summary>
    public static Personagem Por(Personagem p, string imagem)
    {
        var a = new Animacao { Id = Personagem.NovoId(), Nome = "Corpo", Imagens = [imagem] };
        if (CamadaDe(p) is { } c)
        {
            if (p.Animacoes.Achar(c.Silencio) is { } antes) return p with { Animacoes = p.Animacoes.Trocar(antes.Id, x => x with { Imagens = [imagem], Duracoes = [] }) };
            return p with { Animacoes = p.Animacoes.Add(a), Camadas = p.Camadas.Trocar(c.Id, x => x with { Silencio = a.Id }) };
        }
        var boca = MontagemDaBoca.CamadaDaBoca(p);
        var corpo = new Camada { Id = Personagem.NovoId(), Nome = "Corpo", Tipo = TipoDeCamada.Corpo, Silencio = a.Id, Pai = boca.Pai, Movimentos = boca.Pai is null ? boca.Movimentos : [] };
        var inteira = boca.Tipo == TipoDeCamada.Inteiro;
        var camadas = p.Camadas.Trocar(boca.Id, x => x with { Pai = corpo.Id, Movimentos = boca.Pai is null ? [] : x.Movimentos, Tipo = inteira ? TipoDeCamada.Boca : x.Tipo, Nome = inteira ? "Boca" : x.Nome });
        // O que acompanhava a boca passa a acompanhar o corpo, para continuar parado enquanto ela fala.
        camadas = [.. camadas.Select(x => x.Id == boca.Id ? x : x with { Pai = x.Pai == boca.Id ? corpo.Id : x.Pai, Vinculo = x.Vinculo == boca.Id ? corpo.Id : x.Vinculo })];
        return (p with { Animacoes = p.Animacoes.Add(a), Camadas = camadas.Insert(camadas.IndexOf(camadas.Achar(boca.Id)!), corpo) }).EsconderNasInteiras(p, corpo.Id).Corrigido();
    }
}

/// <summary>Cabelo, braços, roupas, orelhas e tudo o mais que fica por cima ou por baixo do corpo.</summary>
public static class Partes
{
    public static ImmutableArray<Camada> Todas(Personagem p)
    {
        var fora = new[] { Corpo.CamadaDe(p)?.Id, Olhos.CamadaDe(p)?.Id, MontagemDaBoca.CamadaDaBoca(p).Id };
        return [.. p.Camadas.Where(c => !fora.Contains(c.Id) && !p.EDeReacao(c.Id))];
    }

    /// <param name="imagens">Já no personagem; várias viram uma sequência.</param>
    public static Personagem Criar(Personagem p, string nome, TipoDeCamada tipo, ImmutableArray<string> imagens, out string id)
    {
        var base_ = Corpo.CamadaDe(p) ?? p.Camadas.FirstOrDefault(c => c.Pai is null && !p.EDeReacao(c.Id)) ?? p.Camadas[0];
        var a = new Animacao { Id = Personagem.NovoId(), Nome = nome, Imagens = imagens };
        var nova = new Camada { Id = id = Personagem.NovoId(), Nome = nome, Tipo = tipo, Pai = base_.Id, Silencio = imagens.IsEmpty ? null : a.Id };
        var lugar = p.Camadas.Select((c, i) => (c, i)).Where(x => !p.EDeReacao(x.c.Id)).Select(x => x.i + 1).DefaultIfEmpty(p.Camadas.Length).Max();
        return (p with { Animacoes = imagens.IsEmpty ? p.Animacoes : p.Animacoes.Add(a), Camadas = p.Camadas.Insert(lugar, nova) }).EsconderNasInteiras(p, id);
    }

    /// <summary>Uma cópia com as próprias animações: mudar os quadros dela não mexe na original.</summary>
    public static Personagem Duplicar(Personagem p, string id, string nome, out string novo)
    {
        var copia = novo = Personagem.NovoId();
        if (p.Camadas.Achar(id) is not { } c) return p;
        var pares = new[] { c.Silencio, c.Fala, c.Piscada, c.PiscadaFalando }.Concat(c.Boca.Values).OfType<string>().Distinct().Where(a => p.Animacoes.Achar(a) is not null).ToDictionary(a => a, _ => Personagem.NovoId());
        string? A(string? a) => a is null ? null : pares.GetValueOrDefault(a);
        return (p with
        {
            Animacoes = [.. p.Animacoes, .. pares.Select(x => p.Animacoes.Achar(x.Key)! with { Id = x.Value, Nome = nome })],
            Camadas = p.Camadas.Duplicar(id, x => x with
            {
                Id = copia, Nome = nome, Silencio = A(x.Silencio), Fala = A(x.Fala), Piscada = A(x.Piscada), PiscadaFalando = A(x.PiscadaFalando),
                Boca = x.Boca.Where(b => pares.ContainsKey(b.Value)).ToImmutableSortedDictionary(b => b.Key, b => pares[b.Value]),
            }),
        }).EsconderNasInteiras(p, copia);
    }
}

/// <summary>Criar e mudar de lugar o que aparece por um tempo: expressões e animações personalizadas.</summary>
public static class Aparicoes
{
    /// <summary>A camada que existe só para esta expressão; nula se ela usa as do personagem.</summary>
    public static Camada? Extra(Personagem p, Expressao e) => p.ReacoesRapidas.Achar(e.Id) is { } r ? p.Camadas.Achar(r.CamadaExtraId) : null;

    public static (LugarDaReacao Lugar, string? Camada) Onde(Personagem p, Expressao e)
    {
        if (e.Trocas.FirstOrDefault(t => (t.Silencio ?? t.Fala) is not null) is not { } t) return (LugarDaReacao.PorCima, null);
        if (p.EDeReacao(t.Camada)) return (LugarDaReacao.PorCima, t.Camada);
        // Esconder as outras é o que faz uma troca ser do personagem inteiro.
        return e.Trocas.Length > 1 && e.Trocas.Where(x => x != t).All(x => x.Silencio is null && x.Fala is null) || !p.EmCamadas ? (LugarDaReacao.Inteiro, t.Camada) : (LugarDaReacao.Camada, t.Camada);
    }

    /// <summary>Uma parte nova também some nas expressões que trocam o personagem inteiro, em vez de ficar por cima delas.</summary>
    /// <param name="antes">O personagem sem a parte.</param>
    internal static Personagem EsconderNasInteiras(this Personagem p, Personagem antes, string camada)
    {
        var inteiras = antes.Expressoes.Where(e => e.Trocas.Any(t => (t.Silencio ?? t.Fala) is not null) && Onde(antes, e).Lugar == LugarDaReacao.Inteiro).Select(e => e.Id).ToHashSet();
        return inteiras.Count == 0 ? p : p with { Expressoes = [.. p.Expressoes.Select(e => inteiras.Contains(e.Id) && e.Trocas.All(t => t.Camada != camada) ? e with { Trocas = e.Trocas.Add(new(camada, null)) } : e)] };
    }

    /// <param name="imagens">Já no personagem.</param>
    public static Personagem Criar(Personagem p, string nome, ImmutableArray<string> imagens, bool personalizada, out string id)
    {
        var r = new ReacaoRapida { Nome = nome };
        id = r.Id;
        var a = new Animacao { Id = r.AnimacaoId, Nome = nome, Imagens = imagens };
        var e = new Expressao { Id = id, Nome = nome, Personalizada = personalizada, Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver };
        p = p with { Animacoes = p.Animacoes.Add(a), Expressoes = p.Expressoes.Add(e), ReacoesRapidas = p.ReacoesRapidas.Add(r) };
        return Mudar(p, id, LugarDaReacao.PorCima, null, a.Id);
    }

    /// <summary>Dá imagens a uma expressão que ainda não tinha nenhuma.</summary>
    /// <param name="imagens">Já no personagem.</param>
    public static Personagem ComImagem(Personagem p, string id, ImmutableArray<string> imagens)
    {
        if (p.Expressoes.Achar(id) is not { } e || imagens.IsEmpty) return p;
        var a = new Animacao { Id = Personagem.NovoId(), Nome = e.Nome, Imagens = imagens };
        p = p with { Animacoes = p.Animacoes.Add(a), ReacoesRapidas = p.ReacoesRapidas.Trocar(id, r => r with { AnimacaoId = a.Id }) };
        return Mudar(p, id, LugarDaReacao.PorCima, null, a.Id);
    }

    /// <summary>Leva a expressão para outro lugar, com a mesma animação.</summary>
    /// <param name="camada">A parte, em <see cref="LugarDaReacao.Camada"/>; nula usa a primeira.</param>
    public static Personagem Mudar(Personagem p, string id, LugarDaReacao lugar, string? camada, string? animacao = null)
    {
        if (p.Expressoes.Achar(id) is not { } e) return p;
        animacao ??= e.Trocas.Select(t => t.Silencio ?? t.Fala).FirstOrDefault(a => a is not null);
        if (p.ReacoesRapidas.Achar(id) is not { } r)
        {
            r = new ReacaoRapida { Id = id, Nome = e.Nome };
            if (animacao is not null) r = r with { AnimacaoId = animacao };
            p = p with { ReacoesRapidas = p.ReacoesRapidas.Add(r) };
        }
        var principal = (p.Camadas.FirstOrDefault(c => !p.EDeReacao(c.Id)) ?? p.Camadas[0]).Id;
        var alvo = lugar switch { LugarDaReacao.PorCima => r.CamadaExtraId, LugarDaReacao.Camada => p.Camadas.Achar(camada)?.Id ?? principal, _ => principal };
        if (lugar == LugarDaReacao.PorCima && p.Camadas.Achar(alvo) is null)
            p = p with { Camadas = p.Camadas.Add(new Camada { Id = alvo, Nome = e.Nome, Tipo = TipoDeCamada.Efeitos, Vinculo = (p.Camadas.FirstOrDefault(c => c.Pai is null && !p.EDeReacao(c.Id)) ?? p.Camadas[0]).Id }) };
        ImmutableArray<Troca> trocas = [new Troca(alvo, animacao, animacao), .. lugar == LugarDaReacao.Inteiro ? p.Camadas.Where(c => c.Id != alvo).Select(c => new Troca(c.Id, null)) : []];
        return p with { Expressoes = p.Expressoes.Trocar(id, x => x with { Trocas = trocas }) };
    }

    public static Personagem Duplicar(Personagem p, string id, string nome, out string novo)
    {
        novo = Personagem.NovoId();
        if (p.Expressoes.Achar(id) is not { } e) return p;
        var (copia, onde) = (novo, Onde(p, e));
        // Cada uma com a própria animação: mudar os quadros da cópia não mexe na original.
        var pares = e.Trocas.SelectMany(t => new[] { t.Silencio, t.Fala }).OfType<string>().Distinct().Where(a => p.Animacoes.Achar(a) is not null).ToDictionary(a => a, _ => Personagem.NovoId());
        p = p with
        {
            Animacoes = [.. p.Animacoes, .. pares.Select(x => p.Animacoes.Achar(x.Key)! with { Id = x.Value, Nome = nome })],
            Expressoes = p.Expressoes.Duplicar(id, x => x with { Id = copia, Nome = nome, Tecla = 0, Trocas = [.. x.Trocas.Select(t => t with { Silencio = t.Silencio is { } s ? pares.GetValueOrDefault(s) : null, Fala = t.Fala is { } f ? pares.GetValueOrDefault(f) : null })] }),
        };
        if (onde.Lugar != LugarDaReacao.PorCima) return p;
        var antes = Extra(p, e);
        p = Mudar(p, copia, LugarDaReacao.PorCima, null);
        var extra = p.ReacoesRapidas.Achar(copia)!.CamadaExtraId;
        return antes is null ? p : p with { Camadas = p.Camadas.Trocar(extra, c => c with { X = antes.X, Y = antes.Y, Escala = antes.Escala }) };
    }

    /// <summary>Tira a expressão e a camada que era só dela. As imagens e os comandos ficam.</summary>
    public static Personagem Excluir(Personagem p, string id)
    {
        if (p.Expressoes.Achar(id) is not { } e) return p;
        var extra = Extra(p, e)?.Id;
        p = p with { ReacoesRapidas = p.ReacoesRapidas.Sem(id), Expressoes = p.Expressoes.Sem(id) };
        if (extra is not null && p.Camadas.Length > 1 && !p.Expressoes.Any(x => x.Trocas.Any(t => t.Camada == extra && (t.Silencio ?? t.Fala) is not null))) p = p with { Camadas = p.Camadas.Sem(extra) };
        return p.Corrigido();
    }
}

/// <summary>O que o editor muda em um comando de voz e mexe em mais de um lugar.</summary>
public static class Comandos
{
    // As reações rápidas encerram com um comando à parte; os outros, com a palavra deles mesmos.
    private static Comando? Fim(Personagem p, string id) => p.ReacoesRapidas.FirstOrDefault(r => r.GatilhoId == id) is { } r ? p.Comandos.Achar(r.CancelarId) : null;

    public static string Encerra(Personagem p, Comando c) => c.Encerrar.Length > 0 ? c.Encerrar : Fim(p, c.Id)?.Palavras.FirstOrDefault() ?? "";

    /// <summary>Muda a palavra que encerra. Vale para tudo o que o comando mostra.</summary>
    public static Personagem ComEncerrar(Personagem p, string id, string palavra)
    {
        if (Fim(p, id) is { } fim) p = p with { Comandos = p.Comandos.Sem(fim.Id) };
        return p with { Comandos = p.Comandos.Trocar(id, c => c with { Encerrar = palavra }) };
    }

    /// <summary>O comando com a palavra que encerra dentro dele, para conferir e mostrar.</summary>
    public static Comando Inteiro(Personagem p, Comando c) => c with { Encerrar = Encerra(p, c) };

    public static Personagem Excluir(Personagem p, string id)
    {
        if (Fim(p, id) is { } fim) p = p with { Comandos = p.Comandos.Sem(fim.Id) };
        return p with { Comandos = p.Comandos.Sem(id) };
    }

    /// <summary>O comando só encerra uma reação rápida: aparece dentro dela, e não na lista.</summary>
    public static bool SoEncerra(Personagem p, Comando c) => p.ReacoesRapidas.Any(r => r.CancelarId == c.Id && p.Comandos.Achar(r.GatilhoId) is not null);
}

/// <summary>Imagens e animações que nada no personagem mostra.</summary>
public static class Sobras
{
    public static Personagem Tirar(Personagem p)
    {
        var usadas = p.Camadas.SelectMany(c => c.Boca.Values.Concat([c.Silencio, c.Fala, c.Piscada, c.PiscadaFalando])).Concat(p.Expressoes.SelectMany(e => e.Trocas).SelectMany(t => new[] { t.Silencio, t.Fala })).OfType<string>().ToHashSet();
        // Uma animação de entrada também pode ter a própria entrada.
        for (var antes = -1; antes != usadas.Count;)
        {
            antes = usadas.Count;
            usadas.UnionWith(p.Animacoes.Where(a => usadas.Contains(a.Id) && a.Suavizacao == Suavizacao.Propria).SelectMany(a => new[] { a.EntradaId, a.SaidaId }).OfType<string>());
        }
        var animacoes = p.Animacoes.RemoveAll(a => !usadas.Contains(a.Id));
        var imagens = animacoes.SelectMany(a => a.Imagens).Concat(p.Camadas.SelectMany(c => new[] { c.OlhosSemi, c.OlhosFechados })).Append(p.Miniatura).OfType<string>().ToHashSet();
        return (p with { Animacoes = animacoes, Imagens = p.Imagens.RemoveAll(i => !imagens.Contains(i.Id)) }).Corrigido();
    }
}
