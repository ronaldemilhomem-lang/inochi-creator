using System.IO;
using VozCore.Nucleo;

namespace VozCore.App;

/// <summary>O que todas as telas compartilham.</summary>
public sealed class Contexto : IDisposable
{
    private readonly string _arquivoDaConfiguracao;

    public Contexto(string? pasta)
    {
        pasta ??= Path.GetDirectoryName(BancoDeVoz.LocalPadrao)!;
        _arquivoDaConfiguracao = Path.Combine(pasta, "configuracao.json");
        Configuracao = Configuracao.Ler(_arquivoDaConfiguracao);
        Banco = new BancoDeVoz(Path.Combine(pasta, "perfis.db"), new ProtecaoDoWindows());
        try
        {
            Sessao = new SessaoDeVoz(Banco, Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
            Sessao.Aplicar(Configuracao);
            if (Banco.Perfis().FirstOrDefault(p => p.Id == Configuracao.Perfil) is { } perfil) Sessao.UsarPerfil(perfil);
        }
        catch
        {
            Sessao?.Dispose();
            Banco.Dispose();
            throw;
        }
    }

    public Configuracao Configuracao { get; private set; }
    public BancoDeVoz Banco { get; }
    public SessaoDeVoz Sessao { get; }

    /// <summary>O item que outra tela pediu para abrir no treinamento.</summary>
    public Item? ParaTreinar { get; set; }

    /// <summary>O perfil em uso, seus itens ou suas amostras mudaram.</summary>
    public event Action? PerfilMudou;
    public event Action? ConfiguracaoMudou;

    public void Mudar(Configuracao nova)
    {
        if (nova == Configuracao) return;
        Configuracao = nova;
        Sessao.Aplicar(nova);
        nova.Guardar(_arquivoDaConfiguracao);
        ConfiguracaoMudou?.Invoke();
    }

    public async Task UsarPerfil(Perfil? perfil)
    {
        await Task.Run(() => Sessao.UsarPerfil(perfil));
        Mudar(Configuracao with { Perfil = perfil?.Id });
        PerfilMudou?.Invoke();
    }

    /// <summary>Leva ao motor uma mudança em um item, sem travar a janela.</summary>
    public async Task Atualizar(Item item)
    {
        await Task.Run(() => Sessao.Atualizar(item));
        PerfilMudou?.Invoke();
    }

    public void AvisarMudanca() => PerfilMudou?.Invoke();

    /// <summary>Liga o microfone escolhido.</summary>
    public void Iniciar() => Sessao.Iniciar(Configuracao.Microfone);

    public void Dispose()
    {
        Sessao.Dispose();
        Banco.Dispose();
    }
}

/// <summary>Uma tela da janela principal.</summary>
public interface ITela
{
    /// <summary>Chamada algumas vezes por segundo, só enquanto a tela está visível.</summary>
    void Atualizar(Painel painel);
}

internal static class Textos
{
    public static string Estado(SessaoDeVoz sessao, Captura c) => !sessao.Ligada ? "Microfone desligado" : c.Estado switch
    {
        EstadoDaCaptura.Ativa => "Capturando áudio",
        EstadoDaCaptura.Pausada => "Pausado",
        EstadoDaCaptura.Abrindo => "Abrindo o microfone",
        EstadoDaCaptura.Reconectando => "Procurando o microfone",
        _ => "Analisando uma gravação",
    };

    public static string Tipo(TipoDeItem t) => t switch
    {
        TipoDeItem.Vogal => "Vogal",
        TipoDeItem.Fonema => "Fonema",
        TipoDeItem.Silaba => "Sílaba",
        _ => "Palavra",
    };

    public static string Tempo(long quadros) => TimeSpan.FromMilliseconds(quadros * 10).ToString(@"hh\:mm\:ss");

    public static string Amostras(int n) => n == 0 ? "sem amostras" : n == 1 ? "1 amostra" : $"{n} amostras";

    /// <summary>O que houve com a gravação e o que fazer.</summary>
    public static string Problema(ProblemaDaGravacao p) => p switch
    {
        _ when p.HasFlag(ProblemaDaGravacao.SemVoz) => "Não ouvi nenhuma voz. Fale mais perto do microfone.",
        _ when p.HasFlag(ProblemaDaGravacao.Saturada) => "O som estourou. Afaste-se um pouco ou diminua a sensibilidade.",
        _ when p.HasFlag(ProblemaDaGravacao.ComRuido) => "Há barulho demais em volta. Tente em um lugar mais quieto.",
        _ when p.HasFlag(ProblemaDaGravacao.Cortada) => "A voz foi cortada. Clique em Gravar, espere um instante e fale.",
        _ when p.HasFlag(ProblemaDaGravacao.Curta) => "Ficou curto demais. Fale com calma.",
        _ when p.HasFlag(ProblemaDaGravacao.Longa) => "Ficou longo demais. Diga só o que está na tela.",
        _ => "",
    };
}
