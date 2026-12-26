using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using VozCore.App.PngTube;
using VozCore.Nucleo;
using VozCore.PngTube;
using static VozCore.App.Lila.Visual;

namespace VozCore.App.Lila;

// A prévia do lado: diz sempre se o que se vê vem de um teste ou do microfone.
internal sealed partial class EditorDaLila
{
    private readonly Previa _previa = new();
    private readonly TextBlock _origem = Letra("", 14), _agora = Nota("", 12);
    private readonly Border _selo = new() { CornerRadius = new(10), Padding = new(10, 4, 10, 4), Margin = new(0, 8, 0, 4) };
    private readonly ComboBox _oQue = new() { MinHeight = 34 };
    private Button _simular = null!, _ouvir = null!, _parar = null!;
    private bool _ouvindo, _ligueiOMicrofone, _estavaPausado, _pausado;
    private CancellationTokenSource? _gravando;

    private DockPanel MontarPrevia()
    {
        _previa.Oficina = Oficina;
        AutomationProperties.SetName(_previa, "Prévia do personagem");
        AutomationProperties.SetName(_oQue, "O que testar");
        _simular = Pequeno("Simular fala", "Mexer a boca sem o microfone", () =>
        {
            Ouvir(false);
            Oficina.Simular(!Oficina.Simulando);
        }, Branco);
        _ouvir = Pequeno("Usar o microfone", "Ver com a sua voz de verdade", () => Ouvir(!_ouvindo), Menta);
        _parar = Pequeno("Parar tudo", "Parar os testes e voltar ao normal", () => PararTestes(true), Branco);
        var testar = Pequeno("Testar", "Mostrar o que está escolhido na lista", TestarEscolhido, Branco);
        testar.Margin = new(6, 0, 0, 0);
        _oQue.DropDownOpened += (_, _) => ListarTestes();
        DockPanel.SetDock(testar, Dock.Right);
        _selo.Child = _origem;
        var embaixo = Pilha(_selo, _agora.Com(2, 0, 0, 8), new WrapPanel { Children = { _simular, _ouvir, _parar } }, new DockPanel { Children = { testar, _oQue } });
        ListarTestes();
        var tudo = new DockPanel();
        DockPanel.SetDock(embaixo, Dock.Bottom);
        tudo.Children.Add(embaixo);
        tudo.Children.Add(new Border { CornerRadius = new(12), ClipToBounds = true, Child = _previa, MinHeight = 80 });
        return tudo;
    }

    /// <summary>Bocas, piscada, animações e comandos: testes seguidos se somam, para ver combinações.</summary>
    private void ListarTestes()
    {
        var antes = (_oQue.SelectedItem as Opcao)?.Id;
        List<Opcao> lista = [.. Boca.Formas.Where(v => Boca.Arquivo(v) is not null).Select(v => new Opcao("boca:" + v, $"Boca: {MontagemDaBoca.Nome(v)}"))];
        if (P.Camadas.Any(c => c.Piscada is not null)) lista.Add(new("piscar", "Piscar os olhos"));
        lista.AddRange(P.Expressoes.Select(e => new Opcao("expressao:" + e.Id, $"{(e.Parte is not null ? "Parte" : e.Personalizada ? "Animação" : "Expressão")}: {e.Nome}")));
        lista.AddRange(ComandosDaLista().Where(c => !c.Palavras.IsEmpty).Select(c => new Opcao("comando:" + c.Id, $"Dizer “{string.Join(" ", c.Palavras)}”")));
        if (lista.Count == 0) lista.Add(new(null, "Nada para testar ainda"));
        if (!lista.SequenceEqual(_oQue.Items.Cast<Opcao>())) _oQue.ItemsSource = lista;
        _oQue.SelectedItem = lista.Find(o => o.Id == antes) ?? lista[0];
    }

    private void TestarEscolhido()
    {
        if ((_oQue.SelectedItem as Opcao)?.Id is not { } id) return;
        var alvo = id[(id.IndexOf(':') + 1)..];
        if (id == "piscar") Tentar(() => Oficina.Modulo.Piscar());
        else if (id.StartsWith("boca:", StringComparison.Ordinal)) TestarBoca(Enum.Parse<Visema>(alvo));
        else if (id.StartsWith("expressao:", StringComparison.Ordinal)) Tentar(() => Oficina.Modulo.Ativar(alvo));
        else if (P.Comandos.Achar(alvo) is { } c) _ = Dizer(c.Palavras, c.SoSozinha);
    }

