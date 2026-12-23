// Abre um OBS Studio de verdade, passa uma frase gravada pelo motor e confere o
// plugin, os comandos por palavra e as reconexões. Uso:
//   VozCore.ProvaDoObs <obs> <pasta de configuração do OBS> <frase.wav> <saída> [opções do OBS]
// A pasta de configuração é alterada: use uma só para o teste, com o plugin já instalado.
using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using VozCore.Nucleo;

if (args.Length < 4)
{
    Console.Error.WriteLine("Uso: VozCore.ProvaDoObs <obs> <configuração do OBS> <frase.wav> <saída> [opções do OBS]");
    return 2;
}
var (programa, configuracao, frase, saida) = (Path.GetFullPath(args[0]), Path.GetFullPath(args[1]), args[2], Path.GetFullPath(args[3]));
const int Porta = 4466;
const string Fonte = "Indicador", Legenda = "Legenda", CenaDaFala = "Conversa", CenaDaPalavra = "Prefeitura";
var senha = Convert.ToHexString(RandomNumberGenerator.GetBytes(12));
Directory.CreateDirectory(saida);
var resultado = new List<string>();
var falhas = 0;

void Conferir(string o_que, bool certo, string detalhe = "")
{
    falhas += certo ? 0 : 1;
    var linha = $"{(certo ? "certo" : "FALHOU")}: {o_que}{(detalhe.Length > 0 ? $" ({detalhe})" : "")}";
    resultado.Add(linha);
    Console.WriteLine(linha);
}

async Task<bool> Esperar(Func<bool> condicao, double segundos)
{
    var relogio = Stopwatch.StartNew();
    while (!condicao() && relogio.Elapsed.TotalSeconds < segundos) await Task.Delay(50);
    return condicao();
}

// --- OBS ---

var pastaDoWebSocket = Path.Combine(configuracao, "plugin_config", "obs-websocket");
Directory.CreateDirectory(pastaDoWebSocket);
File.WriteAllText(Path.Combine(pastaDoWebSocket, "config.json"), new JsonObject
{
    ["alerts_enabled"] = false, ["auth_required"] = true, ["first_load"] = false,
    ["server_enabled"] = true, ["server_password"] = senha, ["server_port"] = Porta,
}.ToJsonString());
foreach (var ini in new[] { "global.ini", "user.ini" })
    File.WriteAllText(Path.Combine(configuracao, ini), "[General]\nFirstRun=true\nLastVersion=553648128\nEnableAutoUpdates=false\n"
        // Até o OBS 30, o WebSocket guardava as opções aqui.
        + $"[OBSWebSocket]\nFirstLoad=false\nServerEnabled=true\nServerPort={Porta}\nAlertsEnabled=false\nAuthRequired=true\nServerPassword={senha}\n");

Process AbrirObs()
{
    // Sobras de um encerramento forçado fariam o OBS perguntar pelo modo de segurança.
    foreach (var sobra in new[] { ".sentinel", "safe_mode" })
    {
        var caminho = Path.Combine(configuracao, sobra);
        if (Directory.Exists(caminho)) Directory.Delete(caminho, true);
        if (File.Exists(caminho)) File.Delete(caminho);
    }
    var inicio = new ProcessStartInfo(programa) { WorkingDirectory = Path.GetDirectoryName(programa)!, UseShellExecute = false };
    foreach (var a in args.Skip(4).Append("--multi").Append("--disable-updater")) inicio.ArgumentList.Add(a);
    return Process.Start(inicio)!;
}

// --- VozCore ---

