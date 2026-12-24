# Dependências e licenças

| Componente | Uso | Licença | Vai no aplicativo? |
|---|---|---|---|
| .NET 10 e WPF | Interface | MIT | Sim |
| Runtime do Visual C++ (estático) | Motor | Termos do Visual Studio | Sim, dentro da DLL |
| Lucide | Desenhos dos botões | ISC e MIT | Sim |
| Microsoft.Data.Sqlite | Banco dos perfis | MIT | Sim |
| SQLitePCLRaw | Acesso ao SQLite | Apache-2.0 | Sim |
| SQLite | Banco dos perfis | Domínio público | Sim |
| System.Security.Cryptography.ProtectedData | Proteção da chave | MIT | Sim |
| OBS Studio (libobs) | Plugin do OBS | GPL-2.0 ou posterior | Só os cabeçalhos, no plugin |
| Corpora LapsBM, Constituição e Código de Defesa do Consumidor, do FalaBrasil | Treino do modelo fonético e do detector de voz | MIT | Só os modelos treinados |
| Corpus CETUC | Só avaliação | Uso em pesquisa | Não |
| Direct2D, Direct3D 11 e WIC | Desenho do PNGTube | Parte do Windows | Não, já vêm no Windows |
| libpng | Ler PNG nos testes do PNGTube no Linux | libpng | Não |
| NumPy, Numba e praat-parselmouth | Treino e validação em Python | BSD, BSD e GPL-3.0 | Não |
| Microsoft.NET.Test.Sdk | Testes | MIT | Não |
| xunit e xunit.runner.visualstudio | Testes | Apache-2.0 | Não |

- Os textos das licenças estão em [LICENCAS-DE-TERCEIROS.txt](../LICENCAS-DE-TERCEIROS.txt), que acompanha o aplicativo.
- As versões do NuGet ficam só em `interface/Directory.Packages.props`. Os arquivos `packages.lock.json` fixam também as dependências indiretas, e a compilação automática recusa qualquer diferença.
- O código de `obs/` é BSD de 2 cláusulas, como o resto, mas `vozcore-obs.dll` se liga ao OBS e por isso é distribuída sob a GPL-2.0. O texto vai junto, em `obs/LICENCA-GPL-2.0.txt`. O aplicativo não se liga ao plugin: os dois só conversam pelo Named Pipe e, para o personagem do PNGTube, por uma memória dividida.
- Uma dependência nova só entra com versão fixa, licença compatível com a BSD de 2 cláusulas e uma linha nesta tabela.
