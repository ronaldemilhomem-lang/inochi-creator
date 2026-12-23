using System.IO.Pipes;
using System.Net;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Text;
using System.Text.Json.Nodes;
using VozCore.Nucleo;
using Xunit;

namespace VozCore.Testes;

public class TestesDoObs
{
    private static readonly TimeSpan Limite = TimeSpan.FromSeconds(10);

    private static Leitura Fala(params string[] palavras) => new(
        [.. Enumerable.Range(0, 3).Select(i => new Quadro((ulong)i, -20.04f, -10, 0, 0, true, false, null, new Analise(0, 0, 142.26f, 1, 0,
            [], [], 0, 0, 0, 0, Entonacao.Subindo, Som.Vozeado, 0, false, 0, new float[128]), Fonema.Todos.Single(f => f.Simbolo == "ʃ")))],
        [], [.. palavras.Select((p, i) => (new PalavraOuvida((uint)i + 1, 0, 300, 0.8f, null), new Item(i + 1, 1, TipoDeItem.Palavra, p, p, 0)))]);

    private static async Task Ate(Func<bool> condicao)
    {
        for (var i = 0; i < 500 && !condicao(); i++) await Task.Delay(20);
        Assert.True(condicao());
    }

    [Fact]
    public async Task ConexaoLocalEntregaSoOQueFoiEscolhido()
    {
        var nome = "VozCoreTeste" + Guid.NewGuid().ToString("N")[..8];
        using var servidor = new ServidorLocal(nome);
        servidor.Aplicar(new() { EnviarDados = true, Frequencia = false, Palavras = true });
        using var cliente = new NamedPipeClientStream(".", nome, PipeDirection.In, PipeOptions.Asynchronous);
        await cliente.ConnectAsync(5000);
        using var leitor = new StreamReader(cliente, Encoding.UTF8);
        async Task<JsonNode> Ler(string tipo)
        {
            while (true)
            {
                var m = JsonNode.Parse((await leitor.ReadLineAsync().WaitAsync(Limite))!)!;
                if ((string)m["tipo"]! == tipo) return m;
            }
        }
        Assert.Equal(1, (int)(await Ler("ola"))["formato"]!);
        await Ate(() => servidor.Clientes == 1);
        servidor.Publicar(Fala("começar"));
        var voz = await Ler("voz");
        Assert.Equal((true, -20.0, "subindo", "ʃ"), ((bool)voz["falando"]!, (double)voz["volume"]!, (string)voz["entonacao"]!, (string)voz["fonema"]!));
        Assert.Null(voz["frequencia"]);
        Assert.Equal("começar", (string)(await Ler("palavra"))["palavra"]!);
        await Ler("vivo");

        // Um segundo programa entra; o primeiro sai e é percebido.
        using var outro = new NamedPipeClientStream(".", nome, PipeDirection.In, PipeOptions.Asynchronous);
        await outro.ConnectAsync(5000);
        await Ate(() => servidor.Clientes == 2);
        cliente.Dispose();
        await Ate(() => servidor.Clientes == 1);
        // Quem não lê nada não trava quem publica.
        var relogio = System.Diagnostics.Stopwatch.StartNew();
        for (var i = 0; i < 20000; i++) servidor.Publicar(Fala());
        Assert.True(relogio.Elapsed < TimeSpan.FromSeconds(5));
        servidor.Aplicar(new());
        Assert.False(servidor.Ligado);
        servidor.Aplicar(new() { EnviarDados = true });
        using var volta = new NamedPipeClientStream(".", nome, PipeDirection.In);
        await volta.ConnectAsync(5000);
    }

    [Fact]
    public void PluginVaiParaOLugarDeCadaVersao()
    {
        var pasta = Directory.CreateTempSubdirectory().FullName;
        var origem = Path.Combine(pasta, "origem.dll");
        File.WriteAllText(origem, "1");
        var plugin = new PluginDoObs(origem, Path.Combine(pasta, "plugins"));
        Version v32 = new(32, 1), v33 = new(33, 0, 1);
        Assert.Equal(EstadoDoPlugin.NaoInstalado, plugin.Estado(v32));
        plugin.Instalar(v32);
        Assert.Equal((EstadoDoPlugin.Instalado, EstadoDoPlugin.Desatualizado), (plugin.Estado(v32), plugin.Estado(v33)));
        plugin.Instalar(v33);
        Assert.Equal(EstadoDoPlugin.Instalado, plugin.Estado(v33));
        Assert.Single(Directory.GetFiles(Path.Combine(pasta, "plugins"), "*.dll", SearchOption.AllDirectories));
        File.WriteAllText(origem, "2");
        Assert.Equal(EstadoDoPlugin.Desatualizado, plugin.Estado(v33));
        plugin.Remover();
        Assert.Equal(EstadoDoPlugin.NaoInstalado, plugin.Estado(v33));
        Directory.Delete(pasta, true);
    }

