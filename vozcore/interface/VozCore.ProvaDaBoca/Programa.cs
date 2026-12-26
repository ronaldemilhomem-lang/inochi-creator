// Passa gravações pelo caminho inteiro do aplicativo, do motor vocal ao módulo do
// personagem, e escreve a forma da boca de cada 10 ms. Quem compara com a frase dita é
// validacao/boca.py.
// Uso: VozCore.ProvaDaBoca modelo.vzf lista.txt saida.txt [--confianca X] [--volume X] [--estabilidade X]
//      [--duracao X] [--sem-fonemas]
// lista.txt: um arquivo .wav (PCM de 16 bits, mono, 16 kHz) por linha. A saída tem uma
// linha por arquivo, com os números de cada forma separados por espaço.
using System.Collections.Immutable;
using System.Globalization;
using System.Runtime.InteropServices;
using VozCore.Nucleo;
using VozCore.PngTube;

float Opcao(string nome, float padrao) => Array.IndexOf(args, nome) is > 0 and var i ? float.Parse(args[i + 1], CultureInfo.InvariantCulture) : padrao;
var boca = new OpcoesDaBoca();
boca = boca with
{
    Fonemas = !args.Contains("--sem-fonemas"), Confianca = Opcao("--confianca", boca.Confianca),
    VolumeMinimoDb = Opcao("--volume", boca.VolumeMinimoDb), EstabilidadeMs = Opcao("--estabilidade", boca.EstabilidadeMs), DuracaoMinimaMs = Opcao("--duracao", boca.DuracaoMinimaMs),
};
// As imagens não importam aqui: só quais formas o personagem tem.
var animacoes = Enum.GetValues<Visema>().Select(v => new Animacao { Id = v.ToString(), Nome = v.ToString() }).ToImmutableArray();
var p = Personagem.Novo("Prova") with { Animacoes = animacoes, Boca = boca };
p = p with { Camadas = [p.Camadas[0] with { Boca = Enum.GetValues<Visema>().ToImmutableSortedDictionary(v => v, v => v.ToString()) }] };

var arquivos = File.ReadAllLines(args[1]);
var saidas = new string[arquivos.Length];
Parallel.For(0, arquivos.Length, new ParallelOptions { MaxDegreeOfParallelism = 4 }, i =>
{
    using var motor = new MotorVocal();
    motor.CarregarModelo(args[0]);
    using var modulo = new ModuloVisual(0);
    modulo.Carregar(p);
    var som = Ler(arquivos[i]);
    var formas = new List<int>();
    var quadros = new List<Quadro>();
    for (var a = 0; a + 160 <= som.Length; a += 160)
    {
        motor.Alimentar(som.AsSpan(a, 160));
        motor.Processar();
        quadros.Clear();
        motor.LerQuadros(quadros);
        modulo.Publicar(new Leitura([.. quadros], motor.LerFonemas(), []));
        modulo.Avancar(10);
        formas.Add((int)modulo.Desenho().Boca);
    }
    saidas[i] = string.Join(' ', formas);
});
File.WriteAllLines(args[2], saidas);

// Meio segundo de silêncio no fim, para a última palavra chegar à boca.
static float[] Ler(string arquivo)
{
    var b = File.ReadAllBytes(arquivo);
    for (var i = 12; i + 8 <= b.Length; i += 8 + BitConverter.ToInt32(b, i + 4))
        if (b.AsSpan(i, 4).SequenceEqual("data"u8))
            return [.. MemoryMarshal.Cast<byte, short>(b.AsSpan(i + 8, Math.Min(b.Length - i - 8, BitConverter.ToInt32(b, i + 4)) & ~1)).ToArray().Select(v => v / 32768f), .. new float[8000]];
    throw new InvalidDataException(arquivo);
}