var dados = Directory.CreateTempSubdirectory("vozcore-prova");
using var banco = new BancoDeVoz(Path.Combine(dados.FullName, "perfis.db"), new SemProtecao());
using var sessao = new SessaoDeVoz(banco, Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
sessao.Aplicar(new Configuracao());
var perfil = banco.CriarPerfil("Prova");
var itens = new[] { "pagamento", "militares", "prefeitura", "computador" }.ToDictionary(p => p, p => banco.CriarItem(perfil.Id, TipoDeItem.Palavra, p).Id);
sessao.UsarPerfil(perfil);
var opcoes = new OpcoesDoObs
{
    EnviarDados = true, Palavras = true, Comandos = true, Porta = Porta, FonteDeTexto = Legenda, ModeloDeTexto = "{estado} {palavra}",
    Acoes =
    [
        new(itens["pagamento"], TipoDeAcao.IniciarGravacao),
        new(itens["militares"], TipoDeAcao.MostrarOuEsconder, CenaDaFala, Legenda),
        new(itens["prefeitura"], TipoDeAcao.TrocarCena, CenaDaPalavra),
        new(itens["computador"], TipoDeAcao.PararGravacao),
    ],
};
using var servidor = new ServidorLocal();
using var cliente = new ClienteDoObs();
var palavras = new List<string>();
sessao.Leu += leitura =>
{
    servidor.Publicar(leitura);
    cliente.Publicar(leitura);
    lock (palavras) palavras.AddRange(leitura.Palavras.Select(p => p.Item.Texto));
};
servidor.Aplicar(opcoes);
cliente.Aplicar(opcoes, senha);

async Task<byte[]> Imagem(string nome)
{
    var r = await cliente.Pedir("GetSourceScreenshot", new() { ["sourceName"] = Fonte, ["imageFormat"] = "png" });
    var png = Convert.FromBase64String(((string)r["imageData"]!).Split(',')[1]);
    await File.WriteAllBytesAsync(Path.Combine(saida, nome + ".png"), png);
    return png;
}

// Sem nada desenhado, o PNG de 520 x 120 fica com menos de 2 KB; com o indicador, passa de 8 KB.
static bool Vazia(byte[] png) => png.Length < 4000;

// Repete a foto até ficar como se espera e devolve em quantos segundos ficou.
async Task<(byte[] Png, double Segundos, bool Certo)> EsperarImagem(string nome, Func<byte[], bool> como)
{
    var relogio = Stopwatch.StartNew();
    while (true)
    {
        var png = await Imagem(nome);
        if (como(png)) return (png, relogio.Elapsed.TotalSeconds, true);
        if (relogio.Elapsed.TotalSeconds > 10) return (png, relogio.Elapsed.TotalSeconds, false);
        await Task.Delay(100);
    }
}

var obs = AbrirObs();
try
{
    Conferir("conecta no OBS com senha", await Esperar(() => cliente.Versao.Length > 0, 60), cliente.Versao);
    if (falhas > 0) return 1;
    // Logo ao abrir, o OBS ainda carrega cenas e plugins e pode levar segundos para
    // responder. A prova começa depois de três respostas seguidas em menos de 0,5 s.
    var abertura = Stopwatch.StartNew();
    for (var rapidas = 0; rapidas < 3 && abertura.Elapsed.TotalSeconds < 90;)
    {
        var pedido = Stopwatch.StartNew();
        try
        {
            await cliente.Cenas();
            rapidas = pedido.ElapsedMilliseconds < 500 ? rapidas + 1 : 0;
        }
        catch (ErroDoObsException)
        {
            rapidas = 0;
        }
        await Task.Delay(300);
    }
    await cliente.Pedir("CreateScene", new() { ["sceneName"] = CenaDaFala });
    await cliente.Pedir("CreateScene", new() { ["sceneName"] = CenaDaPalavra });
    await cliente.Pedir("SetCurrentProgramScene", new() { ["sceneName"] = CenaDaFala });
    await cliente.Pedir("CreateInput", new() { ["sceneName"] = CenaDaFala, ["inputName"] = Fonte, ["inputKind"] = "vozcore_indicador" });
    await cliente.Pedir("CreateInput", new()
    {
        ["sceneName"] = CenaDaFala, ["inputName"] = Legenda, ["inputKind"] = OperatingSystem.IsWindows() ? "text_gdiplus_v3" : "text_ft2_source_v2",
    });
    Conferir("a tela acha cenas e fontes", (await cliente.Cenas()).Contains(CenaDaPalavra)
        && (await cliente.FontesDaCena(CenaDaFala)).Contains(Fonte) && (await cliente.Entradas(true)).SequenceEqual([Legenda]));
    Conferir("o plugin se conecta", await Esperar(() => servidor.Clientes == 1, 10));
    // O texto pode entrar um desenho depois do resto: vale quando a imagem se repete.
    byte[] anterior = [];
    var (silencio, ateAparecer, apareceu) = await EsperarImagem("silencio", png =>
    {
        var parada = !Vazia(png) && png.AsSpan().SequenceEqual(anterior);
        anterior = png;
        return parada;
    });
    Conferir("o plugin aparece", apareceu, $"em {ateAparecer:0.0} s");

    sessao.Reproduzir(LerWav(frase));
    var imagens = new HashSet<string>();
    for (var i = 0; sessao.Ligada; i++)
    {
        imagens.Add(Convert.ToHexString(SHA256.HashData(await Imagem($"fala-{i:00}"))));
        await Task.Delay(200);
    }
    Conferir("a imagem do plugin acompanha a fala", imagens.Count >= 6,
        $"{imagens.Count} imagens diferentes");
    string ouvidas;
    lock (palavras) ouvidas = string.Join(", ", palavras);
    Conferir("as três palavras da frase são ouvidas", new[] { "pagamento", "militares", "prefeitura" }.All(palavras.Contains), ouvidas);
    await Esperar(() => cliente.AcoesFeitas >= 3, 5);
    Conferir("a palavra inicia a gravação", (bool)(await cliente.Pedir("GetRecordStatus"))["outputActive"]!, cliente.UltimoErro);
    var item = (await cliente.Pedir("GetSceneItemId", new() { ["sceneName"] = CenaDaFala, ["sourceName"] = Legenda }))["sceneItemId"]!.DeepClone();
    Conferir("a palavra esconde uma fonte",
        !(bool)(await cliente.Pedir("GetSceneItemEnabled", new() { ["sceneName"] = CenaDaFala, ["sceneItemId"] = item }))["sceneItemEnabled"]!);
    Conferir("a palavra troca a cena", (string?)(await cliente.Pedir("GetCurrentProgramScene"))["currentProgramSceneName"] == CenaDaPalavra);
    var texto = (string?)(await cliente.Pedir("GetInputSettings", new() { ["inputName"] = Legenda }))["inputSettings"]!["text"];
    Conferir("a fonte de texto é escrita", texto is not null && (texto.StartsWith("Falando", StringComparison.Ordinal) || texto.StartsWith("Silêncio", StringComparison.Ordinal)), texto ?? "");
    Conferir("o motor não perde som", sessao.Perdas == 0, $"{sessao.Perdas} perdas");
    Conferir("parar a gravação", await cliente.Fazer(new(0, TipoDeAcao.PararGravacao)), cliente.UltimoErro);
    Conferir("um comando impossível é explicado", !await cliente.Fazer(new(0, TipoDeAcao.TrocarCena, "Nenhuma")), cliente.UltimoErro);

    servidor.Aplicar(opcoes with { EnviarDados = false });
    var (_, ateSumir, sumiu) = await EsperarImagem("vozcore-fechado", Vazia);
    Conferir("o plugin some com o VozCore fechado", sumiu, $"em {ateSumir:0.0} s");
    servidor.Aplicar(opcoes);
    Conferir("o plugin volta sozinho", await Esperar(() => servidor.Clientes == 1, 5));
    var (volta, ateVoltar, voltou) = await EsperarImagem("vozcore-de-volta", png => png.AsSpan().SequenceEqual(silencio));
    Conferir("e mostra o mesmo de antes", voltou, $"em {ateVoltar:0.0} s, {silencio.Length} e {volta.Length} bytes");

    await Task.Delay(1000); // tempo para o OBS guardar a gravação
    obs.Kill(true);
    await obs.WaitForExitAsync();
    Conferir("percebe que o OBS fechou", await Esperar(() => cliente.Estado == EstadoDoObs.Procurando && servidor.Clientes == 0, 5));
    obs = AbrirObs();
    Conferir("reconecta quando o OBS volta", await Esperar(() => cliente.Estado == EstadoDoObs.Conectado, 60));
    cliente.Aplicar(opcoes, "senha errada");
    Conferir("percebe a senha errada", await Esperar(() => cliente.Estado == EstadoDoObs.SenhaErrada, 10));
}
catch (Exception erro) when (erro is ErroDoObsException or InvalidOperationException or IOException)
{
    Conferir("chegar ao fim da prova", false, erro.Message);
}
finally
{
    if (!obs.HasExited) obs.Kill(true);
    File.WriteAllLines(Path.Combine(saida, "resultado.txt"), resultado);
}
return falhas == 0 ? 0 : 1;

static float[] LerWav(string arquivo)
{
    var bytes = File.ReadAllBytes(arquivo);
    var x = new float[(bytes.Length - 44) / 2];
    for (var i = 0; i < x.Length; i++) x[i] = BitConverter.ToInt16(bytes, 44 + i * 2) / 32768f;
    return x;
}

/// <summary>O banco desta prova é descartável e não tem a voz de ninguém.</summary>
internal sealed class SemProtecao : IProtecaoDaChave
{
    public byte[] Fechar(byte[] chave) => chave;
    public byte[] Abrir(byte[] fechada) => fechada;
}
