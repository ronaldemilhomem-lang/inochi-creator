// Toca uma frase real na saída de som do Windows e a ouve de volta pela captura
// WASAPI. Precisa de um cabo de áudio virtual, com a saída ligada ao microfone. Uso:
//   VozCore.ProvaDoMicrofone <frase.wav> <minutos> [--desligar]
// Com --desligar, desativa o microfone no Windows, como faz o painel de Som, e também
// reinicia o serviço de áudio. Pede administrador: use só em uma máquina de teste.
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using VozCore.Nucleo;

[assembly: System.Runtime.Versioning.SupportedOSPlatform("windows")]

if (args.Length < 2 || !OperatingSystem.IsWindows())
{
    Console.Error.WriteLine("Uso, só no Windows: VozCore.ProvaDoMicrofone <frase.wav> <minutos> [--desligar]");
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

// Uso contínuo, com fala e pausas.
var antes = (Estado().Descontinuidades, sessao.Perdas, Total: painel.Total);
lock (trava) latencias.Clear();
using var processo = Process.GetCurrentProcess();
GC.Collect();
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
GC.Collect();
processo.Refresh();
var cresceu = processo.WorkingSet64 / 1048576.0 - memoria;
float[] l2;
lock (trava) l2 = [.. latencias.Order()];
Conferir($"{minutos:0.#} min seguidos sem perder som", erro is null && sessao.Perdas == antes.Perdas && Math.Abs(recebidos - segundos * 100) < 100 + segundos,
    $"{recebidos} quadros em {segundos:0} s, {fim.Descontinuidades - antes.Descontinuidades} interrupções do Windows, {sessao.Perdas - antes.Perdas} perdas");
Conferir("reconhecimento contínuo", completas >= frases * 0.9, $"{completas} de {frases} frases com as três palavras");
Conferir("a memória não cresce", cresceu < 15, $"{cresceu:+0;-0} MB");
if (l2.Length > 0) Console.WriteLine($"Do som no Windows ao fim da análise: mediana {l2[l2.Length / 2]:0.0} ms, 99% {l2[(int)(l2.Length * 0.99)]:0.0} ms, maior {l2[^1]:0.0} ms");
sessao.Encerrar();
Conferir("encerrar", !sessao.Ligada && erro is null, erro?.Message ?? "");
return falhas == 0 ? 0 : 1;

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
    public static void Ativar(string id, bool ativo)
    {
        var classe = Type.GetTypeFromCLSID(new Guid("870AF99C-171D-4F9E-AF0D-E63DF40C2BC9"), true)!;
        var politica = (IPolicyConfig)Activator.CreateInstance(classe)!;
        Marshal.ThrowExceptionForHR(politica.SetEndpointVisibility(id, ativo ? 1 : 0));
        Marshal.ReleaseComObject(politica);
    }

    [ComImport, Guid("F8679F50-850A-41CF-9C72-430F290290C8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IPolicyConfig
    {
        // Só a última função interessa; as outras guardam o lugar delas.
        void GetMixFormat();
        void GetDeviceFormat();
        void ResetDeviceFormat();
        void SetDeviceFormat();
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
