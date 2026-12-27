using System.Collections.Immutable;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

// Fala, piscadas, expressões e animações personalizadas, com os quadros de cada uma.
internal sealed partial class EditorDaLila
{
    /// <summary>Muda quando os campos de uma animação são outros.</summary>
    private static string Forma(Personagem p, string? animacao) => p.Animacoes.Achar(animacao) is { } a ? $"{a.Id},{(a.Imagens.Length > 1 ? 1 : 0)},{(a.Repeticao == Repeticao.UmaVez ? 1 : 0)},{(int)a.Suavizacao}" : "";

    private static Personagem Com(Personagem p, string animacao, Func<Animacao, Animacao> f) => p with { Animacoes = p.Animacoes.Trocar(animacao, f) };

    private static string Segundos(double ms) => ms < 1000 ? $"{ms:0} ms" : $"{ms / 1000:0.##} s";

    /// <summary>Os quadros e o ritmo de uma animação, com o teste na camada em que ela aparece.</summary>
    private void Quadros(Campos<Personagem> c, string id, string camada, string titulo = "Quadros", bool curta = false)
    {
        Animacao A(Personagem p) => p.Animacoes.Achar(id) ?? new();
        c.Titulo(titulo);
        var tira = new Tira(this, id, camada);
        c.Junto(tira, tira.Atualizar);
        if (A(P).Imagens.Length < 2) return;
        c.Numero("Velocidade", 1, 60, "/s", p => A(p).PorSegundo, (p, v) => Com(p, id, a => a with { PorSegundo = v }), passo: 0.5).Dica("Quadros por segundo, para os que não têm tempo próprio.");
        if (!curta)
        {
            c.Escolha("Repetição", p => A(p).Repeticao, (p, v) => Com(p, id, a => a with { Repeticao = v }), Nomes.Repeticoes);
            if (A(P).Repeticao != Repeticao.UmaVez) c.Numero("Quantas vezes", 0, 20, "", p => A(p).Vezes, (p, v) => Com(p, id, a => a with { Vezes = (int)Math.Clamp(v, 0, 10000) })).Dica("Zero repete sem parar. Depois da última vez, fica no quadro final.");
        }
        c.Chave("De trás para a frente", p => A(p).Inverso, (p, v) => Com(p, id, a => a with { Inverso = v }));
        c.Numero("Voz na rapidez", 0, 100, "%", p => A(p).VozNaVelocidade, (p, v) => Com(p, id, a => a with { VozNaVelocidade = v }), 100).Dica("Quanto a voz mais alta acelera a animação.");
        Suavizar(c, id);
    }

    /// <summary>A tira de quadros: a ordem, o tempo de cada um e as trocas.</summary>
    private sealed class Tira : StackPanel
    {
        private const int Vistos = 40;
        private readonly EditorDaLila _e;
        private readonly string _id, _camada;
        private readonly WrapPanel _quadros = new(), _acoes = new() { Margin = new(0, 6, 0, 0) }, _doQuadro = new() { Margin = new(0, 2, 0, 0) };
        private readonly Campos _tempo;
        private readonly ContentControl _paginas = new() { Focusable = false };
        private readonly TextBlock _resumo = Nota("", 12);
        private readonly Button _testar;
        private int _escolhido, _pagina;
        private string _mostrado = "";

        public Tira(EditorDaLila e, string id, string camada)
        {
            (_e, _id, _camada) = (e, id, camada);
            _testar = Pequeno("Ver animação", "Mostrar só esta animação na prévia", () => e.Tentar(() =>
            {
                if (e.Oficina.Experimentando == id) e.Oficina.PararExperiencia();
                else e.Oficina.Experimentar(id, camada);
            }), Menta);
            foreach (var b in new[]
            {
                _testar,
                Pequeno("+ Quadros", "Acrescentar imagens no fim da sequência", () => { if (Bancada.EscolherImagens() is { } a) Acrescentar(a); }, Lilas),
                Pequeno("Já importadas", "Acrescentar uma imagem da biblioteca", DaBiblioteca),
                Pequeno("Inverter a ordem", "Pôr os quadros na ordem contrária", () => Mudar(q => q.Reverse())),
                Pequeno("Trocar todos", "Pôr outras imagens no lugar de toda a sequência", () => { if (Bancada.EscolherImagens() is { } a) Acrescentar(a, true); }),
            }) _acoes.Children.Add(b);
            _tempo = new Campos(e.Oficina);
            _tempo.Numero("Tempo", 0, 2000, "ms", p => A(p) is { } a && _escolhido < a.Duracoes.Length ? a.Duracoes[_escolhido] : 0, (p, v) => ComTempo(p, _escolhido, v), passo: 10).Dica("Deste quadro. Zero usa a velocidade da animação.");
            _tempo.Botoes(("Usar este tempo em todos", () => Mudar(q =>
            {
                var ms = _escolhido < q.Count ? q[_escolhido].Ms : 0;
                for (var i = 0; i < q.Count; i++) q[i] = q[i] with { Ms = ms };
            })));
            foreach (var x in new UIElement[] { _quadros, _paginas, _resumo, _acoes, _doQuadro, _tempo }) Children.Add(x);
            Bancada.ReceberArquivos(this, a => Acrescentar(a));
        }

        private Animacao? A(Personagem p) => p.Animacoes.Achar(_id);
        private Personagem ComTempo(Personagem p, int n, float ms) => Com(p, _id, a => a.ComQuadros(q => { if (n < q.Count) q[n] = q[n] with { Ms = ms }; }));
        private void Mudar(Action<List<Quadrinho>> mudar) => _e.Oficina.Mudar(p => Com(p, _id, a => a.ComQuadros(mudar)));

