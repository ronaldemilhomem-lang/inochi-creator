using System.Collections.Immutable;

namespace VozCore.PngTube;

/// <summary>
/// As palavras que chamam uma expressão, vistas de dentro dela. Por baixo, cada uma é um
/// comando de voz comum, que continua aparecendo na lista dos comandos.
/// </summary>
public static class PalavrasDaExpressao
{
    private static bool Iguais(string a, string b) => string.Equals(Reacoes.Limpa(a), Reacoes.Limpa(b), StringComparison.CurrentCultureIgnoreCase);

    private static bool Chama(Comando c, string expressao) => c.Gatilho == Gatilho.Palavra && !c.Palavras.IsEmpty && c.Acao is AcaoDoComando.Ativar or AcaoDoComando.Alternar && c.Expressoes.Contains(expressao);

    private static bool SoCom(Comando c, string palavra) => c.Gatilho == Gatilho.Palavra && c.Palavras.Length == 1 && Iguais(c.Palavras[0], palavra);

    /// <summary>Os comandos de voz que mostram a expressão, ligados ou não.</summary>
    public static ImmutableArray<Comando> De(Personagem p, string expressao) => [.. p.Comandos.Where(c => Chama(c, expressao))];

    /// <summary>O outro comando ligado que já usa a palavra, para chamar ou para encerrar; nulo se ela está livre.</summary>
    public static Comando? Dono(Personagem p, string expressao, string palavra) =>
        p.Comandos.FirstOrDefault(c => c.Ligado && !Chama(c, expressao) && SoCom(c, palavra)) ?? p.Comandos.FirstOrDefault(c => c.Ligado && c.Gatilho == Gatilho.Palavra && Iguais(c.Encerrar, palavra));

    /// <summary>O que o comando faz, para dizer com quem a palavra está; o nome dele, se não mostra nada.</summary>
    public static string Faz(Personagem p, Comando c) => c.Expressoes.Select(e => p.Expressoes.Achar(e)?.Nome).FirstOrDefault(n => n is { Length: > 0 }) ?? c.Nome;

    /// <summary>
    /// Faz a palavra chamar a expressão. Se ela já faz outra coisa, só muda com
    /// <paramref name="desligarOutros"/>: o outro comando fica guardado, desligado.
    /// </summary>
    public static Personagem Ligar(Personagem p, string expressao, string palavra, bool desligarOutros = false)
    {
        palavra = Reacoes.Limpa(palavra);
        if (palavra.Length == 0) throw new ErroDoPngTubeException("Escreva a palavra que chama a expressão.");
        if (p.Expressoes.Achar(expressao) is null) throw new ErroDoPngTubeException("Esta expressão não existe mais.");
        if (De(p, expressao).Any(c => Iguais(Comandos.Encerra(p, c), palavra))) throw new ErroDoPngTubeException($"“{palavra}” já encerra esta expressão. Use outra para chamar.");
        if (Dono(p, expressao, palavra) is { } dono)
        {
            if (!desligarOutros) throw new ErroDoPngTubeException($"“{palavra}” já é usada em “{Faz(p, dono)}”.");
            if (!SoCom(dono, palavra)) throw new ErroDoPngTubeException($"“{palavra}” encerra “{Faz(p, dono)}”. Escolha outra palavra, ou mude isso no comando.");
            p = p with { Comandos = [.. p.Comandos.Select(c => c.Ligado && !Chama(c, expressao) && SoCom(c, palavra) ? c with { Ligado = false } : c)] };
        }
        if (p.Comandos.FirstOrDefault(c => Chama(c, expressao) && SoCom(c, palavra)) is { } ja)
            return ja.Ligado ? p : p with { Comandos = p.Comandos.Trocar(ja.Id, c => c with { Ligado = true }) };
        // O gatilho da reação rápida, se estiver livre, para as duas telas verem o mesmo comando.
        var id = p.ReacoesRapidas.Achar(expressao) is { } r && p.Comandos.Achar(r.GatilhoId) is null ? r.GatilhoId : Personagem.NovoId();
        return p with { Comandos = p.Comandos.Add(new Comando { Id = id, Nome = palavra, Palavras = [palavra], SoSozinha = true, Confianca = Comando.ConfiancaFacil, IntervaloMs = 3000, Expressoes = [expressao], Acao = p.Expressoes.Achar(expressao)!.FicaLigada ? AcaoDoComando.Alternar : AcaoDoComando.Ativar }) };
    }

