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
        }).EsconderNasInteiras(p, copia).ComAtivacaoDe(p, id, copia);
    }

    // --- Ativação por tecla ou palavra-chave ---

    /// <summary>A expressão que liga e desliga a parte; nula se ela aparece sempre do mesmo jeito.</summary>
    public static Expressao? AtivacaoDe(Personagem p, string id) => p.Expressoes.FirstOrDefault(e => e.Parte == id);

    public static ModoDaParte Modo(Personagem p, string id) =>
        AtivacaoDe(p, id) is null ? ModoDaParte.Sempre : p.Camadas.Achar(id)?.SoQuandoAtivar == true ? ModoDaParte.SoAtivada : ModoDaParte.MudaAtivada;

    /// <summary>Escolhe como a parte aparece. A tecla e as palavras continuam ao trocar entre os dois modos ativados.</summary>
    public static Personagem Ativar(Personagem p, string id, ModoDaParte modo)
    {
        if (p.Camadas.Achar(id) is not { } c || Modo(p, id) == modo) return p;
        var e = AtivacaoDe(p, id);
        if (modo == ModoDaParte.Sempre)
        {
            // As palavras que só chamavam a parte não teriam mais o que fazer.
            foreach (var k in p.Comandos.Where(k => k.Expressoes.Length == 1 && k.Expressoes[0] == e!.Id)) p = Comandos.Excluir(p, k.Id);
            return (p with { Expressoes = p.Expressoes.Sem(e!.Id), Camadas = p.Camadas.Trocar(id, x => x with { SoQuandoAtivar = false }) }).Corrigido();
        }
        if (e is null)
        {
            e = new Expressao { Id = Personagem.NovoId(), Nome = c.Nome, Parte = id, DuracaoMs = 0, NoLugar = false, Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver };
            p = p with { Expressoes = p.Expressoes.Add(e) };
        }
        if (modo == ModoDaParte.MudaAtivada)
        {
            // Começa com a imagem de sempre, para a pessoa trocar.
            var a = new Animacao { Id = Personagem.NovoId(), Nome = $"{c.Nome}, ativada", Imagens = p.Animacoes.Achar(c.Silencio ?? c.Fala)?.Imagens ?? [] };
            p = p with { Animacoes = p.Animacoes.Add(a), Expressoes = p.Expressoes.Trocar(e.Id, x => x with { Trocas = [new(id, a.Id, a.Id)] }) };
        }
        return (p with { Camadas = p.Camadas.Trocar(id, x => x with { SoQuandoAtivar = modo == ModoDaParte.SoAtivada }) }).EmDia();
    }

    private static Personagem ComAtivacaoDe(this Personagem p, Personagem antes, string id, string copia)
    {
        if (AtivacaoDe(antes, id) is not { } e) return p;
        // A tecla e as palavras são de uma parte só.
        var nova = e with { Id = Personagem.NovoId(), Parte = copia, Tecla = 0, Movimentos = [.. e.Movimentos.Select(m => m.Camada == id ? m with { Camada = copia } : m)] };
        foreach (var a in e.Trocas.SelectMany(t => new[] { t.Silencio, t.Fala }).Distinct().Select(a => p.Animacoes.Achar(a)).OfType<Animacao>())
        {
            var outra = a with { Id = Personagem.NovoId() };
            p = p with { Animacoes = p.Animacoes.Add(outra) };
            nova = nova with { Trocas = [.. nova.Trocas.Select(t => t with { Silencio = t.Silencio == a.Id ? outra.Id : t.Silencio, Fala = t.Fala == a.Id ? outra.Id : t.Fala })] };
        }
        nova = nova with { Trocas = [.. nova.Trocas.Select(t => t.Camada == id ? t with { Camada = copia } : t)] };
        return (p with { Expressoes = p.Expressoes.Add(nova) }).EmDia();
    }

    /// <summary>A ativação de cada parte segue o nome e as imagens dela.</summary>
    internal static Personagem EmDia(this Personagem p)
    {
        if (p.Expressoes.All(e => e.Parte is null) && !p.Camadas.Any(c => c.SoQuandoAtivar)) return p;
        var (camadas, expressoes) = EmDia([.. p.Camadas], p.Expressoes);
        // Sem nada para acertar, é o mesmo personagem: quem compara os dois não vê uma mudança.
        if (expressoes.Length == p.Expressoes.Length && camadas.Zip(p.Camadas).All(x => ReferenceEquals(x.First, x.Second)) && expressoes.Zip(p.Expressoes).All(x => ReferenceEquals(x.First, x.Second))) return p;
        var q = p with { Camadas = [.. camadas], Expressoes = expressoes };
        return expressoes.Length == p.Expressoes.Length ? q : q.Corrigido(); // solta o que chamava a que saiu
    }

    internal static (List<Camada>, ImmutableArray<Expressao>) EmDia(List<Camada> camadas, ImmutableArray<Expressao> expressoes)
    {
        var porId = camadas.ToDictionary(c => c.Id);
        var ativadas = new HashSet<string>();
        expressoes = [.. expressoes.Where(e => e.Parte is null || (porId.ContainsKey(e.Parte) && ativadas.Add(e.Parte))).Select(e =>
        {
            if (e.Parte is null) return e;
            var c = porId[e.Parte];
            var minha = new Troca(c.Id, c.Silencio ?? c.Fala, c.Fala ?? c.Silencio);
            var trocas = !c.SoQuandoAtivar || e.Trocas is [var ja] && ja == minha ? e.Trocas : [minha];
            return e.Nome == c.Nome && !e.Personalizada && trocas == e.Trocas ? e : e with { Nome = c.Nome, Personalizada = false, Trocas = trocas };
        })];
        // Sem nada que a ligue, a parte nunca mais apareceria.
        return ([.. camadas.Select(c => c.SoQuandoAtivar && !ativadas.Contains(c.Id) ? c with { SoQuandoAtivar = false } : c)], expressoes);
    }
}

