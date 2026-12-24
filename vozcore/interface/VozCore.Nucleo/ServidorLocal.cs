using System.IO.Pipes;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Threading.Channels;

namespace VozCore.Nucleo;

/// <summary>
/// Entrega os resultados a outros programas deste computador, pelo Named Pipe
/// \\.\pipe\VozCore. Uma mensagem JSON por linha; o formato está em docs/api-local.md.
/// Só o mesmo usuário do Windows se conecta, e o que ele escreve é ignorado.
/// </summary>
public sealed class ServidorLocal(string nome = ServidorLocal.NomePadrao) : IDestino, IDisposable
{
    public const string NomePadrao = "VozCore";
    public const int VersaoDoFormato = 1;
    private const int MaximoDeClientes = 8;
    private const int QuadrosPorMensagem = 3; // 30 ms

    private static readonly JsonWriterOptions Escrita = new() { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };
    private readonly Lock _trava = new();
    private readonly List<Channel<byte[]>> _clientes = [];
    private CancellationTokenSource? _parar;
    private Task _servindo = Task.CompletedTask;
    private volatile OpcoesDoObs _opcoes = new();
    private int _quadros;

    public string Nome => "Conexão local";
    public int Clientes { get { lock (_trava) return _clientes.Count; } }
    /// <summary>Por que a conexão não abriu; nulo se está tudo bem.</summary>
    public string? Erro { get; private set; }
    public bool Ligado => _parar is not null;

    public void Aplicar(OpcoesDoObs opcoes)
    {
        _opcoes = opcoes;
        if (opcoes.EnviarDados && _parar is null)
        {
            _parar = new CancellationTokenSource();
            _servindo = Task.Run(() => Servir(_parar.Token));
        }
        else if (!opcoes.EnviarDados)
        {
            Desligar();
        }
    }

    public void Dispose() => Desligar();

    private void Desligar()
    {
        if (_parar is null) return;
        _parar.Cancel();
        _servindo.Wait();
        _parar.Dispose();
        _parar = null;
        Erro = null;
    }

    public void Publicar(Leitura leitura)
    {
        if (Clientes == 0) return;
        var o = _opcoes;
        foreach (var q in leitura.Quadros)
        {
            if (++_quadros % QuadrosPorMensagem != 0) continue;
            Enviar(Montar("voz", j =>
            {
                j.WriteNumber("quadro", q.Numero);
                if (o.Atividade) j.WriteBoolean("falando", q.Voz);
                if (o.Volume) j.WriteNumber("volume", Math.Round(q.RmsDbfs, 1));
                if (o.Frequencia) j.WriteNumber("frequencia", Math.Round(q.Analise.F0Hz, 1));
                if (o.Entonacao) j.WriteString("entonacao", Escrever(q.Analise.Entonacao));
                if (o.Fonemas) j.WriteString("fonema", q.FonemaAtual?.Simbolo ?? "");
            }));
        }
        if (o.Fonemas)
        {
            foreach (var f in leitura.Fonemas)
            {
                if (f.Rejeitado) continue;
                Enviar(Montar("fonema", j =>
                {
                    j.WriteString("fonema", f.Fonema.Simbolo);
                    j.WriteNumber("duracao", f.DuracaoMs);
                    j.WriteNumber("confianca", Math.Round(f.Confianca, 2));
                }));
            }
        }
        if (!o.Palavras) return;
        foreach (var (p, item) in leitura.Palavras)
        {
            Enviar(Montar("palavra", j =>
            {
                j.WriteString("palavra", item.Texto);
                j.WriteNumber("duracao", p.DuracaoMs);
                j.WriteNumber("confianca", Math.Round(p.Confianca, 2));
            }));
        }
    }

    internal static string Escrever(Entonacao e) => e switch
    {
        Entonacao.Subindo => "subindo", Entonacao.Descendo => "descendo", Entonacao.Estavel => "estavel", _ => "",
    };

    private static byte[] Montar(string tipo, Action<Utf8JsonWriter> campos)
    {
        using var memoria = new MemoryStream(192);
        using (var j = new Utf8JsonWriter(memoria, Escrita))
        {
            j.WriteStartObject();
            j.WriteString("tipo", tipo);
            campos(j);
            j.WriteEndObject();
        }
        memoria.WriteByte((byte)'\n');
        return memoria.ToArray();
    }

