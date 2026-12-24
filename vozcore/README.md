# VozCore

Aplicativo de análise vocal em tempo real para Windows 10 e 11 x64. Funciona sem internet e usa só a CPU. O código é aberto, sob a licença [BSD de 2 cláusulas](LICENSE).

O VozCore é independente do Inochi Creator. Ele fica nesta pasta do repositório e não usa nem altera o código do editor.

O estado de cada etapa está em [docs/etapas.md](docs/etapas.md).

## Compilar no Windows

Você precisa do Visual Studio 2022 ou mais novo com "Desenvolvimento para desktop com C++" e do SDK do .NET 10. Na pasta `vozcore`:

```powershell
cd motor
cmake --preset windows
cmake --build --preset windows
ctest --preset windows
cd ..\pngtube
cmake --preset windows
cmake --build --preset windows
ctest --preset windows
cd ..\interface
dotnet build VozCore.slnx -c Release
dotnet test VozCore.Testes -c Release --no-build
.\VozCore.App\bin\Release\net10.0-windows\win-x64\VozCore.exe
```

O motor e o módulo PNGTube precisam ser compilados antes da interface. No Linux, use o preset `linux`: o motor e os testes de comunicação rodam, e a janela apenas compila.

## Documentação

- [Guia de uso](docs/guia.md)
- [Guia de treinamento vocal](docs/treinamento.md)
- [Guia de integração com o OBS](docs/obs.md)
- [Guia do PNGTube, o personagem animado](docs/guia-pngtube.md)
- [Conexão local, para outros programas](docs/api-local.md)
- [Segurança](docs/seguranca.md)
- [Relatório para a versão 1.0](docs/relatorio.md)
- [PNGTube: desenho, etapas e resultados](docs/pngtube.md)
- [Arquitetura](docs/arquitetura.md)
- [Etapas, resultados e pendências](docs/etapas.md)
- [Modelo fonético](modelos/LEIA-ME.md)
- [Dependências e licenças](docs/dependencias.md)