public enum ModoDaParte { Sempre, SoAtivada, MudaAtivada }

/// <summary>Criar e mudar de lugar o que aparece por um tempo: expressões e animações personalizadas.</summary>
public static class Aparicoes
{
    /// <summary>A camada que existe só para esta expressão; nula se ela usa as do personagem.</summary>
    public static Camada? Extra(Personagem p, Expressao e) => p.ReacoesRapidas.Achar(e.Id) is { } r ? p.Camadas.Achar(r.CamadaExtraId) : null;

    public static (LugarDaReacao Lugar, string? Camada) Onde(Personagem p, Expressao e)
    {
        if (e.Trocas.FirstOrDefault(t => (t.Silencio ?? t.Fala) is not null) is not { } t) return (LugarDaReacao.PorCima, null);
        if (p.EDeReacao(t.Camada)) return (e.NoLugar == true ? LugarDaReacao.Inteiro : LugarDaReacao.PorCima, t.Camada);
        // Esconder as outras é o que faz uma troca ser do personagem inteiro.
        return e.Trocas.Length > 1 && e.Trocas.Where(x => x != t).All(x => x.Silencio is null && x.Fala is null) || !p.EmCamadas ? (LugarDaReacao.Inteiro, t.Camada) : (LugarDaReacao.Camada, t.Camada);
    }

    /// <summary>O que a expressão troca de verdade: a que entra no lugar do personagem esconde tudo o que é dele, também o que foi criado depois dela.</summary>
    public static ImmutableArray<Troca> Trocas(Personagem p, Expressao e)
    {
        if (Onde(p, e).Lugar != LugarDaReacao.Inteiro) return e.Trocas;
        var minhas = e.Trocas.Select(t => t.Camada).ToHashSet();
        // Duas assim não aparecem juntas: a camada de uma também some na outra.
        var outras = p.Expressoes.Where(x => x.Id != e.Id && x.NoLugar == true).Select(x => Extra(p, x)?.Id).OfType<string>().ToHashSet();
        return [.. e.Trocas, .. p.Camadas.Where(c => !minhas.Contains(c.Id) && (outras.Contains(c.Id) || (e.NoLugar == true && !p.EDeReacao(c.Id)))).Select(c => new Troca(c.Id, null))];
    }

    /// <summary>
    /// Antes da 0.15.2 toda expressão nova nascia por cima do personagem, dissolvendo. A que
    /// tem tamanho de rosto ou de personagem passa a entrar no lugar dele; a pequena, como uma
    /// gota ou um coração, continua por cima.
    /// </summary>
    internal static Personagem DeAntes(Personagem p, Func<ImagemPng, (float X, float Y, float W, float H)?> desenhado)
    {
        if (p.Expressoes.All(e => e.NoLugar is not null)) return p;
        (float W, float H)? parte(ImagemPng i) => desenhado(i) is var (_, _, w, h) ? (w, h) : null;
        var fala = Revezamento.DaFala(p, MontagemDaBoca.CamadaDaBoca(p), parte);
        var mudaram = new List<string>();
        p = p with { Expressoes = [.. p.Expressoes.Select(e =>
        {
            if (e.NoLugar is not null) return e;
            var (lugar, camada) = Onde(p, e);
            var troca = e.Parte is not null || e.Personalizada ? null : e.Trocas.FirstOrDefault(t => t.Camada == camada);
            var entra = troca is not null && lugar == LugarDaReacao.PorCima && fala > 0 && Revezamento.Area(p, p.Camadas.Achar(camada)!, troca.Silencio ?? troca.Fala, parte) >= 0.2f * fala;
            e = e with { NoLugar = entra };
            if (entra) mudaram.Add(e.Id);
            return entra || (troca is not null && lugar == LugarDaReacao.Inteiro) ? DeUmaVez(e) : e;
        })] };
        return mudaram.Aggregate(p, (q, id) => NaAltura(q, id, desenhado));
    }

