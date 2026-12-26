using VozCore.PngTube;

namespace VozCore.App.Lila;

// Só para a conferência automática das telas.
internal sealed partial class EditorDaLila
{
    /// <summary>Olhos, uma parte, uma animação com quadros e condições, e um comando que mostra duas animações.</summary>
    internal static (string Animacao, string Comando) Encher(Oficina oficina, string[] arquivos)
    {
        var (novas, _) = oficina.Estante.Importar(oficina.Atual!.Id, arquivos);
        var (animacao, comando) = ("", Personagem.NovoId());
        oficina.Mudar(p =>
        {
            p = p.Encaixar(novas, out var prontas);
            p = p with { Imagens = p.Imagens.AddRange(prontas) };
            foreach (var (onde, i) in new[] { (PosicaoDosOlhos.Semi, 1), (PosicaoDosOlhos.Fechados, 2) }) p = Olhos.Por(p, onde, prontas[i].Id);
            p = Partes.Criar(p, "Chapéu", TipoDeCamada.Acessorios, [prontas[3].Id], out var parte);
            p = Partes.Ativar(p, parte, ModoDaParte.MudaAtivada);
            p = Aparicoes.Criar(p, "Aceno", [.. prontas.Select(i => i.Id)], true, out animacao);
            p = Aparicoes.Criar(p, "Alegria", [prontas[0].Id], false, out var alegria);
            var (a, b) = (animacao, alegria);
            var quadros = p.ReacoesRapidas.First(r => r.Id == a).AnimacaoId;
            p = p with
            {
                Animacoes = p.Animacoes.Trocar(quadros, x => x with { Duracoes = [80, 120, 200, 120, 80], Repeticao = Repeticao.IdaEVolta, Suavizacao = Suavizacao.Quadros, QuadrosDeEntrada = 1, QuadrosDeSaida = 1 }),
                Expressoes = p.Expressoes.Trocar(a, e => e with
                {
                    Comecar = new()
                    {
                        Tipo = TipoDeCondicao.Todas,
                        Filhas = [new() { Tipo = TipoDeCondicao.Silencio, Ms = 5000 }, new() { Tipo = TipoDeCondicao.Qualquer, Filhas = [new() { Tipo = TipoDeCondicao.Tecla, Tecla = 0x78 + 256 }, new() { Tipo = TipoDeCondicao.Terminou, Expressao = b }] }],
                    },
                }),
                Comandos = p.Comandos.Add(new()
                {
                    Id = comando, Nome = "Festa", Palavras = ["festa"], SoSozinha = true, Confianca = Comando.ConfiancaFacil, Expressoes = [a, b], DuracaoMs = 4000, Encerrar = "chega",
                    Condicao = new() { Tipo = TipoDeCondicao.Todas, Filhas = [new() { Tipo = TipoDeCondicao.Fala, Ms = 60000, Negar = true }] },
                }),
            };
            return p.Corrigido();
        });
        return (animacao, comando);
    }
}
