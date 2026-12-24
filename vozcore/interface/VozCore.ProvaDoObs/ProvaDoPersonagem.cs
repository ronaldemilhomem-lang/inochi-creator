using System.Buffers.Binary;
using System.Diagnostics;
using System.IO.Compression;
using System.Text;
using VozCore.Nucleo;
using VozCore.PngTube;

/// <summary>
/// O personagem do PNGTube dentro do OBS: uma cor calado, outra falando e um canto
/// transparente, para conferir pelos pontos do que o OBS mostra.
/// </summary>
internal sealed class ProvaDoPersonagem : IDisposable
{
    public const string Fonte = "Personagem", OutraCena = "Só o personagem", SemPersonagem = "Sem o personagem";
    private const uint Azul = 0xFF2040FF, Vermelho = 0xFFFF3020;
    private const int Lado = 400;
    private readonly string _pasta = Directory.CreateTempSubdirectory("vozcore-personagem").FullName;
    private readonly Estante _estante;
    private readonly Personagem _personagem;
    private readonly ClienteDoObs _obs;
    private readonly Action<string, bool, string> _conferir;
    private ModuloVisual? _modulo;

    public ProvaDoPersonagem(ClienteDoObs obs, Action<string, bool, string> conferir)
    {
        (_obs, _conferir) = (obs, conferir);
        _estante = new(Path.Combine(_pasta, "personagens"));
        var p = Personagem.Novo("Prova") with { Largura = Lado, Altura = Lado };
        string Imagem(string nome, uint cor)
        {
            var arquivo = Path.Combine(_pasta, nome + ".png");
            File.WriteAllBytes(arquivo, Png(cor));
            var imagem = _estante.Importar(p.Id, [arquivo]).Novas[0];
            var a = new Animacao { Id = Personagem.NovoId(), Nome = nome, Imagens = [imagem.Id] };
            p = p with { Imagens = p.Imagens.Add(imagem), Animacoes = p.Animacoes.Add(a) };
            return a.Id;
        }
        var (calado, falando) = (Imagem("calado", Azul), Imagem("falando", Vermelho));
        _personagem = p with { Camadas = [p.Camadas[0] with { Silencio = calado, Fala = falando, Movimentos = [] }] };
    }

    public void Publicar(Leitura leitura) => _modulo?.Publicar(leitura);

    private void Abrir(ModoDeDesenho modo, int lado = 0)
    {
        _modulo?.Dispose();
        _modulo = new ModuloVisual(30);
        _modulo.DefinirDesenho(new(lado, lado, 30, modo));
        _modulo.Carregar(_personagem, _estante.PastaDasImagens(_personagem.Id));
        _modulo.DefinirSaida();
    }

    public void Dispose()
    {
        _modulo?.Dispose();
        _modulo = null;
        if (Directory.Exists(_pasta)) Directory.Delete(_pasta, true);
    }

