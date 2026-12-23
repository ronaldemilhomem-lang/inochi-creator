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
public sealed record Item(long Id, long Perfil, TipoDeItem Tipo, string Texto, string Pronuncia, int Amostras);

public sealed record AmostraGuardada(long Id, long Item, int DuracaoMs, float VozDbfs, float AcimaDoRuidoDb, bool TemAudio);

public sealed class ErroDoBancoException(string mensagem, Exception? causa = null) : Exception(mensagem, causa);

/// <summary>
/// Perfis de voz em um arquivo SQLite local. Amostras, áudio e modelos ficam cifrados;
/// nomes de perfis e palavras ficam legíveis no arquivo. Pode ser usado por várias threads.
/// </summary>
public sealed class BancoDeVoz : IDisposable
{
    private const int Versao = 1;
    private const int MaximoDaImportacao = 256 << 20;
    private const int MaximoDaPronuncia = 200;
    private static ReadOnlySpan<byte> MarcaDoArquivo => "VZPERF1\n"u8;

    private readonly Lock _trava = new();
    private readonly SqliteConnection _conexao;
    private readonly byte[] _chave;

    /// <summary>%LOCALAPPDATA%\VozCore\perfis.db</summary>
    public static string LocalPadrao => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "VozCore", "perfis.db");

    public BancoDeVoz(string arquivo, IProtecaoDaChave protecao)
    {
        if (Path.GetDirectoryName(Path.GetFullPath(arquivo)) is { } pasta) Directory.CreateDirectory(pasta);
        _conexao = new SqliteConnection(new SqliteConnectionStringBuilder { DataSource = arquivo, Pooling = false }.ToString());
        try
        {
            _conexao.Open();
            // secure_delete: o que é apagado é sobrescrito com zeros no arquivo.
            Executar("PRAGMA foreign_keys = ON; PRAGMA secure_delete = ON; PRAGMA journal_mode = TRUNCATE;");
            var versao = Escalar<long>("PRAGMA user_version");
            if (versao > Versao) throw new ErroDoBancoException("Os perfis foram criados por uma versão mais nova do VozCore.");
            if (versao == 0) Criar(protecao);
            _chave = protecao.Abrir(Escalar<byte[]>("SELECT valor FROM segredo"));
        }
        catch (Exception erro) when (erro is SqliteException or CryptographicException or InvalidCastException)
        {
            _conexao.Dispose();
            throw new ErroDoBancoException(erro is CryptographicException
                ? "Estes perfis pertencem a outra conta do Windows ou a outro computador."
                : "O arquivo de perfis está danificado ou em uso por outro programa.", erro);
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
            _conexao.Dispose();
            CryptographicOperations.ZeroMemory(_chave);
        }
    }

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
    public void ExcluirPerfil(long perfil) => Executar("DELETE FROM perfil WHERE id = $0", perfil);

    /// <summary>Retirar a autorização apaga na hora as gravações já guardadas.</summary>
    public void AutorizarAudio(long perfil, bool guardar) => EmTransacao(() =>
    {
        Executar("UPDATE perfil SET guarda_audio = $1 WHERE id = $0", perfil, guardar);
        if (!guardar)
            Executar("UPDATE amostra SET audio = NULL WHERE item IN (SELECT id FROM item WHERE perfil = $0)", perfil);
        return 0;
    });

    // --- Vogais, fonemas, sílabas e palavras ---

    public IReadOnlyList<Item> Itens(long perfil) => Ler("""
        SELECT id, perfil, tipo, texto, pronuncia, (SELECT count(*) FROM amostra WHERE item = item.id)
        FROM item WHERE perfil = $0 ORDER BY tipo, texto
        """, r => new Item(r.GetInt64(0), r.GetInt64(1), (TipoDeItem)r.GetInt32(2), r.GetString(3), r.GetString(4), r.GetInt32(5)),
        perfil);

    /// <param name="pronuncia">Nulo usa o próprio texto.</param>
    public Item CriarItem(long perfil, TipoDeItem tipo, string texto, string? pronuncia = null)
    {
        (texto, var som) = Conferir(tipo, texto, pronuncia);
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

    public void ExcluirItem(Item item) => EmTransacao(() =>
    {
        Executar("DELETE FROM item WHERE id = $0", item.Id);
        return EsquecerModelo(item.Perfil);
    });

    // --- Amostras ---

    public IReadOnlyList<AmostraGuardada> Amostras(long item) => Ler(
        "SELECT id, item, duracao_ms, voz_dbfs, ruido_db, audio IS NOT NULL FROM amostra WHERE item = $0 ORDER BY id",
        r => new AmostraGuardada(r.GetInt64(0), r.GetInt64(1), r.GetInt32(2), r.GetFloat(3), r.GetFloat(4), r.GetBoolean(5)), item);

    /// <param name="audio">Só é guardado se o perfil autorizou; senão é ignorado.</param>
    public long GuardarAmostra(Item item, Avaliacao avaliacao, ReadOnlySpan<float> audio)
    {
        if (avaliacao.Amostra is null) throw new ArgumentException("A gravação foi recusada.", nameof(avaliacao));
        var dados = Fechar<float>(avaliacao.Amostra);
        var som = audio.IsEmpty ? null : Fechar(audio);
        return EmTransacao(() =>
        {
            var guarda = Escalar<long>("SELECT guarda_audio FROM perfil WHERE id = $0", item.Perfil) != 0;
            var id = Escalar<long>("""
                INSERT INTO amostra (item, dados, audio, duracao_ms, voz_dbfs, ruido_db) VALUES ($0, $1, $2, $3, $4, $5) RETURNING id
                """, item.Id, dados, guarda ? som : null, avaliacao.DuracaoMs, avaliacao.VozDbfs, avaliacao.AcimaDoRuidoDb);
            EsquecerModelo(item.Perfil);
            return id;
        });
    }

    public void ExcluirAmostra(Item item, long amostra) => EmTransacao(() =>
    {
        Executar("DELETE FROM amostra WHERE id = $0 AND item = $1", amostra, item.Id);
        return EsquecerModelo(item.Perfil);
    });

    /// <summary>As características de cada amostra, por item.</summary>
    /// <param name="estragadas">Quantas não abriram e ficaram de fora.</param>
    public ILookup<long, float[]> Caracteristicas(long perfil, out int estragadas)
    {
        var todas = Ler("""
            SELECT a.item, a.dados FROM amostra a JOIN item i ON i.id = a.item WHERE i.perfil = $0 ORDER BY a.id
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
                "SELECT dados, audio, duracao_ms, voz_dbfs, ruido_db FROM amostra WHERE item = $0 ORDER BY id",
                r => new AmostraExportada(Decifrar((byte[])r.GetValue(0)),
                    comAudio && !r.IsDBNull(1) ? Decifrar((byte[])r.GetValue(1)) : null, r.GetInt32(2), r.GetFloat(3), r.GetFloat(4)),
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
            p = JsonSerializer.Deserialize<PerfilExportado>(aberto.ToArray())!;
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
                        a.Audio is null ? [] : EmNumeros(a.Audio));
            }
            return novo with { GuardaAudio = guardarAudio };
        });
    }

    private sealed record AmostraExportada(byte[] Dados, byte[]? Audio, int DuracaoMs, float VozDbfs, float AcimaDoRuidoDb);
    private sealed record ItemExportado(TipoDeItem Tipo, string Texto, string Pronuncia, AmostraExportada[] Amostras);
    private sealed record PerfilExportado(string Nome, ItemExportado[] Itens);

    private static bool Valida(AmostraExportada? a) =>
        a?.Dados is { Length: > 0 and < 400_000 } && a.Dados.Length % (4 * 13) == 0 && EmNumeros(a.Dados).All(float.IsFinite) &&
        (a.Audio is null || (a.Audio.Length % 4 == 0 && a.Audio.Length <= 30 * 16000 * 4 && EmNumeros(a.Audio).All(float.IsFinite)));

    public static void ConferirSenha(string senha)
    {
        if (senha.Length < 8) throw new ErroDoBancoException("Use uma senha com pelo menos 8 caracteres.");
    }

    // --- Apoio ---

    private void Criar(IProtecaoDaChave protecao) => EmTransacao(() =>
    {
        Executar($"""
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
            PRAGMA user_version = {Versao};
            """);
        Executar("INSERT INTO segredo VALUES ($0)", protecao.Fechar(RandomNumberGenerator.GetBytes(32)));
        return 0;
    });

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
            }, erro);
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
