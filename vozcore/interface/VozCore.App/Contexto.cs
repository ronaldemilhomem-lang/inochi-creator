using System.IO;
using System.Security.Cryptography;
using System.Text;
using VozCore.Nucleo;

namespace VozCore.App;

/// <summary>O que todas as telas compartilham.</summary>
public sealed class Contexto : IDisposable
{
    private readonly string _arquivoDaConfiguracao;
    private readonly ProtecaoDoWindows _protecao = new();
    private readonly Distribuidor _destinos;

    /// <summary>A versão portátil guarda tudo na própria pasta.</summary>
    public static bool Portatil => File.Exists(Path.Combine(AppContext.BaseDirectory, "portatil.txt"));

    /// <summary>Onde ficam os perfis, as configurações e o registro de falhas.</summary>
    public static string PastaPadrao => Portatil ? Path.Combine(AppContext.BaseDirectory, "dados") : Path.GetDirectoryName(BancoDeVoz.LocalPadrao)!;

    public Contexto(string? pasta)
    {
        pasta ??= PastaPadrao;
        _arquivoDaConfiguracao = Path.Combine(pasta, "configuracao.json");
        Configuracao = Configuracao.Ler(_arquivoDaConfiguracao);
        Banco = new BancoDeVoz(Path.Combine(pasta, "perfis.db"), _protecao);
        try
        {
            Sessao = new SessaoDeVoz(Banco, Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
            Sessao.Aplicar(Configuracao);
            if (Banco.Perfis().FirstOrDefault(p => p.Id == Configuracao.Perfil) is { } perfil)
            {
                try
                {
                    Sessao.UsarPerfil(perfil);
                }
                catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException)
                {
                    // O programa abre mesmo assim, para a pessoa poder consertar ou trocar o perfil.
                    AvisoInicial = $"O perfil “{perfil.Nome}” não abriu: {erro.Message}";
                    Sessao.UsarPerfil(null);
                }
            }
            _destinos = new Distribuidor([Servidor, Obs]);
            Sessao.Leu += Publicar;
            AplicarObs();
        }
        catch
        {
            Sessao?.Dispose();
            Servidor.Dispose();
            Obs.Dispose();
            Banco.Dispose();
            throw;
        }
    }

    public Configuracao Configuracao { get; private set; }
    public BancoDeVoz Banco { get; }
    public SessaoDeVoz Sessao { get; }
    public ServidorLocal Servidor { get; } = new();
    public ClienteDoObs Obs { get; } = new();
    /// <summary>Um erro que desligou o envio ao OBS até o programa ser aberto de novo.</summary>
    public string? FalhaDoEnvio { get; private set; }

    /// <summary>O que deu errado ao abrir o último perfil; vazio se nada.</summary>
    public string AvisoInicial { get; } = "";

    /// <summary>O item que outra tela pediu para abrir no treinamento.</summary>
    public Item? ParaTreinar { get; set; }

    /// <summary>O perfil em uso, seus itens ou suas amostras mudaram.</summary>
    public event Action? PerfilMudou;
    public event Action? ConfiguracaoMudou;

    public void Mudar(Configuracao nova)
    {
        if (nova == Configuracao) return;
        var obsMudou = nova.Obs != Configuracao.Obs;
        Configuracao = nova;
        Sessao.Aplicar(nova);
        if (obsMudou) AplicarObs();
        ConfiguracaoMudou?.Invoke();
        try
        {
            nova.Guardar(_arquivoDaConfiguracao);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            throw new ErroDoBancoException("A mudança vale agora, mas não foi guardada: a pasta do VozCore está cheia ou sem permissão para gravar.", erro);
        }
    }

    public void MudarObs(OpcoesDoObs opcoes) => Mudar(Configuracao with { Obs = opcoes });

    public void GuardarSenhaDoObs(string senha) =>
        MudarObs(Configuracao.Obs with { SenhaFechada = senha.Length == 0 ? null : _protecao.Fechar(Encoding.UTF8.GetBytes(senha)) });

    private void AplicarObs()
    {
        var o = Configuracao.Obs;
        var senha = "";
        try
        {
            if (o.SenhaFechada is { } fechada) senha = Encoding.UTF8.GetString(_protecao.Abrir(fechada));
        }
        catch (CryptographicException)
        {
            // Configuração trazida de outro computador: a tela vai mostrar que a senha está errada.
        }
        Servidor.Aplicar(o);
        Obs.Aplicar(o, senha);
    }

    private void Publicar(Leitura leitura)
    {
        _destinos.Publicar(leitura, out var falhas);
        foreach (var (destino, erro) in falhas) FalhaDoEnvio = $"{destino}: {erro.Message}";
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

    /// <summary>Liga o microfone escolhido.</summary>
    public void Iniciar() => Sessao.Iniciar(Configuracao.Microfone);

    public void Dispose()
    {
        Sessao.Dispose();
        Servidor.Dispose();
        Obs.Dispose();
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

    public static string ConexaoLocal(Contexto c) => c.FalhaDoEnvio ?? c.Servidor.Erro ?? (!c.Servidor.Ligado ? "Desligada"
        : c.Servidor.Clientes switch { 0 => "Esperando o OBS", 1 => "1 programa recebendo", var n => $"{n} programas recebendo" });

    /// <summary>Para usar o texto no meio de uma frase.</summary>
    public static string NoMeio(string t) => char.ToLower(t[0]) + t[1..];

    public static string Comandos(ClienteDoObs c) => c.Estado switch
    {
        EstadoDoObs.Conectado => "Conectados",
        EstadoDoObs.Procurando => "Procurando o OBS",
        EstadoDoObs.SenhaErrada => "Senha errada",
        _ => "Desligados",
    };

    public static string Acao(AcaoPorPalavra a) => a.Tipo switch
    {
        TipoDeAcao.TrocarCena => $"Trocar para a cena “{a.Cena}”",
        TipoDeAcao.MostrarOuEsconder => $"Mostrar ou esconder “{a.Fonte}” na cena “{a.Cena}”",
        TipoDeAcao.SilenciarOuAtivar => $"Silenciar ou ativar “{a.Fonte}”",
        TipoDeAcao.IniciarGravacao => "Começar a gravar",
        TipoDeAcao.PararGravacao => "Parar de gravar",
        _ => "Salvar o replay",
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
