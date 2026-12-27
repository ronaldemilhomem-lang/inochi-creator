using System.Collections.Immutable;
using System.Globalization;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace VozCore.PngTube;

/// <summary>Um arquivo que não entrou no personagem, e por quê.</summary>
public sealed record Recusada(string Arquivo, string Motivo);

/// <summary>Um personagem guardado, sem as imagens.</summary>
/// <param name="Miniatura">O arquivo da imagem que o representa; nulo se não há.</param>
public sealed record Resumo(string Id, string Nome, int Imagens, DateTime Mudou, string Descricao = "", string? Miniatura = null);

/// <summary>Uma edição que não chegou a ser salva.</summary>
/// <param name="Novo">O personagem ainda não existia.</param>
public sealed record Rascunho(Personagem Personagem, DateTime Quando, bool Novo);

/// <summary>“quadro2” antes de “quadro10”, como a pessoa espera.</summary>
public sealed class OrdemDosArquivos : IComparer<string>
{
    public static readonly OrdemDosArquivos Unica = new();
    public int Compare(string? x, string? y) => string.Compare(x, y, CultureInfo.CurrentCulture, CompareOptions.IgnoreCase | CompareOptions.NumericOrdering);
}

/// <summary>
/// Os personagens no disco: uma pasta para cada um, com <c>personagem.json</c> e as imagens
/// dentro de <c>imagens</c>. O nome de cada imagem é o resumo do conteúdo, então duas
/// iguais ocupam o lugar de uma e desfazer uma troca sempre encontra a anterior.
/// </summary>
public sealed class Estante(string pasta)
{
    public const string Extensao = ".vozpng";
    private const string ArquivoDoPersonagem = "personagem.json";
    private const string ArquivoDoRascunho = "rascunho.json";
    // Como o personagem estava antes de a versão nova gravar por cima.
    private const string CopiaDoFormatoAntigo = "personagem.formato1.json";
    private const long MaiorArquivo = 64L << 20;      // o mesmo limite do módulo em C++
    private const long MaiorPersonagem = 1024L << 20; // com todas as imagens
    private const long MaiorProjeto = 16L << 20;

