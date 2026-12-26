// Mede quanto o personagem gasta além do motor vocal, no ritmo de uma transmissão de verdade,
// em cada modo de qualidade, com e sem a placa de vídeo.
// Uso: VozCore.ProvaDoConsumo segundos frase.wav...
// O personagem tem 8 camadas de até 1080 pontos, seis bocas e movimentos que nunca param: é
// o caso pesado. A imagem inteira é copiada, como quando o OBS a recebe pela memória.
// No fim, uma animação de 240 quadros, que não cabe inteira na memória.
using System.Collections.Immutable;
using System.Globalization;
using VozCore.Nucleo;
using VozCore.PngTube;

if (args.Length < 2)
{
    Console.Error.WriteLine("Uso: VozCore.ProvaDoConsumo segundos frase.wav...");
    return 2;
}
var segundos = double.Parse(args[0], CultureInfo.InvariantCulture);
var fala = args[1..].SelectMany(Ler).ToArray();
while (fala.Length < 16000 * (segundos + 2)) fala = [.. fala, .. fala];
var pasta = Directory.CreateTempSubdirectory("vozcore-consumo").FullName;
var medidor = new Medidor();
var linhas = new List<string>();
var certo = true;
try
{
    using var banco = new BancoDeVoz(Path.Combine(pasta, "perfis.db"), new SemProtecao());
    using var sessao = new SessaoDeVoz(banco, Path.Combine(AppContext.BaseDirectory, "modelos", "pt-br.vzf"));
    sessao.Aplicar(new Configuracao());
    var personagem = Montar(pasta);

    var (soVoz, memoria) = await Medir(sessao, null);
    linhas.Add($"{"Só a voz",-34} {soVoz,5:0.0}% de um núcleo, {memoria:0} MB");
    foreach (var placa in new[] { false, true })
        foreach (var qualidade in new[] { Qualidade.Economico, Qualidade.Equilibrado, Qualidade.Maxima })
        {
            using var oficina = new Oficina(Path.Combine(pasta, "personagens"), new OpcoesDoPersonagem { Id = personagem.Id, Qualidade = qualidade, UsarPlaca = placa, NoObs = false });
            await oficina.Carregado;
            var opcoes = new OpcoesDoPersonagem { Qualidade = qualidade };
            var (largura, altura) = Oficina.Tamanho(personagem, opcoes.Valores.Lado);
            oficina.Modulo.PedirPrevia(largura, altura);
            await Task.Delay(1500);
            if (placa && !oficina.Modulo.Desenho().UsaPlaca)
            {
                linhas.Add("Placa de vídeo: não há Direct3D aqui");
                break;
            }
            var antes = oficina.Modulo.Desenho();
            var (cpu, mb) = await Medir(sessao, oficina);
            var d = oficina.Modulo.Desenho();
            var porSegundo = (d.Desenhados - antes.Desenhados + d.Repetidos - antes.Repetidos) / segundos;
            linhas.Add($"{qualidade + (placa ? ", placa" : ", processador"),-34} {cpu,5:0.0}% ({cpu - soVoz:+0.0;-0.0} do personagem), {mb:0} MB, {largura}x{altura}, {porSegundo:0.0} por segundo, "
                + $"{d.DesenhoMs:0.00} ms cada, {d.Atrasados - antes.Atrasados} atrasados, voz até o desenho {oficina.Modulo.Voz().EsperaMs:0.0} ms{(placa ? ", " + d.Placa : "")}");
            // Em um computador ocupado o ritmo pode cair um pouco; metade já é problema.
            certo &= porSegundo > opcoes.Valores.PorSegundo * 0.8;
        }
    var longa = MontarLonga(pasta, 240);
    using (var oficina = new Oficina(Path.Combine(pasta, "personagens"), new OpcoesDoPersonagem { Id = longa.Id, UsarPlaca = false, NoObs = false }))
    {
        await oficina.Carregado;
        var (largura, altura) = Oficina.Tamanho(longa, new OpcoesDoPersonagem().Valores.Lado);
        oficina.Modulo.PedirPrevia(largura, altura);
        await Task.Delay(1500);
        var antes = oficina.Modulo.Desenho();
        var (cpu, mb) = await Medir(sessao, oficina);
        var d = oficina.Modulo.Desenho();
        var trocas = (d.Desenhados - antes.Desenhados) / segundos;
        linhas.Add($"{"240 quadros de 720 pontos",-34} {cpu,5:0.0}% ({cpu - soVoz:+0.0;-0.0} do personagem), {mb:0} MB, {trocas:0.0} quadros por segundo, {d.DesenhoMs:0.00} ms cada, {d.Atrasados - antes.Atrasados} atrasados");
        certo &= trocas > 8;
    }
}
finally
{
    Directory.Delete(pasta, true);
}
Console.WriteLine($"{Environment.ProcessorCount} núcleos, {segundos:0} s cada");
foreach (var l in linhas) Console.WriteLine(l);
Console.WriteLine(certo ? "certo" : "FALHOU: o ritmo não foi mantido");
return certo ? 0 : 1;

