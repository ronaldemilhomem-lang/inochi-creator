using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.Net.WebSockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VozCore.Nucleo;

public enum EstadoDoObs { Desligado, Procurando, Conectado, SenhaErrada }

public sealed class ErroDoObsException(string mensagem) : Exception(mensagem);

/// <summary>
/// Comandos para o OBS pelo OBS WebSocket (protocolo 5), que já vem no OBS. Só fala com
/// este computador e se conecta de novo sozinho.
/// </summary>
public sealed class ClienteDoObs : IDestino, IDisposable
{
    private const int SenhaRecusada = 4009;
    private static readonly TimeSpan Descanso = TimeSpan.FromSeconds(1.5);
    private static readonly TimeSpan EntreTextos = TimeSpan.FromMilliseconds(100);

    private readonly ConcurrentDictionary<string, TaskCompletionSource<JsonObject>> _pedidos = [];
    private readonly SemaphoreSlim _escrita = new(1);
    private readonly Dictionary<long, long> _ultimaVez = [];
    private OpcoesDoObs _opcoes = new();
    private string _senha = "";
    private CancellationTokenSource? _parar;
    private Task _rodando = Task.CompletedTask;
    private ClientWebSocket? _conexao;
    private int _proximo;
    private long _ultimoTexto;
    private string _texto = "", _palavra = "";
    private long _horaDaPalavra;
    private int _escrevendo;

    public string Nome => "OBS WebSocket";
    public EstadoDoObs Estado { get; private set; }
    /// <summary>Versão do OBS conectado.</summary>
    public string Versao { get; private set; } = "";
    /// <summary>O último comando que o OBS recusou; vazio se nenhum.</summary>
    public string UltimoErro { get; private set; } = "";
    public int AcoesFeitas { get; private set; }

    public void Aplicar(OpcoesDoObs opcoes, string senha)
    {
        var mudou = opcoes.Comandos != _opcoes.Comandos || opcoes.Porta != _opcoes.Porta || senha != _senha;
        Volatile.Write(ref _opcoes, opcoes);
        if (!mudou) return;
        Desligar();
        _senha = senha;
        if (!opcoes.Comandos) return;
        _parar = new CancellationTokenSource();
        Estado = EstadoDoObs.Procurando;
        _rodando = Task.Run(() => Manter(opcoes.Porta, senha, _parar.Token));
    }

    public void Dispose()
    {
        Desligar();
        _escrita.Dispose();
    }

    private void Desligar()
    {
        if (_parar is null) return;
        _parar.Cancel();
        _rodando.Wait();
        _parar.Dispose();
        _parar = null;
        Estado = EstadoDoObs.Desligado;
    }

    // --- Voz ---

    public void Publicar(Leitura leitura)
    {
        if (Estado != EstadoDoObs.Conectado) return;
        var o = Volatile.Read(ref _opcoes);
        var agora = Stopwatch.GetTimestamp();
        foreach (var (_, item) in leitura.Palavras)
        {
            (_palavra, _horaDaPalavra) = (item.Texto, agora);
            // A mesma palavra em seguida não repete o comando.
            if (_ultimaVez.TryGetValue(item.Id, out var antes) && Stopwatch.GetElapsedTime(antes, agora) < Descanso) continue;
            _ultimaVez[item.Id] = agora;
            foreach (var acao in o.Acoes.Where(a => a.Item == item.Id)) _ = Fazer(acao);
        }
        if (o.FonteDeTexto.Length == 0 || leitura.Quadros.Count == 0 || Stopwatch.GetElapsedTime(_ultimoTexto, agora) < EntreTextos) return;
        var texto = Preencher(o.ModeloDeTexto, leitura.Quadros[^1], Stopwatch.GetElapsedTime(_horaDaPalavra, agora).TotalSeconds < 2 ? _palavra : "");
        if (texto == _texto || Interlocked.Exchange(ref _escrevendo, 1) != 0) return;
        (_texto, _ultimoTexto) = (texto, agora);
        _ = Tentar(async () =>
        {
            try
            {
                await Pedir("SetInputSettings", new JsonObject
                {
                    ["inputName"] = o.FonteDeTexto, ["inputSettings"] = new JsonObject { ["text"] = texto }, ["overlay"] = true,
                });
            }
            finally
            {
                Volatile.Write(ref _escrevendo, 0);
            }
        });
    }

    internal static string Preencher(string modelo, Quadro q, string palavra) => modelo
        .Replace("{estado}", q.Voz ? "Falando" : "Silêncio")
        .Replace("{fonema}", q.FonemaAtual is { } f ? $"/{f.Simbolo}/" : "")
        .Replace("{palavra}", palavra)
        .Replace("{volume}", q.RmsDbfs.ToString("0", CultureInfo.InvariantCulture) + " dB")
        .Replace("{tom}", q.Analise.F0Hz > 0 ? q.Analise.F0Hz.ToString("0", CultureInfo.InvariantCulture) + " Hz" : "")
        .Trim();

