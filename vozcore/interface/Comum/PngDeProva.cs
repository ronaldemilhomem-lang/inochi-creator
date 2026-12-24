using System.Buffers.Binary;
using System.IO.Compression;
using System.Text;

/// <summary>Escreve um PNG simples para os testes e as provas, com uma cor ARGB por ponto.</summary>
internal static class PngDeProva
{
    public static byte[] Criar(int largura, int altura, Func<int, int, uint> cor)
    {
        var passo = largura * 4 + 1;
        var cru = new byte[passo * altura];
        for (var y = 0; y < altura; y++)
            for (var x = 0; x < largura; x++)
                if (cor(x, y) is var c && c != 0) BinaryPrimitives.WriteUInt32BigEndian(cru.AsSpan(y * passo + 1 + x * 4), c << 8 | c >> 24);
        var z = new MemoryStream();
        using (var c = new ZLibStream(z, CompressionLevel.Fastest, true)) c.Write(cru);
        var s = new MemoryStream();
        s.Write([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
        var ihdr = new byte[13];
        BinaryPrimitives.WriteInt32BigEndian(ihdr, largura);
        BinaryPrimitives.WriteInt32BigEndian(ihdr.AsSpan(4), altura);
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
}
