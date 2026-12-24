// Toca uma frase real na saída de som do Windows e a ouve de volta pela captura
// WASAPI. Precisa de um cabo de áudio virtual, com a saída ligada ao microfone. Uso:
//   VozCore.ProvaDoMicrofone <frase.wav> <minutos> [--desligar] [--formatos] [--apertado]
// Com --desligar, desativa o microfone no Windows, como faz o painel de Som, e também
// reinicia o serviço de áudio. Pede administrador: use só em uma máquina de teste.
// Com --formatos, troca a taxa e os canais do microfone no Windows, com a captura ligada.
// Com --apertado, prende o programa a um núcleo só, disputado por três contas pesadas.
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using VozCore.Nucleo;

[assembly: System.Runtime.Versioning.SupportedOSPlatform("windows")]

if (args.Length < 2 || !OperatingSystem.IsWindows())
{
    Console.Error.WriteLine("Uso, só no Windows: VozCore.ProvaDoMicrofone <frase.wav> <minutos> [--desligar] [--formatos] [--apertado]");
    return 2;
}
Console.OutputEncoding = System.Text.Encoding.UTF8;
var frase = Path.GetFullPath(args[0]);
var minutos = double.Parse(args[1], CultureInfo.InvariantCulture);
var falhas = 0;

void Conferir(string o_que, bool certo, string detalhe = "")
{
    falhas += certo ? 0 : 1;
    Console.WriteLine($"{(certo ? "certo" : "FALHOU")}: {o_que}{(detalhe.Length > 0 ? $" ({detalhe})" : "")}");
}

static async Task<double?> Esperar(Func<bool> condicao, double segundos)
{
    var relogio = Stopwatch.StartNew();
    while (!condicao())
    {
        if (relogio.Elapsed.TotalSeconds > segundos) return null;
        await Task.Delay(20);
    }
    return relogio.Elapsed.TotalSeconds;
}

var microfones = MotorVocal.ListarMicrofones();
Conferir("o Windows tem um microfone", microfones.Count > 0, string.Join("; ", microfones.Select(m => m.Nome)));
if (falhas > 0) return 1;