    private void TestarBoca(Visema v)
    {
        Ouvir(false);
        if (Oficina.BocaParada == v) Oficina.Simular(false);
        else Oficina.SimularBoca(v);
    }

    /// <summary>Entrega as palavras como se o microfone as tivesse ouvido, com o intervalo de quem fala.</summary>
    private async Task Dizer(IEnumerable<string> palavras, bool sozinha)
    {
        await Oficina.Carregado;
        foreach (var palavra in palavras)
        {
            if (_fechada) return;
            Tentar(() => Oficina.Modulo.Dizer(palavra, sozinha));
            await Task.Delay(120);
        }
    }

    private void PararTestes(bool tudo = false) => Tentar(() =>
    {
        Oficina.PararExperiencia();
        if (Oficina.Testando is not null) Oficina.Testar(null);
        if (Oficina.BocaParada is not null) Oficina.Simular(false);
        if (!tudo) return;
        Ouvir(false);
        Oficina.Simular(false);
        Oficina.Modulo.Cancelar();
    });

    private void PassarPrevia(Painel painel)
    {
        _pausado = painel.Captura.Estado == EstadoDaCaptura.Pausada;
        _teclas.Olhar(Oficina.Teclas(P), t => Oficina.Apertar(t));
        var d = Oficina.Modulo.Desenho();
        var deVerdade = _ouvindo && _contexto.Sessao.Ligada && !Oficina.Simulando;
        var andamentos = Oficina.Modulo.Andamentos();
        var nomes = P.Expressoes.Where(e => andamentos.TryGetValue(e.Id, out var a) && a.Valendo).Select(e => e.Nome).ToList();
        var teste = Oficina.Simulando || (nomes.Count > 0 && !deVerdade) || Oficina.Testando is not null || Oficina.Experimentando is not null;
        _origem.Text = Oficina.BocaParada is { } v ? $"Teste: boca {MontagemDaBoca.Nome(v)}" : teste ? "Teste simulado, sem microfone" : deVerdade ? "Sua voz, pelo microfone" : _ouvindo ? "Abrindo o microfone" : "Prévia parada";
        _selo.Background = Tinta(deVerdade ? "#A9E8B8" : teste ? "#FFDF86" : Branco);
        var viva = Oficina.Simulando || deVerdade;
        _agora.Text = (viva ? $"Boca: {Nomes.Bocas[(int)d.Boca].Nome}. " : "") + (nomes.Count == 0 ? viva ? "" : "Só aqui: o estúdio e o OBS não mudam." : $"Na tela: {string.Join(", ", nomes)}.");
        Rotular(_simular, Oficina.Simulando ? "Parar a fala" : "Simular fala");
        Rotular(_ouvir, _ouvindo ? "Largar o microfone" : "Usar o microfone");
        foreach (var (forma, lugar) in _posicoes) lugar.Marcar(viva && forma == d.Boca);
    }

    // --- O microfone ---

    private void Publicar(Leitura leitura) => Oficina.Publicar(leitura);

    /// <summary>Liga a prévia à voz de verdade. Ao terminar, o microfone volta a ficar como estava.</summary>
    private async void Ouvir(bool ouvir)
    {
        if (ouvir == _ouvindo) return;
        var sessao = _contexto.Sessao;
        _ouvindo = ouvir;
        if (ouvir)
        {
            Oficina.Simular(false);
            _estavaPausado = sessao.Ligada && _pausado;
            _ligueiOMicrofone = !sessao.Ligada;
            sessao.Leu += Publicar;
            try
            {
                if (_ligueiOMicrofone) await Task.Run(() => sessao.Iniciar(_contexto.Configuracao.Microfone));
                else if (_estavaPausado) sessao.Pausar(false);
                if (!_ouvindo) Devolver(); // a pessoa desistiu enquanto ele abria
            }
            catch (ErroDoMotorException erro)
            {
                _ligueiOMicrofone = false;
                _erro.Text = erro.Message;
                Ouvir(false);
            }
            return;
        }
        sessao.Leu -= Publicar;
        Devolver();
    }

    private void Devolver()
    {
        if (_ligueiOMicrofone && _contexto.Sessao.Ligada)
        {
            _contexto.Sessao.Encerrar();
            _ligueiOMicrofone = false;
        }
        else if (_estavaPausado && _contexto.Sessao.Ligada) _contexto.Sessao.Pausar(true);
        _estavaPausado = false;
    }
}