    public async Task Rodar(SessaoDeVoz sessao, float[] fala, string cena, string saida)
    {
        Abrir(OperatingSystem.IsWindows() ? ModoDeDesenho.PlacaImitada : ModoDeDesenho.Processador);
        await _obs.Pedir("CreateScene", new() { ["sceneName"] = OutraCena });
        await _obs.Pedir("CreateScene", new() { ["sceneName"] = SemPersonagem });
        await _obs.Pedir("CreateInput", new() { ["sceneName"] = cena, ["inputName"] = Fonte, ["inputKind"] = "vozcore_personagem" });
        await _obs.Pedir("CreateSceneItem", new() { ["sceneName"] = OutraCena, ["sourceName"] = Fonte });
        await Cena(cena);

        var (p, s) = await Esperar(x => x.Meio == Azul);
        var e = _modulo!.Saida();
        _conferir("o personagem aparece no OBS", p.Meio == Azul, $"em {s:0.0} s, {(e.Meio == MeioDaSaida.Placa ? "pela placa de vídeo" : "pela memória")}, {_modulo.Desenho().Placa}");
        _conferir("com o fundo transparente", p.Canto >> 24 == 0, $"{p.Canto:X8}");
        _conferir("no tamanho do personagem", p.Largura == Lado, $"{p.Largura}");
        if (OperatingSystem.IsWindows()) _conferir("a imagem não passa pelo processador", e.Meio == MeioDaSaida.Placa, $"{e}");

        sessao.Reproduzir(fala);
        (p, _) = await Esperar(x => x.Meio == Vermelho);
        _conferir("a boca abre com a voz", p.Meio == Vermelho && sessao.Ligada, $"{p.Meio:X8}");
        while (sessao.Ligada) await Task.Delay(50);
        (p, _) = await Esperar(x => x.Meio == Azul);
        _conferir("e fecha no silêncio", p.Meio == Azul, $"{p.Meio:X8}");

        await Cena(OutraCena);
        await Task.Delay(500);
        (p, _) = await Esperar(x => x.Meio == Azul);
        _conferir("aparece também em outra cena", p.Meio == Azul && _modulo.Saida().Recebendo, "");
        await Cena(SemPersonagem);
        await Task.Delay(3000);
        var antes = _modulo.Desenho().Desenhados;
        sessao.Reproduzir(fala);
        while (sessao.Ligada) await Task.Delay(50);
        _conferir("fora das cenas, não gasta nada", !_modulo.Saida().Recebendo && _modulo.Desenho().Desenhados == antes, $"{_modulo.Desenho().Desenhados - antes} desenhos durante a fala");
        await Cena(cena);

        // Fechar o VozCore, abrir de novo e mudar a qualidade com o OBS aberto.
        _modulo.Dispose();
        _modulo = null;
        (p, s) = await Esperar(x => x.Meio >> 24 == 0);
        _conferir("some com o VozCore fechado", p.Meio >> 24 == 0, $"em {s:0.0} s");
        Abrir(ModoDeDesenho.Processador, 200);
        (p, s) = await Esperar(x => x.Meio == Azul);
        e = _modulo!.Saida();
        _conferir("volta sozinho, agora sem placa de vídeo", p.Meio == Azul && e.Meio == MeioDaSaida.Memoria, $"em {s:0.0} s");
        _conferir("a qualidade não muda o tamanho na cena", p.Largura == Lado && e.Largura == 200, $"{p.Largura} no OBS, {e.Largura} desenhados");
        await File.WriteAllBytesAsync(Path.Combine(saida, "personagem.png"), await Foto());
        Abrir(OperatingSystem.IsWindows() ? ModoDeDesenho.PlacaImitada : ModoDeDesenho.Processador); // continua ligado no resto da prova
    }

    /// <summary>Se o personagem continua no ar e quanto custou.</summary>
    public string Andamento()
    {
        var (d, s) = (_modulo!.Desenho(), _modulo.Saida());
        return $"personagem {(s.Recebendo ? "no ar" : "FORA DO AR")}, {s.Enviados} imagens enviadas, {d.DesenhoMs:0.0} ms cada, {d.Atrasados} atrasadas, {d.Recuperacoes} falhas da placa";
    }

    public bool NoAr => _modulo!.Saida().Recebendo;

    private Task Cena(string nome) => _obs.Pedir("SetCurrentProgramScene", new() { ["sceneName"] = nome });

    private async Task<byte[]> Foto()
    {
        var r = await _obs.Pedir("GetSourceScreenshot", new() { ["sourceName"] = Fonte, ["imageFormat"] = "png" });
        return Convert.FromBase64String(((string)r["imageData"]!).Split(',')[1]);
    }

    private async Task<((uint Meio, uint Canto, int Largura) Pontos, double Segundos)> Esperar(Func<(uint Meio, uint Canto, int Largura), bool> como)
    {
        var relogio = Stopwatch.StartNew();
        while (true)
        {
            var p = Ler(await Foto());
            if (como(p) || relogio.Elapsed.TotalSeconds > 10) return (p, relogio.Elapsed.TotalSeconds);
            await Task.Delay(50);
        }
    }

    // --- PNG, só com o que esta prova usa ---

