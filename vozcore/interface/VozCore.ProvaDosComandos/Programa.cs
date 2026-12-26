// Mede os comandos do personagem em fala contínua: quantos disparam sem a palavra ter sido
// dita, e quantas palavras ditas são achadas. Usa o caminho inteiro do aplicativo, do motor
// vocal ao módulo do personagem.
// Uso: VozCore.ProvaDosComandos modelo.vzf lista.txt palavras.txt
// lista.txt: um arquivo .wav (PCM de 16 bits, mono, 16 kHz) por linha, com a frase em um
// .txt ao lado. As frases da mesma pasta são da mesma pessoa e tocam em seguida.
// palavras.txt: um comando por linha; palavras separadas por + precisam ser ditas em ordem.
using System.Collections.Immutable;
using System.Runtime.InteropServices;
using VozCore.Nucleo;
using VozCore.PngTube;

const int Pausa = 4800; // 300 ms entre as frases
const float Menor = 0.4f;
var comandos = File.ReadAllLines(args[2]).Where(l => l.Trim().Length > 0).Select(l => l.Split('+', StringSplitOptions.TrimEntries)).ToArray();
var palavras = comandos.SelectMany(c => c).Distinct().ToArray();
var simples = comandos.Where(c => c.Length == 1).Select(c => c[0]).ToHashSet();

Personagem Montar(float confianca, bool sozinha)
{
    var p = Personagem.Novo("Prova");
    return p with { Comandos = [.. comandos.Select((c, i) => new Comando { Id = $"c{i}", Nome = c[0], Palavras = [.. c], Confianca = confianca, SoSozinha = sozinha, IntervaloMs = 0 })] };
}

(string Nome, Personagem P)[] variantes =
[
    .. new[] { 0.5f, 0.6f, 0.7f, 0.8f, 0.9f }.Select(c => ($"certeza {c:0%}", Montar(c, false))),
    .. new[] { 0.5f, 0.7f }.Select(c => ($"certeza {c:0%}, só sozinha", Montar(c, true))),
];
var ditas = 0;
var amostras = 0L;
var certas = new int[variantes.Length];
var erradas = new int[variantes.Length];
var compostas = new int[variantes.Length];
Parallel.ForEach(File.ReadAllLines(args[1]).GroupBy(Path.GetDirectoryName), new ParallelOptions { MaxDegreeOfParallelism = 4 }, pessoa =>
{
    using var motor = new MotorVocal();
    motor.CarregarModelo(args[0]);
    motor.DefinirConfiancaDasPalavras(Menor);
    for (var i = 0; i < palavras.Length; i++) motor.CadastrarPalavra((uint)i + 1, palavras[i]);
    var modulos = variantes.Select(v => { var m = new ModuloVisual(0); m.Carregar(v.P); return m; }).ToArray();
    var feitos = new long[modulos.Length];

    var som = new List<float>();
    var frases = new List<(int Inicio, int Fim, List<string> Texto)>();
    foreach (var arquivo in pessoa)
    {
        var inicio = som.Count;
        som.AddRange(Ler(arquivo));
        frases.Add((inicio / 160, som.Count / 160, [.. File.ReadAllText(Path.ChangeExtension(arquivo, ".txt")).ToLowerInvariant().Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries)]));
        som.AddRange(new float[Pausa]);
    }
    Interlocked.Add(ref amostras, som.Count);
    Interlocked.Add(ref ditas, frases.Sum(f => f.Texto.Count(simples.Contains)));

    var restam = modulos.Select(_ => frases.Select(f => f.Texto.ToList()).ToArray()).ToArray();
    var bloco = CollectionsMarshal.AsSpan(som).ToArray();
    var quadros = new List<Quadro>();
    for (var a = 0; a + 160 <= bloco.Length; a += 160)
    {
        motor.Alimentar(bloco.AsSpan(a, 160));
        motor.Processar();
        quadros.Clear();
        motor.LerQuadros(quadros);
        var ouvidas = motor.LerPalavras();
        var leitura = new Leitura([.. quadros], [], [.. ouvidas.Select(o => (o, new Item((long)o.Id, 1, TipoDeItem.Palavra, palavras[o.Id - 1], palavras[o.Id - 1], 0)))]);
        for (var m = 0; m < modulos.Length; m++)
        {
            modulos[m].Publicar(leitura);
            modulos[m].Avancar(10);
            if (ouvidas.Count == 0) continue;
            var d = modulos[m].Desenho();
            if (d.Comandos == feitos[m]) continue;
            feitos[m] = d.Comandos;
            var c = comandos[int.Parse(d.UltimoComando![1..])];
            if (c.Length > 1)
            {
                Interlocked.Increment(ref compostas[m]);
                continue;
            }
            // Vale se a palavra está na frase que tocava, uma vez para cada vez que foi dita.
            var quando = (int)ouvidas[0].QuadroInicial + ouvidas[0].DuracaoMs / 20;
            var n = frases.FindIndex(f => quando >= f.Inicio && quando < f.Fim);
            if (n >= 0 && restam[m][n].Remove(c[0])) Interlocked.Increment(ref certas[m]);
            else Interlocked.Increment(ref erradas[m]);
        }
    }
    foreach (var m in modulos) m.Dispose();
});
var horas = amostras / 16000.0 / 3600;
Console.WriteLine($"{horas * 60:0.0} min de fala, {comandos.Length} comandos ({simples.Count} de uma palavra), {ditas} vezes em que uma dessas palavras foi dita");
for (var i = 0; i < variantes.Length; i++)
    Console.WriteLine($"{variantes[i].Nome,-28} achou {certas[i]} ({(double)certas[i] / Math.Max(ditas, 1):0.0%}); {erradas[i] / horas:0.0} por engano a cada hora, {erradas[i] / horas / simples.Count:0.00} por comando; {compostas[i]} das combinações");

static float[] Ler(string arquivo)
{
    var b = File.ReadAllBytes(arquivo);
    for (var i = 12; i + 8 <= b.Length; i += 8 + BitConverter.ToInt32(b, i + 4))
        if (b.AsSpan(i, 4).SequenceEqual("data"u8))
            return [.. MemoryMarshal.Cast<byte, short>(b.AsSpan(i + 8, Math.Min(b.Length - i - 8, BitConverter.ToInt32(b, i + 4)) & ~1)).ToArray().Select(v => v / 32768f)];
    throw new InvalidDataException(arquivo);
}
