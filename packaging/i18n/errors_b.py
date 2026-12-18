"""Errors and notices: import, packages, library, lyrics, matching, video. pt: (en, es)."""

T = {
    "Não consegui baixar o áudio do YouTube ({0}). Tente de novo ou use um arquivo de áudio seu.":
        ("Could not download the audio from YouTube ({0}). Try again or use an audio file of your own.",
         "No pude descargar el audio de YouTube ({0}). Inténtalo de nuevo o usa un archivo de audio tuyo."),
    "Não consegui preparar o áudio: {0}": ("Could not prepare the audio: {0}", "No pude preparar el audio: {0}"),
    "Sem chart em nenhuma fonte (gerar com IA: Etapa 5)": ("No chart in any source (make with AI: Step 5)",
                                                           "Sin chart en ninguna fuente (crear con IA: Etapa 5)"),
    "Não processadas": ("Not processed", "No procesadas"),
    "Link do Deezer não reconhecido (use o link completo: deezer.com/…/playlist/123)":
        ("Deezer link not recognized (use the full link: deezer.com/…/playlist/123)",
         "Enlace de Deezer no reconocido (usa el enlace completo: deezer.com/…/playlist/123)"),
    "Não consegui falar com o Deezer: {0}": ("Could not reach Deezer: {0}", "No pude comunicarme con Deezer: {0}"),
    "{0} não encontrada no Deezer (privada, apagada ou link errado)": ("{0} not found on Deezer (private, deleted or "
                                                                       "wrong link)",
                                                                       "{0} no encontrada en Deezer (privada, borrada "
                                                                       "o enlace incorrecto)"),
    "Não achei a coluna do título (use 'Track Name', 'Title' ou 'Título')": ("Title column not found (use 'Track "
                                                                             "Name', 'Title' or 'Título')",
                                                                             "No encontré la columna del título (usa "
                                                                             "'Track Name', 'Title' o 'Título')"),
    "Lista com mais de {0} músicas": ("List with more than {0} songs", "Lista con más de {0} canciones"),
    "Arquivo grande demais para uma lista de músicas": ("File too big for a song list",
                                                        "Archivo demasiado grande para una lista de canciones"),
    "JSON inválido: {0}": ("Invalid JSON: {0}", "JSON no válido: {0}"),
    "O JSON deve ser uma lista de músicas (ou ter 'tracks'/'items'/'songs')": ("The JSON must be a list of songs (or "
                                                                               "have 'tracks'/'items'/'songs')",
                                                                               "El JSON debe ser una lista de "
                                                                               "canciones (o tener "
                                                                               "'tracks'/'items'/'songs')"),
    "Client ID do Spotify inválido (32 letras/números). Veja Configurações.": ("Invalid Spotify Client ID (32 "
                                                                              "letters/numbers). See Settings.",
                                                                              "Client ID de Spotify no válido (32 "
                                                                              "letras/números). Mira Ajustes."),
    "A porta {0} está em uso; feche outro programa e tente de novo": ("Port {0} is in use; close another program and "
                                                                      "try again",
                                                                      "El puerto {0} está en uso; cierra otro "
                                                                      "programa e inténtalo de nuevo"),
    "Resposta de login inválida (state não confere)": ("Invalid login response (state does not match)",
                                                       "Respuesta de inicio de sesión no válida (state no coincide)"),
    "O Spotify não devolveu o token de acesso": ("Spotify did not return the access token",
                                                 "Spotify no devolvió el token de acceso"),
    "Login do Spotify expirou ou foi recusado; conecte de novo": ("The Spotify login expired or was refused; connect "
                                                                  "again",
                                                                  "El inicio de sesión de Spotify caducó o fue "
                                                                  "rechazado; conéctate de nuevo"),
    "Spotify indisponível: {0}": ("Spotify unavailable: {0}", "Spotify no disponible: {0}"),
    "Conecte sua conta do Spotify primeiro": ("Connect your Spotify account first", "Conecta tu cuenta de Spotify primero"),
    "Endereço inesperado na resposta do Spotify": ("Unexpected address in Spotify's answer",
                                                   "Dirección inesperada en la respuesta de Spotify"),
    "O Spotify só libera as músicas de playlists suas ou em que você colabora. Para a playlist de outra pessoa, "
    "adicione as músicas a uma playlist sua (ou exporte para CSV) e importe essa.":
        ("Spotify only gives the songs of playlists you own or collaborate on. For someone else's playlist, add the "
         "songs to a playlist of yours (or export it to CSV) and import that one.",
         "Spotify solo da las canciones de playlists tuyas o en las que colaboras. Para la playlist de otra persona, "
         "agrega las canciones a una playlist tuya (o expórtala a CSV) e importa esa."),
    "Não encontrado no Spotify (link errado, ou item apagado ou indisponível)": ("Not found on Spotify (wrong link, or "
                                                                                 "item deleted or unavailable)",
                                                                                 "No encontrado en Spotify (enlace "
                                                                                 "incorrecto, o elemento borrado o no "
                                                                                 "disponible)"),
    "Login do Spotify expirou; tente de novo": ("The Spotify login expired; try again",
                                                "El inicio de sesión de Spotify caducó; inténtalo de nuevo"),
    "Link do Spotify não reconhecido: cole o link de uma playlist, álbum ou música (open.spotify.com/…)":
        ("Spotify link not recognized: paste the link of a playlist, album or song (open.spotify.com/…)",
         "Enlace de Spotify no reconocido: pega el enlace de una playlist, álbum o canción (open.spotify.com/…)"),
    "Link de playlist do Spotify não reconhecido": ("Spotify playlist link not recognized",
                                                    "Enlace de playlist de Spotify no reconocido"),
    "{0} não encontrada no Spotify (privada, apagada ou link errado)": ("{0} not found on Spotify (private, deleted or "
                                                                        "wrong link)",
                                                                        "{0} no encontrada en Spotify (privada, "
                                                                        "borrada o enlace incorrecto)"),
    "Não consegui falar com o Spotify: {0}": ("Could not reach Spotify: {0}", "No pude comunicarme con Spotify: {0}"),
    "O Spotify não mostrou a lista (página diferente do esperado). Tente de novo mais tarde, ou use o login do Spotify "
    "ou um CSV.":
        ("Spotify did not show the list (the page was not as expected). Try again later, or use the Spotify login or "
         "a CSV.",
         "Spotify no mostró la lista (página distinta de la esperada). Inténtalo más tarde, o usa el inicio de sesión "
         "de Spotify o un CSV."),
    "O Spotify não mostrou a lista: a playlist é privada ou o link está errado. Deixe a playlist pública no Spotify, "
    "ou entre com sua conta (Configurações).":
        ("Spotify did not show the list: the playlist is private or the link is wrong. Make the playlist public on "
         "Spotify, or sign in with your account (Settings).",
         "Spotify no mostró la lista: la playlist es privada o el enlace está mal. Haz pública la playlist en "
         "Spotify, o entra con tu cuenta (Ajustes)."),
    "Link do YouTube não reconhecido (use o link de um vídeo ou de uma playlist)": ("YouTube link not recognized (use "
                                                                                    "the link of a video or playlist)",
                                                                                    "Enlace de YouTube no reconocido "
                                                                                    "(usa el enlace de un video o de "
                                                                                    "una playlist)"),
    "Não consegui ler esse link do YouTube (privado, apagado ou sem internet): {0}":
        ("Could not read that YouTube link (private, deleted or no internet): {0}",
         "No pude leer ese enlace de YouTube (privado, borrado o sin internet): {0}"),
    "Nenhum vídeo encontrado nesse link do YouTube": ("No video found in that YouTube link",
                                                      "No se encontró ningún video en ese enlace de YouTube"),
    "Arquivo .zip danificado: {0}": ("Damaged .zip file: {0}", "Archivo .zip dañado: {0}"),
    "A extração demorou demais": ("Extraction took too long", "La extracción tardó demasiado"),
    "Não consegui abrir o arquivo: {0}": ("Could not open the file: {0}", "No pude abrir el archivo: {0}"),
    "Arquivo vazio ou num formato que o 7-Zip não reconhece": ("Empty file or a format 7-Zip does not recognize",
                                                               "Archivo vacío o en un formato que 7-Zip no reconoce"),
    "O arquivo contém um link; extração cancelada": ("The file contains a link; extraction cancelled",
                                                     "El archivo contiene un enlace; extracción cancelada"),
    "{0} (programa ou script: não extraído)": ("{0} (program or script: not extracted)",
                                               "{0} (programa o script: no extraído)"),
    "A pasta de preparo não está vazia": ("The staging folder is not empty", "La carpeta de preparación no está vacía"),
    "Para abrir .7z e .rar instale o 7-Zip (7-zip.org) — é gratuito.": ("To open .7z and .rar install 7-Zip "
                                                                        "(7-zip.org) — it is free.",
                                                                        "Para abrir .7z y .rar instala 7-Zip "
                                                                        "(7-zip.org) — es gratis."),
    "Formato não suportado: {0}": ("Unsupported format: {0}", "Formato no compatible: {0}"),
    "sem extensão": ("no extension", "sin extensión"),
    "Caminho inseguro dentro do arquivo: {0}": ("Unsafe path inside the file: {0}", "Ruta insegura dentro del archivo: {0}"),
    "O arquivo tem itens demais": ("The file has too many items", "El archivo tiene demasiados elementos"),
    "O arquivo contém um atalho/link ({0}); não é seguro extrair": ("The file contains a shortcut/link ({0}); it is "
                                                                    "not safe to extract",
                                                                    "El archivo contiene un acceso directo/enlace "
                                                                    "({0}); no es seguro extraerlo"),
    "Compressão suspeita em {0} (possível “bomba” de compressão)": ("Suspicious compression in {0} (possible "
                                                                    "compression “bomb”)",
                                                                    "Compresión sospechosa en {0} (posible “bomba” de "
                                                                    "compresión)"),
    "O conteúdo descompactado passaria de 8 GB": ("The unpacked content would exceed 8 GB",
                                                  "El contenido descomprimido pasaría de 8 GB"),
    "Compressão suspeita (possível “bomba” de compressão)": ("Suspicious compression (possible compression “bomb”)",
                                                             "Compresión sospechosa (posible “bomba” de compresión)"),
    "O pacote não contém uma música no formato esperado (notes.chart/notes.mid)":
        ("The package has no song in the expected format (notes.chart/notes.mid)",
         "El paquete no contiene una canción en el formato esperado (notes.chart/notes.mid)"),
    "Instalação recusada: {0}": ("Install refused: {0}", "Instalación rechazada: {0}"),
    "Este mesmo chart já está na biblioteca": ("This same chart is already in the library",
                                               "Este mismo chart ya está en la biblioteca"),
    "Pouco espaço livre na pasta da biblioteca": ("Little free space in the library folder",
                                                  "Poco espacio libre en la carpeta de la biblioteca"),
    "instalado de {0}": ("installed from {0}", "instalado de {0}"),
    "o pacote não tem áudio": ("the package has no audio", "el paquete no tiene audio"),
    "não há trilha de 5 trastes jogável": ("there is no playable 5-fret track", "no hay una pista de 5 trastes jugable"),
    "o áudio é só FLAC, que não toca no Switch": ("the audio is FLAC only, which does not play on the Switch",
                                                  "el audio es solo FLAC, que no suena en la Switch"),
    "Pasta da biblioteca não encontrada": ("Library folder not found", "Carpeta de la biblioteca no encontrada"),
    "Pacote inválido: {0}": ("Invalid package: {0}", "Paquete no válido: {0}"),
    "{0} (programa ou script: não copiado)": ("{0} (program or script: not copied)", "{0} (programa o script: no copiado)"),
    "{0} (vídeo: adicione depois, comprimido)": ("{0} (video: add it later, compressed)",
                                                 "{0} (video: agrégalo después, comprimido)"),
    "Escolha uma pasta de música, um .sng, .zip, .7z ou .rar": ("Choose a song folder, a .sng, .zip, .7z or .rar",
                                                                "Elige una carpeta de canción, un .sng, .zip, .7z o "
                                                                ".rar"),
    "Nenhuma música encontrada (procurei notes.chart, notes.mid e .sng)": ("No song found (looked for notes.chart, "
                                                                           "notes.mid and .sng)",
                                                                           "No se encontró ninguna canción (busqué "
                                                                           "notes.chart, notes.mid y .sng)"),
    "Esse arquivo já está dentro da biblioteca; escolha um que esteja fora dela": ("That file is already inside the "
                                                                                   "library; choose one outside it",
                                                                                   "Ese archivo ya está dentro de la "
                                                                                   "biblioteca; elige uno que esté "
                                                                                   "fuera"),
    "Pacote com nome de arquivo inseguro: {0}": ("Package with an unsafe file name: {0}",
                                                 "Paquete con nombre de archivo inseguro: {0}"),
    "Pacote com arquivo repetido: {0}": ("Package with a repeated file: {0}", "Paquete con archivo repetido: {0}"),
    "Pacote com campo grande demais": ("Package with a field too big", "Paquete con un campo demasiado grande"),
    "Não é um pacote .sng": ("Not a .sng package", "No es un paquete .sng"),
    "Pacote com metadados demais": ("Package with too much metadata", "Paquete con demasiados metadatos"),
    "Pacote com arquivos demais": ("Package with too many files", "Paquete con demasiados archivos"),
    "romaji automático: confira": ("automatic romaji: check it", "romaji automático: revísalo"),
    "Origem do romaji": ("Romaji source", "Origen del romaji"),
    "{0}: quebra de linha não é permitida": ("{0}: line breaks are not allowed", "{0}: no se permiten saltos de línea"),
    "campo {0} não ficou como esperado": ("field {0} did not end up as expected", "el campo {0} no quedó como se esperaba"),
    "{0} (simulação: nada gravado)": ("{0} (simulation: nothing saved)", "{0} (simulación: no se guardó nada)"),
    "Sem áudio reconhecido": ("No recognized audio", "Sin audio reconocido"),
    "Áudio só em FLAC (não toca no Switch)": ("FLAC-only audio (does not play on the Switch)",
                                              "Audio solo en FLAC (no suena en la Switch)"),
    "Sem trilha de 5 trastes": ("No 5-fret track", "Sin pista de 5 trastes"),
    "Sem guitarra principal": ("No lead guitar", "Sin guitarra principal"),
    "Vídeo com nome não reconhecido": ("Video with an unrecognized name", "Video con nombre no reconocido"),
    "Vídeo grande": ("Big video", "Video grande"),
    "Sem nome ou artista": ("No name or artist", "Sin nombre o artista"),
    "Possível duplicata": ("Possible duplicate", "Posible duplicado"),
    "Título em japonês ou outra escrita (o jogo mostra '?')": ("Title in Japanese or another script (the game shows "
                                                               "'?')",
                                                               "Título en japonés u otra escritura (el juego muestra "
                                                               "'?')"),
    "Sem capa": ("No cover", "Sin portada"),
    " — regra do Switch Hero": (" — Switch Hero rule", " — regla de Switch Hero"),
    "Chart inválido (o jogo rejeita)": ("Invalid chart (the game rejects it)", "Chart no válido (el juego lo rechaza)"),
    "O arquivo consertado não seria aceito: {0}": ("The fixed file would not be accepted: {0}",
                                                   "El archivo reparado no sería aceptado: {0}"),
    "O conserto mudaria o número de notas; nada foi gravado": ("The fix would change the number of notes; nothing was "
                                                               "saved",
                                                               "La reparación cambiaría el número de notas; no se "
                                                               "guardó nada"),
    "O arquivo mudou depois da prévia; refaça": ("The file changed after the preview; do it again",
                                                 "El archivo cambió después de la vista previa; vuelve a hacerlo"),
    "sem nome": ("no name", "sin nombre"),
    "Encerrar {0} nota(s) que começam antes da anterior terminar ({1}). Nenhuma nota é removida; a nota anterior "
    "passa a terminar onde a seguinte começa.":
        ("End {0} note(s) that start before the previous one ends ({1}). No note is removed; the previous note now "
         "ends where the next one starts.",
         "Cerrar {0} nota(s) que empiezan antes de que termine la anterior ({1}). No se quita ninguna nota; la "
         "anterior pasa a terminar donde empieza la siguiente."),
    "Esta música não tem notes.mid": ("This song has no notes.mid", "Esta canción no tiene notes.mid"),
    "O notes.mid já é aceito pelo jogo; nada a consertar": ("The game already accepts this notes.mid; nothing to fix",
                                                            "El juego ya acepta este notes.mid; nada que reparar"),
    "Este problema não tem conserto automático: {0}": ("This problem has no automatic fix: {0}",
                                                       "Este problema no tiene reparación automática: {0}"),
    "Não encontrei as notas sobrepostas": ("The overlapping notes were not found", "No encontré las notas superpuestas"),
    "{0} maior que 64 MiB": ("{0} over 64 MiB", "{0} de más de 64 MiB"),
    "song.ini ilegível ({0})": ("unreadable song.ini ({0})", "song.ini ilegible ({0})"),
    "o jogo mostra '?' no lugar de kanji/kana": ("the game shows '?' instead of kanji/kana",
                                                 "el juego muestra '?' en lugar de kanji/kana"),
    "LRCLIB marca a música como instrumental": ("LRCLIB marks the song as instrumental",
                                                "LRCLIB marca la canción como instrumental"),
    "Só há letra sem tempo (não sincronizada) ou de outra versão/duração": ("Only lyrics without timing (not synced) "
                                                                            "or from another version/length",
                                                                            "Solo hay letra sin tiempos (no "
                                                                            "sincronizada) o de otra versión/duración"),
    "Nenhuma letra sincronizada da mesma versão (duração diferente)": ("No synced lyrics for the same version "
                                                                       "(different length)",
                                                                       "Ninguna letra sincronizada de la misma "
                                                                       "versión (duración distinta)"),
    "leitura automática pode errar algumas palavras": ("automatic reading may get some words wrong",
                                                       "la lectura automática puede fallar algunas palabras"),
    "Letra em uma escrita que o jogo não mostra e que não sei converter": ("Lyrics in a script the game does not show "
                                                                           "and the program cannot convert",
                                                                           "Letra en una escritura que el juego no "
                                                                           "muestra y que no sé convertir"),
    "A música não tem notes.chart nem notes.mid": ("The song has neither notes.chart nor notes.mid",
                                                   "La canción no tiene notes.chart ni notes.mid"),
    "O chart atual tem um problema: {0}": ("The current chart has a problem: {0}", "El chart actual tiene un problema: {0}"),
    "O chart já tem letra; nada foi alterado": ("The chart already has lyrics; nothing was changed",
                                                "El chart ya tiene letra; no se cambió nada"),
    "O MIDI já tem uma trilha PART VOCALS; nada foi alterado": ("The MIDI already has a PART VOCALS track; nothing was "
                                                                "changed",
                                                                "El MIDI ya tiene una pista PART VOCALS; no se cambió "
                                                                "nada"),
    "A letra encontrada está vazia": ("The lyrics found are empty", "La letra encontrada está vacía"),
    "As notas mudariam; nada foi gravado": ("The notes would change; nothing was saved",
                                            "Las notas cambiarían; no se guardó nada"),
    "A letra não foi lida como esperado; nada foi gravado": ("The lyrics did not read back as expected; nothing was "
                                                             "saved",
                                                             "La letra no se leyó como se esperaba; no se guardó nada"),
    "letra ({0} palavras, {1} frases) de {2}": ("lyrics ({0} words, {1} lines) from {2}",
                                                "letra ({0} palabras, {1} frases) de {2}"),
    "song.ini: origem da letra": ("song.ini: lyrics source", "song.ini: origen de la letra"),
    "Formato de MIDI não suportado": ("Unsupported MIDI format", "Formato de MIDI no compatible"),
    "A letra não saiu toda; nada foi gravado": ("Not all the lyrics came out; nothing was saved",
                                                "La letra no salió completa; no se guardó nada"),
    "letra excluída": ("lyrics deleted", "letra eliminada"),
    "Arquivo de letra grande demais": ("Lyrics file too big", "Archivo de letra demasiado grande"),
    "O arquivo não tem linhas com tempo no formato LRC ([mm:ss.xx] texto)": ("The file has no timed lines in LRC "
                                                                             "format ([mm:ss.xx] text)",
                                                                             "El archivo no tiene líneas con tiempo en "
                                                                             "formato LRC ([mm:ss.xx] texto)"),
    "Letra em coreano: o jogo não mostra e o programa ainda não converte": ("Korean lyrics: the game does not show "
                                                                            "them and the program cannot convert them "
                                                                            "yet",
                                                                            "Letra en coreano: el juego no la muestra "
                                                                            "y el programa aún no la convierte"),
    "automática (romaji)": ("automatic (romaji)", "automática (romaji)"),
    "automática (pinyin)": ("automatic (pinyin)", "automática (pinyin)"),
    "arquivo {0}": ("file {0}", "archivo {0}"),
    "título confere": ("title matches", "el título coincide"),
    "título parecido": ("similar title", "título parecido"),
    "título diferente": ("different title", "título distinto"),
    "também é TV Size": ("also TV Size", "también es TV Size"),
    "versão completa (a pedida é TV Size)": ("full version (the one asked for is TV Size)",
                                             "versión completa (la pedida es TV Size)"),
    "é TV Size (a pedida é completa)": ("is TV Size (the one asked for is full)", "es TV Size (la pedida es completa)"),
    "duração confere": ("length matches", "la duración coincide"),
    "duração diferente ({0}:{1})": ("different length ({0}:{1})", "duración distinta ({0}:{1})"),
    "MusicBrainz indisponível: {0}": ("MusicBrainz unavailable: {0}", "MusicBrainz no disponible: {0}"),
    "guitarra só em {0}": ("guitar only on {0}", "guitarra solo en {0}"),
    "sem guitarra principal": ("no lead guitar", "sin guitarra principal"),
    "Versão curta": ("Short version", "Versión corta"),
    "título/artista correspondem": ("title/artist match", "título/artista coinciden"),
    "correspondência parcial": ("partial match", "coincidencia parcial"),
    "correspondência fraca": ("weak match", "coincidencia débil"),
    "O vídeo convertido não passou na verificação": ("The converted video did not pass the check",
                                                     "El video convertido no pasó la verificación"),
    "O vídeo convertido ficou com duração diferente; nada foi aplicado": ("The converted video has a different length; "
                                                                          "nothing was applied",
                                                                          "El video convertido quedó con otra "
                                                                          "duración; no se aplicó nada"),
    "O arquivo não tem imagem de vídeo": ("The file has no video picture", "El archivo no tiene imagen de video"),
    "Áudio vazio": ("Empty audio", "Audio vacío"),
    "{0} não encontrado. Instale o FFmpeg em “Programas extras” (um clique).": ("{0} not found. Install FFmpeg in "
                                                                              "“Extra Programs” (one click).",
                                                                              "{0} no encontrado. Instala FFmpeg en "
                                                                              "“Programas extra” (un clic)."),
    "bitrate reduzido para {0} kbps para caber em {1} MB": ("bitrate lowered to {0} kbps to fit in {1} MB",
                                                            "bitrate reducido a {0} kbps para caber en {1} MB"),
    "ficou um pouco acima de {0} MB (o mínimo é 100 kbps)": ("ended a little over {0} MB (the minimum is 100 kbps)",
                                                             "quedó un poco por encima de {0} MB (el mínimo es 100 "
                                                             "kbps)"),
    "Já existe uma pasta de amostra: {0} (restaure-a no Histórico primeiro)": ("A sample folder already exists: {0} "
                                                                              "(restore it in History first)",
                                                                              "Ya existe una carpeta de muestra: {0} "
                                                                              "(restáurala en Historial primero)"),
    "Amostras de vídeo: {0}": ("Video samples: {0}", "Muestras de video: {0}"),
    "vídeo {0}": ("video {0}", "video {0}"),
    "A música não tem vídeo": ("The song has no video", "La canción no tiene video"),
    "{0} continua na pasta (o jogo não o usa); apague quando quiser": ("{0} is still in the folder (the game does not "
                                                                       "use it); delete it whenever you like",
                                                                       "{0} sigue en la carpeta (el juego no lo usa); "
                                                                       "bórralo cuando quieras"),
    "Vídeo novo inválido; nada foi alterado": ("Invalid new video; nothing was changed",
                                               "Video nuevo no válido; no se cambió nada"),
    "vídeo de {0}": ("video from {0}", "video de {0}"),
    "A música não tem áudio para sincronizar": ("The song has no audio to sync with",
                                                "La canción no tiene audio para sincronizar"),
    "sincronização não feita: {0}": ("not synced: {0}", "sincronización no hecha: {0}"),
    "sincronizado (confiança {0}): vídeo {1} s": ("synced (confidence {0}): video {1} s",
                                                  "sincronizado (confianza {0}): video {1} s"),
    "sincronização {0}: o vídeo pode ser de outra versão; começa junto com a música":
        ("sync {0}: the video may be another version; it starts with the song",
         "sincronización {0}: el video puede ser de otra versión; empieza junto con la canción"),
    "{0} s iniciais do vídeo cortados (não aparecem na música)": ("first {0} s of the video cut (not in the song)",
                                                                  "{0} s iniciales del video recortados (no aparecen "
                                                                  "en la canción)"),
    "vídeo original tem só {0}p (não foi ampliado)": ("the original video is only {0}p (not upscaled)",
                                                      "el video original solo tiene {0}p (no se amplió)"),
    "não encontrada": ("not found", "no encontrada"),
    "duração parecida": ("similar length", "duración parecida"),
    "bem mais curto que a música (TV Size?): só aplicando à mão": ("much shorter than the song (TV Size?): only by "
                                                                   "hand",
                                                                   "mucho más corto que la canción (¿TV Size?): solo "
                                                                   "aplicándolo a mano"),
    "Automático (pela versão da música)": ("Automatic (by the song's version)", "Automático (según la versión de la "
                                                                                "canción)"),
    "Abertura/encerramento do anime": ("Anime opening/ending", "Opening/ending del anime"),
    "Vídeo de fundo alternativo": ("Alternative background video", "Video de fondo alternativo"),
    "canal oficial do artista (Topic)": ("artist's official channel (Topic)", "canal oficial del artista (Topic)"),
    "áudio oficial": ("official audio", "audio oficial"),
    "duração não confere": ("length does not match", "la duración no coincide"),
    "O YouTube recusou o download deste vídeo agora (tentei 4 vezes, de jeitos diferentes). Isso costuma passar "
    "sozinho: tente de novo em alguns minutos ou escolha outro vídeo da lista.":
        ("YouTube refused this video's download right now (tried 4 times, in different ways). It usually passes on "
         "its own: try again in a few minutes or choose another video from the list.",
         "YouTube rechazó ahora la descarga de este video (lo intenté 4 veces, de formas distintas). Suele pasarse "
         "solo: inténtalo de nuevo en unos minutos o elige otro video de la lista."),
    "Este vídeo não está disponível (foi removido, é privado ou bloqueado no Brasil). Escolha outro da lista.":
        ("This video is not available (removed, private or blocked in your country). Choose another from the list.",
         "Este video no está disponible (fue eliminado, es privado o está bloqueado en tu país). Elige otro de la "
         "lista."),
    "O YouTube pede login para este vídeo (restrição de idade). Escolha outro vídeo da lista.":
        ("YouTube asks for a login for this video (age restriction). Choose another video from the list.",
         "YouTube pide iniciar sesión para este video (restricción de edad). Elige otro video de la lista."),
    "O vídeo é grande demais para baixar. Escolha outro da lista.": ("The video is too big to download. Choose another "
                                                                     "from the list.",
                                                                     "El video es demasiado grande para descargar. "
                                                                     "Elige otro de la lista."),
}