    /// <summary>O mínimo do OBS WebSocket para conferir o protocolo. O OBS de verdade é testado à parte.</summary>
    private sealed class ObsDeMentira : IDisposable
    {
        private readonly HttpListener _escuta = new();
        public readonly List<JsonNode> Pedidos = [];
        public WebSocket? Conexao;
        /// <summary>Quantos pedidos ainda recebem "não estou pronto", como no OBS abrindo.</summary>
        public int Abrindo = 2;
        public int Porta { get; }

        public ObsDeMentira(int porta)
        {
            Porta = porta;
            _escuta.Prefixes.Add($"http://127.0.0.1:{porta}/");
            _escuta.Start();
            _ = Atender();
        }

        public static int PortaLivre()
        {
            using var t = new TcpListener(IPAddress.Loopback, 0);
            t.Start();
            return ((IPEndPoint)t.LocalEndpoint).Port;
        }

        private async Task Atender()
        {
            try
            {
                while (true)
                {
                    var c = (await (await _escuta.GetContextAsync()).AcceptWebSocketAsync("obswebsocket.json")).WebSocket;
                    // Valores do exemplo na documentação do protocolo, com a senha "supersecretpassword".
                    await Enviar(c, """{"op":0,"d":{"rpcVersion":1,"authentication":{"challenge":"+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY=","salt":"lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI="}}}""");
                    var eu = await Ler(c);
                    if ((string?)eu?["d"]?["authentication"] != "1Ct943GAT+6YQUUX47Ia/ncufilbe6+oD6lY+5kaCu4=")
                    {
                        await c.CloseAsync((WebSocketCloseStatus)4009, "Authentication failed.", default);
                        continue;
                    }
                    await Enviar(c, """{"op":2,"d":{"negotiatedRpcVersion":1}}""");
                    Conexao = c;
                    _ = Responder(c);
                }
            }
            catch (Exception) when (!_escuta.IsListening) { }
        }

        private async Task Responder(WebSocket c)
        {
            try
            {
                while (await Ler(c) is { } m)
                {
                    lock (Pedidos) Pedidos.Add(m["d"]!);
                    var tipo = (string)m["d"]!["requestType"]!;
                    var pronto = Interlocked.Decrement(ref Abrindo) < 0;
                    var existe = pronto && (string?)m["d"]!["requestData"]?["sceneName"] != "Nenhuma";
                    var dados = tipo switch
                    {
                        "GetVersion" => """{"obsVersion":"99.0"}""", "GetSceneItemId" => """{"sceneItemId":7}""",
                        "GetRecordStatus" => """{"outputActive":true}""", "GetSceneItemEnabled" => """{"sceneItemEnabled":true}""", _ => "{}",
                    };
                    await Enviar(c, $$$"""{"op":7,"d":{"requestType":"{{{tipo}}}","requestId":"{{{m["d"]!["requestId"]}}}","requestStatus":{"result":{{{(existe ? "true" : "false")}}},"code":{{{(existe ? 100 : pronto ? 600 : 207)}}}},"responseData":{{{dados}}}}}""");
                }
            }
            catch (WebSocketException) { }
        }

        private static Task Enviar(WebSocket c, string t) => c.SendAsync(Encoding.UTF8.GetBytes(t), WebSocketMessageType.Text, true, default);

        private static async Task<JsonNode?> Ler(WebSocket c)
        {
            var lote = new byte[65536];
            var r = await c.ReceiveAsync(lote, default);
            return r.MessageType == WebSocketMessageType.Close ? null : JsonNode.Parse(lote.AsSpan(0, r.Count));
        }

        public JsonNode? Achar(string tipo)
        {
            lock (Pedidos) return Pedidos.LastOrDefault(p => (string)p["requestType"]! == tipo)?["requestData"];
        }

        public void Dispose()
        {
            Conexao?.Abort();
            _escuta.Close();
        }
    }