        private void Acrescentar(string[] arquivos, bool trocar = false) => _ = _e._b.Importar(arquivos.Length == 1 ? arquivos : arquivos.Order(OrdemDosArquivos.Unica), (p, novas) => Com(p with { Imagens = p.Imagens.AddRange(novas) }, _id, a => a.ComQuadros(q =>
        {
            if (trocar) q.Clear();
            q.AddRange(novas.Select(n => new Quadrinho(n.Id, 0)));
        })));

        private void DaBiblioteca()
        {
            if (_e.EscolherDaBiblioteca("Acrescentar quadros") is { } ids) Mudar(q => q.AddRange(ids.Select(i => new Quadrinho(i, 0))));
        }

        public void Atualizar()
        {
            if (A(_e.P) is not { } a) return;
            Rotular(_testar, _e.Oficina.Experimentando == _id ? "Parar de ver" : "Ver animação");
            _escolhido = Math.Clamp(_escolhido, 0, Math.Max(0, a.Imagens.Length - 1));
            _pagina = Math.Clamp(_pagina, 0, Math.Max(0, (a.Imagens.Length - 1) / Vistos));
            var retrato = $"{_escolhido}|{_pagina}|{a.PorSegundo}|{string.Join(',', a.Imagens.Select(i => _e.P.Imagens.Achar(i)?.Arquivo[..8]))}|{string.Join(',', a.Duracoes)}|{a.QuadrosDeEntrada},{a.QuadrosDeSaida},{a.Suavizacao}";
            if (retrato != _mostrado)
            {
                _mostrado = retrato;
                Desenhar(a);
            }
            _tempo.Mostrar(a.Imagens.Length > 1);
            if (!a.Imagens.IsEmpty) _tempo.Atualizar();
        }

        private void Escolher(int n)
        {
            _escolhido = n;
            Atualizar();
            _quadros.Children.OfType<Button>().ElementAtOrDefault(_escolhido - _pagina * Vistos)?.Focus();
        }

        private void Desenhar(Animacao a)
        {
            _quadros.Children.Clear();
            var varios = a.Imagens.Length > 1;
            for (var n = _pagina * Vistos; n < Math.Min(a.Imagens.Length, (_pagina + 1) * Vistos); n++)
            {
                var (i, imagem) = (n, _e.P.Imagens.Achar(a.Imagens[n]));
                var papel = a.Suavizacao != Suavizacao.Quadros ? "" : n < a.QuadrosDeEntrada ? " entrada" : n >= a.Imagens.Length - a.QuadrosDeSaida ? " saída" : "";
                var b = Botao($"Quadro {n + 1}", () => Escolher(i));
                (b.Width, b.Padding, b.Margin, b.HorizontalContentAlignment) = (74, new(4), new(0, 0, 5, 5), HorizontalAlignment.Stretch);
                (b.Background, b.BorderBrush) = (Tinta(n == _escolhido && varios ? Amarelo : papel.Length > 0 ? Azul : Branco), (Brush)Recurso(n == _escolhido && varios ? "Destaque" : "Borda"));
                b.ToolTip = $"{imagem?.Nome}, {Segundos(a.DuracaoDe(n))}{papel}";
                b.Content = Pilha(new Border { Height = 52, CornerRadius = new(7), Background = Miniaturas.Xadrez, Child = new Image { Source = _e._b.Miniaturas.De(imagem), Margin = new(1) } },
                    new TextBlock { Text = varios ? $"{n + 1}. {Segundos(a.DuracaoDe(n))}" : imagem?.Nome ?? "", FontSize = 11, Margin = new(0, 2, 0, 0), TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis });
                // As setas mudam a ordem sem o mouse.
                b.PreviewKeyDown += (_, e) =>
                {
                    if (Keyboard.Modifiers == ModifierKeys.Control && e.Key is Key.Left or Key.Right) Levar(e.Key == Key.Left ? -1 : 1);
                    else if (e.Key == Key.Delete) Tirar();
                    else return;
                    e.Handled = true;
                };
                _quadros.Children.Add(b);
            }
            _paginas.Content = a.Imagens.Length > Vistos ? Paginas(_pagina, a.Imagens.Length, Vistos, n =>
            {
                (_pagina, _escolhido) = (n, n * Vistos);
                Atualizar();
            }) : null;
            _resumo.Text = a.Imagens.IsEmpty ? "Sem imagem." : varios ? $"{a.Imagens.Length} quadros, uma volta leva {Segundos(Enumerable.Range(0, a.Imagens.Length).Sum(n => (double)a.DuracaoDe(n)))}." : "Uma imagem parada. Acrescente quadros para animar.";
            _doQuadro.Children.Clear();
            if (a.Imagens.IsEmpty) return;
            var nome = $"o quadro {_escolhido + 1}";
            if (varios) _doQuadro.Children.Add(Letra($"Quadro {_escolhido + 1}", 14).Com(0, 6, 8, 0));
            if (varios)
            {
                _doQuadro.Children.Add(Pequeno("‹", $"Pôr {nome} antes (Ctrl+seta)", () => Levar(-1)));
                _doQuadro.Children.Add(Pequeno("›", $"Pôr {nome} depois (Ctrl+seta)", () => Levar(1)));
                _doQuadro.Children.Add(Pequeno("Duplicar", $"Duplicar {nome}", () => Mudar(q => q.Insert(_escolhido, q[_escolhido]))));
            }
            _doQuadro.Children.Add(Pequeno("Trocar", $"Trocar a imagem de {nome}", () =>
            {
                if (Bancada.EscolherImagens(false) is not { } arquivo) return;
                var n = _escolhido;
                _ = _e._b.Importar(arquivo, (p, novas) => Com(p with { Imagens = p.Imagens.Add(novas[0]) }, _id, x => x.ComQuadros(q => { if (n < q.Count) q[n] = q[n] with { Imagem = novas[0].Id }; })));
            }));
            if (_e.P.Imagens.Achar(a.Imagens[_escolhido]) is { } vista) _doQuadro.Children.Add(Pequeno("Ver", $"Ver {nome} grande", () => _e.VerImagem(vista)));
            if (varios) _doQuadro.Children.Add(Pequeno("Tirar", $"Tirar {nome}", Tirar));
        }

