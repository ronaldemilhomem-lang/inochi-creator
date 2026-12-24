// Procura vazamentos, travamentos e perdas: passa horas de fala real pelo motor, pelo
// painel e pela conexão local, o mais rápido possível, enquanto o vocabulário muda. Uso:
//   VozCore.ProvaLonga <horas de som> <palavras.txt> <frase.wav>...
// Não mede o tempo real nem o microfone; isso é da prova com a janela aberta.
using System.Diagnostics;
using System.Globalization;
using System.IO.Pipes;
using VozCore.Nucleo;

if (args.Length < 3)
{
    Console.Error.WriteLine("Uso: VozCore.ProvaLonga <horas de som> <palavras.txt> <frase.wav>...");
    return 2;
}
var horas = double.Parse(args[0], CultureInfo.InvariantCulture);
var palavras = File.ReadLines(args[1]).Take(60).ToArray();
var frases = args[2..].Select(LerWav).ToArray();

using var motor = new MotorVocal();
motor.CarregarModelo(Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
for (var i = 0; i < 30; i++) motor.CadastrarPalavra((uint)i + 1, palavras[i], []);
using var servidor = new ServidorLocal("VozCoreProvaLonga");
servidor.Aplicar(new() { EnviarDados = true, Palavras = true });
using var leitor = new NamedPipeClientStream(".", "VozCoreProvaLonga", PipeDirection.In);
leitor.Connect(5000);
long recebidos = 0;
new Thread(() =>
{
    var lote = new byte[65536];
    try
    {
        while (leitor.Read(lote) is > 0 and var n) Interlocked.Add(ref recebidos, n);
    }
    catch (Exception e) when (e is IOException or ObjectDisposedException) { }
}) { IsBackground = true }.Start();

var alvo = (long)(horas * 3600 * 100);
var quadros = new List<Quadro>();
long total = 0, fonemas = 0, ouvidas = 0, esperados = 0;
var maior = 0.0;
double base_ = 0, ultima = 0;
var proximo = 0L;
var relogio = Stopwatch.StartNew();
using var processo = Process.GetCurrentProcess();
for (var volta = 0; total < alvo; volta++)
{
    var frase = frases[volta % frases.Length];
    for (var i = 0; i + 160 <= frase.Length; i += 1600)
    {
        var n = Math.Min(1600, (frase.Length - i) / 160 * 160);
        var antes = Stopwatch.GetTimestamp();
        motor.Alimentar(frase.AsSpan(i, n));
        motor.Processar();
        quadros.Clear();
        motor.LerQuadros(quadros);
        var f = motor.LerFonemas();
        var p = motor.LerPalavras();
        servidor.Publicar(new Leitura(quadros, f, [.. p.Select(x => (x, new Item(x.Id, 1, TipoDeItem.Palavra, "palavra", "", 0)))]));
        maior = Math.Max(maior, Stopwatch.GetElapsedTime(antes).TotalMilliseconds);
        esperados += n / 160;
        total += quadros.Count;
        (fonemas, ouvidas) = (fonemas + f.Count, ouvidas + p.Count);
    }
    // Troca uma palavra a cada frase, como quem mexe no vocabulário durante o uso.
    var id = (uint)(volta % 30) + 1;
    motor.RemoverPalavra(id);
    motor.CadastrarPalavra(id, palavras[(volta / 30 + (int)id) % palavras.Length], []);
    if (total < proximo) continue;
    proximo = total + alvo / 8;
    GC.Collect();
    processo.Refresh();
    ultima = processo.WorkingSet64 / 1048576.0;
    // A primeira leitura vem depois de tudo aquecer.
    if (base_ == 0 && total > alvo / 10) base_ = ultima;
    Console.WriteLine($"{total / 360000.0:0.0} h de som, {relogio.Elapsed.TotalSeconds:0} s: {ultima:0} MB");
}
var perdas = motor.AmostrasDescartadas + motor.QuadrosDescartados;
Console.WriteLine($"{fonemas} fonemas, {ouvidas} palavras, {recebidos / 1e6:0} MB pela conexão local");
Console.WriteLine($"Maior tempo para 100 ms de som: {maior:0} ms. Quadros: {total} de {esperados}. Perdas: {perdas}. Memória: {base_:0} para {ultima:0} MB");
var certo = perdas == 0 && total == esperados && ultima - base_ < 15 && fonemas > 0 && recebidos > 0;
Console.WriteLine(certo ? "certo" : "FALHOU");
return certo ? 0 : 1;

static float[] LerWav(string arquivo)
{
    var bytes = File.ReadAllBytes(arquivo);
    var x = new float[(bytes.Length - 44) / 2];
    for (var i = 0; i < x.Length; i++) x[i] = BitConverter.ToInt16(bytes, 44 + i * 2) / 32768f;
    return x;
}