    private static byte[] Png(uint argb)
    {
        var cru = new byte[(Lado * 4 + 1) * Lado];
        for (var y = 0; y < Lado; y++)
            for (var x = y < 40 ? 40 : 0; x < Lado; x++) // o canto de cima fica transparente
                BinaryPrimitives.WriteUInt32BigEndian(cru.AsSpan(y * (Lado * 4 + 1) + 1 + x * 4), argb << 8 | argb >> 24);
        var z = new MemoryStream();
        using (var c = new ZLibStream(z, CompressionLevel.Fastest, true)) c.Write(cru);
        var s = new MemoryStream();
        s.Write([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
        var ihdr = new byte[13];
        BinaryPrimitives.WriteInt32BigEndian(ihdr, Lado);
        BinaryPrimitives.WriteInt32BigEndian(ihdr.AsSpan(4), Lado);
        (ihdr[8], ihdr[9]) = (8, 6);
        foreach (var (tipo, dados) in new[] { ("IHDR", ihdr), ("IDAT", z.ToArray()), ("IEND", Array.Empty<byte>()) })
        {
            byte[] corpo = [.. Encoding.ASCII.GetBytes(tipo), .. dados];
            var n = new byte[4];
            BinaryPrimitives.WriteInt32BigEndian(n, dados.Length);
            s.Write(n);
            s.Write(corpo);
            var crc = 0xFFFFFFFFu;
            foreach (var b in corpo)
            {
                crc ^= b;
                for (var k = 0; k < 8; k++) crc = (crc & 1) != 0 ? 0xEDB88320u ^ (crc >> 1) : crc >> 1;
            }
            BinaryPrimitives.WriteUInt32BigEndian(n, ~crc);
            s.Write(n);
        }
        return s.ToArray();
    }

    /// <summary>O ponto do meio e o do canto, em ARGB.</summary>
    private static (uint Meio, uint Canto, int Largura) Ler(byte[] png)
    {
        int l = 0, a = 0, canais = 0;
        var z = new MemoryStream();
        for (var i = 8; i < png.Length;)
        {
            var n = BinaryPrimitives.ReadInt32BigEndian(png.AsSpan(i));
            var tipo = Encoding.ASCII.GetString(png, i + 4, 4);
            var dados = png.AsSpan(i + 8, n);
            if (tipo == "IHDR") (l, a, canais) = (BinaryPrimitives.ReadInt32BigEndian(dados), BinaryPrimitives.ReadInt32BigEndian(dados[4..]), dados[9] == 6 ? 4 : 3);
            if (tipo == "IDAT") z.Write(dados);
            i += n + 12;
        }
        z.Position = 0;
        using var d = new ZLibStream(z, CompressionMode.Decompress);
        var largura = l * canais;
        var (antes, linha) = (new byte[largura], new byte[largura]);
        (uint, uint) pontos = default;
        for (var y = 0; y < a; y++)
        {
            var filtro = d.ReadByte();
            d.ReadExactly(linha);
            for (var x = 0; x < largura; x++)
            {
                var (e, c, ec) = (x >= canais ? linha[x - canais] : 0, antes[x], x >= canais ? antes[x - canais] : 0);
                var (pe, pc, pec) = (Math.Abs(c - ec), Math.Abs(e - ec), Math.Abs(e + c - 2 * ec));
                linha[x] += (byte)(filtro switch { 1 => e, 2 => c, 3 => (e + c) / 2, 4 => pe <= pc && pe <= pec ? e : pc <= pec ? c : ec, _ => 0 });
            }
            uint Ponto(int x) => (canais == 4 ? (uint)linha[x * 4 + 3] << 24 : 0xFF000000) | (uint)linha[x * canais] << 16 | (uint)linha[x * canais + 1] << 8 | linha[x * canais + 2];
            if (y == 5) pontos.Item2 = Ponto(5);
            if (y == a / 2) pontos.Item1 = Ponto(l / 2);
            (antes, linha) = (linha, antes);
        }
        return (pontos.Item1, pontos.Item2, l);
    }
}