    /// <summary>Volta a ligar um comando. Os ligados que usam as mesmas palavras são desligados: uma palavra faz uma coisa só.</summary>
    public static Personagem Religar(Personagem p, string comando) => p.Comandos.Achar(comando) is not { } c ? p
        : p with { Comandos = [.. p.Comandos.Select(o => o.Id == comando ? o with { Ligado = true } : Repete(o, c) ? o with { Ligado = false } : o)] };

    /// <summary>O outro comando ligado que <see cref="Religar"/> desligaria; nulo se nenhum.</summary>
    public static Comando? Repetido(Personagem p, string comando) => p.Comandos.Achar(comando) is not { } c ? null : p.Comandos.FirstOrDefault(o => Repete(o, c));

    private static bool Repete(Comando o, Comando c) => o.Id != c.Id && o.Ligado && o.Gatilho == Gatilho.Palavra && !c.Palavras.IsEmpty && o.Palavras.Length == c.Palavras.Length && o.Palavras.Zip(c.Palavras).All(x => Iguais(x.First, x.Second));

    /// <summary>A palavra deixa de chamar esta expressão. Se o comando mostra outras, ele continua com elas.</summary>
    public static Personagem Tirar(Personagem p, string expressao, string comando) =>
        p.Comandos.Achar(comando) is not { } c ? p
        : c.Expressoes.Any(e => e != expressao) ? p with { Comandos = p.Comandos.Trocar(comando, x => x with { Expressoes = x.Expressoes.RemoveAll(e => e == expressao) }) }
        : Comandos.Excluir(p, comando);
}

/// <summary>As palavras e os perfis de voz que um personagem cita pelo nome.</summary>
public static class Citados
{
    /// <summary>Todas as palavras de que o personagem precisa com este perfil, sem repetir.</summary>
    public static ImmutableArray<string> Palavras(Personagem p, string? perfil) =>
        [.. p.Comandos.Where(c => Vale(c, perfil)).SelectMany(Avisos.Palavras)
            .Concat(p.Expressoes.SelectMany(e => new[] { e.Comecar, e.Terminar }).OfType<Condicao>().SelectMany(c => c.Partes).Where(c => c.Tipo == TipoDeCondicao.Palavra).Select(c => Reacoes.Limpa(c.Palavra)))
            .Where(x => x.Length > 0).Distinct(StringComparer.CurrentCultureIgnoreCase)];

    /// <summary>
    /// Uma palavra do perfil mudou de nome. Os comandos presos a outro perfil continuam como
    /// estavam. Devolve o mesmo objeto se nada a citava.
    /// </summary>
    public static Personagem RenomearPalavra(Personagem p, string de, string para, string? perfil)
    {
        var achou = false;
        string T(string x)
        {
            if (!string.Equals(Reacoes.Limpa(x), Reacoes.Limpa(de), StringComparison.CurrentCultureIgnoreCase) || x == para) return x;
            achou = true;
            return para;
        }
        Condicao? K(Condicao? c) => c is null ? null : c with { Palavra = c.Tipo == TipoDeCondicao.Palavra ? T(c.Palavra) : c.Palavra, Filhas = [.. c.Filhas.Select(f => K(f)!)] };
        var novo = p with
        {
            Comandos = [.. p.Comandos.Select(c => Vale(c, perfil) ? c with { Palavras = [.. c.Palavras.Select(T)], Encerrar = T(c.Encerrar), Condicao = K(c.Condicao) } : c)],
            Expressoes = [.. p.Expressoes.Select(e => e with { Comecar = K(e.Comecar), Terminar = K(e.Terminar) })],
        };
        return achou ? novo : p;
    }

    public static Personagem RenomearPerfil(Personagem p, string de, string para)
    {
        bool Este(Comando c) => string.Equals(c.Perfil, de, StringComparison.CurrentCultureIgnoreCase) && c.Perfil != para;
        return p.Comandos.Any(Este) ? p with { Comandos = [.. p.Comandos.Select(c => Este(c) ? c with { Perfil = para } : c)] } : p;
    }

    private static bool Vale(Comando c, string? perfil) => c.Perfil.Length == 0 || string.Equals(c.Perfil, perfil, StringComparison.CurrentCultureIgnoreCase);
}
