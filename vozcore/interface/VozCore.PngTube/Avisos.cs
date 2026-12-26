using System.Collections.Immutable;
using VozCore.Nucleo;

namespace VozCore.PngTube;

/// <param name="Impede">O comando ou a animação não funciona assim; falso só recomenda.</param>
/// <param name="Outro">O Id do outro comando, quando o problema é entre dois.</param>
public sealed record Aviso(string Texto, bool Impede, string? Outro = null);

/// <summary>Procura o que falta ou briga em um comando de voz ou em uma animação, para dizer antes de a pessoa descobrir ao vivo.</summary>
public static class Avisos
{
    public const int GravacoesSugeridas = 5;

    private static bool Iguais(string a, string b) => string.Equals(Reacoes.Limpa(a), Reacoes.Limpa(b), StringComparison.CurrentCultureIgnoreCase);

    // Em perfis de voz diferentes, os dois nunca valem ao mesmo tempo.
    private static bool Juntos(Comando a, Comando b) => a.Perfil.Length == 0 || b.Perfil.Length == 0 || string.Equals(a.Perfil, b.Perfil, StringComparison.CurrentCultureIgnoreCase);

    /// <param name="gravacoes">Quantas gravações a palavra tem no perfil em uso; nulo se não está nele.</param>
    /// <param name="perfil">O nome do perfil em uso; nulo se não há.</param>
    public static ImmutableArray<Aviso> De(Personagem p, Comando c, Func<string, int?> gravacoes, string? perfil)
    {
        var saida = ImmutableArray.CreateBuilder<Aviso>();
        var deVoz = c.Gatilho == Gatilho.Palavra;
        if (deVoz && c.Palavras.IsEmpty) saida.Add(new("Escreva a palavra-chave.", true));

        if (c.Acao != AcaoDoComando.Piscar && c.Expressoes.IsEmpty && c.Acao != AcaoDoComando.Cancelar) saida.Add(new("Escolha a animação que o comando mostra.", true));
        if (c.Acao == AcaoDoComando.Piscar && p.Camadas.All(x => x.Piscada is null && x.PiscadaFalando is null)) saida.Add(new("O personagem ainda não tem imagem de piscar.", true));
        foreach (var e in c.Expressoes.Select(id => p.Expressoes.Achar(id)).OfType<Expressao>().Where(e => NaoMostraNada(p, e))) saida.Add(new($"“{e.Nome}” ainda não tem imagem nem movimento.", true));

        var ligados = p.Comandos.Where(o => o.Id != c.Id && o.Ligado && o.Gatilho == Gatilho.Palavra && !o.Palavras.IsEmpty && Juntos(o, c)).ToList();
        if (deVoz && !c.Palavras.IsEmpty)
        {
            if (ligados.Find(o => o.Palavras.Length == c.Palavras.Length && o.Palavras.Zip(c.Palavras).All(x => Iguais(x.First, x.Second))) is { } igual)
                saida.Add(new($"“{string.Join(" ", c.Palavras)}” já chama {igual.Nome}.", true, igual.Id));
            if (ligados.Find(o => o.Encerrar.Length > 0 && c.Palavras.Length == 1 && Iguais(o.Encerrar, c.Palavras[0])) is { } encerra)
                saida.Add(new($"“{c.Palavras[0]}” já encerra {encerra.Nome}.", true, encerra.Id));
        }
        if (c.Encerrar.Length > 0)
        {
            if (c.Palavras.Any(x => Iguais(x, c.Encerrar))) saida.Add(new("Use outra palavra para encerrar: esta já chama o comando.", true));
            else if (ligados.Find(o => o.Palavras.Length == 1 && o.Acao != AcaoDoComando.Cancelar && Iguais(o.Palavras[0], c.Encerrar)) is { } chama)
                saida.Add(new($"“{c.Encerrar}”, que encerra, também chama {chama.Nome}.", true, chama.Id));
        }
        if (c.Perfil.Length > 0 && !string.Equals(c.Perfil, perfil, StringComparison.CurrentCultureIgnoreCase))
            saida.Add(new($"Só vale com o perfil de voz “{c.Perfil}”, e {(perfil is null ? "nenhum está em uso" : $"o que está em uso é “{perfil}”")}.", true));
        else
            foreach (var palavra in Palavras(c))
                if (gravacoes(palavra) switch
                {
                    null => $"“{palavra}” ainda não está no seu perfil de voz. Treine para ela ser ouvida.",
                    0 => $"“{palavra}” ainda não tem gravação da sua voz. Grave {GravacoesSugeridas} vezes.",
                    _ => null,
                } is { } falta) saida.Add(new(falta, true));
        if (c.Condicao is { } condicao && condicao.Partes.Any(x => x.Incompleta)) saida.Add(new("Uma condição está pela metade: ela nunca vai valer.", true));

        // Daqui para baixo funciona, mas pode surpreender.
        foreach (var palavra in Palavras(c))
        {
            if (gravacoes(palavra) is > 0 and < GravacoesSugeridas and var n) saida.Add(new($"“{palavra}” tem {n} de {GravacoesSugeridas} gravações. Com mais, erra menos.", false));
            var outras = p.Comandos.Where(o => o.Id != c.Id && o.Ligado && o.Gatilho == Gatilho.Palavra && Juntos(o, c)).SelectMany(Palavras).Concat(Palavras(c));
            if (Parecidas.Achar(palavra, outras.Where(o => !Iguais(o, palavra))) is { } parecida) saida.Add(new($"“{palavra}” soa parecido com “{parecida}”: uma pode ser ouvida no lugar da outra.", false));
        }
        if (Disputa(p, c) is { } disputa) saida.Add(new(disputa, false));
        if (c.Acao == AcaoDoComando.Ativar && c.Encerrar.Length == 0 && Sobra(p, c) is { } fica) saida.Add(new($"“{fica}” não tem duração nem palavra para encerrar: fica até você cancelar.", false));
        return [.. saida.DistinctBy(a => a.Texto)];
    }