    /// <summary>
    /// Uma expressão desenhada em outro tamanho de tela aparece com a altura do personagem e no
    /// mesmo chão. A do mesmo tamanho já vem no lugar certo, e a que a pessoa ajustou não muda.
    /// </summary>
    /// <param name="sempre">Mesmo que já esteja no lugar ou ajustada.</param>
    public static Personagem NaAltura(Personagem p, string id, Func<ImagemPng, (float X, float Y, float W, float H)?> desenhado, bool sempre = false)
    {
        if (p.Expressoes.Achar(id) is not { NoLugar: true } e || Extra(p, e) is not { } extra) return p;
        ImagemPng? Primeira(string? a) => p.Animacoes.Achar(a)?.Imagens.Select(i => p.Imagens.Achar(i)).OfType<ImagemPng>().FirstOrDefault();
        var boca = MontagemDaBoca.CamadaDaBoca(p);
        var corpo = Corpo.CamadaDe(p);
        var dele = corpo is not null && Primeira(corpo.Silencio) is not null ? corpo : boca;
        if (Primeira(e.Trocas.FirstOrDefault(t => t.Camada == extra.Id)?.Silencio) is not { } nova || Primeira(dele.Silencio ?? dele.Fala) is not { } certa) return p;
        if (!sempre && ((nova.Largura, nova.Altura) == (certa.Largura, certa.Altura) || (extra.X, extra.Y, extra.Escala) != (0, 0, 1))) return p;
        // O meio e o chão do desenho, e a altura dele, na tela do personagem.
        (float X, float Y, float H)? Onde(ImagemPng i)
        {
            if (desenhado(i) is not (var x, var y, var w, var h) || h <= 0) return null;
            return (i.AlinharX * p.Largura + i.X + i.Escala * (x + w / 2 - i.AlinharX * i.Largura), i.AlinharY * p.Altura + i.Y + i.Escala * (y + h - i.AlinharY * i.Altura), h * i.Escala);
        }
        if (Onde(nova) is not { } de || Onde(certa) is not { } para) return p;
        for (var c = dele; c is not null; c = p.Camadas.Achar(c.Pai))
        {
            var (ox, oy) = (c.OrigemX * p.Largura, c.OrigemY * p.Altura);
            para = (ox + c.Escala * (para.X - ox) + c.X, oy + c.Escala * (para.Y - oy) + c.Y, para.H * c.Escala);
        }
        var k = Math.Clamp(para.H / de.H, 0.05f, 20);
        var (px, py) = (extra.OrigemX * p.Largura, extra.OrigemY * p.Altura);
        return p with { Camadas = p.Camadas.Trocar(extra.Id, c => c with { Escala = k, X = MathF.Round(para.X - px - k * (de.X - px)), Y = MathF.Round(para.Y - py - k * (de.Y - py)) }) };
    }

    /// <summary>Dissolver mostraria as duas imagens misturadas.</summary>
    private static Expressao DeUmaVez(Expressao e) => e with { Entrada = e.Entrada == Efeito.Dissolver ? Efeito.Nenhum : e.Entrada, Saida = e.Saida == Efeito.Dissolver ? Efeito.Nenhum : e.Saida };

    /// <summary>Uma parte nova também some nas expressões que trocam o personagem inteiro, em vez de ficar por cima delas.</summary>
    /// <param name="antes">O personagem sem a parte.</param>
    internal static Personagem EsconderNasInteiras(this Personagem p, Personagem antes, string camada)
    {
        var inteiras = antes.Expressoes.Where(e => e.NoLugar != true && e.Trocas.Any(t => (t.Silencio ?? t.Fala) is not null) && Onde(antes, e).Lugar == LugarDaReacao.Inteiro).Select(e => e.Id).ToHashSet();
        return inteiras.Count == 0 ? p : p with { Expressoes = [.. p.Expressoes.Select(e => inteiras.Contains(e.Id) && e.Trocas.All(t => t.Camada != camada) ? e with { Trocas = e.Trocas.Add(new(camada, null)) } : e)] };
    }

