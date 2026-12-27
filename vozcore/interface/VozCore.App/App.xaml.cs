using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;
using VozCore.Nucleo;

namespace VozCore.App;

public partial class Aplicativo : Application
{
    private Contexto? _contexto;
    private Mutex? _unico;

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        RelatoDoWindows.Desligar();
        ListasCalmas.Ligar();
        // Os números seguem o português, como os textos, em qualquer Windows.
        CultureInfo.DefaultThreadCurrentCulture = CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("pt-BR");
        if (!PlacaDeVideo.Existe()) RenderOptions.ProcessRenderMode = RenderMode.SoftwareOnly;
        // Usados pela compilação automática, que não tem microfone:
        //   --dados pasta        guarda perfis e configuração em outro lugar
        //   --gravacao a.wav     analisa um WAV de 16 kHz no ritmo real, no lugar do microfone
        //   --palavras a,b       cadastra estas palavras; alguma precisa ser reconhecida
        //   --medir              com --verificar e --gravacao, compara o consumo em cada modo
        //   --pngtube            liga a expansão PNGTube
        //   --verificar pasta    salva a imagem de cada tela e termina com 0 se tudo abriu
        string? Opcao(string nome) => Array.IndexOf(e.Args, nome) is >= 0 and var i && i + 1 < e.Args.Length ? e.Args[i + 1] : null;
        var verificar = Opcao("--verificar");
        var registro = new RegistroDeFalhas(Opcao("--dados") ?? Contexto.PastaPadrao);
        AppDomain.CurrentDomain.UnhandledException += (_, erro) =>
        {
            RelatoDoWindows.Garantir();
            registro.Anotar(erro.ExceptionObject);
        };
        var avisando = false;
        DispatcherUnhandledException += (_, erro) =>
        {
            registro.Anotar(erro.Exception);
            if (verificar is not null) return;
            erro.Handled = true;
            // Um erro que se repete a cada desenho abriria uma janela por cima da outra.
            if (avisando) return;
            avisando = true;
            try
            {
                Dialogo.Avisar(MainWindow, "Algo deu errado", erro.Exception.Message);
            }
            finally
            {
                avisando = false;
            }
        };
        // Duas cópias disputariam o microfone, os perfis e a conexão com o OBS.
        _unico = new Mutex(true, @"Local\VozCore", out var primeiro);
        if (!primeiro && verificar is null)
        {
            Dialogo.Avisar(null, "O VozCore já está aberto", "Procure a janela dele na barra de tarefas.");
            Shutdown(0);
            return;
        }
        try
        {
            try
            {
                _contexto = new Contexto(Opcao("--dados"));
            }
            catch (ErroDoBancoException erro) when (verificar is null && erro.Danificado && OferecerCopia(Contexto.ArquivoDosPerfis(Opcao("--dados"))))
            {
                _contexto = new Contexto(Opcao("--dados"));
            }
        }
        catch (Exception erro) when (verificar is null)
        {
            Dialogo.Avisar(null, "O VozCore não conseguiu abrir", erro is DllNotFoundException or BadImageFormatException or EntryPointNotFoundException
                ? "O motor de voz (vozcore_motor.dll) está faltando ou é de outra versão. Instale o VozCore de novo."
                : erro.Message);
            Shutdown(1);
            return;
        }
        if (e.Args.Contains("--pngtube")) _contexto.Mudar(_contexto.Configuracao with { PngTube = true });
        var janela = new JanelaPrincipal(_contexto);
        MainWindow = janela;
        janela.Show();
        if (verificar is not null) _ = Verificar(janela, _contexto, verificar, Opcao("--gravacao"), Opcao("--palavras"), e.Args.Contains("--medir"));
        else if (Opcao("--gravacao") is { } gravacao) _contexto.Sessao.Reproduzir(LerWav(gravacao));
    }

    /// <returns>Verdadeiro se a cópia já está no lugar.</returns>
    private static bool OferecerCopia(string arquivo)
    {
        var copia = BancoDeVoz.LocalDaCopia(arquivo);
        if (!File.Exists(copia) || !Dialogo.Confirmar(null, "Os perfis estão danificados",
            $"O arquivo dos perfis não abre, mas há uma cópia de segurança de {File.GetLastWriteTime(copia):dd/MM/yyyy 'às' HH:mm}. "
            + "O que foi gravado depois dela não volta. O arquivo danificado fica guardado na mesma pasta.", "Usar a cópia")) return false;
        BancoDeVoz.RestaurarCopia(arquivo);
        return true;
    }

    protected override void OnExit(ExitEventArgs e)
    {
        _contexto?.Dispose();
        _unico?.Dispose();
        base.OnExit(e);
    }

    private async Task Verificar(JanelaPrincipal janela, Contexto contexto, string pasta, string? gravacao, string? palavras, bool medir)
    {
        try
        {
            Directory.CreateDirectory(pasta);
            janela.Abrir("Início");
            // Aqui a voz vem de uma gravação.
            contexto.Mudar(contexto.Configuracao with { Personagem = contexto.Configuracao.Personagem with { LigarMicrofone = false } });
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
            RelatoDoWindows.Religar();
            await Task.Delay(4 * RelatoDoWindows.Intervalo);
            var painel = new Painel();
            contexto.Sessao.Copiar(painel);
            File.WriteAllLines(Path.Combine(pasta, "resultado.txt"),
            [
                $"VozCore {MotorVocal.Versao}{(Contexto.Portatil ? ", portátil" : "")}",
                $"Quadros analisados: {painel.Total}",
                $"Fonemas: {string.Join(" ", painel.Fonemas.Select(f => f.Fonema.Simbolo))}",
                $"Palavras: {string.Join(", ", painel.Palavras.Select(p => $"{p.Texto} ({p.Confianca:P0})"))}",
                $"Perdas: {contexto.Sessao.Perdas}",
                consumo,
                $"Relato de falhas à Microsoft: {(RelatoDoWindows.Desligado ? "desligado" : "LIGADO")}",
                await ConferirPngTube(contexto, gravacao is null ? null : painel),
            ]);
            if (!RelatoDoWindows.Desligado) throw new InvalidOperationException("O relato de falhas do Windows continua ligado.");
            if (palavras is not null && painel.Palavras.Count == 0) throw new InvalidOperationException("Nenhuma palavra foi reconhecida.");
            if (gravacao is not null && medir) File.WriteAllLines(Path.Combine(pasta, "consumo.txt"), await Medir(janela, contexto, LerWav(gravacao)));
            // A tela inteira de um notebook de 1366 por 768, com o Windows em 100%, 125% e 150%.
            var problemas = new SortedSet<string>();
            foreach (var (nome, largura, altura) in new[] { ("", 1280, 728), ("125%, ", 1093, 566), ("150%, ", 910, 464) })
            {
                (janela.Width, janela.Height) = (largura, altura);
                foreach (var tela in janela.Telas)
                {
                    janela.Abrir(tela);
                    await Task.Delay(250);
                    await Dispatcher.InvokeAsync(() => janela.SalvarImagem(Path.Combine(pasta, nome + tela + ".png")), DispatcherPriority.ApplicationIdle);
                    problemas.UnionWith(Conferencia.Problemas(janela).Select(p => $"{nome}{tela}: {p}"));
                }
                foreach (var (tela, mostrar) in janela.Simples)
                {
                    mostrar();
                    await Fotografar(janela, pasta, nome + tela, problemas);
                }
                if (!contexto.PngTube.Ligada) continue;
                await ConferirALila(janela, contexto, pasta, nome, problemas);
                await ConferirAsAbas(janela, pasta, nome, problemas);
            }
            File.WriteAllLines(Path.Combine(pasta, "tela.txt"), problemas.DefaultIfEmpty("Tela: nenhum texto cortado e nenhum controle sem nome."));
            if (problemas.Count > 0) throw new InvalidOperationException("Há texto cortado ou controle sem nome; veja tela.txt.");
            if (gravacao is not null) await FalarEmTodasAsTelas(janela, contexto, LerWav(gravacao));
            var versoes = new JanelaDasVersoes(janela, contexto);
            versoes.Show();
            await Task.Delay(500);
            JanelaPrincipal.SalvarImagem(versoes, Path.Combine(pasta, "Versões.png"));
            versoes.Close();
            Shutdown(0);
        }
        catch (Exception erro)
        {
            File.WriteAllText(Path.Combine(pasta, "erro.txt"), erro.ToString());
            Shutdown(1);
        }
    }

    /// <summary>Um erro que só aparece enquanto alguém fala derruba o programa aqui, e não na mão de quem usa.</summary>
    private static async Task FalarEmTodasAsTelas(JanelaPrincipal janela, Contexto contexto, float[] fala)
    {
        foreach (var (largura, altura, escala) in new[] { (1000, 600, 0.7), (910, 464, 1) })
        {
            (janela.Width, janela.Height) = (largura, altura);
            // A janela não passa do tamanho da tela, e a das máquinas de teste é estreita: reduzido, cabe tudo.
            janela.Raiz.LayoutTransform = new System.Windows.Media.ScaleTransform(escala, escala);
            foreach (var mostrar in janela.Telas.Select(t => (Action)(() => janela.Abrir(t))).Concat(janela.Simples.Select(s => s.Mostrar)))
            {
                contexto.Sessao.Reproduzir(fala);
                mostrar();
                var falou = false;
                var painel = new Painel();
                for (var i = 0; i < 100 && contexto.Sessao.Ligada; i++)
                {
                    await Task.Delay(30);
                    contexto.Sessao.Copiar(painel);
                    if (painel.Preenchidos > 0 && painel.Ultimo.Voz && !falou) (falou, i) = (true, 80); // mais 0,6 s falando
                }
                if (escala < 1 && janela.Conteudo.Content is Telas.TelaInicio { MostraOObs: false }) throw new InvalidOperationException("O painel do OBS ficou de fora.");
                if (!falou) throw new InvalidOperationException("A gravação não chegou como fala.");
                contexto.Sessao.Encerrar();
            }
        }
    }

    /// <summary>A expansão ligada recebeu tudo o que a análise leu; desligada, nem foi carregada.</summary>
    private static async Task<string> ConferirPngTube(Contexto contexto, Painel? painel)
    {
        var carregada = AppDomain.CurrentDomain.GetAssemblies().Any(a => a.GetName().Name == "VozCore.PngTube");
        if (!contexto.Configuracao.PngTube)
            return carregada ? throw new InvalidOperationException("O PNGTube foi carregado mesmo desligado.") : "PNGTube: desligado e não carregado";
        if (contexto.PngTube.Falha is { } falha) throw new InvalidOperationException(falha);
        await Task.Delay(100); // o último pedaço ainda pode estar na fila
        return LerPngTube(contexto, painel);
    }

    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    private static string LerPngTube(Contexto contexto, Painel? painel)
    {
        var v = contexto.PngTube.Oficina!.Modulo.Voz();
        if (painel is not null && (v.Quadros != painel.Total || v.Palavras != painel.TotalDePalavras + painel.TotalDeQuase || v.Descartados != 0))
            throw new InvalidOperationException($"O PNGTube recebeu {v.Quadros} de {painel.Total} quadros e {v.Palavras} de {painel.TotalDePalavras + painel.TotalDeQuase} palavras.");
        return $"PNGTube: {v.Quadros} quadros, {v.Fonemas} fonemas e {v.Palavras} palavras recebidos, sem perdas; espera média de {v.EsperaMs:0.0} ms, maior de {v.MaiorEsperaMs:0.0} ms";
    }

    private static async Task Fotografar(JanelaPrincipal janela, string pasta, string nome, SortedSet<string> problemas, FrameworkElement? alvo = null)
    {
        await Task.Delay(400);
        alvo ??= janela.Raiz;
        await janela.Dispatcher.InvokeAsync(() => JanelaPrincipal.SalvarImagem(alvo, Path.Combine(pasta, nome + ".png")), DispatcherPriority.ApplicationIdle);
        problemas.UnionWith(Conferencia.Problemas(alvo).Select(p => $"{nome}: {p}"));
    }

    /// <summary>O controle com este nome para o leitor de tela.</summary>
    private static T Procurar<T>(DependencyObject de, string nome) where T : FrameworkElement
    {
        T? Achar(DependencyObject o)
        {
            if (o is T t && System.Windows.Automation.AutomationProperties.GetName(t) == nome) return t;
            for (var i = 0; i < System.Windows.Media.VisualTreeHelper.GetChildrenCount(o); i++)
                if (Achar(System.Windows.Media.VisualTreeHelper.GetChild(o, i)) is { } achado) return achado;
            return null;
        }
        return Achar(de) ?? throw new InvalidOperationException($"Não achei “{nome}” na tela.");
    }

    /// <summary>A montagem da Lila do começo ao fim: imagens, erro em uma, reação, salvar e abrir para editar.</summary>
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    private static async Task ConferirALila(JanelaPrincipal janela, Contexto contexto, string pasta, string nome, SortedSet<string> problemas)
    {
        var temporaria = Directory.CreateTempSubdirectory("vozcore-verificar-").FullName;
        try
        {
            string Arquivo(string n) => Path.Combine(temporaria, n + ".png");
            foreach (var v in VozCore.PngTube.MontagemDaBoca.Vogais)
                Lila.DesenhoDaLila.Gravar(Lila.DesenhoDaLila.De(v == VozCore.PngTube.Visema.Fechada ? null : v.ToString()[0]), Arquivo(v.ToString()));
            Lila.PersonagemLila.GravarCoracao(Arquivo("coracao"));
            File.WriteAllText(Arquivo("estragada"), "isto não é um PNG");
            janela.Simples.First(s => s.Nome == "Criar personagem").Mostrar();
            var tela = (Lila.EditorDaLila)janela.Conteudo.Content;
            await tela.Preencher([.. VozCore.PngTube.MontagemDaBoca.Vogais.Select(v => (v, Arquivo(v == VozCore.PngTube.Visema.I ? "estragada" : v.ToString())))]);
            await Fotografar(janela, pasta, nome + "Editor, uma imagem ruim", problemas);
            if (tela.Edicao.Boca.Problemas().Count != 1) throw new InvalidOperationException("A imagem estragada não foi apontada.");
            await tela.Preencher((VozCore.PngTube.Visema.I, Arquivo("I")));
            var oficina = tela.Edicao.Oficina;
            var r = new VozCore.PngTube.ReacaoRapida();
            var opcoes = new VozCore.PngTube.OpcoesDaReacao { Nome = "Coração", Palavra = "obrigado", Quadros = [new(Arquivo("coracao"))] };
            oficina.Mudar(p => VozCore.PngTube.Reacoes.Aplicar(oficina.Estante, p, ref r, opcoes));
            var (animacao, comando) = Lila.EditorDaLila.Encher(oficina, [.. "AEIOU".Select(v => Arquivo(v.ToString()))]);
            await oficina.Carregado;
            foreach (var folha in Lila.EditorDaLila.Folhas)
            {
                tela.Abrir(folha);
                await Fotografar(janela, pasta, $"{nome}Editor, {Lila.EditorDaLila.NomeDaFolha(folha)}", problemas);
            }
            tela.Abrir("expressao:" + animacao);
            // A palavra cadastrada em outra tela tem que aparecer aqui sem reabrir nada, e escolher basta.
            await Task.Delay(100);
            var perfil = contexto.Sessao.Perfil ?? contexto.Banco.CriarPerfil("Prova");
            contexto.Banco.CriarItem(perfil.Id, TipoDeItem.Palavra, "maravilhosa");
            await contexto.UsarPerfil(perfil);
            var lista = Procurar<System.Windows.Controls.ComboBox>(janela, "Escolher uma palavra cadastrada");
            lista.SelectedItem = lista.Items.Cast<PngTube.Opcao>().FirstOrDefault(o => o.Id == "maravilhosa") ?? throw new InvalidOperationException("A palavra cadastrada não apareceu na expressão.");
            if (VozCore.PngTube.PalavrasDaExpressao.De(oficina.Atual!, animacao).Count(c => c.Palavras is ["maravilhosa"]) != 1) throw new InvalidOperationException("Escolher a palavra não a ligou à expressão.");
            // Rolar a página com o ponteiro em cima da lista não pode ligar outra palavra.
            await Task.Delay(100);
            lista = Procurar<System.Windows.Controls.ComboBox>(janela, "Escolher uma palavra cadastrada");
            lista.Focus();
            var semRolar = oficina.Atual;
            var roda = new System.Windows.Input.MouseWheelEventArgs(System.Windows.Input.Mouse.PrimaryDevice, 0, -120) { RoutedEvent = UIElement.PreviewMouseWheelEvent };
            lista.RaiseEvent(roda);
            // Como o Windows faz: o segundo aviso só vale se ninguém tratou o primeiro.
            if (!roda.Handled) lista.RaiseEvent(new System.Windows.Input.MouseWheelEventArgs(System.Windows.Input.Mouse.PrimaryDevice, 0, -120) { RoutedEvent = UIElement.MouseWheelEvent });
            System.Windows.Input.Keyboard.ClearFocus();
            if (lista.SelectedIndex != 0 || !ReferenceEquals(semRolar, oficina.Atual)) throw new InvalidOperationException("Rolar a página mudou a palavra.");
            await Fotografar(janela, pasta, nome + "Editor, uma animação", problemas);
            tela.Abrir("parte:" + VozCore.PngTube.Partes.Todas(oficina.Atual!)[0].Id);
            await Fotografar(janela, pasta, nome + "Editor, uma parte", problemas);
            tela.Abrir("comando:" + comando);
            await Fotografar(janela, pasta, nome + "Editor, um comando", problemas);
            // O teste simulado passa pela palavra, pela condição e pelas duas animações, como na voz.
            var resposta = await tela.Simular(oficina.Atual!.Comandos.First(c => c.Id == comando));
            await Task.Delay(200);
            var juntas = oficina.Modulo.Andamentos().Count(x => x.Value.Valendo);
            if (!resposta.Contains("funcionou") || juntas != 2) throw new InvalidOperationException($"O comando não mostrou as duas animações: {juntas}. {resposta}");
            await Fotografar(janela, pasta, nome + "Editor, comando testado", problemas);
            oficina.Modulo.Cancelar();
            // Desfazer tudo e refazer volta ao mesmo personagem.
            var montado = oficina.Atual;
            var passos = 0;
            for (; oficina.PodeDesfazer; passos++) oficina.Desfazer();
            for (var i = 0; i < passos; i++) oficina.Refazer();
            if (!ReferenceEquals(montado, oficina.Atual)) throw new InvalidOperationException("Refazer não voltou ao mesmo lugar.");
            tela.Abrir("bocas");
            oficina.Simular(true);
            oficina.Modulo.Ativar(r.Id);
            await Fotografar(janela, pasta, nome + "Editor, pronto", problemas);
            oficina.Simular(false);
            var lidos = VozCore.PngTube.MontagemDaBoca.Identificar([Arquivo("A"), Arquivo("Fechada"), Arquivo("coracao")]);
            var lote = new Lila.DialogoDoLote(janela, lidos, VozCore.PngTube.MontagemDaBoca.Vogais);
            lote.Show();
            await Fotografar(janela, pasta, nome + "Importar várias", problemas, (FrameworkElement)lote.Content);
            lote.Close();
            var dialogo = new Lila.DialogoDaReacao(janela, contexto, oficina, tela.Palavras, r);
            dialogo.Show();
            await Fotografar(janela, pasta, nome + "Reação rápida", problemas, (FrameworkElement)dialogo.Content);
            // Testar mostra a reação no rascunho; fechar sem salvar devolve o que havia.
            var rascunho = oficina.Atual;
            dialogo.Testar();
            await Task.Delay(700);
            await Fotografar(janela, pasta, nome + "Reação rápida, testando", problemas, (FrameworkElement)dialogo.Content);
            if (oficina.Modulo.Desenho() is var teste && teste.Expressao != r.Id) throw new InvalidOperationException($"O teste da reação não apareceu: {teste}");
            dialogo.Close();
            if (!ReferenceEquals(rascunho, oficina.Atual)) throw new InvalidOperationException("Cancelar a reação mudou o personagem.");
            await Task.Delay(400);
            oficina.Mudar(p => p with { Nome = "Lila de teste" });
            if (!tela.SalvarAgora() || tela.Edicao.PorSalvar) throw new InvalidOperationException("O personagem não foi salvo.");
            var antes = contexto.PngTube.Oficina!.Atual!;
            if (antes.Nome != "Lila de teste" || antes.ReacoesRapidas.Length != 3) throw new InvalidOperationException("O personagem salvo não ficou em uso.");
            janela.Simples.First(s => s.Nome == "Estúdio").Mostrar();
            await contexto.PngTube.Oficina.Carregado;
            contexto.PngTube.Oficina.Simular(true);
            contexto.PngTube.Oficina.Modulo.Ativar(r.Id);
            await Fotografar(janela, pasta, nome + "Estúdio, com reação", problemas);
            if (contexto.PngTube.Oficina.Modulo.Desenho() is not { TrocasDaBoca: > 0 } d || d.Expressao != r.Id) throw new InvalidOperationException("A reação não apareceu no estúdio.");
            // O botão e a tecla trocam a reação, que fica até apertar de novo.
            var estudio = contexto.PngTube.Oficina;
            estudio.Modulo.Cancelar();
            estudio.Mudar(p => VozCore.PngTube.Oficina.ComTecla(VozCore.PngTube.Oficina.ComTecla(p, r.Id, 0x71), animacao, 0x72 + 256));
            await estudio.Carregado;
            await Task.Delay(100);
            var coracao = Procurar<System.Windows.Controls.Button>(janela, "Coração");
            var lugar = coracao.TranslatePoint(new(), janela);
            coracao.RaiseEvent(new(System.Windows.Controls.Primitives.ButtonBase.ClickEvent));
            await Fotografar(janela, pasta, nome + "Estúdio, reação do botão", problemas);
            if (coracao.TranslatePoint(new(), janela) != lugar) throw new InvalidOperationException("Os botões saíram do lugar quando a reação apareceu.");
            if (!estudio.Modulo.Andamentos()[r.Id].DoBotao) throw new InvalidOperationException("O botão não trocou a reação.");
            estudio.Apertar(0x72 + 256);
            await Task.Delay(500);
            // A personalizada se soma à reação do botão; outra reação toma o lugar dela.
            if (estudio.Modulo.Andamentos() is var somadas && !(somadas[r.Id].Valendo && somadas[animacao].Valendo)) throw new InvalidOperationException("A tecla não somou a animação à reação.");
            var outra = estudio.Atual!.Expressoes.First(e => e.Nome == "Alegria").Id;
            estudio.Acionar(outra);
            await Task.Delay(500);
            if (estudio.Modulo.Andamentos() is var trocadas && (trocadas[r.Id].Valendo || !trocadas[outra].DoBotao)) throw new InvalidOperationException("O botão não trocou uma reação pela outra.");
            estudio.Apertar(0x72 + 256);
            await Task.Delay(500);
            if (estudio.Modulo.Andamentos()[animacao].Valendo) throw new InvalidOperationException("A tecla não voltou ao normal.");
            // Com outro personagem, de outro tamanho, a tecla troca na hora e o OBS continua com a mesma tela.
            var primeiro = estudio.Atual!;
            var tela1 = estudio.Tela;
            var segundo = PngTube.Exemplo.Criar(estudio, "Outro de teste", false) with { Largura = 700, Altura = 1000 };
            estudio.Estante.Salvar(segundo);
            contexto.Mudar(contexto.Configuracao with { Personagem = contexto.Configuracao.Personagem.ComTecla(segundo.Id, 0x76).ComTecla(primeiro.Id, 0x77).ComTecla(null, 0x78) });
            janela.Simples.First(s => s.Nome == "Editar personagem").Mostrar();
            janela.Apertar(0x76);
            if (estudio.Atual!.Id != primeiro.Id) throw new InvalidOperationException("A tecla trocou de personagem no meio de uma edição.");
            janela.Simples.First(s => s.Nome == "Estúdio").Mostrar();
            janela.Apertar(0x76);
            if (estudio.Atual!.Id != segundo.Id || estudio.Tela != tela1 || contexto.Configuracao.Personagem.Id != segundo.Id) throw new InvalidOperationException("A tecla não trocou de personagem, ou a tela mudou.");
            await estudio.Carregado;
            await Fotografar(janela, pasta, nome + "Estúdio, outro personagem", problemas);
            Procurar<System.Windows.Controls.Button>(janela, "Próximo personagem").BringIntoView();
            await Fotografar(janela, pasta, nome + "Estúdio, trocar de personagem", problemas);
            janela.Apertar(0x77);
            if (estudio.Atual!.Id != primeiro.Id) throw new InvalidOperationException("A tecla não voltou ao primeiro personagem.");
            janela.Apertar(0x78);
            if (estudio.Atual!.Id == primeiro.Id) throw new InvalidOperationException("A tecla não passou para o próximo personagem.");
            janela.Apertar(0x77);
            await estudio.Carregado;
            contexto.Mudar(contexto.Configuracao with { Personagem = contexto.Configuracao.Personagem.ComTecla(segundo.Id, 0).ComTecla(primeiro.Id, 0).ComTecla(null, 0) });
            estudio.Estante.Excluir(segundo.Id);
            estudio.Simular(false);
            // Mudar o nome de uma palavra leva junto o personagem em uso.
            janela.Simples.First(s => s.Nome == "Palavras e voz").Mostrar();
            contexto.Banco.CriarItem(perfil.Id, TipoDeItem.Palavra, "ainda sem uso");
            var antiga = contexto.Banco.Itens(perfil.Id).Single(i => i.Texto == "maravilhosa");
            var falhas = await contexto.RenomearPalavra(antiga, "maravilha", null);
            contexto.PngTube.Oficina.Testar(r.Id);
            if (falhas.Length > 0 || !contexto.PngTube.Oficina.Atual!.Comandos.Any(c => c.Palavras is ["maravilha"])) throw new InvalidOperationException("A palavra mudou de nome e o comando não acompanhou. " + falhas);
            await Fotografar(janela, pasta, nome + "Palavras e voz", problemas);
            // Quem chega recebe as palavras do personagem, faltando só gravar.
            var chegou = contexto.Banco.Perfis().FirstOrDefault(p => p.Nome == "Quem chegou") ?? contexto.Banco.CriarPerfil("Quem chegou");
            await contexto.UsarPerfil(chegou);
            if (contexto.Banco.Itens(chegou.Id).All(i => i.Texto != "maravilha")) throw new InvalidOperationException("Trocar de perfil perdeu as palavras do personagem.");
            await Fotografar(janela, pasta, nome + "Palavras e voz, outro perfil", problemas);
            await contexto.UsarPerfil(perfil);
            contexto.Banco.ExcluirPerfil(chegou.Id);
            foreach (var i in contexto.Banco.Itens(perfil.Id).Where(i => i.Texto is "maravilha" or "ainda sem uso")) contexto.Banco.ExcluirItem(i);
            await contexto.UsarPerfil(perfil);
            antes = contexto.PngTube.Oficina.Atual;
            // Abrir para editar e sair sem mexer não muda nada.
            janela.Simples.First(s => s.Nome == "Editar personagem").Mostrar();
            if (contexto.PngTube.Oficina.Testando is not null) throw new InvalidOperationException("O teste da palavra ficou preso ao sair da tela.");
            await Task.Delay(100);
            janela.MostrarMenu();
            if (!ReferenceEquals(antes, contexto.PngTube.Oficina.Atual)) throw new InvalidOperationException("Abrir o editor mudou o personagem.");
        }
        finally
        {
            Directory.Delete(temporaria, true);
        }
    }

    /// <summary>Cada aba do editor, com o exemplo simples e com o de camadas falando.</summary>
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    private static async Task ConferirAsAbas(JanelaPrincipal janela, string pasta, string nome, SortedSet<string> problemas)
    {
        janela.Abrir("PNGTube");
        var tela = (PngTube.TelaPngTube)janela.Conteudo.Content;
        foreach (var camadas in new[] { false, true })
        {
            tela.Exemplo(camadas);
            await tela.Oficina.Carregado;
            if (tela.Oficina.Aviso is { } aviso) throw new InvalidOperationException(aviso);
            tela.Oficina.Mudar(VozCore.PngTube.ComandosProntos.Acrescentar);
            await tela.Oficina.Carregado;
            var antes = tela.Oficina.Modulo.Desenho();
            tela.Oficina.Simular(true);
            foreach (var aba in tela.Abas)
            {
                tela.Abrir(aba);
                await Task.Delay(150);
                var arquivo = $"{nome}PNGTube, {(camadas ? "camadas, " : "")}{aba}";
                await janela.Dispatcher.InvokeAsync(() => janela.SalvarImagem(Path.Combine(pasta, arquivo + ".png")), DispatcherPriority.ApplicationIdle);
                problemas.UnionWith(Conferencia.Problemas(janela).Select(p => $"{arquivo}: {p}"));
            }
            tela.Oficina.Simular(false);
            var depois = tela.Oficina.Modulo.Desenho();
            if (depois.Desenhados == antes.Desenhados || depois.TrocasDaBoca == antes.TrocasDaBoca)
                throw new InvalidOperationException($"O personagem não se mexeu: {depois}");
        }
    }

    /// <summary>O consumo da tela inicial em cada modo, com a mesma fala repetida.</summary>
    private static async Task<List<string>> Medir(JanelaPrincipal janela, Contexto contexto, float[] fala)
    {
        const int Segundos = 6;
        float[] fala3 = [.. fala, .. fala, .. fala];
        var antes = contexto.Configuracao;
        var medidor = new Medidor();
        var linhas = new List<string> { $"{Environment.ProcessorCount} núcleos, {(PlacaDeVideo.Existe() ? "com" : "sem")} placa de vídeo" };
        foreach (var (nome, leve, ritmo, janelaAberta) in new[]
        {
            ("minimizada", false, 30, false), ("leve", true, 10, true), ("completo", false, 30, true),
            ("completo, 60 desenhos", false, 60, true), ("completo, com a placa imitada pelo Windows", false, 30, true),
        })
        {
            if (nome.EndsWith("Windows")) RenderOptions.ProcessRenderMode = RenderMode.Default;
            janela.WindowState = janelaAberta ? WindowState.Normal : WindowState.Minimized;
            contexto.Mudar(antes with { ModoAutomatico = false, ModoLeve = leve, AtualizacoesPorSegundo = ritmo });
            contexto.Sessao.Reproduzir(fala3);
            await Task.Delay(1500);
            medidor.Medir();
            var alocado = GC.GetTotalAllocatedBytes();
            await Task.Delay(Segundos * 1000);
            medidor.Medir();
            linhas.Add($"{nome}: {medidor.CpuPorCento * Environment.ProcessorCount:0.0}% de um núcleo, {medidor.MemoriaMb:0} MB, "
                + $"{(GC.GetTotalAllocatedBytes() - alocado) / 1e6 / Segundos:0.0} MB/s alocados");
            contexto.Sessao.Encerrar();
        }
        contexto.Mudar(antes);
        return linhas;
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