    private void Enviar(byte[] mensagem)
    {
        // Um programa lento perde as mensagens mais antigas; nunca atrasa os outros.
        lock (_trava) foreach (var c in _clientes) c.Writer.TryWrite(mensagem);
    }

    private NamedPipeServerStream Abrir()
    {
        if (!OperatingSystem.IsWindows())
            return new(nome, PipeDirection.Out, MaximoDeClientes, PipeTransmissionMode.Byte, PipeOptions.Asynchronous | PipeOptions.CurrentUserOnly);
        var regras = new PipeSecurity();
        using var eu = WindowsIdentity.GetCurrent();
        // Nem com a mesma conta alguém entra por outro computador da rede.
        regras.AddAccessRule(new(new SecurityIdentifier(WellKnownSidType.NetworkSid, null), PipeAccessRights.FullControl, AccessControlType.Deny));
        regras.AddAccessRule(new(eu.User!, PipeAccessRights.ReadWrite | PipeAccessRights.CreateNewInstance, AccessControlType.Allow));
        // A primeira instância precisa ser nossa: outro programa não pode se passar pelo VozCore.
        var primeira = Clientes == 0 && _abertos == 0 ? PipeOptions.FirstPipeInstance : 0;
        return NamedPipeServerStreamAcl.Create(nome, PipeDirection.Out, MaximoDeClientes, PipeTransmissionMode.Byte,
            PipeOptions.Asynchronous | primeira, 0, 65536, regras);
    }

    private int _abertos;

    private async Task Servir(CancellationToken parar)
    {
        var tarefas = new List<Task>();
        while (!parar.IsCancellationRequested)
        {
            NamedPipeServerStream? tubo = null;
            try
            {
                tubo = Abrir();
                Interlocked.Increment(ref _abertos);
                Erro = null;
                await tubo.WaitForConnectionAsync(parar);
                tarefas.RemoveAll(t => t.IsCompleted);
                tarefas.Add(Atender(tubo, parar));
            }
            catch (OperationCanceledException)
            {
                Soltar(tubo);
            }
            catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
            {
                Soltar(tubo);
                // Com oito programas ligados não cabe outro; isso não é uma falha.
                if (Clientes < MaximoDeClientes - 1) Erro = "Outro programa está usando a conexão local do VozCore.";
                await Task.Delay(1000, parar).ContinueWith(_ => { }, TaskScheduler.Default);
            }
        }
        await Task.WhenAll(tarefas);
    }

    private void Soltar(NamedPipeServerStream? tubo)
    {
        if (tubo is null) return;
        tubo.Dispose();
        Interlocked.Decrement(ref _abertos);
    }

    private async Task Atender(NamedPipeServerStream tubo, CancellationToken parar)
    {
        var fila = Channel.CreateBounded<byte[]>(new BoundedChannelOptions(64) { FullMode = BoundedChannelFullMode.DropOldest, SingleReader = true });
        fila.Writer.TryWrite(Montar("ola", j =>
        {
            j.WriteNumber("formato", VersaoDoFormato);
            j.WriteString("programa", MotorVocal.Versao);
        }));
        lock (_trava) _clientes.Add(fila);
        try
        {
            while (true)
            {
                // Um sinal por segundo quando não há voz, para perceber quem saiu.
                using var espera = CancellationTokenSource.CreateLinkedTokenSource(parar);
                espera.CancelAfter(1000);
                byte[] mensagem;
                try
                {
                    mensagem = await fila.Reader.ReadAsync(espera.Token);
                }
                catch (OperationCanceledException) when (!parar.IsCancellationRequested)
                {
                    mensagem = "{\"tipo\":\"vivo\"}\n"u8.ToArray();
                }
                await tubo.WriteAsync(mensagem, parar);
            }
        }
        catch (Exception erro) when (erro is IOException or OperationCanceledException or ObjectDisposedException)
        {
            // O programa fechou, ou a conexão foi desligada.
        }
        finally
        {
            lock (_trava) _clientes.Remove(fila);
            Soltar(tubo);
        }
    }
}
