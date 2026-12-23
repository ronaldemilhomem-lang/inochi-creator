// Treina um perfil por pessoa com palavras recortadas de gravações reais, pelo mesmo
// caminho do aplicativo (avaliar, conferir, guardar no banco, adaptar), e mede:
//   - quantas amostras certas são aceitas, inclusive mais baixas e mais rápidas;
//   - quantas trocadas (outra palavra no lugar) são separadas;
//   - quanto o treino ajuda em palavras que ficaram de fora dele, com e sem a conferência.
// Uso: VozCore.ProvaDoTreino modelo.vzf lista.txt
// lista.txt: pessoa<TAB>texto<TAB>arquivo.wav<TAB>primeiro quadro<TAB>quadros (de 10 ms)
using System.Collections.Concurrent;
using System.Globalization;
using VozCore.Nucleo;

const int Treino = 12, Trocadas = 6;
var modelo = args[0];
var pessoas = File.ReadLines(args[1]).Select(l => l.Split('\t'))
    .Select(c => (Pessoa: c[0], Texto: c[1], Arquivo: c[2], Inicio: int.Parse(c[3]), Quadros: int.Parse(c[4])))
    .GroupBy(l => l.Pessoa).Where(g => g.Count() >= 2 * Treino).ToList();
var contas = new ConcurrentDictionary<string, (int Sim, int Total)>();
var motivos = new ConcurrentDictionary<string, int>();
var notas = new ConcurrentBag<(double Geral, double Certo, double Conferido, double SemConferir)>();
void Contar(string nome, bool sim) => contas.AddOrUpdate(nome, (sim ? 1 : 0, 1), (_, v) => (v.Sim + (sim ? 1 : 0), v.Total + 1));

Parallel.ForEach(pessoas, new ParallelOptions { MaxDegreeOfParallelism = 4 }, pessoa =>
{
    var pasta = Directory.CreateTempSubdirectory("vozcore").FullName;
    try
    {
        using var motor = new MotorVocal();
        motor.CarregarModelo(modelo);
        using var banco = new BancoDeVoz(Path.Combine(pasta, "p.db"), new SemProtecao());
        using var treino = new Treinamento(motor, banco, modelo);
        var perfil = banco.CriarPerfil("P");
        treino.Usar(perfil);
        // Só entram as que passam na avaliação de sempre: volume, ruído, duração.
        var boas = pessoa.Select(p => (p.Texto, Som: Recortar(p.Arquivo, p.Inicio, p.Quadros)))
            .Where(p => motor.Avaliar(p.Som, false).Amostra is not null).ToList();
        if (boas.Count < Treino + 4) return;
        var itens = boas.Select(b => b.Texto).Distinct().ToDictionary(t => t, t => banco.CriarItem(perfil.Id, TipoDeItem.Palavra, t));
        bool Gravar(string texto, float[] som, string? conta)
        {
            var a = treino.Adicionar(itens[texto], som);
            if (a.Amostra is null) return false;
            treino.Atualizar(itens[texto]);
            if (conta is not null)
            {
                Contar(conta, a.Separada.Length == 0);
                if (a.Separada.Length > 0)
                    motivos.AddOrUpdate($"{conta}: {(a.Separada.StartsWith("Não parece") ? "Não parece com o item." : a.Separada)}", 1, (_, n) => n + 1);
            }
            return true;
        }
        var (usar, fora) = (boas.Take(Treino).ToList(), boas.Skip(Treino).ToList());
        // Não basta a nota da palavra certa: um modelo borrado dá nota boa a tudo. Vale quantas
        // vezes ela fica na frente de todas as outras palavras da pessoa.
        double Nota(float[]? adaptacao) => 100 * fora.Average(b =>
        {
            var amostra = motor.Avaliar(b.Som, false).Amostra!;
            return itens.MaxBy(i => motor.Conferir(i.Value.Pronuncia, amostra, adaptacao) ?? -100).Key == b.Texto ? 1.0 : 0;
        });
        foreach (var b in usar) Gravar(b.Texto, b.Som, "certas aceitas");
        var certo = motor.LerAdaptacao();
        foreach (var b in usar.Take(4)) Gravar(b.Texto, [.. b.Som.Select(x => x * 0.35f)], "certas, 9 dB mais baixas, aceitas");
        foreach (var b in usar.Take(4)) Gravar(b.Texto, Acelerar(b.Som, 1.2), "certas, 20% mais rápidas e agudas, aceitas");
        foreach (var a in banco.TodasAsAmostras(perfil.Id).Skip(usar.Count).ToList()) banco.ExcluirAmostra(a.Item, a.Amostra);
        for (var i = 0; i < Trocadas; i++)
        {
            var outra = usar[(i + Treino / 2) % usar.Count];
            if (outra.Texto != usar[i].Texto) Gravar(usar[i].Texto, outra.Som, "trocadas aceitas por engano");
        }
        treino.Atualizar(itens[usar[0].Texto]);
        var conferido = motor.LerAdaptacao();
        foreach (var a in banco.TodasAsAmostras(perfil.Id).Where(a => !a.EmUso).ToList()) treino.Separar(a.Item, a.Amostra, false);
        treino.Atualizar(itens[usar[0].Texto]);
        notas.Add((Nota(null), Nota(certo), Nota(conferido), Nota(motor.LerAdaptacao())));
    }
    finally
    {
        Directory.Delete(pasta, true);
    }
});