    /// <summary>Executa uma ação agora; serve também para a pessoa testar.</summary>
    public Task<bool> Fazer(AcaoPorPalavra a) => Tentar(async () =>
    {
        switch (a.Tipo)
        {
            case TipoDeAcao.TrocarCena:
                await Pedir("SetCurrentProgramScene", new() { ["sceneName"] = a.Cena });
                break;
            case TipoDeAcao.MostrarOuEsconder:
                var id = (int)(await Pedir("GetSceneItemId", new() { ["sceneName"] = a.Cena, ["sourceName"] = a.Fonte }))["sceneItemId"]!;
                var visivel = (bool)(await Pedir("GetSceneItemEnabled", new() { ["sceneName"] = a.Cena, ["sceneItemId"] = id }))["sceneItemEnabled"]!;
                await Pedir("SetSceneItemEnabled", new() { ["sceneName"] = a.Cena, ["sceneItemId"] = id, ["sceneItemEnabled"] = !visivel });
                break;
            case TipoDeAcao.SilenciarOuAtivar:
                await Pedir("ToggleInputMute", new() { ["inputName"] = a.Fonte });
                break;
            case TipoDeAcao.IniciarGravacao:
                await Pedir("StartRecord");
                break;
            case TipoDeAcao.PararGravacao:
                await Pedir("StopRecord");
                break;
            case TipoDeAcao.SalvarReplay:
                await Pedir("SaveReplayBuffer");
                break;
        }
        AcoesFeitas++;
        UltimoErro = "";
    });

    private async Task<bool> Tentar(Func<Task> acao)
    {
        try
        {
            await acao();
            return true;
        }
        catch (ErroDoObsException erro)
        {
            UltimoErro = erro.Message;
            return false;
        }
    }

    // --- Consultas para as telas ---

    public async Task<IReadOnlyList<string>> Cenas() =>
        [.. (await Pedir("GetSceneList"))["scenes"]!.AsArray().Select(c => (string)c!["sceneName"]!).Reverse()];

    public async Task<IReadOnlyList<string>> FontesDaCena(string cena) =>
        [.. (await Pedir("GetSceneItemList", new() { ["sceneName"] = cena }))["sceneItems"]!.AsArray().Select(c => (string)c!["sourceName"]!).Reverse()];

    /// <param name="deTexto">Só as fontes de texto; senão, todas as entradas.</param>
    public async Task<IReadOnlyList<string>> Entradas(bool deTexto) =>
        [.. (await Pedir("GetInputList"))["inputs"]!.AsArray()
            .Where(i => !deTexto || ((string)i!["unversionedInputKind"]!).StartsWith("text_", StringComparison.Ordinal))
            .Select(i => (string)i!["inputName"]!)];

    // --- Protocolo ---

    /// <exception cref="ErroDoObsException">Sem conexão, ou o OBS recusou.</exception>
    public async Task<JsonObject> Pedir(string tipo, JsonObject? dados = null)
    {
        if (_conexao is not { } conexao) throw new ErroDoObsException("O OBS não está conectado.");
        var id = Interlocked.Increment(ref _proximo).ToString(CultureInfo.InvariantCulture);
        var resposta = _pedidos[id] = new(TaskCreationOptions.RunContinuationsAsynchronously);
        try
        {
            await Escrever(conexao, 6, new JsonObject { ["requestType"] = tipo, ["requestId"] = id, ["requestData"] = dados ?? [] });
            var r = await resposta.Task.WaitAsync(TimeSpan.FromSeconds(5));
            var estado = r["requestStatus"]!;
            if ((bool)estado["result"]!) return r["responseData"] as JsonObject ?? [];
            throw new ErroDoObsException(Explicar((int)estado["code"]!, tipo, dados));
        }
        catch (Exception erro) when (erro is TimeoutException or WebSocketException or OperationCanceledException or ObjectDisposedException or InvalidOperationException)
        {
            throw new ErroDoObsException("O OBS não respondeu.");
        }
        finally
        {
            _pedidos.TryRemove(id, out _);
        }
    }

    private static string Explicar(int codigo, string tipo, JsonObject? dados) => codigo switch
    {
        600 => $"O OBS não encontrou “{dados?["sourceName"] ?? dados?["inputName"] ?? dados?["sceneName"]}”.",
        500 => "O OBS já está gravando.",
        501 when tipo == "SaveReplayBuffer" => "O replay não está ligado no OBS.",
        501 => "O OBS não está gravando.",
        604 => "O replay não está configurado no OBS.",
        _ => $"O OBS recusou o comando {tipo} (código {codigo}).",
    };

