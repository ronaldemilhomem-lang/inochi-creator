using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Threading;
using VozCore.Nucleo;

namespace VozCore.App;

public partial class Aplicativo : Application
{
    private Contexto? _contexto;

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        // Os números seguem o português, como os textos, em qualquer Windows.
        CultureInfo.DefaultThreadCurrentCulture = CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("pt-BR");
        // Usados pela compilação automática, que não tem microfone:
        //   --dados pasta        guarda perfis e configuração em outro lugar
        //   --gravacao a.wav     analisa um WAV de 16 kHz no ritmo real, no lugar do microfone
        //   --palavras a,b       cadastra estas palavras; alguma precisa ser reconhecida
        //   --verificar pasta    salva a imagem de cada tela e termina com 0 se tudo abriu
        string? Opcao(string nome) => Array.IndexOf(e.Args, nome) is >= 0 and var i && i + 1 < e.Args.Length ? e.Args[i + 1] : null;
        var verificar = Opcao("--verificar");
        DispatcherUnhandledException += (_, erro) =>
        {
            if (verificar is not null) return;
            erro.Handled = true;
            Dialogo.Avisar(MainWindow, "Algo deu errado", erro.Exception.Message);
        };
        try
        {
            _contexto = new Contexto(Opcao("--dados"));
        }
        catch (Exception erro) when (verificar is null)
        {
            Dialogo.Avisar(null, "O VozCore não conseguiu abrir", erro is DllNotFoundException or BadImageFormatException or EntryPointNotFoundException
                ? "O motor de voz (vozcore_motor.dll) está faltando ou é de outra versão. Instale o VozCore de novo."
                : erro.Message);
            Shutdown(1);
            return;
        }
        var janela = new JanelaPrincipal(_contexto);
        MainWindow = janela;
        janela.Show();
        if (verificar is not null) _ = Verificar(janela, _contexto, verificar, Opcao("--gravacao"), Opcao("--palavras"));
        else if (Opcao("--gravacao") is { } gravacao) _contexto.Sessao.Reproduzir(LerWav(gravacao));
    }

    protected override void OnExit(ExitEventArgs e)
    {
        _contexto?.Dispose();
        base.OnExit(e);
    }

    private async Task Verificar(JanelaPrincipal janela, Contexto contexto, string pasta, string? gravacao, string? palavras)
    {
        try
        {
            Directory.CreateDirectory(pasta);
            var consumo = "Consumo: não medido";
            if (contexto.Banco.Perfis().Count == 0)
            {
                var perfil = contexto.Banco.CriarPerfil("Verificação");
                contexto.Banco.CriarItem(perfil.Id, TipoDeItem.Vogal, "a");
                foreach (var palavra in (palavras ?? "começar").Split(',')) contexto.Banco.CriarItem(perfil.Id, TipoDeItem.Palavra, palavra);
                await contexto.UsarPerfil(perfil);
            }
            if (gravacao is not null)
            {
                var medidor = new Medidor();
                var (coletas, alocado) = (GC.CollectionCount(0), GC.GetTotalAllocatedBytes());
                contexto.Sessao.Reproduzir(LerWav(gravacao));
                await Task.Delay(3500); // no meio da fala
                medidor.Medir();
                consumo = $"Consumo na tela inicial: {medidor.CpuPorCento:0.0}% do processador ({Environment.ProcessorCount} núcleos), "
                    + $"{medidor.MemoriaMb:0} MB, {(GC.GetTotalAllocatedBytes() - alocado) / 3.5 / 1e6:0.0} MB/s alocados, {GC.CollectionCount(0) - coletas} coletas";
                janela.SalvarImagem(Path.Combine(pasta, "Início, durante a fala.png"));
                while (contexto.Sessao.Ligada) await Task.Delay(100);
            }
            var painel = new Painel();
            contexto.Sessao.Copiar(painel);
            File.WriteAllLines(Path.Combine(pasta, "resultado.txt"),
            [
                $"Quadros analisados: {painel.Total}",
                $"Fonemas: {string.Join(" ", painel.Fonemas.Select(f => f.Fonema.Simbolo))}",
                $"Palavras: {string.Join(", ", painel.Palavras.Select(p => $"{p.Texto} ({p.Confianca:P0})"))}",
                $"Perdas: {contexto.Sessao.Perdas}",
                consumo,
            ]);
            if (palavras is not null && painel.Palavras.Count == 0) throw new InvalidOperationException("Nenhuma palavra foi reconhecida.");
            foreach (var tela in janela.Telas)
            {
                janela.Abrir(tela);
                await Task.Delay(300);
                await Dispatcher.InvokeAsync(() => janela.SalvarImagem(Path.Combine(pasta, tela + ".png")), DispatcherPriority.ApplicationIdle);
            }
            Shutdown(0);
        }
        catch (Exception erro)
        {
            File.WriteAllText(Path.Combine(pasta, "erro.txt"), erro.ToString());
            Shutdown(1);
        }
    }

    /// <summary>Só o formato mais simples: PCM de 16 bits, um canal, 16 kHz.</summary>
    private static float[] LerWav(string arquivo)
    {
        using var r = new BinaryReader(File.OpenRead(arquivo));
        r.ReadBytes(12);
        while (true)
        {
            var bloco = new string(r.ReadChars(4));
            var tamanho = r.ReadInt32();
            if (bloco == "data")
            {
                var x = new float[tamanho / 2];
                for (var i = 0; i < x.Length; i++) x[i] = r.ReadInt16() / 32768f;
                return x;
            }
            var dados = r.ReadBytes(tamanho);
            if (bloco == "fmt " && (dados[0], dados[2], BitConverter.ToInt32(dados, 4), dados[14]) != (1, 1, 16000, 16))
                throw new InvalidDataException("O arquivo precisa ser WAV de 16 bits, um canal e 16 kHz.");
        }
    }
}