async Task<(double Cpu, double Memoria)> Medir(SessaoDeVoz sessao, Oficina? oficina)
{
    void Leu(Leitura l) => oficina?.Publicar(l);
    sessao.Leu += Leu;
    sessao.Reproduzir(fala);
    await Task.Delay(700);
    medidor.Medir();
    await Task.Delay(TimeSpan.FromSeconds(segundos));
    medidor.Medir();
    var saida = (medidor.CpuPorCento * Environment.ProcessorCount, medidor.MemoriaMb);
    sessao.Encerrar();
    sessao.Leu -= Leu;
    return saida;
}

static Personagem Montar(string pasta)
{
    var estante = new Estante(Path.Combine(pasta, "personagens"));
    var p = Personagem.Novo("Consumo") with { Largura = 1080, Altura = 1080, Camadas = [] };
    string Imagem(string nome, int largura, int altura, uint cor, float x, float y)
    {
        var arquivo = Path.Combine(pasta, nome + ".png");
        // Uma elipse com a borda macia e a cor variando, como um desenho de verdade.
        File.WriteAllBytes(arquivo, PngDeProva.Criar(largura, altura, (px, py) =>
        {
            var (dx, dy) = ((px + 0.5) / largura * 2 - 1, (py + 0.5) / altura * 2 - 1);
            var fora = Math.Clamp((1 - Math.Sqrt(dx * dx + dy * dy)) * 20, 0, 1);
            return fora == 0 ? 0 : (uint)(fora * 255) << 24 | (cor ^ ((uint)(px * 40 / largura) << 8 | (uint)(py * 40 / altura)));
        }));
        var imagem = estante.Importar(p.Id, [arquivo]).Novas[0] with { AlinharX = 0, AlinharY = 0, X = x, Y = y };
        var a = new Animacao { Id = Personagem.NovoId(), Nome = nome, Imagens = [imagem.Id] };
        p = p with { Imagens = p.Imagens.Add(imagem), Animacoes = p.Animacoes.Add(a) };
        return a.Id;
    }
    void Camada(string nome, string? pai, string? animacao, params Movimento[] movimentos) =>
        p = p with { Camadas = p.Camadas.Add(new Camada { Id = nome, Nome = nome, Pai = pai, Silencio = animacao, Movimentos = [.. movimentos] }) };
    Camada("cabelo-atras", "cabeca", Imagem("cabelo-atras", 760, 800, 0x503070, 160, 20));
    Camada("corpo", null, Imagem("corpo", 820, 620, 0x7040C0, 130, 460), new Movimento());
    Camada("cabeca", "corpo", Imagem("cabeca", 560, 600, 0xF0C0A0, 260, 80), new Movimento { Gesto = Gesto.Balanco, PeriodoMs = 4000 });
    Camada("olhos", "cabeca", Imagem("olhos", 360, 120, 0x203040, 360, 300));
    Camada("boca", "cabeca", null);
    Camada("franja", "cabeca", Imagem("franja", 640, 300, 0x603080, 220, 40));
    Camada("braco", "corpo", Imagem("braco", 240, 460, 0x8050D0, 760, 560), new Movimento { Gesto = Gesto.Balanco, Amplitude = 6, PeriodoMs = 2500 });
    Camada("brilho", null, Imagem("brilho", 1080, 1080, 0xC0A0FF, 0, 0));
    p = p with { Camadas = p.Camadas.Replace(p.Camadas[^1], p.Camadas[^1] with { Opacidade = 0.15f }) };
    var bocas = ImmutableSortedDictionary<Visema, string>.Empty;
    foreach (var (v, i) in new[] { Visema.Fechada, Visema.A, Visema.E, Visema.O, Visema.Labial, Visema.Dental }.Select((v, i) => (v, i)))
        bocas = bocas.Add(v, Imagem($"boca{i}", 160, 30 + i * 18, 0xC03050, 460, 500));
    var boca = p.Camadas.First(c => c.Id == "boca");
    p = p with { Camadas = p.Camadas.Replace(boca, boca with { Boca = bocas }) };
    estante.Salvar(p.Corrigido());
    return p;
}

static Personagem MontarLonga(string pasta, int quantos)
{
    var estante = new Estante(Path.Combine(pasta, "personagens"));
    var p = Personagem.Novo("Longa") with { Largura = 720, Altura = 720 };
    var arquivos = Enumerable.Range(0, quantos).Select(i => Path.Combine(pasta, $"quadro{i:000}.png")).ToArray();
    Parallel.For(0, quantos, i => File.WriteAllBytes(arquivos[i], PngDeProva.Criar(720, 720, (x, y) => 0xFF000000 | (uint)(x * 40 / 720) << 18 | (uint)(y * 40 / 720) << 10 | (uint)i)));
    var imagens = estante.Importar(p.Id, arquivos).Novas;
    var a = new Animacao { Id = Personagem.NovoId(), Nome = "Longa", Imagens = [.. imagens.Select(i => i.Id)], PorSegundo = 12 };
    p = (p with { Imagens = imagens, Animacoes = [a], Camadas = [p.Camadas[0] with { Silencio = a.Id, Fala = a.Id, Movimentos = [] }] }).Corrigido();
    estante.Salvar(p);
    return p;
}

static float[] Ler(string arquivo)
{
    var b = File.ReadAllBytes(arquivo);
    return [.. Enumerable.Range(0, (b.Length - 44) / 2).Select(i => BitConverter.ToInt16(b, 44 + i * 2) / 32768f)];
}