    /// <summary>Todas as palavras de que o comando precisa, também as das condições dele.</summary>
    public static IEnumerable<string> Palavras(Comando c) =>
        (c.Gatilho == Gatilho.Palavra ? c.Palavras : []).Append(c.Encerrar).Concat(c.Condicao?.Partes.Where(x => x.Tipo == TipoDeCondicao.Palavra).Select(x => x.Palavra) ?? [])
            .Select(Reacoes.Limpa).Where(x => x.Length > 0).Distinct(StringComparer.CurrentCultureIgnoreCase);

    public static bool NaoMostraNada(Personagem p, Expressao e) =>
        e.Movimentos.IsEmpty && (e.Cor.Length == 0 || e.ForcaDaCor == 0) && e.Trocas.All(t => (t.Silencio ?? t.Fala) is { } a && p.Animacoes.Achar(a) is null or { Imagens.IsEmpty: true });

    // Duas animações do mesmo comando na mesma camada: só uma aparece.
    private static string? Disputa(Personagem p, Comando c)
    {
        var minhas = c.Expressoes.Select(id => p.Expressoes.Achar(id)).OfType<Expressao>().ToList();
        foreach (var camada in p.Camadas)
            if (minhas.Where(e => e.Trocas.Any(t => t.Camada == camada.Id)).ToList() is [var a, var b, ..])
            {
                var vence = c.Prioridade is null && a.Prioridade > b.Prioridade ? a : b;
                return $"“{a.Nome}” e “{b.Nome}” usam a mesma parte ({camada.Nome}): só “{vence.Nome}” aparece nela.";
            }
        return null;
    }

    private static string? Sobra(Personagem p, Comando c) =>
        c.Expressoes.Select(id => p.Expressoes.Achar(id)).OfType<Expressao>().FirstOrDefault(e => (c.DuracaoMs ?? (e.DuracaoPelaAnimacao ? 1 : e.DuracaoMs)) == 0 && e.Terminar is null
            && !p.Comandos.Any(o => o.Acao == AcaoDoComando.Cancelar && o.Ligado && (o.Expressoes.IsEmpty || o.Expressoes.Contains(e.Id))))?.Nome;

    public static ImmutableArray<Aviso> De(Personagem p, Expressao e)
    {
        var saida = ImmutableArray.CreateBuilder<Aviso>();
        if (NaoMostraNada(p, e)) saida.Add(new("Ainda não tem imagem, movimento nem cor: não mostra nada.", true));
        foreach (var (c, nome) in new[] { (e.Comecar, "começar"), (e.Terminar, "terminar") })
            if (c?.Partes.Any(x => x.Incompleta) == true) saida.Add(new($"A condição de {nome} está pela metade: falta escolher a palavra, a tecla ou a outra animação.", true));
        // A começa quando B termina, e B quando A termina: as duas não param mais.
        bool Espera(Expressao a, Expressao b) => a.Comecar?.Partes.Any(x => x.Tipo is TipoDeCondicao.Comecou or TipoDeCondicao.Terminou && x.Expressao == b.Id && !x.Negar) == true;
        if (Espera(e, e)) saida.Add(new("Começa por causa dela mesma: depois da primeira vez, repete sem parar.", false));
        foreach (var o in p.Expressoes.Where(o => o.Id != e.Id && Espera(e, o) && Espera(o, e))) saida.Add(new($"Esta e “{o.Nome}” chamam uma à outra: depois da primeira vez, repetem sem parar.", false, o.Id));
        if (e is { DuracaoMs: 0, DuracaoPelaAnimacao: false, EnquantoValer: false, Terminar: null, Comecar: not null }) saida.Add(new("Não tem duração nem condição para terminar: depois de começar, fica.", false));
        return saida.ToImmutable();
    }
}
