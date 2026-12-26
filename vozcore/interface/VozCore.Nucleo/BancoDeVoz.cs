using System.Globalization;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;
using Microsoft.Data.Sqlite;

namespace VozCore.Nucleo;

public enum TipoDeItem { Vogal = 1, Fonema = 2, Silaba = 3, Palavra = 4 }

/// <param name="GuardaAudio">A pessoa autorizou guardar as gravações originais. Começa em falso.</param>
public sealed record Perfil(long Id, string Nome, bool GuardaAudio);

/// <param name="Pronuncia">Como em <see cref="MotorVocal.CadastrarPalavra"/>.</param>
/// <param name="Amostras">Todas, inclusive as que ficaram fora do treino.</param>
public sealed record Item(long Id, long Perfil, TipoDeItem Tipo, string Texto, string Pronuncia, int Amostras)
{
    /// <summary>Só as que ensinam o programa. É por elas que se diz se ainda falta gravar.</summary>
    public int EmUso { get; init; }
}

/// <param name="EmUso">Falso para uma amostra separada, que não entra no modelo nem na comparação.</param>
/// <param name="Motivo">Por que foi separada; vazio se está em uso.</param>
public sealed record AmostraGuardada(
    long Id, long Item, int DuracaoMs, float VozDbfs, float AcimaDoRuidoDb, bool TemAudio, bool EmUso, string Motivo);

/// <summary>Uma fotografia do treino: quais amostras valiam e o modelo que saiu delas.</summary>
/// <param name="Amostras">As que ainda existem.</param>
/// <param name="Excluidas">Quantas a pessoa apagou depois; não voltam ao restaurar.</param>
public sealed record VersaoDoTreino(long Id, long Perfil, DateTime Criada, IReadOnlySet<long> Amostras, int Excluidas, bool EmUso);

public sealed class ErroDoBancoException(string mensagem, Exception? causa = null, bool danificado = false) : Exception(mensagem, causa)
{
    /// <summary>O arquivo inteiro está estragado; a saída é a cópia de segurança.</summary>
    public bool Danificado { get; } = danificado;
}

/// <summary>
/// Perfis de voz em um arquivo SQLite local. Amostras, áudio e modelos ficam cifrados;
/// nomes de perfis e palavras ficam legíveis no arquivo. Pode ser usado por várias threads.
/// </summary>
public sealed class BancoDeVoz : IDisposable
{
    private const int Versao = 2;
    /// <summary>As mais antigas são apagadas.</summary>
    public const int MaximoDeVersoes = 20;
    /// <summary>Em bytes, no arquivo e depois de aberto.</summary>
    public const int MaximoDaImportacao = 256 << 20;
    private const int MaximoDaPronuncia = 200;
    /// <summary>Por perfil. Bem acima do uso normal; impede que um arquivo de má-fé trave o reconhecimento.</summary>
    public const int MaximoDeItens = 1000;
    /// <summary>Por item.</summary>
    public const int MaximoDeAmostras = 100;
    private static ReadOnlySpan<byte> MarcaDoArquivo => "VZPERF1\n"u8;

    private readonly Lock _trava = new();
    private readonly SqliteConnection _conexao;
    private readonly byte[] _chave;
    private readonly string _copia;