    private async Task Escrever(ClientWebSocket conexao, int op, JsonObject d)
    {
        var bytes = Encoding.UTF8.GetBytes(new JsonObject { ["op"] = op, ["d"] = d }.ToJsonString());
        await _escrita.WaitAsync();
        try
        {
            using var limite = new CancellationTokenSource(TimeSpan.FromSeconds(5));
            await conexao.SendAsync(bytes, WebSocketMessageType.Text, true, limite.Token);
        }
        finally
        {
            _escrita.Release();
        }
    }

    private static async Task<JsonObject?> Receber(ClientWebSocket conexao, CancellationToken parar)
    {
        using var memoria = new MemoryStream();
        var lote = new byte[16384];
        while (true)
        {
            var r = await conexao.ReceiveAsync(lote, parar);
            if (r.MessageType == WebSocketMessageType.Close) return null;
            memoria.Write(lote, 0, r.Count);
            if (memoria.Length > 16 << 20) return null;
            if (r.EndOfMessage) return JsonNode.Parse(memoria.ToArray()) as JsonObject;
        }
    }

    private async Task Manter(int porta, string senha, CancellationToken parar)
    {
        var espera = 1.0;
        while (!parar.IsCancellationRequested)
        {
            using var conexao = new ClientWebSocket();
            try
            {
                conexao.Options.AddSubProtocol("obswebsocket.json");
                conexao.Options.Proxy = null;
                using (var limite = CancellationTokenSource.CreateLinkedTokenSource(parar))
                {
                    limite.CancelAfter(TimeSpan.FromSeconds(5));
                    await conexao.ConnectAsync(new Uri($"ws://127.0.0.1:{porta}"), limite.Token);
                    await Identificar(conexao, senha, limite.Token);
                }
                _conexao = conexao;
                espera = 1;
                _ = Apresentar(conexao);
                while (await Receber(conexao, parar) is { } m)
                {
                    if ((int?)m["op"] == 7 && m["d"] is JsonObject d && _pedidos.TryGetValue((string?)d["requestId"] ?? "", out var dono))
                        dono.TrySetResult(d);
                }
            }
            catch (Exception erro) when (erro is WebSocketException or IOException or OperationCanceledException or JsonException
                or InvalidOperationException or NullReferenceException or FormatException)
            {
                // Fechado, reiniciando ou ainda não aberto: tenta de novo.
            }
            _conexao = null;
            _texto = "";
            Versao = "";
            foreach (var p in _pedidos.Values) p.TrySetCanceled(CancellationToken.None);
            Estado = (int?)conexao.CloseStatus == SenhaRecusada ? EstadoDoObs.SenhaErrada : EstadoDoObs.Procurando;
            // Com a senha errada, insistir só enche o registro do OBS.
            await Task.Delay(TimeSpan.FromSeconds(Estado == EstadoDoObs.SenhaErrada ? 15 : espera), parar).ContinueWith(_ => { }, TaskScheduler.Default);
            espera = Math.Min(espera * 1.5, 10);
        }
    }

    /// <summary>
    /// O OBS aceita a conexão antes de terminar de abrir e, até lá, recusa todos os
    /// pedidos. Só conta como conectado quando responde ao primeiro.
    /// </summary>
    private async Task Apresentar(ClientWebSocket conexao)
    {
        while (ReferenceEquals(_conexao, conexao))
        {
            try
            {
                var versao = (string?)(await Pedir("GetVersion"))["obsVersion"] ?? "";
                if (!ReferenceEquals(_conexao, conexao)) return;
                Versao = versao;
                Estado = EstadoDoObs.Conectado;
                return;
            }
            catch (ErroDoObsException)
            {
                await Task.Delay(300);
            }
        }
    }

    private async Task Identificar(ClientWebSocket conexao, string senha, CancellationToken limite)
    {
        var ola = (await Receber(conexao, limite))?["d"] ?? throw new WebSocketException();
        var eu = new JsonObject { ["rpcVersion"] = 1, ["eventSubscriptions"] = 0 };
        if (ola["authentication"] is { } a)
        {
            static string Resumo(string t) => Convert.ToBase64String(SHA256.HashData(Encoding.UTF8.GetBytes(t)));
            eu["authentication"] = Resumo(Resumo(senha + (string)a["salt"]!) + (string)a["challenge"]!);
        }
        await Escrever(conexao, 1, eu);
        if ((int?)(await Receber(conexao, limite))?["op"] != 2) throw new WebSocketException();
    }
}
