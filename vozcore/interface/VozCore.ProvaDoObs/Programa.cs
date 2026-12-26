// Abre um OBS Studio de verdade, passa uma frase gravada pelo motor e confere o
// plugin, os comandos por palavra e as reconexões. Uso:
//   VozCore.ProvaDoObs <obs> <pasta de configuração do OBS> <frase.wav> <saída> [--minutos N] [--transmitir rtmp://...] [opções do OBS]
// Com --minutos, grava com o x264 enquanto o VozCore ouve a frase sem parar, no ritmo real.
// Com --transmitir, também transmite para esse endereço: use um servidor deste computador.
// A pasta de configuração é alterada: use uma só para o teste, com o plugin já instalado.
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using VozCore.Nucleo;

if (args.Length < 4)
{
    Console.Error.WriteLine("Uso: VozCore.ProvaDoObs <obs> <configuração do OBS> <frase.wav> <saída> [opções do OBS]");
    return 2;
}
string? Opcao(string nome)
{
    var i = Array.IndexOf(args, nome);
    if (i < 0) return null;
    var valor = args[i + 1];
    args = [.. args[..i], .. args[(i + 2)..]];
    return valor;
}
var minutos = double.Parse(Opcao("--minutos") ?? "0", System.Globalization.CultureInfo.InvariantCulture);
var endereco = Opcao("--transmitir");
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
// Gravação e transmissão codificadas pelo processador, com o x264.
var perfilDoObs = Directory.CreateDirectory(Path.Combine(configuracao, "basic", "profiles", "Prova")).FullName;
File.WriteAllText(Path.Combine(perfilDoObs, "basic.ini"), "[General]\nName=Prova\n[Output]\nMode=Simple\n"
    + $"[SimpleOutput]\nRecQuality=Small\nRecEncoder=x264\nStreamEncoder=x264\nFilePath={saida.Replace('\\', '/')}\n");
