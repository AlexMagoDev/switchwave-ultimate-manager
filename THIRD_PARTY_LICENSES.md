# Créditos e licenças de terceiros

O SwitchWave é feito com projetos de código aberto. Obrigado a quem os criou e mantém. Cada um continua sob a
sua própria licença e pertence aos seus autores.

## Programas e bibliotecas

| Componente | Autor / projeto | Licença | Como é usado |
|---|---|---|---|
| Python | Python Software Foundation | PSF License | Linguagem do programa, embutida no executável |
| PySide6 / Qt 6 | The Qt Company e Qt Project | LGPL-3.0 | Interface (dependência dinâmica) |
| PyInstaller | PyInstaller Development Team | GPL-2.0 com exceção do bootloader | Gera o executável; o bootloader pode ser distribuído com o programa |
| FFmpeg (build BtbN) | FFmpeg developers | GPL-3.0 | Distribuído sem modificação em `programas/ffmpeg`, com `LICENSE.txt`; código-fonte em ffmpeg.org e github.com/BtbN/FFmpeg-Builds. Processo externo (vídeo, áudio e medição de volume) |
| yt-dlp (+ yt-dlp-ejs) | yt-dlp contributors | Unlicense | Busca e download de vídeos |
| Deno | Deno Land Inc. e colaboradores | MIT | Distribuído sem modificação em `programas/deno`; processo externo usado pelo yt-dlp |
| 7-Zip | Igor Pavlov | LGPL-2.1 + restrição do unRAR | Distribuído sem modificação em `programas/7zip`, com `License.txt`; processo externo (pacotes .7z e .rar) |
| chartgen | Ernest Sarna (github.com/ErnestSarna/chartgen) | MIT | Gerador de charts com IA, incluído em `shum/third_party/chartgen` com a licença original; `shum/generate/reduce.py` é adaptado do `reduce.py` dele |
| Switch Hero | R-drg (github.com/R-drg/switch-hero) | MIT | Referência das regras de formato que o jogo aceita (reimplementadas; nenhum código do jogo é distribuído) |
| GuitarGame_ChartFormats | TheNathannator e colaboradores | CC0-1.0 | Referência dos formatos de chart |
| NumPy | NumPy Developers | BSD-3-Clause | Sincronização de vídeo por correlação de áudio |
| RapidFuzz | Max Bachmann | MIT | Comparação de nomes |
| pykakasi | Hiroshi Miura e colaboradores | GPL-3.0-or-later | Romanização automática de japonês |
| pypinyin | mozillazg | MIT | Pinyin para letras em chinês |
| Inter (rsms/inter 4.1) | Rasmus Andersson | SIL OFL 1.1 | Fonte da interface, em `shum/assets/fonts`, com `LICENSE-Inter.txt` |
| Lucide | Lucide Contributors | ISC | Ícones, em `shum/assets/icons`, com `LICENSE-lucide.txt` |

## Serviços públicos consultados

O programa consulta, pela internet, serviços públicos de charts, letras sincronizadas, metadados, capas e prévias,
sempre pelos meios que cada um oferece e respeitando os seus termos. Os dados e as obras pertencem aos seus donos e
a quem os publicou. O SwitchWave não tem ligação com nenhum desses serviços.

## Marcas

Os nomes de jogos, programas e serviços que aparecem no programa servem apenas para indicar compatibilidade.
Todas as marcas pertencem aos seus donos.

## Avisos de copyright

- Switch Hero (MIT): ver https://github.com/R-drg/switch-hero/blob/main/LICENSE.
- chartgen (MIT): Copyright (c) 2026 Ernest Sarna — ver `shum/third_party/chartgen/LICENSE`.
- FFmpeg, 7-Zip e Deno: as licenças completas vão junto, nas pastas de cada um, dentro de `programas`.
- Bibliotecas Python, Python e Qt (LGPL-3.0): os textos completos vão na pasta `licencas`, junto do programa.
- O próprio SwitchWave: GPL-3.0, texto completo no arquivo `LICENSE`.
