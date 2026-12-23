using System.Security.Cryptography;

namespace VozCore.Nucleo;

/// <summary>Protege a chave do banco para que só este usuário deste computador a abra.</summary>
public interface IProtecaoDaChave
{
    byte[] Fechar(byte[] chave);
    byte[] Abrir(byte[] fechada);
}

/// <summary>DPAPI: a chave depende da conta do Windows. Copiar o arquivo do banco não basta para lê-lo.</summary>
public sealed class ProtecaoDoWindows : IProtecaoDaChave
{
    private static readonly byte[] Finalidade = "VozCore.Perfis"u8.ToArray();

    public byte[] Fechar(byte[] chave) => OperatingSystem.IsWindows()
        ? ProtectedData.Protect(chave, Finalidade, DataProtectionScope.CurrentUser)
        : throw new PlatformNotSupportedException();

    public byte[] Abrir(byte[] fechada) => OperatingSystem.IsWindows()
        ? ProtectedData.Unprotect(fechada, Finalidade, DataProtectionScope.CurrentUser)
        : throw new PlatformNotSupportedException();
}

/// <summary>AES-256-GCM: cifra e também percebe qualquer alteração.</summary>
internal static class Cifra
{
    private const int Nonce = 12, Selo = 16, Sal = 16, Iteracoes = 600_000;

    public static byte[] Fechar(byte[] chave, ReadOnlySpan<byte> dados)
    {
        var saida = new byte[Nonce + Selo + dados.Length];
        RandomNumberGenerator.Fill(saida.AsSpan(0, Nonce));
        using var aes = new AesGcm(chave, Selo);
        aes.Encrypt(saida.AsSpan(0, Nonce), dados, saida.AsSpan(Nonce + Selo), saida.AsSpan(Nonce, Selo));
        return saida;
    }

    /// <exception cref="CryptographicException">Chave errada ou dados alterados.</exception>
    public static byte[] Abrir(byte[] chave, ReadOnlySpan<byte> fechado)
    {
        if (fechado.Length < Nonce + Selo) throw new CryptographicException("Dados incompletos.");
        var saida = new byte[fechado.Length - Nonce - Selo];
        using var aes = new AesGcm(chave, Selo);
        aes.Decrypt(fechado[..Nonce], fechado[(Nonce + Selo)..], fechado.Slice(Nonce, Selo), saida);
        return saida;
    }

    public static byte[] FecharComSenha(string senha, ReadOnlySpan<byte> dados)
    {
        var sal = RandomNumberGenerator.GetBytes(Sal);
        return [.. sal, .. Fechar(ChaveDaSenha(senha, sal), dados)];
    }

    public static byte[] AbrirComSenha(string senha, ReadOnlySpan<byte> fechado)
    {
        if (fechado.Length < Sal) throw new CryptographicException("Dados incompletos.");
        return Abrir(ChaveDaSenha(senha, fechado[..Sal].ToArray()), fechado[Sal..]);
    }

    private static byte[] ChaveDaSenha(string senha, byte[] sal) =>
        Rfc2898DeriveBytes.Pbkdf2(senha, sal, Iteracoes, HashAlgorithmName.SHA256, 32);
}