    [Fact]
    public async Task ComandosReconexaoESenha()
    {
        var opcoes = new OpcoesDoObs
        {
            Comandos = true, Porta = ObsDeMentira.PortaLivre(), FonteDeTexto = "Legenda", ModeloDeTexto = "{estado} {fonema} {palavra} {volume} {tom}",
            Acoes = [new(1, TipoDeAcao.TrocarCena, "Jogo"), new(2, TipoDeAcao.MostrarOuEsconder, "Jogo", "Câmera")],
        };
        using var cliente = new ClienteDoObs();
        cliente.Aplicar(opcoes, "supersecretpassword");
        await Assert.ThrowsAsync<ErroDoObsException>(cliente.Cenas); // o OBS ainda está fechado
        using (var obs = new ObsDeMentira(opcoes.Porta))
        {
            await Ate(() => cliente.Versao == "99.0");
            cliente.Publicar(Fala("um", "dois"));
            cliente.Publicar(Fala("um", "dois")); // repetida logo em seguida: não conta
            await Ate(() => cliente.AcoesFeitas == 2);
            Assert.Equal("Jogo", (string?)obs.Achar("SetCurrentProgramScene")?["sceneName"]);
            Assert.Equal((7, false), ((int)obs.Achar("SetSceneItemEnabled")!["sceneItemId"]!, (bool)obs.Achar("SetSceneItemEnabled")!["sceneItemEnabled"]!));
            await Ate(() => obs.Achar("SetInputSettings") is not null);
            Assert.Equal("Falando /ʃ/ dois -20 dB 142 Hz", (string?)obs.Achar("SetInputSettings")!["inputSettings"]!["text"]);
            Assert.False(await cliente.Fazer(new(1, TipoDeAcao.TrocarCena, "Nenhuma")));
            Assert.Contains("não encontrou “Nenhuma”", cliente.UltimoErro);
        }
        await Ate(() => cliente.Estado == EstadoDoObs.Procurando);
        using (new ObsDeMentira(opcoes.Porta))
        {
            await Ate(() => cliente.Estado == EstadoDoObs.Conectado);
            cliente.Aplicar(opcoes, "errada");
            await Ate(() => cliente.Estado == EstadoDoObs.SenhaErrada);
        }
        cliente.Aplicar(new(), "");
        Assert.Equal(EstadoDoObs.Desligado, cliente.Estado);
    }

    [Fact]
    public async Task RespostasEstranhasOrdemEPalavraTrocada()
    {
        var opcoes = new OpcoesDoObs
        {
            Comandos = true, Porta = ObsDeMentira.PortaLivre(),
            Acoes =
            [
                new(1, TipoDeAcao.MostrarOuEsconder, "Jogo", "Câmera", "um"), new(1, TipoDeAcao.TrocarCena, "Jogo", "", "um"),
                new(1, TipoDeAcao.IniciarGravacao), new(2, TipoDeAcao.SalvarReplay, "", "", "outra palavra"),
            ],
        };
        using var obs = new ObsDeMentira(opcoes.Porta) { Abrindo = 0 };
        using var cliente = new ClienteDoObs();
        cliente.Aplicar(opcoes, "supersecretpassword");
        await Ate(() => cliente.Estado == EstadoDoObs.Conectado);
        // A resposta vem sem a lista de cenas.
        Assert.Contains("não entende", (await Assert.ThrowsAsync<ErroDoObsException>(cliente.Cenas)).Message);
        cliente.Publicar(Fala("um", "dois"));
        await Ate(() => cliente.AcoesFeitas == 3);
        string[] tipos;
        lock (obs.Pedidos) tipos = [.. obs.Pedidos.Select(p => (string)p["requestType"]!)];
        // Os comandos de uma palavra saem na ordem da lista, um depois do outro.
        Assert.Equal(["GetSceneItemId", "GetSceneItemEnabled", "SetSceneItemEnabled", "SetCurrentProgramScene", "StartRecord", "GetRecordStatus", "GetRecordStatus"], tipos[^7..]);
        Assert.DoesNotContain("SaveReplayBuffer", tipos); // o número 2 agora é de outra palavra
        foreach (var lixo in new[] { "[1,2]", "{\"op\":\"sete\"}", "{\"op\":7,\"d\":{\"requestId\":5}}", "não é json" })
        {
            await obs.Conexao!.SendAsync(Encoding.UTF8.GetBytes(lixo), WebSocketMessageType.Text, true, default);
            await Task.Delay(100);
            await Ate(() => cliente.Estado == EstadoDoObs.Conectado); // cai e volta, sem parar de vez
        }
    }
}