    /// <summary>
    /// Uma personalizada fica repetindo por cima do personagem até ser desligada; uma expressão
    /// entra no lugar dele e some depois de um tempo.
    /// </summary>
    /// <param name="imagens">Já no personagem.</param>
    public static Personagem Criar(Personagem p, string nome, ImmutableArray<string> imagens, bool personalizada, out string id)
    {
        var r = new ReacaoRapida { Nome = nome };
        id = r.Id;
        var a = new Animacao { Id = r.AnimacaoId, Nome = nome, Imagens = imagens };
        var e = new Expressao { Id = id, Nome = nome, Personalizada = personalizada, DuracaoMs = personalizada ? 0 : 3000, Entrada = Efeito.Dissolver, Saida = Efeito.Dissolver };
        p = p with { Animacoes = p.Animacoes.Add(a), Expressoes = p.Expressoes.Add(e), ReacoesRapidas = p.ReacoesRapidas.Add(r) };
        return Mudar(p, id, personalizada ? LugarDaReacao.PorCima : LugarDaReacao.Inteiro, null, a.Id);
    }

    /// <summary>
    /// Muda quando a expressão termina. As palavras que chamam só ela acompanham: a que fica
    /// ligada desliga quando a palavra é dita de novo.
    /// </summary>
    public static Personagem ComFim(Personagem p, string id, Func<Expressao, Expressao> mudar)
    {
        p = p with { Expressoes = p.Expressoes.Trocar(id, mudar) };
        if (p.Expressoes.Achar(id) is not { } e) return p;
        var acao = e.FicaLigada ? AcaoDoComando.Alternar : AcaoDoComando.Ativar;
        return p with { Comandos = [.. p.Comandos.Select(c => c.Acao is AcaoDoComando.Ativar or AcaoDoComando.Alternar && c.DuracaoMs is null && c.Expressoes.Length == 1 && c.Expressoes[0] == id ? c with { Acao = acao } : c)] };
    }

    /// <summary>Dá imagens a uma expressão que ainda não tinha nenhuma.</summary>
    /// <param name="imagens">Já no personagem.</param>
    public static Personagem ComImagem(Personagem p, string id, ImmutableArray<string> imagens)
    {
        if (p.Expressoes.Achar(id) is not { } e || imagens.IsEmpty) return p;
        var a = new Animacao { Id = Personagem.NovoId(), Nome = e.Nome, Imagens = imagens };
        p = p with { Animacoes = p.Animacoes.Add(a), ReacoesRapidas = p.ReacoesRapidas.Trocar(id, r => r with { AnimacaoId = a.Id }) };
        return Mudar(p, id, e.Personalizada ? LugarDaReacao.PorCima : LugarDaReacao.Inteiro, null, a.Id);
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
        var alvo = lugar == LugarDaReacao.Camada ? p.Camadas.Achar(camada)?.Id ?? principal : r.CamadaExtraId;
        if (lugar != LugarDaReacao.Camada && p.Camadas.Achar(alvo) is null)
            p = p with { Camadas = p.Camadas.Add(new Camada { Id = alvo, Nome = e.Nome, Tipo = TipoDeCamada.Efeitos, Vinculo = (p.Camadas.FirstOrDefault(c => c.Pai is null && !p.EDeReacao(c.Id)) ?? p.Camadas[0]).Id }) };
        var inteiro = lugar == LugarDaReacao.Inteiro;
        // O ajuste de altura era para o lugar do personagem: por cima, a figura volta ao tamanho dela.
        if (lugar == LugarDaReacao.PorCima && e.NoLugar == true) p = p with { Camadas = p.Camadas.Trocar(alvo, c => c with { X = 0, Y = 0, Escala = 1 }) };
        return p with { Expressoes = p.Expressoes.Trocar(id, x => (inteiro && x.NoLugar != true ? DeUmaVez(x) : x) with { Trocas = [new Troca(alvo, animacao, animacao)], NoLugar = inteiro }) };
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
            Expressoes = p.Expressoes.Duplicar(id, x => x with { Id = copia, Nome = nome, Tecla = 0, Parte = null, Trocas = [.. x.Trocas.Select(t => t with { Silencio = t.Silencio is { } s ? pares.GetValueOrDefault(s) : null, Fala = t.Fala is { } f ? pares.GetValueOrDefault(f) : null })] }),
        };
        var antes = Extra(p, e);
        if (onde.Lugar != LugarDaReacao.PorCima && antes?.Id != onde.Camada) return p;
        p = Mudar(p, copia, onde.Lugar, null);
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
