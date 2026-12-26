using VozCore.Nucleo;

namespace VozCore.App.PngTube;

/// <summary>As palavras do perfil de voz em uso, para as telas que ligam uma palavra ao personagem.</summary>
internal sealed class PalavrasDoPerfil(Contexto contexto)
{
    /// <summary>Com quantas gravações o programa começa a reconhecer bem.</summary>
    public const int Sugeridas = 5;

    private Dictionary<string, Item> _itens = new(StringComparer.CurrentCultureIgnoreCase);

    public IReadOnlyCollection<Item> Itens => _itens.Values;
    public Item? Achar(string palavra) => _itens.GetValueOrDefault(palavra);
    public bool Tem(string palavra) => _itens.ContainsKey(palavra);

    public void Ler()
    {
        try
        {
            var itens = contexto.Sessao.Perfil is { } perfil ? contexto.Banco.Itens(perfil.Id).Where(i => i.Tipo == TipoDeItem.Palavra) : [];
            _itens = new(StringComparer.CurrentCultureIgnoreCase);
            foreach (var i in itens) _itens[i.Texto] = i;
        }
        catch (ErroDoBancoException)
        {
            // A tela Perfis explica o que houve.
        }
    }

    /// <summary>Garante um perfil em uso com estas palavras. Devolve o que deu errado, ou nulo.</summary>
    public async Task<string?> Cadastrar(IEnumerable<string> palavras)
    {
        try
        {
            if (contexto.Sessao.Perfil is null) await contexto.UsarPerfil(contexto.Banco.Perfis().FirstOrDefault() ?? contexto.Banco.CriarPerfil("Minha voz"));
            Ler();
            foreach (var p in palavras.Where(p => !Tem(p)).ToList()) await contexto.Atualizar(contexto.Banco.CriarItem(contexto.Sessao.Perfil!.Id, TipoDeItem.Palavra, p));
            Ler();
            return null;
        }
        catch (Exception erro) when (erro is ErroDoBancoException or ErroDoMotorException)
        {
            return erro.Message;
        }
    }

    /// <summary>Se dá para dizer esta palavra e ser entendido, com a cor da frase.</summary>
    public (string Frase, string Cor) Treino(string palavra) => Achar(palavra) switch
    {
        null => ("Fora do seu perfil de voz: ainda não será ouvida.", "Amarelo"),
        { Amostras: 0 } => ($"Falta gravar a sua voz. Grave {Sugeridas} vezes.", "Amarelo"),
        { Amostras: < Sugeridas } i => ($"{i.Amostras} de {Sugeridas} gravações da sua voz.", "Texto"),
        var i => ($"{i.Amostras} gravações da sua voz.", "Verde"),
    };

    /// <summary>A última palavra ouvida, e se ela valeu.</summary>
    public static string Ouvida(Contexto contexto, Painel? painel)
    {
        if (!contexto.Sessao.Ligada) return "O microfone está desligado. As palavras só funcionam com ele ligado.";
        if (painel?.UltimaOuvida is not { } u) return "Nenhuma palavra ouvida ainda. Diga uma das suas.";
        var certeza = $"“{u.Palavra.Texto}” às {u.Palavra.Hora:HH:mm:ss}, com {u.Palavra.Confianca:P0} de certeza";
        return u.Aceita || (u.Sozinha && u.Palavra.Confianca >= SessaoDeVoz.MinimaSozinha) ? $"Ouvi {certeza}."
            : $"Ouvi algo parecido com {certeza}: só vale nos comandos que aceitam menos do que isso. Grave mais a sua voz, ou diga com uma pausa antes e depois.";
    }
}

/// <summary>Liga o microfone sozinho nas telas do personagem, a menos que a pessoa o tenha desligado.</summary>
internal sealed class MicrofoneDoPersonagem(Contexto contexto)
{
    private bool _tentou;
    private string _erro = "";

    public bool Ligando { get; private set; }

    /// <summary>A tela apareceu ou sumiu: a próxima passada pode tentar de novo.</summary>
    public void Recomecar() => _tentou = false;

    public void Alternar()
    {
        if (contexto.Sessao.Ligada) contexto.Parar();
        else Ligar();
    }

    /// <summary>Liga se for o caso e diz como está.</summary>
    /// <param name="tem">Há um personagem aberto.</param>
    public string Passar(Painel painel, bool tem)
    {
        var ligado = contexto.Sessao.Ligada;
        if (tem && !ligado && !_tentou && !contexto.MicrofoneDispensado && contexto.Configuracao.Personagem.LigarMicrofone)
        {
            _tentou = true;
            Ligar();
        }
        return ligado ? painel.Captura.Estado == EstadoDaCaptura.Pausada ? "Microfone pausado" : painel.Ultimo.Voz ? "Ouvindo a sua voz" : "Microfone ligado"
            : Ligando ? "Ligando o microfone" : _erro.Length > 0 ? _erro : "Microfone desligado";
    }

    private async void Ligar()
    {
        if (Ligando) return;
        Ligando = true;
        try
        {
            await Task.Run(contexto.Iniciar); // abrir o microfone pode demorar
            _erro = "";
        }
        catch (ErroDoMotorException erro)
        {
            _erro = erro.Message;
        }
        finally
        {
            Ligando = false;
        }
    }
}