    /// <summary>%LOCALAPPDATA%\VozCore\perfis.db</summary>
    public static string LocalPadrao => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "VozCore", "perfis.db");

    public BancoDeVoz(string arquivo, IProtecaoDaChave protecao)
    {
        if (Path.GetDirectoryName(Path.GetFullPath(arquivo)) is { } pasta) Directory.CreateDirectory(pasta);
        _copia = LocalDaCopia(arquivo);
        _conexao = new SqliteConnection(new SqliteConnectionStringBuilder { DataSource = arquivo, Pooling = false }.ToString());
        try
        {
            _conexao.Open();
            // secure_delete: o que é apagado é sobrescrito com zeros no arquivo.
            Executar("PRAGMA foreign_keys = ON; PRAGMA secure_delete = ON; PRAGMA journal_mode = TRUNCATE;");
            if (Escalar<string>("PRAGMA quick_check(1)") != "ok") throw new ErroDoBancoException("O arquivo de perfis está danificado.", null, true);
            var versao = Escalar<long>("PRAGMA user_version");
            if (versao > Versao) throw new ErroDoBancoException("Os perfis foram criados por uma versão mais nova do VozCore.");
            if (versao == 0) Criar(protecao);
            if (versao < 2) AcrescentarVersoes();
            _chave = protecao.Abrir(Escalar<byte[]>("SELECT valor FROM segredo"));
            if (!File.Exists(_copia) || File.GetLastWriteTimeUtc(_copia) < DateTime.UtcNow.AddDays(-1)) Copiar();
        }
        catch (Exception erro) when (erro is SqliteException or CryptographicException or InvalidCastException)
        {
            _conexao.Dispose();
            throw new ErroDoBancoException(erro is CryptographicException
                ? "Estes perfis pertencem a outra conta do Windows ou a outro computador."
                : "O arquivo de perfis está danificado ou em uso por outro programa.", erro, erro is SqliteException { SqliteErrorCode: 11 or 26 });
        }
        catch
        {
            _conexao.Dispose();
            throw;
        }
    }

    public void Dispose()
    {
        lock (_trava)
        {
            if (!File.Exists(_copia)) Copiar();
            _conexao.Dispose();
            CryptographicOperations.ZeroMemory(_chave);
        }
    }

    // --- Cópia de segurança ---

    public static string LocalDaCopia(string arquivo) => Path.ChangeExtension(arquivo, ".copia.db");

    /// <summary>Põe a cópia no lugar do arquivo danificado, que é guardado com outro nome.</summary>
    public static void RestaurarCopia(string arquivo)
    {
        try
        {
            if (File.Exists(arquivo)) File.Move(arquivo, Path.ChangeExtension(arquivo, $".danificado-{DateTime.Now:yyyyMMdd-HHmmss}.db"));
            File.Copy(LocalDaCopia(arquivo), arquivo);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            throw new ErroDoBancoException("Não foi possível usar a cópia de segurança.", erro);
        }
    }

    /// <summary>
    /// Uma por dia, cifrada como o original. Perder a cópia não impede o trabalho: sem disco
    /// ou sem permissão, fica para a próxima vez.
    /// </summary>
    private void Copiar()
    {
        try
        {
            if (Perfis().Count == 0) return;
            File.Delete(_copia + ".nova");
            Executar("VACUUM INTO $0", _copia + ".nova");
            File.Move(_copia + ".nova", _copia, true);
        }
        catch (Exception erro) when (erro is ErroDoBancoException or IOException or UnauthorizedAccessException)
        {
        }
    }

    /// <summary>O que a pessoa apaga não pode continuar na cópia. Outra é feita ao fechar.</summary>
    private void ApagarCopia()
    {
        try
        {
            File.Delete(_copia);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            throw new ErroDoBancoException("Foi excluído, mas a cópia de segurança ainda guarda o que você apagou. Feche o programa que está usando a pasta dos perfis e exclua o arquivo perfis.copia.db.", erro);
        }
    }

    /// <summary>O arquivo que se danificou um dia também tem a voz de quem agora pediu para apagar.</summary>
    private void ApagarDanificados()
    {
        try
        {
            foreach (var a in Directory.EnumerateFiles(Path.GetDirectoryName(Path.GetFullPath(_copia))!, Danificado("*"))) File.Delete(a);
        }
        catch (Exception erro) when (erro is IOException or UnauthorizedAccessException)
        {
            throw new ErroDoBancoException("Foi excluído, mas um arquivo antigo e danificado ainda guarda o que você apagou. Exclua os arquivos perfis.danificado da pasta dos perfis.", erro);
        }
    }

    private string Danificado(string quando) => Path.GetFileName(_copia).Replace(".copia.db", $".danificado-{quando}.db");

    // --- Perfis ---

    public IReadOnlyList<Perfil> Perfis() => Ler("SELECT id, nome, guarda_audio FROM perfil ORDER BY nome",
        r => new Perfil(r.GetInt64(0), r.GetString(1), r.GetBoolean(2)));

    public Perfil CriarPerfil(string nome)
    {
        nome = Limpar(nome, "Dê um nome ao perfil.");
        var id = Tentar("Já existe um perfil com esse nome.",
            () => Escalar<long>("INSERT INTO perfil (nome) VALUES ($0) RETURNING id", nome));
        return new Perfil(id, nome, false);
    }

    public void RenomearPerfil(long perfil, string nome) => Tentar("Já existe um perfil com esse nome.",
        () => Executar("UPDATE perfil SET nome = $1 WHERE id = $0", perfil, Limpar(nome, "Dê um nome ao perfil.")));

    /// <summary>Apaga também as palavras, amostras, gravações e o modelo do perfil.</summary>
    public void ExcluirPerfil(long perfil)
    {
        Executar("DELETE FROM perfil WHERE id = $0", perfil);
        ApagarCopia();
        ApagarDanificados();
    }

    /// <summary>Retirar a autorização apaga na hora as gravações já guardadas.</summary>
    public void AutorizarAudio(long perfil, bool guardar)
    {
        var apagou = EmTransacao(() =>
        {
            Executar("UPDATE perfil SET guarda_audio = $1 WHERE id = $0", perfil, guardar);
            return guardar ? 0 : Executar(
                "UPDATE amostra SET audio = NULL WHERE audio IS NOT NULL AND item IN (SELECT id FROM item WHERE perfil = $0)", perfil);
        });
        if (apagou > 0) ApagarCopia();
        if (!guardar) ApagarDanificados();
    }

    // --- Vogais, fonemas, sílabas e palavras ---

    public IReadOnlyList<Item> Itens(long perfil) => Ler("""
        SELECT id, perfil, tipo, texto, pronuncia, (SELECT count(*) FROM amostra WHERE item = item.id),
            (SELECT count(*) FROM amostra WHERE item = item.id AND em_uso)
        FROM item WHERE perfil = $0 ORDER BY tipo, texto
        """, r => new Item(r.GetInt64(0), r.GetInt64(1), (TipoDeItem)r.GetInt32(2), r.GetString(3), r.GetString(4), r.GetInt32(5)) { EmUso = r.GetInt32(6) },
        perfil);

    /// <param name="pronuncia">Nulo usa o próprio texto.</param>
    public Item CriarItem(long perfil, TipoDeItem tipo, string texto, string? pronuncia = null)
    {
        (texto, var som) = Conferir(tipo, texto, pronuncia);
        if (Escalar<long>("SELECT count(*) FROM item WHERE perfil = $0", perfil) >= MaximoDeItens)
            throw new ErroDoBancoException($"Um perfil tem no máximo {MaximoDeItens} itens. Exclua algum que não usa.");
        var id = Tentar("Esse item já está no perfil.", () => Escalar<long>(
            "INSERT INTO item (perfil, tipo, texto, pronuncia) VALUES ($0, $1, $2, $3) RETURNING id", perfil, (int)tipo, texto, som));
        return new Item(id, perfil, tipo, texto, som, 0);
    }

    /// <summary>Mudar a pronúncia não apaga as amostras, mas pede um novo ajuste do modelo.</summary>
    public Item EditarItem(Item item, string texto, string? pronuncia = null)
    {
        (texto, var som) = Conferir(item.Tipo, texto, pronuncia);
        Tentar("Esse item já está no perfil.", () => EmTransacao(() =>
        {
            Executar("UPDATE item SET texto = $1, pronuncia = $2 WHERE id = $0", item.Id, texto, som);
            return EsquecerModelo(item.Perfil);
        }));
        return item with { Texto = texto, Pronuncia = som };
    }

    public void ExcluirItem(Item item) => Excluir(item, "DELETE FROM item WHERE id = $0");

    private void Excluir(Item item, string sql, params object?[] outros)
    {
        EmTransacao(() =>
        {
            Executar(sql, [item.Id, .. outros]);
            return EsquecerModelo(item.Perfil);
        });
        ApagarCopia();
    }

    // --- Amostras ---

    public IReadOnlyList<AmostraGuardada> Amostras(long item) => Ler(
        "SELECT id, item, duracao_ms, voz_dbfs, ruido_db, audio IS NOT NULL, em_uso, motivo FROM amostra WHERE item = $0 ORDER BY id",
        r => new AmostraGuardada(r.GetInt64(0), r.GetInt64(1), r.GetInt32(2), r.GetFloat(3), r.GetFloat(4), r.GetBoolean(5),
            r.GetBoolean(6), r.GetString(7)), item);

    /// <param name="audio">Só é guardado se o perfil autorizou; senão é ignorado.</param>
    /// <param name="motivo">Se não for vazio, a amostra fica separada e não muda o modelo.</param>
    public long GuardarAmostra(Item item, Avaliacao avaliacao, ReadOnlySpan<float> audio, string motivo = "")
    {
        if (avaliacao.Amostra is null) throw new ArgumentException("A gravação foi recusada.", nameof(avaliacao));
        var dados = Fechar<float>(avaliacao.Amostra);
        var som = audio.IsEmpty ? null : Fechar(audio);
        return EmTransacao(() =>
        {
            if (Escalar<long>("SELECT count(*) FROM amostra WHERE item = $0", item.Id) >= MaximoDeAmostras)
                throw new ErroDoBancoException($"Este item já tem {MaximoDeAmostras} amostras. Exclua as piores antes de gravar outra.");
            var guarda = Escalar<long>("SELECT guarda_audio FROM perfil WHERE id = $0", item.Perfil) != 0;
            var id = Escalar<long>("""
                INSERT INTO amostra (item, dados, audio, duracao_ms, voz_dbfs, ruido_db, em_uso, motivo)
                VALUES ($0, $1, $2, $3, $4, $5, $6, $7) RETURNING id
                """, item.Id, dados, guarda ? som : null, avaliacao.DuracaoMs, avaliacao.VozDbfs, avaliacao.AcimaDoRuidoDb,
                motivo.Length == 0, motivo);
            if (motivo.Length == 0) EsquecerModelo(item.Perfil);
            return id;
        });
    }

    /// <param name="motivo">Vazio põe a amostra em uso; outro texto a separa e diz por quê.</param>
    public void SepararAmostra(Item item, long amostra, string motivo) => EmTransacao(() =>
    {
        Executar("UPDATE amostra SET em_uso = $2, motivo = $3 WHERE id = $0 AND item = $1", amostra, item.Id, motivo.Length == 0, motivo);
        return EsquecerModelo(item.Perfil);
    });

    public void ExcluirAmostra(Item item, long amostra) => Excluir(item, "DELETE FROM amostra WHERE item = $0 AND id = $1", amostra);

    /// <summary>As características de cada amostra em uso, por item.</summary>
    /// <param name="estragadas">Quantas não abriram e ficaram de fora.</param>
    public ILookup<long, float[]> Caracteristicas(long perfil, out int estragadas)
    {
        var todas = Ler("""
            SELECT a.item, a.dados FROM amostra a JOIN item i ON i.id = a.item WHERE i.perfil = $0 AND a.em_uso ORDER BY a.id
            """, r => (Item: r.GetInt64(0), Dados: AbrirSeDer((byte[])r.GetValue(1))), perfil);
        estragadas = todas.Count(x => x.Dados is null);
        return todas.Where(x => x.Dados is not null).ToLookup(x => x.Item, x => x.Dados!);
    }

    public ILookup<long, float[]> Caracteristicas(long perfil) => Caracteristicas(perfil, out _);

    /// <summary>Nulo se a gravação original não foi guardada.</summary>
    public float[]? Audio(long amostra) => Ler("SELECT audio FROM amostra WHERE id = $0 AND audio IS NOT NULL",
        r => Abrir((byte[])r.GetValue(0)), amostra).FirstOrDefault();

    // --- Modelo adaptado ---

    /// <param name="modeloBase">Identifica o arquivo de modelo; outro arquivo invalida o que foi guardado.</param>
    public float[]? Modelo(long perfil, string modeloBase) => Ler("SELECT dados FROM modelo WHERE perfil = $0 AND base = $1",
        r => AbrirSeDer((byte[])r.GetValue(0)), perfil, modeloBase).FirstOrDefault();

    public void GuardarModelo(long perfil, string modeloBase, ReadOnlySpan<float> dados) => Executar(
        "INSERT OR REPLACE INTO modelo (perfil, base, dados) VALUES ($0, $1, $2)", perfil, modeloBase, Fechar(dados));

    /// <summary>Todas as amostras do perfil, em uso ou separadas, com o item de cada uma.</summary>
    public IReadOnlyList<(long Amostra, Item Item, bool EmUso, float[] Dados)> TodasAsAmostras(long perfil)
    {
        var itens = Itens(perfil).ToDictionary(i => i.Id);
        return [.. Ler("SELECT a.id, a.item, a.em_uso, a.dados FROM amostra a JOIN item i ON i.id = a.item WHERE i.perfil = $0 ORDER BY a.id",
                r => (Amostra: r.GetInt64(0), Item: itens.GetValueOrDefault(r.GetInt64(1)), EmUso: r.GetBoolean(2), Dados: AbrirSeDer((byte[])r.GetValue(3))), perfil)
            .Where(a => a.Item is not null && a.Dados is not null).Select(a => (a.Amostra, a.Item!, a.EmUso, a.Dados!))];
    }

    // --- Versões do treino ---

    public IReadOnlyList<VersaoDoTreino> Versoes(long perfil)
    {
        lock (_trava)
        {
            var emUso = AmostrasEmUso(perfil);
            return Ler("SELECT id, criada, amostras FROM versao WHERE perfil = $0 ORDER BY id DESC",
                r => (Id: r.GetInt64(0), Criada: r.GetInt64(1), Total: r.GetInt32(2)), perfil).ConvertAll(v =>
            {
                var tem = Ler("SELECT amostra FROM versao_amostra WHERE versao = $0", r => r.GetInt64(0), v.Id).ToHashSet();
                return new VersaoDoTreino(v.Id, perfil, DateTimeOffset.FromUnixTimeSeconds(v.Criada).LocalDateTime, tem,
                    v.Total - tem.Count, emUso.SetEquals(tem));
            });
        }
    }

    /// <summary>Fotografa as amostras em uso.</summary>
    /// <param name="substitui">A versão que esta continua; ela é apagada.</param>
    /// <returns>A versão guardada, ou nulo se não há amostras.</returns>
    public long? GuardarVersao(long perfil, string modeloBase, ReadOnlySpan<float> dados, long? substitui = null)
    {
        var modelo = Fechar(dados);
        return EmTransacao<long?>(() =>
        {
            var emUso = AmostrasEmUso(perfil);
            if (substitui is not null) Executar("DELETE FROM versao WHERE id = $0 AND perfil = $1", substitui, perfil);
            if (emUso.Count == 0) return null;
            if (Versoes(perfil).Any(v => v.EmUso && v.Excluidas == 0)) return null; // já existe uma igual
            var id = Escalar<long>("INSERT INTO versao (perfil, criada, amostras, base, dados) VALUES ($0, $1, $2, $3, $4) RETURNING id",
                perfil, DateTimeOffset.UtcNow.ToUnixTimeSeconds(), emUso.Count, modeloBase, modelo);
            foreach (var a in emUso) Executar("INSERT INTO versao_amostra VALUES ($0, $1)", id, a);
            Executar("""
                DELETE FROM versao WHERE perfil = $0 AND id NOT IN (SELECT id FROM versao WHERE perfil = $0 ORDER BY id DESC LIMIT $1)
                """, perfil, MaximoDeVersoes);
            return id;
        });
    }

    /// <summary>O modelo guardado na versão; nulo se é de outro arquivo de modelo ou se usava uma amostra já apagada.</summary>
    public float[]? ModeloDaVersao(long versao, string modeloBase) => Ler(
        "SELECT dados FROM versao WHERE id = $0 AND base = $1 AND dados IS NOT NULL", r => AbrirSeDer((byte[])r.GetValue(0)),
        versao, modeloBase).FirstOrDefault();

    /// <summary>Volta a usar as amostras daquela versão. As outras ficam separadas, sem serem apagadas.</summary>
    public void RestaurarVersao(VersaoDoTreino versao, string modeloBase) => EmTransacao(() =>
    {
        if (versao.Amostras.Count == 0) throw new ErroDoBancoException("As amostras desta versão já foram excluídas.");
        Executar("""
            UPDATE amostra SET em_uso = id IN (SELECT amostra FROM versao_amostra WHERE versao = $1),
                motivo = CASE WHEN id IN (SELECT amostra FROM versao_amostra WHERE versao = $1) THEN ''
                    WHEN em_uso THEN 'Fora da versão restaurada.' ELSE motivo END
            WHERE item IN (SELECT id FROM item WHERE perfil = $0)
            """, versao.Perfil, versao.Id);
        EsquecerModelo(versao.Perfil);
        return Executar("INSERT INTO modelo (perfil, base, dados) SELECT perfil, base, dados FROM versao WHERE id = $0 AND base = $1 AND dados IS NOT NULL",
            versao.Id, modeloBase);
    });

    private HashSet<long> AmostrasEmUso(long perfil) => [.. Ler(
        "SELECT a.id FROM amostra a JOIN item i ON i.id = a.item WHERE i.perfil = $0 AND a.em_uso", r => r.GetInt64(0), perfil)];

    // --- Exportar e importar ---

    /// <summary>
    /// Um perfil inteiro em um arquivo cifrado com senha, que abre em outro computador.
    /// </summary>
    /// <param name="comAudio">Inclui as gravações originais, se houver.</param>
    public byte[] Exportar(long perfil, string senha, bool comAudio)
    {
        ConferirSenha(senha);
        lock (_trava)
        {
            var p = Perfis().Single(x => x.Id == perfil);
            var itens = Itens(perfil).Select(i => new ItemExportado(i.Tipo, i.Texto, i.Pronuncia, Ler(
                "SELECT dados, audio, duracao_ms, voz_dbfs, ruido_db, motivo FROM amostra WHERE item = $0 ORDER BY id",
                r => new AmostraExportada(Decifrar((byte[])r.GetValue(0)),
                    comAudio && !r.IsDBNull(1) ? Decifrar((byte[])r.GetValue(1)) : null, r.GetInt32(2), r.GetFloat(3), r.GetFloat(4),
                    r.GetString(5)),
                i.Id).ToArray())).ToArray();
            using var memoria = new MemoryStream();
            using (var zip = new GZipStream(memoria, CompressionLevel.Optimal))
                JsonSerializer.Serialize(zip, new PerfilExportado(p.Nome, itens));
            return [.. MarcaDoArquivo, .. Cifra.FecharComSenha(senha, memoria.ToArray())];
        }
    }

    /// <summary>
    /// Cria um perfil novo; nunca mistura com um existente. Gravações originais só são
    /// guardadas se <paramref name="guardarAudio"/> autorizar.
    /// </summary>
    public Perfil Importar(ReadOnlySpan<byte> arquivo, string senha, bool guardarAudio)
    {
        if (!arquivo.StartsWith(MarcaDoArquivo)) throw new ErroDoBancoException("Este arquivo não é um perfil do VozCore.");
        PerfilExportado p;
        try
        {
            using var zip = new GZipStream(
                new MemoryStream(Cifra.AbrirComSenha(senha, arquivo[MarcaDoArquivo.Length..])), CompressionMode.Decompress);
            using var aberto = new MemoryStream();
            var lote = new byte[81920];
            for (int n; (n = zip.Read(lote)) > 0; aberto.Write(lote, 0, n))
                if (aberto.Length > MaximoDaImportacao) throw new InvalidDataException();
            p = JsonSerializer.Deserialize<PerfilExportado>(aberto.GetBuffer().AsSpan(0, (int)aberto.Length))!;
            // Quem fez o arquivo pode ter errado ou agido de má-fé: tudo é conferido de novo.
            if (p?.Itens is null || p.Itens.Any(i => i?.Amostras is null || !Enum.IsDefined(i.Tipo) || i.Amostras.Any(a => !Valida(a))))
                throw new InvalidDataException();
        }
        catch (CryptographicException erro)
        {
            throw new ErroDoBancoException("A senha está errada ou o arquivo foi alterado.", erro);
        }
        catch (Exception erro) when (erro is JsonException or InvalidDataException)
        {
            throw new ErroDoBancoException("O arquivo do perfil está danificado.", erro);
        }
        return EmTransacao(() =>
        {
            var usados = Perfis().Select(x => x.Nome).ToHashSet(StringComparer.CurrentCultureIgnoreCase);
            var nome = Limpar(p.Nome, "O perfil importado não tem nome.");
            for (var n = 2; usados.Contains(nome); n++) nome = $"{Limpar(p.Nome, "")} ({n})";
            var novo = CriarPerfil(nome);
            if (guardarAudio) AutorizarAudio(novo.Id, true);
            foreach (var i in p.Itens)
            {
                var item = CriarItem(novo.Id, i.Tipo, i.Texto, i.Pronuncia);
                foreach (var a in i.Amostras)
                    GuardarAmostra(item, new Avaliacao(0, 0, a.DuracaoMs, a.VozDbfs, a.AcimaDoRuidoDb, EmNumeros(a.Dados)),
                        a.Audio is null ? [] : EmNumeros(a.Audio), a.Motivo?.Trim() ?? "");
            }
            return novo with { GuardaAudio = guardarAudio };
        });
    }

    private sealed record AmostraExportada(byte[] Dados, byte[]? Audio, int DuracaoMs, float VozDbfs, float AcimaDoRuidoDb,
        string? Motivo = null);
    private sealed record ItemExportado(TipoDeItem Tipo, string Texto, string Pronuncia, AmostraExportada[] Amostras);
    private sealed record PerfilExportado(string Nome, ItemExportado[] Itens);

    private static bool Valida(AmostraExportada? a) =>
        a?.Dados is { Length: > 0 and < 400_000 } && a.Motivo is null or { Length: <= 200 } && a.Dados.Length % (4 * 13) == 0 && EmNumeros(a.Dados).All(float.IsFinite) &&
        (a.Audio is null || (a.Audio.Length % 4 == 0 && a.Audio.Length <= 30 * 16000 * 4 && EmNumeros(a.Audio).All(float.IsFinite)));

    public static void ConferirSenha(string senha)
    {
        if (senha.Length < 8) throw new ErroDoBancoException("Use uma senha com pelo menos 8 caracteres.");
    }

    // --- Apoio ---

    private void Criar(IProtecaoDaChave protecao) => EmTransacao(() =>
    {
        Executar("""
            CREATE TABLE segredo (valor BLOB NOT NULL);
            CREATE TABLE perfil (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL UNIQUE COLLATE NOCASE,
                guarda_audio INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE item (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                perfil INTEGER NOT NULL REFERENCES perfil(id) ON DELETE CASCADE,
                tipo INTEGER NOT NULL, texto TEXT NOT NULL, pronuncia TEXT NOT NULL,
                UNIQUE (perfil, tipo, texto));
            CREATE TABLE amostra (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item INTEGER NOT NULL REFERENCES item(id) ON DELETE CASCADE,
                dados BLOB NOT NULL, audio BLOB,
                duracao_ms INTEGER NOT NULL, voz_dbfs REAL NOT NULL, ruido_db REAL NOT NULL);
            CREATE INDEX amostra_item ON amostra (item);
            CREATE TABLE modelo (
                perfil INTEGER PRIMARY KEY REFERENCES perfil(id) ON DELETE CASCADE,
                base TEXT NOT NULL, dados BLOB NOT NULL);
            PRAGMA user_version = 1;
            """);
        Executar("INSERT INTO segredo VALUES ($0)", protecao.Fechar(RandomNumberGenerator.GetBytes(32)));
        return 0;
    });

    /// <summary>De 1 para 2. Bancos antigos passam por aqui e não perdem nada.</summary>
    private void AcrescentarVersoes() => EmTransacao(() => Executar("""
        ALTER TABLE amostra ADD COLUMN em_uso INTEGER NOT NULL DEFAULT 1;
        ALTER TABLE amostra ADD COLUMN motivo TEXT NOT NULL DEFAULT '';
        CREATE TABLE versao (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            perfil INTEGER NOT NULL REFERENCES perfil(id) ON DELETE CASCADE,
            criada INTEGER NOT NULL, amostras INTEGER NOT NULL,
            base TEXT NOT NULL, dados BLOB);
        CREATE INDEX versao_perfil ON versao (perfil);
        CREATE TABLE versao_amostra (
            versao INTEGER NOT NULL REFERENCES versao(id) ON DELETE CASCADE,
            amostra INTEGER NOT NULL REFERENCES amostra(id) ON DELETE CASCADE,
            PRIMARY KEY (versao, amostra)) WITHOUT ROWID;
        CREATE INDEX versao_amostra_amostra ON versao_amostra (amostra);
        -- O que uma amostra apagada ensinou também some: o modelo é refeito se a versão voltar.
        CREATE TRIGGER amostra_apagada BEFORE DELETE ON amostra BEGIN
            UPDATE versao SET dados = NULL WHERE id IN (SELECT versao FROM versao_amostra WHERE amostra = OLD.id);
        END;
        PRAGMA user_version = 2;
        """));

    private static (string Texto, string Pronuncia) Conferir(TipoDeItem tipo, string texto, string? pronuncia)
    {
        texto = Limpar(texto, "Escreva o que será falado.");
        var som = string.IsNullOrWhiteSpace(pronuncia) ? texto : pronuncia.Trim().Normalize();
        if (som.Length > MaximoDaPronuncia) throw new ErroDoBancoException($"As formas de dizer, somadas, passam de {MaximoDaPronuncia} letras.");
        // Vogais e fonemas são escolhidos em uma lista: o texto já é o símbolo do som.
        if (tipo is TipoDeItem.Vogal or TipoDeItem.Fonema)
        {
            if (Fonema.Todos.Skip(1).All(f => f.Simbolo != texto)) throw new ErroDoBancoException("Esse som não existe na lista.");
            som = $"/{texto}/";
        }
        else if (som.Split(',').Any(v => MotorVocal.Pronunciar(v).Length == 0))
        {
            throw new ErroDoBancoException("Escreva a pronúncia com letras, por exemplo \"você, ocê\".");
        }
        return (texto, som);
    }

    private static string Limpar(string? texto, string seVazio)
    {
        texto = texto?.Trim().Normalize() ?? ""; // "é" sempre como uma letra só
        if (texto.Length is 0 or > 100) throw new ErroDoBancoException(texto.Length == 0 ? seVazio : "Use no máximo 100 letras.");
        // Sem caracteres invisíveis, que quebram a linha ou invertem o texto na tela e no OBS.
        if (texto.Any(c => char.IsControl(c) || char.GetUnicodeCategory(c) is UnicodeCategory.Format or UnicodeCategory.LineSeparator or UnicodeCategory.ParagraphSeparator))
            throw new ErroDoBancoException("O texto tem caracteres invisíveis. Digite de novo, sem colar.");
        return texto;
    }

    private int EsquecerModelo(long perfil) => Executar("DELETE FROM modelo WHERE perfil = $0", perfil);

    private byte[] Fechar<T>(ReadOnlySpan<T> dados) where T : unmanaged => Cifra.Fechar(_chave, MemoryMarshal.AsBytes(dados));

    private float[] Abrir(byte[] fechado) => EmNumeros(Decifrar(fechado));

    private float[]? AbrirSeDer(byte[] fechado)
    {
        try
        {
            return Abrir(fechado);
        }
        catch (ErroDoBancoException)
        {
            return null;
        }
    }

    private byte[] Decifrar(byte[] fechado)
    {
        try
        {
            return Cifra.Abrir(_chave, fechado);
        }
        catch (CryptographicException erro)
        {
            throw new ErroDoBancoException("O arquivo de perfis está danificado.", erro);
        }
    }

    private static float[] EmNumeros(byte[] dados) => MemoryMarshal.Cast<byte, float>(dados).ToArray();

    private SqliteCommand Comando(string sql, object?[] valores)
    {
        var c = _conexao.CreateCommand();
        c.CommandText = sql;
        for (var i = 0; i < valores.Length; i++) c.Parameters.AddWithValue($"${i}", valores[i] ?? DBNull.Value);
        return c;
    }

    private int Executar(string sql, params object?[] valores)
    {
        lock (_trava)
        {
            using var c = Comando(sql, valores);
            return Explicar(c.ExecuteNonQuery);
        }
    }

    private T Escalar<T>(string sql, params object?[] valores)
    {
        lock (_trava)
        {
            using var c = Comando(sql, valores);
            return (T)Explicar(c.ExecuteScalar)!;
        }
    }

    private List<T> Ler<T>(string sql, Func<SqliteDataReader, T> converter, params object?[] valores)
    {
        lock (_trava)
        {
            using var c = Comando(sql, valores);
            return Explicar(() =>
            {
                using var r = c.ExecuteReader();
                var saida = new List<T>();
                while (r.Read()) saida.Add(converter(r));
                return saida;
            });
        }
    }

    /// <summary>Troca o erro do SQLite por um texto que diz o que fazer. Repetições são tratadas em <see cref="Tentar"/>.</summary>
    private static T Explicar<T>(Func<T> acao)
    {
        try
        {
            return acao();
        }
        catch (SqliteException erro) when (erro.SqliteExtendedErrorCode is not (2067 or 1555))
        {
            throw new ErroDoBancoException(erro.SqliteErrorCode switch
            {
                13 => "O disco está cheio. Libere espaço e tente de novo.",
                5 or 6 => "Outro programa está usando o arquivo de perfis. Feche-o e tente de novo.",
                8 or 14 => "O VozCore não tem permissão para gravar na pasta dos perfis.",
                19 => "Esse item não existe mais. Abra a tela de novo.",
                10 => "O disco falhou ao ler ou gravar os perfis.",
                _ => "O arquivo de perfis está danificado ou em uso por outro programa.",
            }, erro, erro.SqliteErrorCode is 11 or 26);
        }
    }

    private int _profundidade;

    /// <summary>Tudo ou nada. Chamadas dentro de outra participam da mesma transação.</summary>
    private T EmTransacao<T>(Func<T> acao)
    {
        lock (_trava)
        {
            if (_profundidade > 0) return acao();
            Executar("BEGIN IMMEDIATE");
            ++_profundidade;
            try
            {
                var r = acao();
                Executar("COMMIT");
                return r;
            }
            catch
            {
                try
                {
                    Executar("ROLLBACK");
                }
                catch (ErroDoBancoException)
                {
                    // Com o disco cheio o SQLite já desfez tudo sozinho; vale o primeiro erro.
                }
                throw;
            }
            finally
            {
                --_profundidade;
            }
        }
    }

    private static T Tentar<T>(string seRepetido, Func<T> acao)
    {
        try
        {
            return acao();
        }
        catch (SqliteException erro) when (erro.SqliteExtendedErrorCode is 2067 or 1555) // UNIQUE ou PRIMARY KEY
        {
            throw new ErroDoBancoException(seRepetido, erro);
        }
    }
}