foreach (var ini in new[] { "global.ini", "user.ini" })
    File.WriteAllText(Path.Combine(configuracao, ini), "[General]\nFirstRun=true\nLastVersion=553648128\nEnableAutoUpdates=false\n[Basic]\nProfile=Prova\nProfileDir=Prova\n"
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
using var personagem = new ProvaDoPersonagem(cliente, (o_que, certo, detalhe) => Conferir(o_que, certo, detalhe));
sessao.Leu += personagem.Publicar;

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

    // Antes da frase com comandos, porque eles trocam de cena.
    cliente.Aplicar(opcoes with { Comandos = true, Acoes = [] }, senha);
    await Esperar(() => cliente.Estado == EstadoDoObs.Conectado, 10);
    await personagem.Rodar(sessao, LerWav(frase), CenaDaFala, saida);
    cliente.Aplicar(opcoes, senha);
    await Esperar(() => cliente.Estado == EstadoDoObs.Conectado, 10);
    lock (palavras) palavras.Clear();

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

    if (minutos > 0) await GravarMuito();
    await Congelar();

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

// Vídeo codificado pelo processador, na mesma máquina e ao mesmo tempo que a análise.
async Task GravarMuito()
{
    await cliente.Pedir("SetCurrentProgramScene", new() { ["sceneName"] = CenaDaFala });
    if (endereco is not null)
    {
        await cliente.Pedir("SetStreamServiceSettings", new()
        {
            ["streamServiceType"] = "rtmp_custom", ["streamServiceSettings"] = new JsonObject { ["server"] = endereco, ["key"] = "prova" },
        });
        await cliente.Pedir("StartStream");
    }
    // Uma palavra da frase troca a cena: o personagem está nas duas, como faria quem transmite.
    await cliente.Pedir("CreateSceneItem", new() { ["sceneName"] = CenaDaPalavra, ["sourceName"] = ProvaDoPersonagem.Fonte });
    var enviadas = personagem.Enviadas;
    // As palavras da frase continuam dando comandos, como em uma transmissão de verdade.
    cliente.Aplicar(opcoes with { Acoes = [.. opcoes.Acoes.Where(a => a.Tipo != TipoDeAcao.IniciarGravacao)] }, senha);
    Conferir("uma gravação começa logo depois da outra", await cliente.Fazer(new(0, TipoDeAcao.IniciarGravacao)), cliente.UltimoErro);
    var som = LerWav(frase);
    var medidor = new Medidor();
    var (perdas, feitas, frases, completas) = (sessao.Perdas, cliente.AcoesFeitas, 0, 0);
    var relogio = Stopwatch.StartNew();
    var quedas = 0;
    var maiorAtraso = 0.0;
    while (relogio.Elapsed.TotalMinutes < minutos)
    {
        lock (palavras) palavras.Clear();
        var vez = Stopwatch.StartNew();
        sessao.Reproduzir(som);
        await Esperar(() => !sessao.Ligada, 60);
        maiorAtraso = Math.Max(maiorAtraso, vez.Elapsed.TotalSeconds - som.Length / 16000.0);
        frases++;
        lock (palavras) completas += new[] { "pagamento", "militares", "prefeitura" }.All(palavras.Contains) ? 1 : 0;
        if (cliente.Estado != EstadoDoObs.Conectado || servidor.Clientes != 1) quedas++;
    }
    medidor.Medir();
    var gravacao = await cliente.Pedir("GetRecordStatus");
    var contas = await cliente.Pedir("GetStats");
    double Numero(JsonObject de, string nome) => (double)de[nome]!;
    var gravados = Numero(gravacao, "outputDuration") / 60000;
    Conferir("grava sem parar com o x264", (bool)gravacao["outputActive"]! && Math.Abs(gravados - relogio.Elapsed.TotalMinutes) < 0.05 * minutos + 0.1,
        $"{gravados:0.0} min gravados em {relogio.Elapsed.TotalMinutes:0.0}, {Numero(gravacao, "outputBytes") / 1e6:0.0} MB");
    Conferir("o VozCore ouve tudo durante a gravação", sessao.Perdas == perdas && completas == frases,
        $"{completas} de {frases} frases completas, {sessao.Perdas - perdas} perdas, maior atraso de uma frase {maiorAtraso:0.0} s");
    Conferir("as conexões não caem", quedas == 0, $"{quedas} quedas, {cliente.AcoesFeitas - feitas} comandos feitos");
    if (endereco is not null)
    {
        var t = await cliente.Pedir("GetStreamStatus");
        Conferir("a transmissão continua", (bool)t["outputActive"]! && !(bool)t["outputReconnecting"]!,
            $"{Numero(t, "outputDuration") / 60000:0.0} min, {Numero(t, "outputSkippedFrames"):0} de {Numero(t, "outputTotalFrames"):0} quadros perdidos");
        await cliente.Pedir("StopStream");
    }
    Conferir("o personagem fica no ar durante toda a gravação",
        personagem.NoAr && personagem.Enviadas - enviadas > 20 * 60 * minutos, personagem.Andamento());
    var parou = await cliente.Pedir("StopRecord");
    await Task.Delay(1000);
    var arquivo = new FileInfo((string)parou["outputPath"]!);
    Conferir("o arquivo da gravação ficou inteiro", arquivo.Exists && arquivo.Length > 20_000, $"{arquivo.Length / 1e6:0.0} MB");
    // Uma máquina sem placa de vídeo pode não dar conta do vídeo; isso é do OBS, e só é informado.
    var linha = $"medido: VozCore {medidor.CpuPorCento * Environment.ProcessorCount:0.0}% de um núcleo; OBS {Numero(contas, "cpuUsage") * Environment.ProcessorCount:0}% de um núcleo, "
        + $"{Numero(contas, "activeFps"):0} quadros por segundo, {Numero(contas, "renderSkippedFrames"):0} de {Numero(contas, "renderTotalFrames"):0} atrasados no desenho e "
        + $"{Numero(contas, "outputSkippedFrames"):0} de {Numero(contas, "outputTotalFrames"):0} na codificação";
    resultado.Add(linha);
    Console.WriteLine(linha);
}

// Um OBS travado aceita as conexões, mas não responde a nada.
async Task Congelar()
{
    var perdas = sessao.Perdas;
    Processos.Congelar(obs, true);
    var som = LerWav(frase);
    var relogio = Stopwatch.StartNew();
    var notou = 0.0;
    while (relogio.Elapsed.TotalSeconds < 20)
    {
        lock (palavras) palavras.Clear();
        sessao.Reproduzir(som);
        await Esperar(() => !sessao.Ligada, 30);
        if (notou == 0 && cliente.Estado != EstadoDoObs.Conectado) notou = relogio.Elapsed.TotalSeconds;
    }
    bool ouviu;
    lock (palavras) ouviu = palavras.Contains("prefeitura");
    Conferir("com o OBS travado, o motor continua", ouviu && sessao.Perdas == perdas, $"{sessao.Perdas - perdas} perdas em {relogio.Elapsed.TotalSeconds:0} s");
    Conferir("percebe que o OBS travou", notou > 0, $"até {notou:0} s");
    Processos.Congelar(obs, false);
    Conferir("volta quando o OBS destrava", await Esperar(() => cliente.Estado == EstadoDoObs.Conectado && servidor.Clientes == 1, 30));
    cliente.Aplicar(opcoes, senha);
}

static float[] LerWav(string arquivo)
{
    var bytes = File.ReadAllBytes(arquivo);
    var x = new float[(bytes.Length - 44) / 2];
    for (var i = 0; i < x.Length; i++) x[i] = BitConverter.ToInt16(bytes, 44 + i * 2) / 32768f;
    return x;
}

internal static partial class Processos
{
    /// <summary>Para o processo inteiro, como faz um programa que travou.</summary>
    public static void Congelar(Process p, bool sim)
    {
        if (OperatingSystem.IsWindows()) _ = sim ? NtSuspendProcess(p.Handle) : NtResumeProcess(p.Handle);
        else _ = kill(p.Id, sim ? 19 : 18); // SIGSTOP e SIGCONT
    }

    [LibraryImport("ntdll.dll")]
    private static partial int NtSuspendProcess(nint processo);

    [LibraryImport("ntdll.dll")]
    private static partial int NtResumeProcess(nint processo);

    [LibraryImport("libc")]
    private static partial int kill(int processo, int sinal);
}

/// <summary>O banco desta prova é descartável e não tem a voz de ninguém.</summary>