    internal static readonly JsonSerializerOptions Opcoes = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        Converters = { new JsonStringEnumConverter(JsonNamingPolicy.CamelCase) },
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping, // acentos legíveis; o arquivo nunca vai para uma página
        MaxDepth = 32,
    };

    public string Pasta { get; } = Path.GetFullPath(pasta);

    private string PastaDe(string id) => Personagem.IdValido(id) ? Path.Combine(Pasta, id) : throw new ErroDoPngTubeException("Esse personagem não existe.");
    public string PastaDasImagens(string id) => Path.Combine(PastaDe(id), "imagens");
    public string CaminhoDe(string id, ImagemPng imagem) => Path.Combine(PastaDasImagens(id), imagem.Arquivo);

    public bool Existe(string id) => Personagem.IdValido(id) && Directory.Exists(PastaDe(id));

    public IReadOnlyList<Resumo> Listar()
    {
        if (!Directory.Exists(Pasta)) return [];
        var saida = new List<Resumo>();
        foreach (var arquivo in Directory.EnumerateDirectories(Pasta).Select(d => Path.Combine(d, ArquivoDoPersonagem)).Where(File.Exists))
        {
            var id = Path.GetFileName(Path.GetDirectoryName(arquivo))!;
            if (!Personagem.IdValido(id)) continue;
            // Um personagem estragado aparece na lista, para a pessoa poder tentar abrir ou apagar.
            var p = Ler(arquivo) ?? Ler(arquivo + ".anterior");
            saida.Add(new Resumo(id, p?.Nome is { Length: > 0 } nome ? nome : "Personagem danificado", p is null || p.Imagens.IsDefault ? 0 : p.Imagens.Length, File.GetLastWriteTime(arquivo),
                p?.Descricao ?? "", p?.Corrigido() is { } bom && bom.Rosto() is { } rosto ? CaminhoDe(id, rosto) : null));
        }
        return [.. saida.OrderBy(r => r.Nome, StringComparer.CurrentCultureIgnoreCase)];
    }

    /// <summary>Quem já usa uma tecla em uma reação ou condição, entre todos os personagens.</summary>
    /// <param name="emUso">Vale no lugar do que está no disco, que pode ainda não ter a última mudança.</param>
    /// <returns>O nome do personagem e o da reação; esta é vazia quando a tecla está só em uma condição.</returns>
    public (string Personagem, string Reacao)? QuemUsa(int tecla, Personagem? emUso)
    {
        foreach (var r in Listar())
        {
            var p = r.Id == emUso?.Id ? emUso : Ler(Path.Combine(PastaDe(r.Id), ArquivoDoPersonagem))?.Corrigido();
            if (p is not null && Oficina.Teclas(p).Contains(tecla)) return (p.Nome, p.Expressoes.FirstOrDefault(e => e.Tecla == tecla)?.Nome ?? "");
        }
        return null;
    }

    /// <summary>Abre um personagem. Se o arquivo se estragou, usa a cópia do salvamento anterior.</summary>
    public Personagem Abrir(string id, out bool recuperado)
    {
        var arquivo = Path.Combine(PastaDe(id), ArquivoDoPersonagem);
        var p = Ler(arquivo);
        recuperado = p is null;
        p ??= Ler(arquivo + ".anterior") ?? throw new ErroDoPngTubeException("O arquivo deste personagem está danificado e não há cópia anterior.");
        if (p.Formato > Personagem.FormatoAtual) throw new ErroDoPngTubeException("Este personagem foi feito em uma versão mais nova do VozCore. Atualize o programa para abrir.");
        return DeAntes(p.Corrigido() with { Id = id });
    }

    private Personagem DeAntes(Personagem p) => Aparicoes.DeAntes(p, i => ModuloVisual.Desenhado(CaminhoDe(p.Id, i)));

    private static Personagem? Ler(string arquivo)
    {
        try
        {
            if (!File.Exists(arquivo) || new FileInfo(arquivo).Length > MaiorProjeto) return null;
            return JsonSerializer.Deserialize<Personagem>(File.ReadAllBytes(arquivo), Opcoes);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException or JsonException or NotSupportedException)
        {
            return null;
        }
    }

    /// <summary>Grava ao lado e troca de uma vez; a versão de antes fica guardada.</summary>
    public void Salvar(Personagem p)
    {
        var arquivo = Path.Combine(PastaDe(p.Id), ArquivoDoPersonagem);
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(arquivo)!);
            using (var f = new FileStream(arquivo + ".novo", FileMode.Create, FileAccess.Write))
            {
                JsonSerializer.Serialize(f, p, Opcoes);
                f.Flush(flushToDisk: true);
            }
            GuardarFormatoAntigo(p.Id, arquivo);
            if (File.Exists(arquivo)) File.Move(arquivo, arquivo + ".anterior", true);
            File.Move(arquivo + ".novo", arquivo, true);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            throw new ErroDoPngTubeException("Não consegui salvar o personagem: a pasta está cheia ou sem permissão para gravar.", erro);
        }
    }

    private readonly HashSet<string> _conferidos = [];

    // Uma vez só: o original de um personagem antigo fica ao lado, com as imagens que ele usa.
    private void GuardarFormatoAntigo(string id, string arquivo)
    {
        lock (_conferidos) if (!_conferidos.Add(id)) return;
        var copia = Path.Combine(PastaDe(id), CopiaDoFormatoAntigo);
        if (!File.Exists(copia) && Ler(arquivo) is { Formato: < Personagem.FormatoAtual }) File.Copy(arquivo, copia);
    }

    /// <summary>
    /// A mesma mudança em todos os personagens guardados, e nas edições que ficaram por salvar.
    /// Quem devolve o mesmo objeto não é regravado.
    /// </summary>
    /// <param name="menos">O que está em uso, que muda por outro caminho.</param>
    /// <returns>Os que não puderam mudar.</returns>
    public IReadOnlyList<string> MudarTodos(Func<Personagem, Personagem> mudar, string? menos = null)
    {
        var falhas = new List<string>();
        var rascunhos = Rascunhos(); // antes de salvar: um personagem mais novo faria o rascunho parecer velho
        foreach (var r in Listar().Where(r => r.Id != menos))
        {
            try
            {
                var p = Abrir(r.Id, out _);
                if (mudar(p) is var novo && !ReferenceEquals(novo, p)) Salvar(novo);
            }
            catch (ErroDoPngTubeException)
            {
                falhas.Add(r.Nome);
            }
        }
        foreach (var r in rascunhos) SalvarRascunho(mudar(r.Personagem));
        return falhas;
    }

    // --- O que ainda não foi salvo ---

    /// <summary>Guarda a edição em andamento, sem tocar no personagem salvo.</summary>
    internal void SalvarRascunho(Personagem p)
    {
        var arquivo = Path.Combine(PastaDe(p.Id), ArquivoDoRascunho);
        try
        {
            Directory.CreateDirectory(PastaDe(p.Id));
            using (var f = new FileStream(arquivo + ".novo", FileMode.Create, FileAccess.Write))
            {
                JsonSerializer.Serialize(f, p, Opcoes);
                f.Flush(flushToDisk: true);
            }
            File.Move(arquivo + ".novo", arquivo, true);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            // Só perde a recuperação; salvar o personagem avisa do problema.
        }
    }

    /// <summary>
    /// As edições que não chegaram a ser salvas, da mais nova para a mais velha: o programa
    /// fechou no meio. Um rascunho mais velho que o personagem salvo já não interessa.
    /// </summary>
    public IReadOnlyList<Rascunho> Rascunhos()
    {
        if (!Directory.Exists(Pasta)) return [];
        var saida = new List<Rascunho>();
        foreach (var arquivo in Directory.EnumerateDirectories(Pasta).Select(d => Path.Combine(d, ArquivoDoRascunho)).Where(File.Exists))
        {
            var id = Path.GetFileName(Path.GetDirectoryName(arquivo))!;
            var salvo = Path.Combine(Path.GetDirectoryName(arquivo)!, ArquivoDoPersonagem);
            var (quando, novo) = (File.GetLastWriteTime(arquivo), !File.Exists(salvo));
            if (!Personagem.IdValido(id) || (!novo && File.GetLastWriteTime(salvo) > quando) || Ler(arquivo) is not { } p || p.Formato > Personagem.FormatoAtual) continue;
            saida.Add(new(DeAntes(p.Corrigido() with { Id = id }), quando, novo));
        }
        return [.. saida.OrderByDescending(r => r.Quando)];
    }

    /// <summary>Joga fora a edição em andamento. Um personagem que nunca foi salvo sai inteiro.</summary>
    public void EsquecerRascunho(string id)
    {
        try
        {
            File.Delete(Path.Combine(PastaDe(id), ArquivoDoRascunho));
            var arquivo = Path.Combine(PastaDe(id), ArquivoDoPersonagem);
            if (Existe(id) && !File.Exists(arquivo) && !File.Exists(arquivo + ".anterior")) Excluir(id);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            // Fica para a próxima vez.
        }
    }

    public void Excluir(string id)
    {
        var de = PastaDe(id);
        if (Directory.Exists(de)) Directory.Delete(de, true);
    }

    /// <summary>
    /// Confere os PNGs e copia para dentro do personagem. As pastas entram com o que há nelas.
    /// Um arquivo ruim não impede os outros.
    /// </summary>
    public (ImmutableArray<ImagemPng> Novas, IReadOnlyList<Recusada> Recusadas) Importar(string id, IEnumerable<string> caminhos)
    {
        var novas = ImmutableArray.CreateBuilder<ImagemPng>();
        var recusadas = new List<Recusada>();
        foreach (var caminho in caminhos.SelectMany(Abrir))
        {
            var nome = Path.GetFileName(caminho);
            if (novas.Count >= Personagem.MaximoDeItens)
            {
                recusadas.Add(new(nome, "Há imagens demais. Importe em partes."));
                break;
            }
            try
            {
                novas.Add(Guardar(id, caminho));
            }
            catch (Exception erro) when (erro is ErroDoPngTubeException or IOException or UnauthorizedAccessException)
            {
                recusadas.Add(new(nome, erro is ErroDoPngTubeException ? erro.Message : "O arquivo está em uso, sumiu ou não pode ser lido."));
            }
        }
        return (novas.ToImmutable(), recusadas);

        static IEnumerable<string> Abrir(string c)
        {
            if (!Directory.Exists(c)) return [c];
            try
            {
                return Directory.GetFiles(c, "*.png").Order(OrdemDosArquivos.Unica);
            }
            catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
            {
                return [c];
            }
        }
    }

    private ImagemPng Guardar(string id, string caminho)
    {
        if (new FileInfo(caminho) is { Exists: true, Length: > MaiorArquivo }) throw new ErroDoPngTubeException(Textos.Grande);
        // Copia primeiro e confere a cópia: o arquivo de fora pode mudar no meio.
        var dados = File.ReadAllBytes(caminho);
        var pastaDasImagens = PastaDasImagens(id);
        Directory.CreateDirectory(pastaDasImagens);
        var arquivo = Convert.ToHexStringLower(SHA256.HashData(dados)) + ".png";
        var destino = Path.Combine(pastaDasImagens, arquivo);
        var provisorio = destino + ".novo";
        try
        {
            if (!File.Exists(destino) || new FileInfo(destino).Length != dados.Length)
            {
                File.WriteAllBytes(provisorio, dados);
                File.Move(provisorio, destino, true);
            }
            var i = ModuloVisual.Examinar(destino);
            if (i.Vazia) throw new ErroDoPngTubeException("A imagem é toda transparente: não há nada para mostrar.");
            return new ImagemPng
            {
                Id = Personagem.NovoId(), Nome = Path.GetFileNameWithoutExtension(caminho), Arquivo = arquivo,
                Largura = i.Largura, Altura = i.Altura, Transparente = i.Transparente,
            };
        }
        catch
        {
            File.Delete(provisorio);
            // Só some o que acabou de chegar e não presta.
            if (File.Exists(destino) && !Usada(id, arquivo)) File.Delete(destino);
            throw;
        }
    }

    private bool Usada(string id, string arquivo) => Ler(Path.Combine(PastaDe(id), ArquivoDoPersonagem)) is { Imagens.IsDefault: false } p && p.Imagens.Any(i => i.Arquivo == arquivo);

    /// <summary>Os arquivos de imagem que estão na pasta do personagem agora.</summary>
    internal HashSet<string> ArquivosDe(string id) => Directory.Exists(PastaDasImagens(id)) ? [.. Directory.EnumerateFiles(PastaDasImagens(id)).Select(a => Path.GetFileName(a))] : [];

    /// <summary>Desfaz as importações de uma edição cancelada: só o que não estava na pasta antes.</summary>
    internal void Descartar(string id, HashSet<string> antes)
    {
        try
        {
            File.Delete(Path.Combine(PastaDe(id), ArquivoDoRascunho));
            var novo = !File.Exists(Path.Combine(PastaDe(id), ArquivoDoPersonagem)) && !File.Exists(Path.Combine(PastaDe(id), ArquivoDoPersonagem + ".anterior"));
            foreach (var arquivo in ArquivosDe(id).Except(antes)) File.Delete(Path.Combine(PastaDasImagens(id), arquivo));
            if (novo && antes.Count == 0) Excluir(id);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            // Sobra algum arquivo, que sai quando o personagem for aberto.
        }
    }

    /// <summary>Apaga as imagens que nem o personagem nem a cópia anterior usam. Só ao abrir, quando não há o que desfazer.</summary>
    public void Limpar(Personagem p)
    {
        var pastaDasImagens = PastaDasImagens(p.Id);
        if (!Directory.Exists(pastaDasImagens)) return;
        var outros = new[] { ArquivoDoPersonagem + ".anterior", ArquivoDoRascunho, CopiaDoFormatoAntigo }.Select(a => Ler(Path.Combine(PastaDe(p.Id), a)));
        var usadas = outros.Where(o => o is { Imagens.IsDefault: false }).SelectMany(o => o!.Imagens).Concat(p.Imagens).Select(i => i.Arquivo).ToHashSet();
        foreach (var arquivo in Directory.EnumerateFiles(pastaDasImagens).Where(a => !usadas.Contains(Path.GetFileName(a))))
        {
            try
            {
                File.Delete(arquivo);
            }
            catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
            {
                // Fica para a próxima vez.
            }
        }
    }

    public Personagem Duplicar(Personagem p, string nome)
    {
        var copia = p with { Id = Personagem.NovoId(), Nome = nome };
        CopiarImagens(p, PastaDasImagens(p.Id), PastaDasImagens(copia.Id));
        Salvar(copia);
        return copia;
    }

    private static void CopiarImagens(Personagem p, string de, string para)
    {
        Directory.CreateDirectory(para);
        foreach (var arquivo in p.Imagens.Select(i => i.Arquivo).Distinct())
            if (File.Exists(Path.Combine(de, arquivo))) File.Copy(Path.Combine(de, arquivo), Path.Combine(para, arquivo), true);
    }

    /// <summary>Um arquivo só, com o personagem e as imagens que ele usa.</summary>
    public void Exportar(Personagem p, string destino)
    {
        var provisorio = destino + ".novo";
        try
        {
            File.Delete(provisorio);
            using (var zip = ZipFile.Open(provisorio, ZipArchiveMode.Create))
            {
                using (var s = zip.CreateEntry(ArquivoDoPersonagem).Open()) JsonSerializer.Serialize(s, p, Opcoes);
                foreach (var arquivo in p.Imagens.Select(i => i.Arquivo).Distinct())
                    zip.CreateEntryFromFile(Path.Combine(PastaDasImagens(p.Id), arquivo), "imagens/" + arquivo, CompressionLevel.NoCompression);
            }
            File.Move(provisorio, destino, true);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            throw new ErroDoPngTubeException("Não consegui exportar: falta uma imagem, ou o lugar escolhido está cheio ou sem permissão.", erro);
        }
        finally
        {
            File.Delete(provisorio);
        }
    }

    /// <summary>
    /// Traz um personagem de um arquivo de qualquer origem. Nada do que está nele escolhe onde
    /// gravar: os nomes são conferidos, cada imagem precisa bater com o próprio resumo e abrir.
    /// </summary>
    public Personagem Trazer(string arquivo)
    {
        const string ruim = "Este arquivo não é um personagem do VozCore ou está danificado.";
        var id = Personagem.NovoId();
        try
        {
            using var zip = ZipFile.OpenRead(arquivo);
            Personagem p;
            using (var s = Abrir(zip.GetEntry(ArquivoDoPersonagem), MaiorProjeto))
                p = JsonSerializer.Deserialize<Personagem>(s, Opcoes) ?? throw new ErroDoPngTubeException(ruim);
            if (p.Formato > Personagem.FormatoAtual) throw new ErroDoPngTubeException("Este personagem foi feito em uma versão mais nova do VozCore. Atualize o programa para abrir.");
            p = p.Corrigido() with { Id = id };
            Directory.CreateDirectory(PastaDasImagens(id));
            long total = 0;
            foreach (var nome in p.Imagens.Select(i => i.Arquivo).Distinct())
            {
                using var dados = Abrir(zip.GetEntry("imagens/" + nome), MaiorArquivo);
                if ((total += dados.Length) > MaiorPersonagem) throw new ErroDoPngTubeException("As imagens deste personagem passam de 1 GB.");
                if (Convert.ToHexStringLower(SHA256.HashData(dados.GetBuffer().AsSpan(0, (int)dados.Length))) + ".png" != nome) throw new ErroDoPngTubeException(ruim);
                var destino = Path.Combine(PastaDasImagens(id), nome);
                using (var f = File.Create(destino)) dados.WriteTo(f);
                var i = ModuloVisual.Examinar(destino);
                p = p with { Imagens = [.. p.Imagens.Select(x => x.Arquivo == nome ? x with { Largura = i.Largura, Altura = i.Altura, Transparente = i.Transparente } : x)] };
            }
            p = DeAntes(p);
            Salvar(p);
            return p;
        }
        catch (Exception erro)
        {
            if (Directory.Exists(PastaDe(id))) Directory.Delete(PastaDe(id), true);
            if (erro is ErroDoPngTubeException) throw;
            if (erro is InvalidDataException or JsonException or NotSupportedException or IOException or UnauthorizedAccessException) throw new ErroDoPngTubeException(ruim, erro);
            throw;
        }

        // O tamanho declarado pode mentir: conta o que sai de verdade.
        static MemoryStream Abrir(ZipArchiveEntry? entrada, long maximo)
        {
            if (entrada is null) throw new ErroDoPngTubeException(ruim);
            using var s = entrada.Open();
            var saida = new MemoryStream();
            var parte = new byte[81920];
            for (int n; (n = s.Read(parte)) > 0;)
            {
                if (saida.Length + n > maximo) throw new ErroDoPngTubeException(Textos.Grande);
                saida.Write(parte, 0, n);
            }
            saida.Position = 0;
            return saida;
        }
    }
}