var pt = CultureInfo.GetCultureInfo("pt-BR");
Console.WriteLine($"{notas.Count} pessoas");
foreach (var (nome, v) in contas.OrderBy(c => c.Key)) Console.WriteLine(string.Create(pt, $"  {nome}: {v.Sim} de {v.Total} ({(double)v.Sim / v.Total:P1})"));
foreach (var (nome, n) in motivos.OrderBy(m => m.Key)) Console.WriteLine($"    {nome} {n}");
Console.WriteLine("Palavras fora do treino em que a certa ficou em primeiro lugar:");
Console.WriteLine(string.Create(pt, $"  sem treino {notas.Average(n => n.Geral):0.0}%; só com certas {notas.Average(n => n.Certo):0.0}% (melhorou em {notas.Count(n => n.Certo > n.Geral)}, piorou em {notas.Count(n => n.Certo < n.Geral)})"));
Console.WriteLine(string.Create(pt, $"  com trocadas no meio: com a conferência {notas.Average(n => n.Conferido):0.0}%, sem ela {notas.Average(n => n.SemConferir):0.0}%"));
return 0;

// A palavra entre duas pausas tiradas do começo da mesma gravação.
static float[] Recortar(string arquivo, int inicio, int quadros)
{
    const int Pausa = 6400, Rampa = 160;
    var tudo = new List<float>();
    var bytes = File.ReadAllBytes(arquivo);
    var dados = bytes.AsSpan().IndexOf("data"u8) + 8;
    for (var i = dados; i + 1 < bytes.Length; i += 2) tudo.Add(BitConverter.ToInt16(bytes, i) / 32768f);
    var x = tudo.GetRange(inicio * 160, Math.Min(quadros * 160, tudo.Count - inicio * 160)).ToArray();
    for (var i = 0; i < Rampa && i < x.Length; i++)
    {
        x[i] *= (float)i / Rampa;
        x[^(i + 1)] *= (float)i / Rampa;
    }
    var pausa = Enumerable.Range(0, Pausa).Select(i => tudo[(i / 1600 % 2 == 0 ? i % 1600 : 1599 - i % 1600)]).ToArray();
    return [.. pausa, .. x, .. pausa];
}

static float[] Acelerar(float[] x, double vezes)
{
    var y = new float[(int)(x.Length / vezes) - 1];
    for (var i = 0; i < y.Length; i++)
    {
        var p = i * vezes;
        var k = (int)p;
        y[i] = (float)(x[k] + (p - k) * (x[k + 1] - x[k]));
    }
    return y;
}

/// <summary>O banco daqui dura um minuto e é apagado; não precisa da conta do Windows.</summary>
internal sealed class SemProtecao : IProtecaoDaChave
{
    public byte[] Fechar(byte[] chave) => chave;
    public byte[] Abrir(byte[] fechada) => fechada;
}