var dados = Directory.CreateTempSubdirectory("vozcore-prova");
using var banco = new BancoDeVoz(Path.Combine(dados.FullName, "perfis.db"), new ProtecaoDoWindows());
using var sessao = new SessaoDeVoz(banco, Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
// Esta prova é da captura, não do reconhecedor: "pagamento" fica entre 0,65 e 0,84 nesta
// frase, mesmo lida do arquivo, então o limite padrão de 0,7 a mostraria só às vezes.
sessao.Aplicar(new Configuracao { ConfiancaDasPalavras = 0.5f });
var perfil = banco.CriarPerfil("Prova");
string[] esperadas = ["pagamento", "militares", "prefeitura"];
foreach (var p in esperadas.Append("computador")) banco.CriarItem(perfil.Id, TipoDeItem.Palavra, p);
sessao.UsarPerfil(perfil);

var trava = new Lock();
var ouvidas = new List<string>();
var latencias = new List<float>();
var maiorVolume = -100f;
Exception? erro = null;
sessao.Falhou += e => erro = e;
sessao.Leu += leitura =>
{
    lock (trava)
    {
        ouvidas.AddRange(leitura.Palavras.Select(p => p.Item.Texto));
        foreach (var q in leitura.Quadros)
        {
            if (q.LatenciaMs is { } l) latencias.Add(l);
            maiorVolume = Math.Max(maiorVolume, q.RmsDbfs);
        }
    }
};
var painel = new Painel();
Captura Estado()
{
    sessao.Copiar(painel);
    return painel.Captura;
}

async Task<string> Falar()
{
    lock (trava) (ouvidas, maiorVolume) = ([], -100f);
    await Task.Run(() => Som.PlaySoundW(frase, 0, Som.Arquivo | Som.SemPadrao));
    await Task.Delay(1000); // a última palavra é confirmada depois do silêncio
    lock (trava) return $"{string.Join(", ", ouvidas)}; pico {maiorVolume:0} dBFS";
}

bool Todas()
{
    lock (trava) return esperadas.All(ouvidas.Contains);
}

sessao.Iniciar(null);
var abriu = await Esperar(() => Estado().Estado == EstadoDaCaptura.Ativa, 10);
Conferir("a captura começa", abriu is not null, abriu is { } s ? $"em {s:0.00} s, {Estado().TaxaHz} Hz, {Estado().Canais} canais" : $"erro 0x{Estado().UltimoErro:X8}");
var ouviu = await Falar();
Conferir("as três palavras chegam pelo microfone", Todas(), ouviu);

sessao.Pausar(true);
Conferir("pausar solta o microfone", await Esperar(() => Estado().Estado == EstadoDaCaptura.Pausada, 3) is not null);
sessao.Pausar(false);
var voltou = await Esperar(() => Estado().Estado == EstadoDaCaptura.Ativa, 5);
Conferir("continuar", voltou is not null, $"em {voltou:0.00} s");

if (args.Contains("--desligar"))
{
    var id = microfones[0].Id;
    foreach (var (nome, desligar, ligar) in new (string, Action, Action)[]
    {
        ("microfone desativado", () => PainelDeSom.Ativar(id, false), () => PainelDeSom.Ativar(id, true)),
        ("microfone desativado de novo", () => PainelDeSom.Ativar(id, false), () => PainelDeSom.Ativar(id, true)),
        ("serviço de áudio parado", () => Rodar("net stop audiosrv /y"), () => Rodar("net start audiosrv")),
    })
    {
        desligar();
        var caiu = await Esperar(() => Estado().Estado == EstadoDaCaptura.Reconectando, 10);
        Conferir($"percebe: {nome}", caiu is not null, $"em {caiu:0.0} s, erro 0x{Estado().UltimoErro:X8}");
        await Task.Delay(1500);
        Conferir("continua tentando", Estado().Estado == EstadoDaCaptura.Reconectando && erro is null);
        ligar();
        var tornou = await Esperar(() => Estado().Estado == EstadoDaCaptura.Ativa, 15);
        Conferir("volta sozinho", tornou is not null, $"em {tornou:0.0} s");
    }
    await Task.Delay(1000);
    ouviu = await Falar();
    Conferir("depois disso, ainda ouve as três palavras", Todas(), ouviu);
}

if (args.Contains("--formatos"))
{
    var id = microfones[0].Id;
    var aceitos = 0;
    foreach (var (taxa, canais, bits) in new[] { (8000, 1, 16), (16000, 1, 16), (44100, 1, 16), (44100, 2, 24), (48000, 1, 16), (48000, 2, 24), (96000, 2, 24), (192000, 2, 24), (48000, 2, 16) })
    {
        var nome = $"{taxa} Hz, {canais} canal(is), {bits} bits";
        if (PainelDeSom.Formatar(id, taxa, canais, bits) is var recusa && recusa != 0)
        {
            Console.WriteLine($"este aparelho não aceita: {nome} (0x{recusa:X8})");
            continue;
        }
        aceitos++;
        var trocou = await Esperar(() => Estado() is { Estado: EstadoDaCaptura.Ativa } e && e.TaxaHz == taxa && e.Canais == canais, 10);
        Conferir($"acompanha a troca para {nome}", trocou is not null, $"em {trocou:0.0} s, {Estado().TaxaHz} Hz, {Estado().Canais} canais");
        ouviu = await Falar();
        // Em 8 kHz, como em fones Bluetooth antigos, falta metade dos sons agudos: só informa.
        if (taxa < 16000) Console.WriteLine($"em {nome}: {ouviu}");
        else Conferir($"ouve as três palavras em {nome}", Todas(), ouviu);
    }
    Conferir("o aparelho aceitou formatos diferentes", aceitos >= 3, $"{aceitos}");
}

using var parar = new CancellationTokenSource();
if (args.Contains("--apertado"))
{
    Process.GetCurrentProcess().ProcessorAffinity = 1;
    for (var i = 0; i < 3; i++)
        new Thread(() => { while (!parar.IsCancellationRequested) Thread.SpinWait(1000); }) { IsBackground = true }.Start();
    Console.WriteLine("daqui em diante, um núcleo só, disputado por três contas pesadas");
}

// Uso contínuo, com fala e pausas.
var antes = (Estado().Descontinuidades, sessao.Perdas, Total: painel.Total);
lock (trava) latencias.Clear();
using var processo = Process.GetCurrentProcess();
Limpar();
processo.Refresh();
var memoria = processo.WorkingSet64 / 1048576.0;
var relogio = Stopwatch.StartNew();
int frases = 0, completas = 0;
while (relogio.Elapsed.TotalMinutes < minutos && erro is null)
{
    await Falar();
    frases++;
    completas += Todas() ? 1 : 0;
}
var fim = Estado();
var segundos = relogio.Elapsed.TotalSeconds;
var recebidos = painel.Total - antes.Total;
Limpar();
processo.Refresh();
var cresceu = processo.WorkingSet64 / 1048576.0 - memoria;
float[] l2;
lock (trava) l2 = [.. latencias.Order()];
Conferir($"{minutos:0.#} min seguidos sem perder som", erro is null && sessao.Perdas == antes.Perdas && Math.Abs(recebidos - segundos * 100) < 100 + segundos,
    $"{recebidos} quadros em {segundos:0} s, {fim.Descontinuidades - antes.Descontinuidades} interrupções do Windows, {sessao.Perdas - antes.Perdas} perdas");
Conferir("reconhecimento contínuo", completas >= frases * 0.9, $"{completas} de {frases} frases com as três palavras");
Conferir("a memória não cresce", cresceu < 15, $"{cresceu:+0;-0} MB");
if (l2.Length > 0) Console.WriteLine($"Do som no Windows ao fim da análise: mediana {l2[l2.Length / 2]:0.0} ms, 99% {l2[(int)(l2.Length * 0.99)]:0.0} ms, maior {l2[^1]:0.0} ms");
parar.Cancel();
sessao.Encerrar();
Conferir("encerrar", !sessao.Ligada && erro is null, erro?.Message ?? "");
return falhas == 0 ? 0 : 1;

// O .NET só limpa quando precisa e guarda para si o que limpou. Devolvendo tudo ao Windows,
// o que sobra a mais é vazamento.
static void Limpar() => GC.Collect(GC.MaxGeneration, GCCollectionMode.Aggressive, blocking: true, compacting: true);

static void Rodar(string comando)
{
    using var p = Process.Start(new ProcessStartInfo("cmd.exe", "/c " + comando) { UseShellExecute = false })!;
    p.WaitForExit();
}

internal static partial class Som
{
    public const uint SemPadrao = 0x0002, Arquivo = 0x00020000;

    [LibraryImport("winmm.dll", StringMarshalling = StringMarshalling.Utf16)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static partial bool PlaySoundW(string arquivo, nint modulo, uint opcoes);
}

/// <summary>
/// O que o painel de Som do Windows usa para desativar um aparelho. Não é documentado
/// pela Microsoft, e por isso só aparece nesta prova.
/// </summary>
internal static class PainelDeSom
{
    public static void Ativar(string id, bool ativo) => Marshal.ThrowExceptionForHR(Usar(p => p.SetEndpointVisibility(id, ativo ? 1 : 0)));

    /// <returns>Zero se o aparelho aceitou.</returns>
    public static int Formatar(string id, int taxa, int canais, int bits)
    {
        var inteiro = Formato(taxa, canais, bits, "00000001-0000-0010-8000-00aa00389b71");
        var real = Formato(taxa, canais, 32, "00000003-0000-0010-8000-00aa00389b71");
        return Usar(p => p.SetDeviceFormat(id, inteiro, real));
    }

    /// <summary>Um WAVEFORMATEXTENSIBLE.</summary>
    private static byte[] Formato(int taxa, int canais, int bits, string tipo)
    {
        using var m = new MemoryStream();
        using var w = new BinaryWriter(m);
        var bloco = canais * bits / 8;
        w.Write((ushort)0xFFFE);
        w.Write((ushort)canais);
        w.Write(taxa);
        w.Write(taxa * bloco);
        w.Write((ushort)bloco);
        w.Write((ushort)bits);
        w.Write((ushort)22);
        w.Write((ushort)bits);
        w.Write(canais == 1 ? 4 : 3); // centro, ou esquerda e direita
        w.Write(new Guid(tipo).ToByteArray());
        return m.ToArray();
    }

    private static int Usar(Func<IPolicyConfig, int> acao)
    {
        var classe = Type.GetTypeFromCLSID(new Guid("870AF99C-171D-4F9E-AF0D-E63DF40C2BC9"), true)!;
        var politica = (IPolicyConfig)Activator.CreateInstance(classe)!;
        try
        {
            return acao(politica);
        }
        finally
        {
            Marshal.ReleaseComObject(politica);
        }
    }

    [ComImport, Guid("F8679F50-850A-41CF-9C72-430F290290C8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IPolicyConfig
    {
        // Só duas funções interessam; as outras guardam o lugar delas.
        void GetMixFormat();
        void GetDeviceFormat();
        void ResetDeviceFormat();
        [PreserveSig]
        int SetDeviceFormat([MarshalAs(UnmanagedType.LPWStr)] string id,
            [MarshalAs(UnmanagedType.LPArray)] byte[] doAparelho, [MarshalAs(UnmanagedType.LPArray)] byte[] daMistura);
        void GetProcessingPeriod();
        void SetProcessingPeriod();
        void GetShareMode();
        void SetShareMode();
        void GetPropertyValue();
        void SetPropertyValue();
        void SetDefaultEndpoint();
        [PreserveSig]
        int SetEndpointVisibility([MarshalAs(UnmanagedType.LPWStr)] string id, int visivel);
    }
}
