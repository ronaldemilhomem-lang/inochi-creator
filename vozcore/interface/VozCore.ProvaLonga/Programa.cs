// Procura vazamentos, travamentos e perdas: passa horas de fala real pelo motor, pelo
// painel, pela conexão local e pelo personagem do PNGTube, o mais rápido possível, enquanto
// o vocabulário e o personagem mudam. Uso:
//   VozCore.ProvaLonga <horas de som> <palavras.txt> <frase.wav>...
// Não mede o tempo real nem o microfone; isso é da prova com a janela aberta.
using System.Diagnostics;
using System.Globalization;
using System.IO.Pipes;
using VozCore.Nucleo;
using VozCore.PngTube;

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

var pasta = Directory.CreateTempSubdirectory("vozcore-longa").FullName;
using var personagem = new ModuloVisual(0);
var estante = new Estante(pasta);
var doPersonagem = Montar(estante, pasta);
personagem.Carregar(doPersonagem, estante.PastaDasImagens(doPersonagem.Id));
personagem.PedirPrevia(150, 150);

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
        var leitura = new Leitura(quadros, f, [.. p.Select(x => (x, new Item(x.Id, 1, TipoDeItem.Palavra, palavras[(int)x.Id - 1], "", 0)))]);
        servidor.Publicar(leitura);
        personagem.Publicar(leitura);
        personagem.Avancar(n / 16);
        maior = Math.Max(maior, Stopwatch.GetElapsedTime(antes).TotalMilliseconds);
        esperados += n / 160;
        total += quadros.Count;
        (fonemas, ouvidas) = (fonemas + f.Count, ouvidas + p.Count);
    }
    // Troca uma palavra a cada frase, como quem mexe no vocabulário durante o uso.
    var id = (uint)(volta % 30) + 1;
    motor.RemoverPalavra(id);
    motor.CadastrarPalavra(id, palavras[(volta / 30 + (int)id) % palavras.Length], []);
    // E mexe no personagem, como quem o edita; às vezes ele sai e volta.
    if (volta % 50 == 49) personagem.Carregar(null);
    doPersonagem = doPersonagem with { Camadas = [doPersonagem.Camadas[0] with { X = volta % 40 }] };
    personagem.Carregar(doPersonagem, estante.PastaDasImagens(doPersonagem.Id));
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
var (d, v) = (personagem.Desenho(), personagem.Voz());
Console.WriteLine($"Personagem: {d.Desenhados} desenhos, {d.TrocasDaBoca} trocas da boca, {d.Comandos} comandos, {d.Bytes / 1048576.0:0.0} MB, {v.Descartados} eventos perdidos");
Directory.Delete(pasta, true);
var certo = d.Desenhados > total / 40 && d.TrocasDaBoca > 0 && v.Descartados == 0 && perdas == 0 && total == esperados && ultima - base_ < 15 && fonemas > 0 && recebidos > 0;
Console.WriteLine(certo ? "certo" : "FALHOU");
return certo ? 0 : 1;

Personagem Montar(Estante estante, string pasta)
{
    var p = Personagem.Novo("Longa") with { Largura = 200, Altura = 200 };
    var nomes = new[] { Visema.Fechada, Visema.A, Visema.O, Visema.Labial };
    foreach (var (cor, i) in new uint[] { 0xFF2040FF, 0xFFFF3020, 0xFF30C040, 0xFFFFD030 }.Select((c, i) => (c, i)))
    {
        var arquivo = Path.Combine(pasta, $"{i}.png");
        File.WriteAllBytes(arquivo, PngDeProva.Criar(180, 180, (x, y) => x + y < 60 ? 0 : cor));
        var imagem = estante.Importar(p.Id, [arquivo]).Novas[0];
        var a = new Animacao { Id = $"a{i}", Nome = $"a{i}", Imagens = [imagem.Id] };
        p = p with
        {
            Imagens = p.Imagens.Add(imagem), Animacoes = p.Animacoes.Add(a),
            Camadas = [p.Camadas[0] with { Boca = p.Camadas[0].Boca.Add(nomes[i], a.Id) }],
        };
    }
    var susto = new Expressao { Id = "susto", Nome = "Susto", DuracaoMs = 800, Trocas = [new(p.Camadas[0].Id, "a3")], Entrada = Efeito.Dissolver };
    return p with { Expressoes = [susto], Comandos = [.. palavras.Take(30).Select((t, i) => new Comando { Id = $"c{i}", Nome = t, Palavras = [t], Confianca = 0.5f, Expressoes = ["susto"] })] };
}

static float[] LerWav(string arquivo)
{
    var bytes = File.ReadAllBytes(arquivo);
    var x = new float[(bytes.Length - 44) / 2];
    for (var i = 0; i < x.Length; i++) x[i] = BitConverter.ToInt16(bytes, 44 + i * 2) / 32768f;
    return x;
}
