"""Vídeos e Compressão, Letras Sincronizadas and the metadata / title windows. pt: (en, es)."""

T = {
    # metadata and titles
    "Pasta": ("Folder", "Carpeta"),
    "Nome no jogo": ("Name in game", "Nombre en el juego"),
    "Artista original": ("Original artist", "Artista original"),
    "Artista no jogo": ("Artist in game", "Artista en el juego"),
    "Observação": ("Note", "Observación"),
    "Editar metadados": ("Edit metadata", "Editar metadatos"),
    "Você verá uma prévia antes de gravar.": ("You will see a preview before saving.",
                                              "Verás una vista previa antes de guardar."),
    "Ver prévia": ("Preview", "Ver vista previa"),
    "Tornar títulos legíveis no jogo": ("Make titles readable in the game", "Hacer legibles los títulos en el juego"),
    "O Switch Hero mostra kanji e kana como '?'. O nome em romaji vai para o campo exibido pelo jogo e o original "
    "fica guardado no song.ini, para o programa continuar encontrando vídeos, letras e charts. Pastas não são "
    "renomeadas (suas pontuações continuam valendo). Clique duas vezes em 'Nome no jogo' para corrigir. Romaji "
    "automático pode errar: confira.":
        ("Switch Hero shows kanji and kana as '?'. The romaji name goes into the field the game shows, and the "
         "original stays in song.ini, so the program keeps finding videos, lyrics and charts. Folders are not "
         "renamed (your scores still count). Double-click 'Name in game' to fix it. Automatic romaji can be wrong: "
         "check it.",
         "Switch Hero muestra los kanji y kana como '?'. El nombre en romaji va al campo que muestra el juego y el "
         "original queda guardado en song.ini, para que el programa siga encontrando videos, letras y charts. Las "
         "carpetas no se renombran (tus puntuaciones siguen valiendo). Haz doble clic en 'Nombre en el juego' para "
         "corregirlo. El romaji automático puede equivocarse: revísalo."),
    "Nenhuma das músicas escolhidas precisa de correção (ou já foram corrigidas).":
        ("None of the chosen songs needs fixing (or they were already fixed).",
         "Ninguna de las canciones elegidas necesita corrección (o ya se corrigieron)."),
    "Ver prévia ({0})": ("Preview ({0})", "Ver vista previa ({0})"),
    # Letras
    "Letra atual": ("Current lyrics", "Letra actual"),
    "Baixa a letra para ela aparecer no jogo durante a música. Só entra quando combina com a música; dá para "
    "desfazer no Histórico.":
        ("Downloads the lyrics so they show up in the game during the song. They are only added when they match "
         "the song; you can undo it in History.",
         "Descarga la letra para que aparezca en el juego durante la canción. Solo se agrega cuando coincide con la "
         "canción; se puede deshacer en el Historial."),
    "Músicas em que a última tentativa nesta sessão falhou": ("Songs whose last try in this session failed",
                                                             "Canciones cuyo último intento en esta sesión falló"),
    "Japonês e chinês escritos com as nossas letras (romaji, pinyin): o jogo mostra":
        ("Japanese and Chinese written in Latin letters (romaji, pinyin): the game shows them",
         "Japonés y chino escritos con nuestras letras (romaji, pinyin): el juego los muestra"),
    "Como no original: o jogo mostra '?' no lugar de kanji e kana":
        ("As in the original: the game shows '?' instead of kanji and kana",
         "Como en el original: el juego muestra '?' en lugar de kanji y kana"),
    "Baixar todas sem letra": ("Download all missing lyrics", "Descargar todas las que no tienen letra"),
    "Procura e grava a letra de todas as músicas da biblioteca que não têm":
        ("Finds and saves lyrics for every song in the library that has none",
         "Busca y guarda la letra de todas las canciones de la biblioteca que no la tienen"),
    "Baixar letra das selecionadas": ("Download lyrics for selected", "Descargar letra de las seleccionadas"),
    "Tira a letra das músicas selecionadas. Fica um backup no Histórico.":
        ("Removes the lyrics from the selected songs. A backup stays in History.",
         "Quita la letra de las canciones seleccionadas. Queda una copia de seguridad en el Historial."),
    "Importar arquivo .lrc…": ("Import .lrc file…", "Importar archivo .lrc…"),
    "Um arquivo LRC com tempos ([mm:ss.xx] texto) para a música selecionada.\nOs tempos precisam ser os da mesma "
    "gravação do chart.":
        ("An LRC file with timings ([mm:ss.xx] text) for the selected song.\nThe timings must come from the same "
         "recording as the chart.",
         "Un archivo LRC con tiempos ([mm:ss.xx] texto) para la canción seleccionada.\nLos tiempos tienen que ser de "
         "la misma grabación del chart."),
    "Mais ações": ("More actions", "Más acciones"),
    "Escolha o arquivo de letra": ("Choose the lyrics file", "Elige el archivo de letra"),
    "Buscar em todas: título ou artista…": ("Search all: title or artist…", "Buscar en todas: título o artista…"),
    # Vídeos e Compressão
    "Vídeo atual": ("Current video", "Video actual"),
    "Qualidade": ("Quality", "Calidad"),
    "Ler e gravar vídeos em outra pasta de músicas (a biblioteca não muda)":
        ("Read and save videos in another songs folder (the library does not change)",
         "Leer y guardar videos en otra carpeta de canciones (la biblioteca no cambia)"),
    "Usar a biblioteca": ("Use the library", "Usar la biblioteca"),
    "Personalizado…": ("Custom…", "Personalizado…"),
    "Escolha só a altura (ex.: 240p, 480p, 1080p). O bitrate e os 30 fps são os comuns para ela.\nAcima de 720p pode "
    "travar no Switch; no Clone Hero funciona.\nVídeos menores nunca são ampliados.":
        ("Choose only the height (e.g. 240p, 480p, 1080p). The bitrate and 30 fps are the usual ones for it.\nAbove "
         "720p it may stutter on the Switch; it works in Clone Hero.\nSmaller videos are never enlarged.",
         "Elige solo la altura (ej.: 240p, 480p, 1080p). El bitrate y los 30 fps son los habituales para ella.\nPor "
         "encima de 720p puede trabarse en la Switch; en Clone Hero funciona.\nLos videos más pequeños nunca se "
         "agrandan."),
    "Tamanho máximo de cada vídeo. Músicas longas recebem um bitrate menor para caber.":
        ("Maximum size of each video. Long songs get a lower bitrate to fit.",
         "Tamaño máximo de cada video. Las canciones largas reciben un bitrate menor para que entren."),
    "Duas passagens": ("Two passes", "Dos pasadas"),
    "Analisa o vídeo antes de comprimir: qualidade um pouco melhor no mesmo tamanho, leva o dobro do tempo.":
        ("Analyzes the video before compressing: slightly better quality at the same size, takes twice as long.",
         "Analiza el video antes de comprimir: calidad un poco mejor con el mismo tamaño, tarda el doble."),
    "Cortar o que a música não mostra": ("Trim what the song does not show", "Recortar lo que la canción no muestra"),
    "Depois de sincronizar, remove o começo e o fim do vídeo que ficam fora da música.":
        ("After syncing, removes the start and end of the video that fall outside the song.",
         "Después de sincronizar, quita el principio y el final del video que quedan fuera de la canción."),
    "Para anime: videoclipe, abertura/encerramento (sem créditos) ou outro vídeo de fundo.\nVídeo bem mais curto que "
    "a música (TV Size em uma versão Full) nunca é aplicado sozinho.":
        ("For anime: music video, opening/ending (creditless) or another background video.\nA video much shorter "
         "than the song (TV Size on a Full version) is never applied on its own.",
         "Para anime: videoclip, opening/ending (sin créditos) u otro video de fondo.\nUn video mucho más corto que "
         "la canción (TV Size en una versión Full) nunca se aplica solo."),
    "Vídeo grande: acima do tamanho escolhido em Configurações": ("Large video: above the size chosen in Settings",
                                                                 "Video grande: más del tamaño elegido en Ajustes"),
    "Qualidade da conversão (VP8 sem som). 720p é o limite seguro no console.":
        ("Conversion quality (VP8, no sound). 720p is the safe limit on the console.",
         "Calidad de la conversión (VP8 sin sonido). 720p es el límite seguro en la consola."),
    "Média estimada pelo tamanho que cada vídeo fica nesta qualidade (duração da música).":
        ("Average estimated from the size each video ends up at this quality (song length).",
         "Promedio estimado por el tamaño que queda cada video con esta calidad (duración de la canción)."),
    "Marca as músicas mostradas na lista; as ações valem para as marcadas":
        ("Checks the songs shown in the list; the actions apply to the checked ones",
         "Marca las canciones que muestra la lista; las acciones valen para las marcadas"),
    "Desmarcar todas": ("Uncheck all", "Desmarcar todas"),
    "Procurar vídeo": ("Find video", "Buscar video"),
    "Para cada música selecionada: procura, baixa o melhor vídeo, sincroniza, comprime e grava. Só aplica quando o "
    "vídeo é claramente o certo; os outros ficam para você ver.":
        ("For each selected song: finds, downloads the best video, syncs, compresses and saves it. It is only "
         "applied when the video is clearly the right one; the rest are left for you to look at.",
         "Para cada canción seleccionada: busca, descarga el mejor video, lo sincroniza, lo comprime y lo guarda. "
         "Solo se aplica cuando el video es claramente el correcto; los demás quedan para que los revises."),
    "Baixar os sem vídeo": ("Download missing videos", "Descargar los que no tienen video"),
    "Seleciona todas as músicas sem vídeo e roda o Automático nelas (dá para cancelar).":
        ("Selects every song without a video and runs Auto on them (you can cancel).",
         "Selecciona todas las canciones sin video y ejecuta el modo automático en ellas (se puede cancelar)."),
    "Comprimir as selecionadas": ("Compress selected", "Comprimir las seleccionadas"),
    "Amostras 360p/480p/720p": ("360p/480p/720p samples", "Muestras 360p/480p/720p"),
    "Cria cópias da música selecionada com o vídeo em 360p, 480p e 720p, para você\ncomparar no console antes de "
    "processar a biblioteca. Usa o vídeo atual ou, se não\nhouver, o vídeo escolhido na lista. Apague-as depois "
    "restaurando no Histórico.":
        ("Makes copies of the selected song with the video in 360p, 480p and 720p, so you can\ncompare them on the "
         "console before processing the library. Uses the current video or, if there is none,\nthe video chosen in "
         "the list. Delete them later by restoring in History.",
         "Crea copias de la canción seleccionada con el video en 360p, 480p y 720p, para que\nlas compares en la "
         "consola antes de procesar la biblioteca. Usa el video actual o, si no\nhay, el video elegido en la "
         "lista. Bórralas después restaurando en el Historial."),
    "Abre no Explorer a pasta da música selecionada": ("Opens the selected song's folder in File Explorer",
                                                       "Abre en el Explorador la carpeta de la canción seleccionada"),
    "Baixar e aplicar este vídeo": ("Download and apply this video", "Descargar y aplicar este video"),
    "Procura vídeos desta música no YouTube; eles aparecem logo abaixo":
        ("Finds videos for this song on YouTube; they show up right below",
         "Busca videos de esta canción en YouTube; aparecen justo abajo"),
    "Vídeos encontrados (melhores primeiro):": ("Videos found (best first):", "Videos encontrados (los mejores primero):"),
    "Arquivo do PC…": ("File from PC…", "Archivo del PC…"),
    "Ver no navegador": ("View in browser", "Ver en el navegador"),
    "Abre o vídeo marcado acima no seu navegador": ("Opens the video checked above in your browser",
                                                    "Abre en tu navegador el video marcado arriba"),
    "Baixar e aplicar": ("Download and apply", "Descargar y aplicar"),
    "Baixa o vídeo marcado acima, sincroniza com a música e grava na pasta dela":
        ("Downloads the video checked above, syncs it with the song and saves it in its folder",
         "Descarga el video marcado arriba, lo sincroniza con la canción y lo guarda en su carpeta"),
    "Ou cole aqui o link do YouTube desta música": ("Or paste this song's YouTube link here",
                                                    "O pega aquí el enlace de YouTube de esta canción"),
    "Usar link": ("Use link", "Usar enlace"),
    "Escolha o arquivo de vídeo": ("Choose the video file", "Elige el archivo de video"),
    "Pasta:": ("Folder:", "Carpeta:"),
    "Tipo de vídeo:": ("Video type:", "Tipo de video:"),
    "Limite por vídeo:": ("Limit per video:", "Límite por video:"),
    "Tamanho médio de um vídeo nesta qualidade (pela duração das músicas da lista)":
        ("Average size of a video at this quality (from the length of the songs in the list)",
         "Tamaño promedio de un video con esta calidad (según la duración de las canciones de la lista)"),
    "Procurando vídeos desta música…": ("Finding videos for this song…", "Buscando videos de esta canción…"),
    "Isso não parece um link do YouTube (ex.: https://www.youtube.com/watch?v=…)":
        ("That does not look like a YouTube link (e.g. https://www.youtube.com/watch?v=…)",
         "Eso no parece un enlace de YouTube (ej.: https://www.youtube.com/watch?v=…)"),
    "{0} · ≈ {1} para {2} sem vídeo": ("{0} · ≈ {1} for {2} without video", "{0} · ≈ {1} para {2} sin video"),
    "Download estimado de {0} para {1} música{2} sem vídeo, nesta qualidade":
        ("Estimated download of {0} for {1} song(s) without video, at this quality",
         "Descarga estimada de {0} para {1} canción(es) sin video, con esta calidad"),
}