        private void Tirar() => Mudar(q => { if (q.Count > 1 && _escolhido < q.Count) q.RemoveAt(_escolhido); });

        private void Levar(int quanto)
        {
            var (de, para) = (_escolhido, _escolhido + quanto);
            if (A(_e.P) is not { } a || para < 0 || para >= a.Imagens.Length) return;
            _escolhido = para;
            _pagina = para / Vistos;
            Mudar(q =>
            {
                var x = q[de];
                q.RemoveAt(de);
                q.Insert(para, x);
            });
        }
    }

    private ImmutableArray<string>? EscolherDaBiblioteca(string titulo)
    {
        var escolhidas = new List<string>();
        var w = new Window { Title = titulo, Owner = Window.GetWindow(this), WindowStartupLocation = WindowStartupLocation.CenterOwner, ShowInTaskbar = false, Width = 560, Height = 480, MinWidth = 340, MinHeight = 300, Background = (Brush)Recurso("Fundo"), FontFamily = new("Segoe UI"), FontSize = 14 };
        var usar = Botao("Usar", () => w.DialogResult = true, true);
        usar.IsEnabled = false;
        var cancelar = Botao("Cancelar", () => { });
        cancelar.IsCancel = true;
        var itens = new WrapPanel();
        foreach (var i in P.Imagens.Take(500))
        {
            Button b = null!;
            b = Figura(i, false, () =>
            {
                escolhidas.Add(i.Id);
                b.Background = Tinta(Amarelo);
                usar.IsEnabled = true;
                Rotular(usar, escolhidas.Count == 1 ? "Usar 1 imagem" : $"Usar {escolhidas.Count} imagens");
            });
            itens.Children.Add(b);
        }
        var baixo = Fila(usar, cancelar);
        DockPanel.SetDock(baixo, Dock.Bottom);
        var alto = Pilha(Letra(titulo, 19), Nota("Entram na ordem em que você tocar.", 13).Com(0, 2, 0, 8));
        DockPanel.SetDock(alto, Dock.Top);
        w.Content = new DockPanel { Margin = new(16), Children = { alto, baixo.Com(0, 10, 0, 0), new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Content = itens } } };
        return w.ShowDialog() == true ? [.. escolhidas] : null;
    }

    // --- Fala ---

    private Visema _bocaDaFala = Visema.A;

    private Folha FolhaDaFala() => Fazer("Fala", "A boca acompanha a sua voz. Cada posição pode ser uma imagem parada ou uma sequência de quadros.", c =>
    {
        var formas = Boca.Formas;
        if (!formas.Contains(_bocaDaFala)) _bocaDaFala = formas[^1];
        c.Escolha("Posição", _ => formas.Select(v => new Opcao(v.ToString(), MontagemDaBoca.Nome(v) + (QuadrosDaBoca(v) is > 1 and var n ? $" ({n} quadros)" : ""))), _ => _bocaDaFala.ToString(), (p, v) =>
        {
            if (v is not null && Enum.Parse<Visema>(v) is var nova && nova != _bocaDaFala)
            {
                _bocaDaFala = nova;
                Dispatcher.BeginInvoke(() => Montar(0));
            }
            return p;
        });
        if (AnimacaoDaBoca(_bocaDaFala) is { } a) Quadros(c, a, Boca.Camada, $"Boca {MontagemDaBoca.Nome(_bocaDaFala)}");
        else c.Por(Nota("Esta posição ainda não tem imagem.", 13).Com(0, 4, 0, 6)).Por(new WrapPanel { Children = { Pequeno("Escolher em Bocas", "Ir para as imagens da boca", () => Navegar("bocas"), Lilas) } });
        c.Titulo("Como a boca responde")
            .Chave("Reconhecer as vogais", p => p.Boca.Fonemas, (p, v) => p with { Boca = p.Boca with { Fonemas = v } }).Dica("Desligado, a boca só abre e fecha com o volume.")
            .Numero("Certeza", 0, 100, "%", p => p.Boca.Confianca, (p, v) => p with { Boca = p.Boca with { Confianca = v } }, 100).Dica("Abaixo disso, usa a boca dos sons em dúvida.")
            .Numero("Tempo mínimo", 0, 300, "ms", p => p.Boca.DuracaoMinimaMs, (p, v) => p with { Boca = p.Boca with { DuracaoMinimaMs = v } }).Dica("De cada boca. Maior treme menos e atrasa mais.")
            .Numero("Volume mínimo", -90, -20, "dB", p => p.Boca.VolumeMinimoDb, (p, v) => p with { Boca = p.Boca with { VolumeMinimoDb = v } }).Dica("Suba só se ruídos baixos abrirem a boca.");
    }, p => $"{Boca.EmVogais}{_bocaDaFala}|{Forma(p, AnimacaoDaBoca(_bocaDaFala))}");

    // --- Piscadas ---

    private string? _camadaQuePisca;

    private Folha FolhaDasPiscadas()
    {
        string? Qual(Personagem p) => (p.Camadas.Achar(_camadaQuePisca) ?? Olhos.CamadaDe(p) ?? p.Camadas.FirstOrDefault(x => x.Piscada is not null) ?? MontagemDaBoca.CamadaDaBoca(p)).Id;
        Camada C(Personagem p) => p.Camadas.Achar(Qual(p))!;
        Personagem Com(Personagem p, Func<Camada, Camada> f) => p with { Camadas = p.Camadas.Trocar(Qual(p)!, f) };
        bool Revezam(Personagem p) => C(p) is { Piscada: not null, PiscadaEFala: not PiscadaEFala.Juntas } x && x.Id != MontagemDaBoca.CamadaDaBoca(p).Id;
        bool SoOsOlhos(Personagem p) => Revezamento.SoOsOlhos(p, C(p), i => ModuloVisual.ParteQueAparece(Oficina.Estante.CaminhoDe(p.Id, i)));
        return Fazer("Piscadas", "A piscada entra no lugar da imagem da fala. A fala volta quando a piscada acaba ou assim que você falar.", c =>
        {
            if (P.EmCamadas) c.Escolha("O que pisca", p => p.Camadas.Where(x => !p.EDeReacao(x.Id)).Select(x => new Opcao(x.Id, x.Nome + (x.Piscada is null ? "" : ", pisca"))), Qual, (p, v) =>
            {
                if (v != _camadaQuePisca && v != Qual(p))
                {
                    _camadaQuePisca = v;
                    Dispatcher.BeginInvoke(() => Montar(0));
                }
                return p;
            });
            var camada = C(P);
            if (camada.Piscada is not { } a)
            {
                c.Nota(Olhos.CamadaDe(P) is null ? "Ainda não há imagem de olhos fechados." : "Falta a imagem dos olhos fechados.")
                    .Por(new WrapPanel
                    {
                        Children =
                        {
                            Pequeno("Escolher em Olhos", "Ir para as imagens dos olhos", () => Navegar("olhos"), Lilas),
                            Pequeno("Usar imagens inteiras", "Escolher uma ou mais imagens do personagem inteiro de olhos fechados", () =>
                            {
                                if (Bancada.EscolherImagens() is { } arquivos) _ = _b.ImportarAnimacao("Piscada", arquivos.Order(OrdemDosArquivos.Unica), (p, id) => Com(p, x => x with { Piscada = id }));
                            }),
                        },
                    });
                return;
            }
            c.Por(new WrapPanel
            {
                Children =
                {
                    Pequeno("Piscar agora", "Ver a piscada na prévia", () => Tentar(() => Oficina.Modulo.Piscar()), Menta),
                    Pequeno("Criar comando de voz", "Piscar quando você disser uma palavra", () => CriarComando(new Comando { Nome = "Piscar", Acao = AcaoDoComando.Piscar }), Amarelo),
                },
            });
            if (camada.Id != MontagemDaBoca.CamadaDaBoca(P).Id)
                c.Escolha("Com a fala", _ => [new("troca", "No lugar da fala"), new("juntas", "Por cima da fala")], p => C(p).PiscadaEFala == PiscadaEFala.Juntas ? "juntas" : "troca",
                        (p, v) => Com(p, x => x with { PiscadaEFala = v == "juntas" ? PiscadaEFala.Juntas : PiscadaEFala.Revezam }))
                    .Nota(!Revezam(P) ? "As duas aparecem juntas: os olhos piscam por cima, e a boca continua falando."
                        : SoOsOlhos(P) ? "Na piscada, a imagem da fala some. A sua piscada é bem menor que a fala: se ela tem só os olhos, escolha “Por cima da fala”."
                        : "Na piscada, a imagem da fala some e fica só a da piscada.");
            c.Titulo("Quando pisca")
                .Chave("Piscar sozinho", p => C(p).PiscadaLigada, (p, v) => Com(p, x => x with { PiscadaLigada = v })).Dica("Desligado, só pisca à mão ou por um comando de voz.");
            if (camada.PiscadaLigada)
            {
                // Revezando, a fala sempre tem a vez.
                if (!Revezam(P)) c.Escolha("Em que momento", _ => [new("0", "Sempre"), new("1", "Só falando"), new("2", "Só calado")], p => ((int)C(p).PiscadaQuando).ToString(CultureInfo.InvariantCulture), (p, v) => Com(p, x => x with { PiscadaQuando = Enum.Parse<Quando>(v!) }));
                c.Escolha("Intervalo", _ => [new("fixo", "Sempre igual"), new("sorteado", "Sorteado")], p => C(p).PiscadaDeMs == C(p).PiscadaAteMs ? "fixo" : "sorteado",
                        (p, v) => Com(p, x => x with { PiscadaAteMs = v == "fixo" ? x.PiscadaDeMs : x.PiscadaAteMs > x.PiscadaDeMs ? x.PiscadaAteMs : x.PiscadaDeMs * 2 }));
                var fixo = camada.PiscadaDeMs == camada.PiscadaAteMs;
                c.Numero(fixo ? "A cada" : "De", 0.2, 20, "s", p => C(p).PiscadaDeMs, (p, v) => Com(p, x => x with { PiscadaDeMs = v, PiscadaAteMs = fixo ? v : Math.Max(v + 50, x.PiscadaAteMs) }), 0.001, 0.1);
                if (!fixo) c.Numero("Até", 0.2, 20, "s", p => C(p).PiscadaAteMs, (p, v) => Com(p, x => x with { PiscadaAteMs = Math.Max(v, x.PiscadaDeMs + 50) }), 0.001, 0.1);
            }
            c.Titulo("Como pisca")
                .Numero("Quantas seguidas", 1, 5, "", p => C(p).PiscadaVezes, (p, v) => Com(p, x => x with { PiscadaVezes = (int)Math.Clamp(v, 1, 10) })).Dica("Duas fazem a piscada dupla.")
                .Numero("Duração", 0, 1000, "ms", p => C(p).PiscadaDuracaoMs, (p, v) => Com(p, x => x with { PiscadaDuracaoMs = v }), passo: 10).Dica("De cada piscada. Zero usa o tempo dos quadros.");
            Quadros(c, a, camada.Id, "Quadros da piscada", true);
            if (camada.OlhosFechados is not null && !Olhos.Montada(P, camada)) c.Botoes(("Refazer com as imagens de Olhos", () => Oficina.Mudar(p => Olhos.Montar(p, camada.Id).Corrigido())));
            if (P.Camadas.Achar(camada.Id) is { PiscadaFalando: { } f } && f != a) Quadros(c, f, camada.Id, "Quadros da piscada durante a fala", true);
        }, p => C(p) is var x ? $"{p.EmCamadas}{x.Id}|{x.Piscada}|{x.PiscadaFalando}|{x.PiscadaLigada}|{x.PiscadaDeMs == x.PiscadaAteMs}|{Forma(p, x.Piscada)}|{x.OlhosFechados is not null && !Olhos.Montada(p, x)}|{x.PiscadaEFala}{Revezam(p)}{SoOsOlhos(p)}" : "");
    }

    // --- Expressões e animações personalizadas ---

    private Folha FolhaDasAparicoes(bool personalizadas) => Fazer(personalizadas ? "Animações personalizadas" : "Expressões",
        personalizadas ? "Acenos, efeitos, objetos e o que mais você inventar. Você liga com uma tecla ou palavra-chave, e ela repete até você desligar, com tempo de entrada e de saída." : "O rosto que muda por um tempo: rir, chorar, se assustar. Você liga com uma tecla ou palavra-chave.", c =>
        {
            c.Por(new WrapPanel { Margin = new(0, 0, 0, 4), Children =
            {
                Pequeno(personalizadas ? "+ Nova animação" : "+ Nova expressão", "Escolher uma imagem, ou várias em sequência", () => { if (Bancada.EscolherImagens() is { } a) CriarAparicao(a, personalizadas); }, Menta),
            } });
            foreach (var e in P.Expressoes.Where(e => e.Parte is null && e.Personalizada == personalizadas))
            {
                var a = e.Trocas.Select(t => t.Silencio ?? t.Fala).FirstOrDefault(t => t is not null);
                var quadros = P.Animacoes.Achar(a)?.Imagens.Length ?? 0;
                var chamada = P.Comandos.Where(x => x.Expressoes.Contains(e.Id) && x.Acao != AcaoDoComando.Cancelar && !x.Palavras.IsEmpty).Select(x => $"“{string.Join(" ", x.Palavras)}”").Take(3).ToList();
                var detalhe = string.Join(", ", new[] { quadros > 1 ? $"{quadros} quadros" : "", Fim(e), chamada.Count > 0 ? "por voz: " + string.Join(", ", chamada) : "", e.Tecla > 0 ? "tecla " + TeclasDoPersonagem.Nome(e.Tecla) : "", e.Comecar is not null ? "com condição" : "" }.Where(x => x.Length > 0));
                c.Por(Atalho("expressao:" + e.Id, e.Nome, detalhe, personalizadas ? "IconeEstrela" : "IconeRosto", Menta, Miniaturas.SemSobra(_b.Miniaturas.DaAnimacao(a))));
            }
        }, p => string.Join('\n', p.Expressoes.Select(e => $"{e.Id}{e.Nome}{e.Personalizada}{Fim(e)}{e.Comecar is null}")) + string.Join(',', p.Comandos.Select(x => string.Join(' ', x.Palavras))));

    private static string Fim(Expressao e) => e.EnquantoValer && e.Comecar is not null ? "enquanto a condição valer" : e.DuracaoPelaAnimacao ? "até a animação acabar" : e.DuracaoMs > 0 ? Segundos(e.DuracaoMs) : "repete até desligar";

    private void CriarAparicao(string[] arquivos, bool personalizada, Action<string>? depois = null)
    {
        if (P.Imagens.IsEmpty)
        {
            _erro.Text = "Escolha primeiro a imagem do personagem, em Corpo ou Bocas.";
            return;
        }
        _ = Criar();
        async Task Criar()
        {
            string? id = null;
            await _b.Importar(arquivos.Order(OrdemDosArquivos.Unica), (p, novas) =>
            {
                p = Aparicoes.Criar(p with { Imagens = p.Imagens.AddRange(novas) }, Bancada.NomeLivre(novas[0].Nome, p.Expressoes.Select(e => e.Nome)), [.. novas.Select(n => n.Id)], personalizada, out var novo);
                id = novo;
                return Aparicoes.NaAltura(p, novo, Desenhado(p)).Corrigido();
            });
            if (id is null || _fechada) return;
            if (depois is not null) depois(id);
            else Navegar("expressao:" + id);
        }
    }

    /// <summary>A primeira imagem de uma expressão que só tinha movimento ou cor.</summary>
    internal void DarImagem(string id, string[] arquivos) => _ = _b.Importar(arquivos.Order(OrdemDosArquivos.Unica), (p, novas) =>
        Aparicoes.NaAltura(Aparicoes.ComImagem(p with { Imagens = p.Imagens.AddRange(novas) }, id, [.. novas.Select(n => n.Id)]), id, Desenhado(p)).Corrigido());

    private Func<ImagemPng, (float X, float Y, float W, float H)?> Desenhado(Personagem p) => i => ModuloVisual.Desenhado(Oficina.Estante.CaminhoDe(p.Id, i));

    private readonly Dictionary<string, string> _trocaVista = [];

    private Folha FolhaDaAparicao(string id)
    {
        Expressao E(Personagem p) => p.Expressoes.Achar(id) ?? new();
        Personagem Com(Personagem p, Func<Expressao, Expressao> f) => p with { Expressoes = p.Expressoes.Trocar(id, f) };
        // Uma expressão pode mudar várias partes de uma vez; aqui se vê uma por vez.
        Troca? Vista(Personagem p) => E(p).Trocas.FirstOrDefault(t => t.Camada == _trocaVista.GetValueOrDefault(id)) ?? E(p).Trocas.FirstOrDefault(t => (t.Silencio ?? t.Fala) is not null) ?? E(p).Trocas.FirstOrDefault();
        Personagem NaTroca(Personagem p, string camada, Func<Troca, Troca> f) => Com(p, e => e with { Trocas = [.. e.Trocas.Select(t => t.Camada == camada ? f(t) : t)] });
        bool Varias(Personagem p) => E(p).Trocas.Count(t => (t.Silencio ?? t.Fala) is not null) > 1;
        return Fazer(E(P).Nome, "", c =>
        {
            var e = E(P);
            Avisar(c, () => Avisos.De(P, E(P)));
            c.Por(new WrapPanel
            {
                Children =
                {
                    Pequeno("Testar", "Mostrar com a entrada, a duração e a saída de verdade", () => Tentar(() =>
                    {
                        PararTestes();
                        if (E(P).FicaLigada) Oficina.Acionar(id); // apertar de novo desliga
                        else Oficina.Modulo.Ativar(id);
                    }), Menta),
                    Pequeno("Segurar na tela", "Deixar na prévia enquanto você ajusta", () => Tentar(() => Oficina.Testar(Oficina.Testando == id ? null : id))),
                    Pequeno("Duplicar", $"Duplicar {e.Nome}", () =>
                    {
                        var novo = "";
                        Oficina.Mudar(p => Aparicoes.Duplicar(p, id, Bancada.NomeLivre(e.Nome, p.Expressoes.Select(x => x.Nome)), out novo).Corrigido());
                        Navegar("expressao:" + novo);
                    }),
                    Pequeno("Excluir", $"Excluir {e.Nome}", () => Excluir(E(P).Nome, "Sai deste personagem e dos comandos que a chamam. As imagens continuam na biblioteca.", p => Aparicoes.Excluir(p, id), e.Personalizada ? "personalizadas" : "expressoes")),
                },
            });
            c.Texto("Nome", p => E(p).Nome, (p, v) => Com(p, x => x with { Nome = v }))
                .Escolha("Grupo", _ => [new("0", "Expressões"), new("1", "Animações personalizadas")], p => E(p).Personalizada ? "1" : "0", (p, v) => Com(p, x => x with { Personalizada = v == "1" }));

            Chamar(c, id);
            Durar(c, id);

            c.Titulo("Onde aparece");
            // As palavras prontas só têm movimento e cor. Sem imagem não há o que levar de um lugar para outro.
            if ((Vista(P)?.Silencio ?? Vista(P)?.Fala) is null)
                c.Nota("Esta expressão ainda não tem imagem.").Por(new WrapPanel { Children = { Pequeno("+ Escolher imagens", "Uma imagem, ou várias em sequência", () => { if (Bancada.EscolherImagens() is { } arquivos) DarImagem(id, arquivos); }, Lilas) } });
            else if (Varias(P)) c.Nota("Esta muda várias partes ao mesmo tempo.").Escolha("Parte", p => E(p).Trocas.Select(t => new Opcao(t.Camada, p.Camadas.Achar(t.Camada)?.Nome ?? "")), p => Vista(p)?.Camada, (p, v) =>
            {
                if (v is not null && v != Vista(p)?.Camada)
                {
                    _trocaVista[id] = v;
                    Dispatcher.BeginInvoke(() => Montar(_rolagem.VerticalOffset));
                }
                return p;
            });
            else
            {
                c.Escolha("Lugar", p => Aparicoes.Onde(p, E(p)).Lugar, (p, v) => v == Aparicoes.Onde(p, E(p)).Lugar ? p : Aparicoes.NaAltura(Aparicoes.Mudar(p, id, v, null), id, Desenhado(p)).Corrigido(), "Por cima do personagem", "No lugar de uma parte", "No lugar do personagem inteiro")
                    .Nota(Aparicoes.Onde(P, e).Lugar switch
                    {
                        LugarDaReacao.PorCima => "O personagem continua aparecendo atrás. Bom para um coração, uma gota ou outro efeito pequeno.",
                        LugarDaReacao.Inteiro => "Enquanto durar, o personagem some e fica só esta imagem. Se o tamanho não ficar bom, ajuste abaixo.",
                        _ => "Só esta parte muda. As outras continuam na tela.",
                    });
                if (Aparicoes.Onde(P, e) is { Lugar: LugarDaReacao.Camada }) c.Escolha("Parte", p => p.Camadas.Where(x => !p.EDeReacao(x.Id)).Select(x => new Opcao(x.Id, x.Nome)), p => Aparicoes.Onde(p, E(p)).Camada, (p, v) => v == Aparicoes.Onde(p, E(p)).Camada ? p : Aparicoes.Mudar(p, id, LugarDaReacao.Camada, v).Corrigido());
            }
            if (Aparicoes.Extra(P, e) is { } extra && Vista(P)?.Camada == extra.Id)
            {
                Personagem Mover(Personagem p, Func<Camada, Camada> f) => p with { Camadas = p.Camadas.Trocar(extra.Id, f) };
                Camada C(Personagem p) => p.Camadas.Achar(extra.Id) ?? extra;
                c.Numero("Para o lado", -1000, 1000, "px", p => C(p).X, (p, v) => Mover(p, x => x with { X = v })).Numero("Para baixo", -1000, 1000, "px", p => C(p).Y, (p, v) => Mover(p, x => x with { Y = v })).Numero("Tamanho", 5, 300, "%", p => C(p).Escala, (p, v) => Mover(p, x => x with { Escala = v }), 100);
                if (e.NoLugar == true) c.Botoes(("Deixar na altura do personagem", () => Oficina.Mudar(p => Aparicoes.NaAltura(p, id, Desenhado(p), true).Corrigido())));
            }
            else if (Vista(P) is { } t) c.Chave("A boca continua falando", p => Vista(p)?.ManterBoca ?? false, (p, v) => NaTroca(p, t.Camada, x => x with { ManterBoca = v })).Dica("Se esta parte tem as bocas, elas continuam seguindo a sua voz.");
            var livres = P.Camadas.Where(x => !P.EDeReacao(x.Id) && E(P).Trocas.All(t => t.Camada != x.Id)).ToList();
            if (P.EmCamadas && livres.Count > 0 && Aparicoes.Onde(P, e).Lugar != LugarDaReacao.Inteiro)
                c.Escolha("Mudar também", _ => [new(null, "Outra parte…"), .. livres.Select(x => new Opcao(x.Id, x.Nome))], _ => null, (p, v) =>
                {
                    if (v is null) return p;
                    // Começa com a imagem de sempre, para a pessoa trocar.
                    var camada = p.Camadas.Achar(v)!;
                    var a = new Animacao { Id = Personagem.NovoId(), Nome = $"{E(p).Nome}, {camada.Nome}", Imagens = p.Animacoes.Achar(camada.Silencio)?.Imagens ?? [] };
                    _trocaVista[id] = v;
                    return Com(p with { Animacoes = p.Animacoes.Add(a) }, x => x with { Trocas = x.Trocas.Add(new Troca(v, a.Id, a.Id)) });
                });
            if (Vista(P) is { } vista)
            {
                if ((vista.Silencio ?? vista.Fala) is { } a) Quadros(c, a, vista.Camada);
                else c.Nota("Enquanto durar, esta parte fica escondida.");
                if (vista.Fala is { } f && vista.Silencio is not null && f != vista.Silencio) Quadros(c, f, vista.Camada, "Quadros, falando");
                if (Varias(P)) c.Botoes(("Não mudar mais esta parte", () => Oficina.Mudar(p => Com(p, x => x with { Trocas = [.. x.Trocas.Where(t => t.Camada != vista.Camada)] }))));
            }

            c.Titulo("Quando começa").Nota("Além da palavra-chave, a expressão pode começar sozinha.");
            Condicionar(c, "comecar:" + id, p => E(p).Comecar, (p, v) => Com(p, x => x with { Comecar = v, EnquantoValer = v is not null && x.EnquantoValer }));
            if (e.Comecar is not null) c.Numero("Descanso", 0, 60, "s", p => E(p).IntervaloMs, (p, v) => Com(p, x => x with { IntervaloMs = v }), 0.001, 0.1).Dica("O menor tempo entre um começo e outro.");

            c.Titulo("Terminar antes").Nota("Também pode terminar antes do tempo, se isto acontecer:");
            Condicionar(c, "terminar:" + id, p => E(p).Terminar, (p, v) => Com(p, x => x with { Terminar = v }));

            c.Titulo("Se já estiver na tela").Escolha("Chamar de novo", p => E(p).SeJa, (p, v) => Com(p, x => x with { SeJa = v }), Nomes.SeJa)
                .Numero("Prioridade", -10, 10, "", p => E(p).Prioridade, (p, v) => Com(p, x => x with { Prioridade = (int)Math.Clamp(v, -100, 100) })).Dica("Quando duas usam o mesmo lugar, vale a maior. No empate, a mais nova.");
        }, p => E(p) is var x ? $"{string.Join(',', x.Trocas.Select(t => $"{t.Camada}{t.Silencio}{t.Fala}"))}|{Aparicoes.Onde(p, x)}|{Vista(p)?.Camada}|{Forma(p, Vista(p)?.Silencio ?? Vista(p)?.Fala)}|{Desenho(x.Comecar)}|{Desenho(x.Terminar)}|{x.DuracaoMs > 0}{x.DuracaoPelaAnimacao}{x.EnquantoValer}|{x.Entrada != Efeito.Nenhum}{x.Saida != Efeito.Nenhum}|{string.Join(',', p.Camadas.Select(k => k.Nome))}" : "");
    }

    /// <summary>A palavra-chave e a tecla que ligam a expressão, ou a parte adicional que ela ativa.</summary>
    private void Chamar(Campos<Personagem> c, string id)
    {
        Expressao E(Personagem p) => p.Expressoes.Achar(id) ?? new();
        var parte = E(P).Parte is not null;
        var palavras = new PalavrasNaExpressao(_contexto, Oficina, id, () =>
        {
            Ouvir(false);
            PararTestes(true);
        });
        c.Titulo("Palavra-chave").Nota(E(P).FicaLigada ? "Diga uma destas para ligar, e diga de novo para desligar." : $"Diga uma destas para mostrar {(parte ? "a parte" : "a expressão")}.").Junto(palavras, palavras.Atualizar);
        var tecla = new TeclaDaReacao(E(P).Nome, t => { if (TeclaDaReacao.PodeUsar(Window.GetWindow(this), _contexto, P, id, t)) Oficina.Mudar(p => Oficina.ComTecla(p, id, t)); }) { HorizontalAlignment = HorizontalAlignment.Left, Margin = new(0, 0, 0, 6) };
        c.Titulo("Tecla").Nota("Aperte para ligar, e de novo para voltar ao normal. Vale mesmo com o jogo ou o OBS na frente. O estúdio também tem um botão.")
            .Junto(tecla, () => tecla.Mostrar(E(P).Tecla)).Aviso(p => TeclaDaReacao.Aviso(_contexto, p, E(p).Tecla));
    }

    /// <summary>Quanto tempo fica na tela, e como entra e sai.</summary>
    private void Durar(Campos<Personagem> c, string id)
    {
        Expressao E(Personagem p) => p.Expressoes.Achar(id) ?? new();
        var e = E(P);
        c.Titulo("Duração, entrada e saída").Escolha("Fica", _ => [new("nunca", "Repetindo, até eu desligar"), new("tempo", "Um tempo certo"), new("animacao", "Até a animação acabar"), .. e.Comecar is null ? Array.Empty<Opcao>() : [new Opcao("vale", "Enquanto a condição valer")]],
            p => E(p) is var x && x.EnquantoValer && x.Comecar is not null ? "vale" : x.DuracaoPelaAnimacao ? "animacao" : x.DuracaoMs > 0 ? "tempo" : "nunca",
            (p, v) => Aparicoes.ComFim(p, id, x => x with { EnquantoValer = v == "vale", DuracaoPelaAnimacao = v == "animacao", DuracaoMs = v == "tempo" ? x.DuracaoMs > 0 ? x.DuracaoMs : 3000 : v == "animacao" ? x.DuracaoMs : 0 }));
        if (e is { EnquantoValer: false, DuracaoPelaAnimacao: false, DuracaoMs: > 0 }) c.Numero("Duração", 0.1, 30, "s", p => E(p).DuracaoMs, (p, v) => p with { Expressoes = p.Expressoes.Trocar(id, x => x with { DuracaoMs = Math.Max(50, v) }) }, 0.001, 0.1);
        Efeitos(c, id, true);
        Efeitos(c, id, false);
    }

    private static void Efeitos(Campos<Personagem> c, string id, bool entrada)
    {
        Expressao E(Personagem p) => p.Expressoes.Achar(id) ?? new();
        Personagem Com(Personagem p, Func<Expressao, Expressao> f) => p with { Expressoes = p.Expressoes.Trocar(id, f) };
        if (entrada)
            c.Escolha("Entrada", p => E(p).Entrada, (p, v) => Com(p, x => x with { Entrada = v }), Nomes.Efeitos).Numero("Entra em", 0, 2000, "ms", p => E(p).EntradaMs, (p, v) => Com(p, x => x with { EntradaMs = v }), passo: 10);
        else
            c.Escolha("Saída", p => E(p).Saida, (p, v) => Com(p, x => x with { Saida = v }), Nomes.Efeitos).Numero("Sai em", 0, 2000, "ms", p => E(p).SaidaMs, (p, v) => Com(p, x => x with { SaidaMs = v }), passo: 10);
    }

    /// <summary>O que falta ou briga, com um atalho para o outro lado do problema.</summary>
    private void Avisar(Campos<Personagem> c, Func<ImmutableArray<Aviso>> ler)
    {
        var lista = new StackPanel();
        var antes = "";
        c.Junto(lista, () =>
        {
            var avisos = ler();
            var agora = string.Join('\n', avisos);
            if (agora == antes) return;
            antes = agora;
            lista.Children.Clear();
            foreach (var a in avisos)
            {
                var t = Nota(a.Texto, 13);
                t.Foreground = (Brush)Recurso("Texto");
                var d = new DockPanel();
                var icone = new Icone { Width = 17, Height = 17, Desenho = Recurso(a.Impede ? "IconeAlerta" : "IconeSobre"), Margin = new(0, 1, 8, 0), VerticalAlignment = VerticalAlignment.Top };
                DockPanel.SetDock(icone, Dock.Left);
                d.Children.Add(icone);
                if (a.Outro is { } outro)
                {
                    var ver = Pequeno("Ver", "Abrir o outro lado do problema", () => Navegar((P.Comandos.Achar(outro) is null ? "expressao:" : "comando:") + outro));
                    ver.Margin = new(6, 0, 0, 0);
                    DockPanel.SetDock(ver, Dock.Right);
                    d.Children.Add(ver);
                }
                d.Children.Add(t);
                lista.Children.Add(new Border { CornerRadius = new(12), Background = Tinta(a.Impede ? "#FFE0D6" : Amarelo), Padding = new(10, 6, 10, 6), Margin = new(0, 0, 0, 6), Child = d });
            }
        });
    }
}
