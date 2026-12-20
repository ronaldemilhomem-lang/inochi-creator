# J06 — Instalador offline (rascunho)

- Data: 20/12/2026. Branch `claude/project-thread-477o7t`. **A J06 continua `pendente`** no plano
  (depende da J05, da P20 e do G0).
- Critério: o instalador offline leva runtimes, modelos e o FFmpeg redistribuível, e passa numa
  máquina limpa.

## O que foi feito (`tools/j06_instalador.py`)

1. **`montar`** junta numa pasta tudo o que vai para o usuário e escreve `MANIFESTO.json` com o
   SHA-256 de cada arquivo:
   - o editor (`inochi-creator.exe`, as DLLs ao lado e as traduções);
   - os 4 modelos de rastreio do catálogo P11/P12 (rosto, corpo leve, corpo completo e mão),
     baixados uma vez no build e conferidos pelo SHA-256 do catálogo;
   - o FFmpeg 7.1.5 LGPL da P18 (só `ffmpeg.exe` e `ffprobe.exe`), mais o texto da LGPL e um
     LEIA-ME com a fonte e a receita, como a ADR-004 pede;
   - a pasta `licencas/`: LICENSE, avisos de terceiros, SBOM e o LEIA-ME dos modelos.

   As DLLs de que cada `.exe` precisa são lidas do próprio arquivo (tabela de importação do PE).
   As que não são do Windows são copiadas da pasta do build. Se faltar alguma, o manifesto diz
   qual. No FFmpeg do MSYS2 foram 2 (`libwinpthread-1.dll` e `libz-1.dll`); o resto é do Windows.
2. **`scripts`** gera os dois instaladores a partir do manifesto, nunca de uma lista à mão:
   - **Inno Setup**: `PrivilegesRequired=lowest`, pasta do usuário, AppId fixo para atualizar
     por cima;
   - **NSIS**: `RequestExecutionLevel user`, `%LOCALAPPDATA%\Programs\InochiVTuber`, chave de
     desinstalação em HKCU. A desinstalação apaga arquivo por arquivo e só remove pasta vazia.
3. **`testar`** (CI Windows), para cada instalador:
   - bloqueia a rede do instalador e dos programas instalados no firewall;
   - instala em silêncio numa pasta com acentos e espaços
     (`Instalação de Teste\Programas Áudio e Vídeo\InochiVTuber`);
   - confere cada SHA-256 do manifesto e a chave em HKCU;
   - deixa um arquivo do usuário dentro da pasta do programa;
   - faz a fumaça:
     - editor: abre vazio e abre a Aka;
     - FFmpeg: `-version` sem `--enable-gpl` nem `--enable-nonfree`, e 1 s de MP4 (mpeg4) a partir
       de quadros crus, como o editor manda;
     - as duas rodam com o PATH só do Windows, sem MSYS2 nem Git;
   - instala de novo por cima (atualização);
   - desinstala e confere:
     - só o arquivo do usuário pode sobrar;
     - o projeto do usuário fica intacto;
     - a chave some do HKCU.

## Resultados (CI, windows-2022, commit `fac532a`)

| Pacote | Instalador | Tamanho | Instalar | Atualizar | Desinstalar | Fumaça | Resultado |
|---|---|---|---|---|---|---|---|
| Editor + modelos | Inno | 38,9 MiB | 3,7 s | 2,4 s | 2,4 s | abriu a Aka em 1,0 s (639 MiB) | aprovado |
| Editor + modelos | NSIS | 37,1 MiB | 3,0 s | 2,9 s | 2,5 s | abriu a Aka em 1,1 s (613 MiB) | aprovado |
| FFmpeg | Inno | 3,6 MiB | 1,3 s | 0,4 s | 2,1 s | MP4 ok, sem GPL | aprovado |
| FFmpeg | NSIS | 1,7 MiB | 0,5 s | 0,2 s | 2,5 s | MP4 ok, sem GPL | aprovado |

- Compilar: Inno 7,2 s e NSIS 21,4 s (editor); 2,9 s e 3,1 s (FFmpeg).
- O editor só importa DLLs do Windows (13) além das que vão na pasta dele.
- O editor no runner usa o Mesa (sem GPU), copiado só durante o teste e apagado antes de
  desinstalar.
- Os instaladores juntos (editor + FFmpeg) ficam em ~42 MiB (Inno) ou ~39 MiB (NSIS).

### Problemas achados e corrigidos

- **O NSIS ignorava a pasta escolhida.** O `/D=` só vale sem aspas e por último. Passado como lista
  para o `subprocess`, o caminho com espaços ganhava aspas, e o NSIS instalava na pasta padrão.
  Isso também vale para um usuário que chame o instalador por script.
- **O perfil LGPL da P18 não tem `lavfi`.** A fumaça agora usa quadros crus (`rawvideo`), que é o
  que o editor usa de verdade.

## Inno Setup x NSIS

Os dois passaram em tudo. Diferenças:

- **Inno**: o desinstalador e a atualização por cima (pelo AppId) vêm prontos, com log próprio.
  Traz o português do Brasil na instalação padrão (`BrazilianPortuguese.isl`), ainda não ligado
  no script. O instalador é ~5% maior.
- **NSIS**: é menor e mais rápido de instalar. Precisa de mais script, e a desinstalação segura
  (sem apagar arquivo do usuário) tem de ser escrita à mão; o gerador já faz isso.

Proposta para a P20/G0: **Inno Setup**, com o português ligado. Menos código nosso para errar vale
mais que 2 MiB. O NSIS fica como reserva, testado no mesmo CI.

## Lacunas (`docs/j06/lacunas.json`, todas no MSI do upstream `build-aux/windows/wix/Product.wxs`)

| Lacuna | Prioridade |
|---|---|
| **Pede administrador** (`InstallScope="perMachine"`). Quem não é dono do PC não instala. Proposta: por usuário, como os dois instaladores da J06 | alta |
| **Lista fixa de arquivos.** O que o fork acrescenta (FFmpeg, modelos, DLLs, licenças) fica de fora sem aviso. Proposta: gerar do `MANIFESTO.json` | alta |
| **Sem licenças de terceiros.** Só a licença do editor vai junto; falta o texto da LGPL, a fonte do FFmpeg, o SBOM e os avisos. Proposta: pasta `licencas/` | média |

## O que falta para concluir a J06

- P20 e G0 (adoção do FFmpeg LGPL e do instalador).
- Assinatura digital do instalador (sem certificado, o Windows mostra o aviso do SmartScreen).
- Q14 (offline) e Q17 (Windows limpo de verdade, numa VM e não no runner do CI).
