using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Windows;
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

    public static string ArquivoDosPerfis(string? pasta) => Path.Combine(pasta ?? PastaPadrao, "perfis.db");

    public Contexto(string? pasta)
    {
        pasta ??= PastaPadrao;
        _arquivoDaConfiguracao = Path.Combine(pasta, "configuracao.json");
        Configuracao = Configuracao.Ler(_arquivoDaConfiguracao);
        PngTube = new ExpansaoPngTube(Path.Combine(pasta, "personagens"));
        Banco = new BancoDeVoz(ArquivoDosPerfis(pasta), _protecao);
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
            _destinos = new Distribuidor([Servidor, Obs, PngTube]);
            Sessao.Leu += Publicar;
            AplicarObs();
            PngTube.Aplicar(Configuracao.PngTube, Configuracao.Personagem);
        }
        catch
        {
            Sessao?.Dispose();
            Servidor.Dispose();
            Obs.Dispose();
            PngTube.Dispose();
            Banco.Dispose();
            throw;
        }
    }

    public Configuracao Configuracao { get; private set; }
    public BancoDeVoz Banco { get; }
    public SessaoDeVoz Sessao { get; }
    public ServidorLocal Servidor { get; } = new();
    public ClienteDoObs Obs { get; } = new();
    public ExpansaoPngTube PngTube { get; }
    private readonly RitmoAutomatico _ritmo = new(Environment.ProcessorCount);
    public int Desenhos => Configuracao.ModoAutomatico ? _ritmo.Desenhos : Configuracao.AtualizacoesPorSegundo;
    public bool Leve => Configuracao.ModoAutomatico ? _ritmo.Leve : Configuracao.ModoLeve;

    /// <summary>Uma vez por segundo, com a janela à vista. Ver <see cref="RitmoAutomatico.Medir"/>.</summary>
    public void MedirFolga(Medidor medidor, int desenhados)
    {
        if (Configuracao.ModoAutomatico && _ritmo.Medir(medidor.ComputadorPorCento, medidor.CpuPorCento * Environment.ProcessorCount, desenhados))
            RitmoMudou?.Invoke();
    }

    /// <summary>Um erro que desligou o envio ao OBS até o programa ser aberto de novo.</summary>
    public string? FalhaDoEnvio { get; private set; }

    /// <summary>O que deu errado ao abrir o último perfil; vazio se nada.</summary>
    public string AvisoInicial { get; } = "";

    /// <summary>O item que outra tela pediu para abrir no treinamento.</summary>
    public Item? ParaTreinar { get; set; }

    /// <summary>O perfil em uso, seus itens ou suas amostras mudaram.</summary>
    public event Action? PerfilMudou;
    public event Action? ConfiguracaoMudou;
    /// <summary>O quanto desenhar mudou, pela pessoa ou pelo ajuste automático.</summary>
    public event Action? RitmoMudou;

    public void Mudar(Configuracao nova)
    {
        if (nova == Configuracao) return;
        var obsMudou = nova.Obs != Configuracao.Obs;
        Configuracao = nova;
        Sessao.Aplicar(nova);
        if (obsMudou) AplicarObs();
        PngTube.Aplicar(nova.PngTube, nova.Personagem);
        ConfiguracaoMudou?.Invoke();
        RitmoMudou?.Invoke();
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
        if (perfil?.Id != Sessao.Perfil?.Id)
        {
            _gravando?.Cancel(); // a gravação em andamento é da voz de quem saiu
            // As palavras do personagem continuam na lista; falta só a voz de quem chegou.
            if (perfil is not null) Completar(perfil, PngTube.Palavras(perfil.Nome));
        }
        await Task.Run(() => Sessao.UsarPerfil(perfil));
        Mudar(Configuracao with { Perfil = perfil?.Id });
        PerfilMudou?.Invoke();
    }

    private void Completar(Perfil perfil, IReadOnlyList<string> palavras)
    {
        try
        {
            var ha = Banco.Itens(perfil.Id).Where(i => i.Tipo == TipoDeItem.Palavra).Select(i => i.Texto).ToHashSet(StringComparer.CurrentCultureIgnoreCase);
            foreach (var p in palavras.Where(p => !ha.Contains(p))) Banco.CriarItem(perfil.Id, TipoDeItem.Palavra, p);
        }
        catch (ErroDoBancoException)
        {
            // Perfil cheio ou disco sem espaço: trocar de perfil não depende disso, e as telas dizem o que falta.
        }
    }

    /// <summary>
    /// Muda o nome ou o som de uma palavra. Os comandos do OBS e dos personagens passam a
    /// esperar a nova.
    /// </summary>
    /// <returns>O que não pôde acompanhar; vazio se está tudo certo.</returns>
    public async Task<string> RenomearPalavra(Item antiga, string texto, string? pronuncia)
    {
        var perfil = Banco.Perfis().Single(p => p.Id == antiga.Perfil);
        var nova = Banco.EditarItem(antiga, texto, pronuncia);
        IReadOnlyList<string> falhas = [];
        if (nova.Texto != antiga.Texto)
        {
            if (Configuracao.Obs.Acoes.Any(a => a.Vale(antiga)))
                MudarObs(Configuracao.Obs with { Acoes = [.. Configuracao.Obs.Acoes.Select(a => a.Vale(antiga) ? a with { Palavra = nova.Texto } : a)] });
            if (antiga.Tipo == TipoDeItem.Palavra) falhas = PngTube.RenomearPalavra(antiga.Texto, nova.Texto, perfil.Nome);
        }
        await Atualizar(nova);
        return Falhas(falhas);
    }

    /// <inheritdoc cref="RenomearPalavra"/>
    public async Task<string> RenomearPerfil(Perfil perfil, string nome)
    {
        Banco.RenomearPerfil(perfil.Id, nome);
        var novo = Banco.Perfis().Single(p => p.Id == perfil.Id);
        var falhas = PngTube.RenomearPerfil(perfil.Nome, novo.Nome);
        if (Sessao.Perfil?.Id == perfil.Id) await UsarPerfil(novo);
        return Falhas(falhas);
    }

    private static string Falhas(IReadOnlyList<string> personagens) => personagens.Count == 0 ? ""
        : $"O nome mudou, mas não consegui atualizar estes personagens: {string.Join(", ", personagens)}. Abra cada um e escolha a palavra ou o perfil de novo.";

    /// <summary>Leva ao motor uma mudança em um item, sem travar a janela.</summary>
    public async Task Atualizar(Item item)
    {
        await Task.Run(() => Sessao.Atualizar(item));
        PerfilMudou?.Invoke();
    }

    /// <summary>Volta o perfil em uso a um treino anterior.</summary>
    public async Task Restaurar(VersaoDoTreino versao)
    {
        await Task.Run(() => Sessao.Restaurar(versao));
        PerfilMudou?.Invoke();
    }

    /// <summary>Liga o microfone escolhido.</summary>
    public void Iniciar()
    {
        MicrofoneDispensado = false;
        Sessao.Iniciar(Configuracao.Microfone);
    }

    /// <summary>A pessoa desligou o microfone: nada volta a ligá-lo sozinho até ela pedir.</summary>
    public void Parar()
    {
        MicrofoneDispensado = true;
        Sessao.Encerrar();
    }

    public bool MicrofoneDispensado { get; private set; }

    /// <summary>
    /// Liga o microfone se for preciso e grava uma amostra do item, contando o andamento em
    /// <paramref name="dizer"/>, com a cor da frase.
    /// </summary>
    public async Task Gravar(Item item, CancellationToken cancelar, Action<string, string> dizer)
    {
        var pausado = false;
        try
        {
            pausado = await AbrirParaGravar();
            dizer("Ouvindo. Fale e espere um instante em silêncio.", "Texto");
            var audio = await Sessao.Gravar(cancelar);
            dizer("Conferindo a gravação.", "Texto");
            var avaliacao = await Task.Run(() => Sessao.Adicionar(item, audio));
            Array.Clear(audio);
            if (avaliacao.Amostra is null)
            {
                dizer(Textos.Problema(avaliacao.Problemas), "Amarelo");
                return;
            }
            await Atualizar(item);
            if (avaliacao.Separada.Length == 0) dizer("Amostra guardada.", "Verde");
            else dizer($"{avaliacao.Separada} Ela ficou fora do treino. Grave de novo ou, se estiver certa, clique em Usar na tela Treinamento.", "Amarelo");
        }
        catch (OperationCanceledException)
        {
            dizer("Gravação cancelada.", "Texto");
        }
        catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException or InvalidOperationException)
        {
            dizer(erro.Message, "Vermelho");
        }
        finally
        {
            if (pausado) Sessao.Pausar(true);
        }
    }

    /// <summary>
    /// Deixa o microfone pronto para gravar. Gravar não é pedir para ele ficar ligado: quem o
    /// tinha desligado ou pausado encontra tudo como estava.
    /// </summary>
    /// <returns>Se estava pausado, para pausar de novo depois.</returns>
    private async Task<bool> AbrirParaGravar()
    {
        if (!Sessao.Ligada) await Task.Run(() => Sessao.Iniciar(Configuracao.Microfone)); // abrir o microfone pode demorar
        if (!Sessao.Pausada) return false;
        Sessao.Pausar(false);
        return true;
    }

    private CancellationTokenSource? _gravando;

    /// <summary>
    /// Um toque grava até a palavra ter <paramref name="meta"/> amostras boas, uma depois da
    /// outra. Parar no meio guarda as que já foram feitas.
    /// </summary>
    public async Task GravarVarias(Item item, int meta, CancellationToken cancelar, Action<string, string> dizer)
    {
        using var parar = CancellationTokenSource.CreateLinkedTokenSource(cancelar);
        _gravando = parar;
        var (guardadas, pausado) = (0, false);
        var fim = ("Gravação cancelada.", "Texto");
        try
        {
            pausado = await AbrirParaGravar();
            var boas = Banco.Amostras(item.Id).Count(a => a.EmUso);
            var r = await GravacaoSeguida.Fazer(boas, meta, () => Sessao.Gravar(parar.Token), async audio =>
            {
                var a = await Task.Run(() => Sessao.Adicionar(item, audio));
                if (a.Amostra is not null) guardadas++;
                return a;
            }, p =>
            {
                var conta = p.Meta > boas + 1 ? $" ({p.Numero} de {p.Meta})" : "";
                if (p.Anterior is null) dizer($"Diga “{item.Texto}” e espere um instante em silêncio{conta}.", "Texto");
                else if (GravacaoSeguida.Boa(p.Anterior)) dizer($"Guardada. Diga “{item.Texto}” de novo{conta}.", "Verde");
                else dizer($"{Textos.Recusa(p.Anterior)} Diga “{item.Texto}” de novo{conta}.", "Amarelo");
            });
            fim = r.Ultima is { } ruim ? ($"{Textos.Recusa(ruim)} Parei depois de {GravacaoSeguida.MaximoDeRuins} tentativas. Toque em gravar para continuar.", "Amarelo")
                : (r.Guardadas == 1 ? "Gravação guardada." : $"Pronto, {r.Guardadas} gravações guardadas.", "Verde");
        }
        catch (OperationCanceledException)
        {
            if (guardadas > 0) fim = ("Parei. O que você já gravou ficou guardado.", "Texto");
        }
        catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException or InvalidOperationException)
        {
            fim = (erro.Message, "Vermelho");
        }
        finally
        {
            if (ReferenceEquals(_gravando, parar)) _gravando = null;
            if (pausado) Sessao.Pausar(true);
        }
        try
        {
            // O modelo aprende com todas de uma vez, e elas formam uma versão só do treino.
            if (guardadas > 0) await Atualizar(item);
        }
        catch (Exception erro) when (erro is ErroDoMotorException or ErroDoBancoException or InvalidOperationException)
        {
            fim = (erro.Message, "Vermelho");
        }
        dizer(fim.Item1, fim.Item2);
    }

    // --- O plugin do OBS ---

    private readonly PluginDoObs _plugin = new(Path.Combine(AppContext.BaseDirectory, "obs", "vozcore-obs.dll"), PluginDoObs.PastaPadrao);
    private (DateTime Quando, EstadoDoPlugin Estado) _lido;

    /// <summary>Esta cópia do VozCore trouxe o plugin.</summary>
    public bool TemPlugin => _plugin.Disponivel;

    /// <summary>Comparar os arquivos custa uma leitura do disco; por isso o resultado vale por 2 s.</summary>
    public EstadoDoPlugin EstadoDoPlugin()
    {
        if (DateTime.Now - _lido.Quando < TimeSpan.FromSeconds(2)) return _lido.Estado;
        try
        {
            _lido = (DateTime.Now, ObsInstalado.Achar() is { } obs ? _plugin.Estado(obs.Versao) : Nucleo.EstadoDoPlugin.NaoInstalado);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            _lido.Quando = DateTime.Now; // alguém está trocando o arquivo agora
        }
        return _lido.Estado;
    }

    public void InstalarPlugin(Window? janela) => MexerNoPlugin(janela, "Não consegui instalar o plugin", () => _plugin.Instalar(ObsInstalado.Achar()!.Versao));
    public void RemoverPlugin(Window? janela) => MexerNoPlugin(janela, "Não consegui remover o plugin", _plugin.Remover);

    private void MexerNoPlugin(Window? janela, string titulo, Action fazer)
    {
        try
        {
            fazer();
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            // Uma DLL em uso dá "acesso negado" ao ser trocada.
            Dialogo.Avisar(janela, titulo, "Feche o OBS e tente de novo. Se continuar, abra o VozCore como administrador só para isto.");
        }
        _lido = default;
    }

    public void Dispose()
    {
        Sessao.Dispose();
        Servidor.Dispose();
        Obs.Dispose();
        PngTube.Dispose();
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

    /// <summary>Por que não há som e o que a pessoa pode fazer; vazio se está tudo certo.</summary>
    /// <param name="calado">Há segundos o microfone só entrega silêncio total.</param>
    public static string Ajuda(SessaoDeVoz sessao, Captura c, bool calado)
    {
        if (!sessao.Ligada) return "";
        if (c.Estado == EstadoDaCaptura.Ativa && calado)
            return "O microfone está ligado, mas não chega nenhum som. Veja se ele tem um botão de mudo e se o volume dele está aberto nas configurações de som do Windows.";
        if (c.Estado != EstadoDaCaptura.Reconectando) return "";
        return (uint)c.UltimoErro switch
        {
            0x80070005 => "O Windows está bloqueando o microfone. Abra Configurações, Privacidade, Microfone e permita o acesso dos aplicativos da área de trabalho.",
            0x8889000A => "Outro programa pegou o microfone só para ele. Feche esse programa, ou desligue o modo exclusivo nas propriedades do microfone.",
            0x80070490 => "Nenhum microfone encontrado. Conecte um; o VozCore continua sozinho quando ele aparecer.",
            0x88890008 => "Este microfone usa um formato que o Windows não consegue converter. Escolha outro formato nas propriedades dele, na aba Avançado.",
            0x88890010 => "O serviço de áudio do Windows parou. Se não voltar em um minuto, reinicie o computador.",
            _ => "O microfone foi desconectado ou parou de responder. Confira o cabo; o VozCore continua sozinho quando ele voltar.",
        };
    }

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

    /// <summary>Por que esta gravação não contou.</summary>
    public static string Recusa(Avaliacao a) => a.Amostra is null ? Problema(a.Problemas) : $"{a.Separada} Ela ficou fora do treino.";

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
