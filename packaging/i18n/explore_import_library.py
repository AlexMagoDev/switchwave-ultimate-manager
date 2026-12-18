"""Explorar, Importar playlist and Biblioteca. pt: (en, es)."""

T = {
    # Explorar
    "Playlist aleatória": ("Random playlist", "Playlist aleatoria"),
    "Qualquer": ("Any", "Cualquiera"),
    "Sortear": ("Shuffle", "Sortear"),
    "Opcional": ("Optional", "Opcional"),
    "Pesquisar": ("Search", "Buscar"),
    "Fontes": ("Sources", "Fuentes"),
    "Onde procurar (todas marcadas) e outras fontes no navegador":
        ("Where to search (all checked) and other sources in the browser",
         "Dónde buscar (todas marcadas) y otras fuentes en el navegador"),
    "Outras fontes (no navegador)": ("Other sources (in the browser)", "Otras fuentes (en el navegador)"),
    "Sites sem acesso automático permitido: abrem no navegador":
        ("Sites that do not allow automatic access: they open in the browser",
         "Sitios que no permiten acceso automático: se abren en el navegador"),
    "Consultar no navegador (o texto da busca é copiado; depois de baixar, use “Instalar pacote do PC…”):":
        ("Look it up in the browser (the search text is copied; after downloading, use “Install pack from PC…”):",
         "Consultar en el navegador (el texto de la búsqueda se copia; después de descargar, usa “Instalar paquete "
         "del PC…”):"),
    "Instalar pacote do PC…": ("Install pack from PC…", "Instalar paquete del PC…"),
    "Uma música ou um pack baixado: .sng, .zip, .7z, .rar ou uma pasta.\nProgramas e scripts nunca são extraídos; "
    "cada música é conferida com as regras do Switch Hero e tudo pode ser desfeito no Histórico.":
        ("A downloaded song or pack: .sng, .zip, .7z, .rar or a folder.\nPrograms and scripts are never extracted; "
         "each song is checked against the Switch Hero rules and everything can be undone in History.",
         "Una canción o un pack descargado: .sng, .zip, .7z, .rar o una carpeta.\nNunca se extraen programas ni "
         "scripts; cada canción se revisa con las reglas de Switch Hero y todo se puede deshacer en el Historial."),
    "Sorteia músicas do Encore: na hora (gênero surpresa) ou com os seus filtros":
        ("Picks random songs from Encore: right away (surprise genre) or with your filters",
         "Sortea canciones de Encore: al instante (género sorpresa) o con tus filtros"),
    "Instalar na biblioteca": ("Install in library", "Instalar en la biblioteca"),
    "Abrir pasta do chart": ("Open chart folder", "Abrir carpeta del chart"),
    "Abre no Explorer a pasta da biblioteca onde este chart está":
        ("Opens the library folder with this chart in File Explorer",
         "Abre en el Explorador la carpeta de la biblioteca donde está este chart"),
    "Cancelar download": ("Cancel download", "Cancelar descarga"),
    "Outras charts desta música": ("Other charts for this song", "Otros charts de esta canción"),
    "Instala todas as músicas marcadas de uma vez (vão para Importar playlist, onde dá para acompanhar)":
        ("Installs every checked song at once (they go to Import Playlist, where you can follow along)",
         "Instala todas las canciones marcadas de una vez (van a Importar playlist, donde puedes seguir el avance)"),
    "Procura músicas dos mesmos artistas e de artistas parecidos (Deezer) às marcadas (ou selecionadas)":
        ("Finds songs by the same and similar artists (Deezer) as the checked (or selected) ones",
         "Busca canciones de los mismos artistas y de artistas parecidos (Deezer) a las marcadas (o seleccionadas)"),
    "Gerar chart com IA as marcadas": ("Make AI charts for checked", "Crear charts con IA de las marcadas"),
    "Manda as músicas marcadas que não têm chart em nenhuma fonte para o Gerar Chart (IA)":
        ("Sends the checked songs that no source has a chart for to the AI Chart Maker",
         "Envía al creador de charts con IA las canciones marcadas que no tienen chart en ninguna fuente"),
    "Músicas encontradas sem chart: gere com IA!": ("Songs found with no chart: make one with AI!",
                                                    "Canciones encontradas sin chart: ¡créalo con IA!"),
    "Instalar pacote do PC": ("Install pack from PC", "Instalar paquete del PC"),
    "O que você baixou?": ("What did you download?", "¿Qué descargaste?"),
    "Um arquivo (.sng, .zip, .7z, .rar)…": ("A file (.sng, .zip, .7z, .rar)…", "Un archivo (.sng, .zip, .7z, .rar)…"),
    "Uma pasta (música ou pack já extraído)…": ("A folder (song or pack already extracted)…",
                                                "Una carpeta (canción o pack ya extraído)…"),
    "Baixando…": ("Downloading…", "Descargando…"),
    "Chart ou artista. Trilha sonora: escreva filme ou série antes do nome":
        ("Chart or artist. Soundtrack: type movie or series before the name",
         "Chart o artista. Banda sonora: escribe película o serie antes del nombre"),
    "Escolha o pacote": ("Choose the pack", "Elige el paquete"),
    "Escolha a pasta da música ou do pack": ("Choose the song or pack folder", "Elige la carpeta de la canción o del pack"),
    "Marque pelo menos uma fonte.": ("Check at least one source.", "Marca al menos una fuente."),
    "Clique para usar esta chart no lugar da mostrada": ("Click to use this chart instead of the one shown",
                                                         "Haz clic para usar este chart en lugar del que se muestra"),
    "Todas as charts de <b>{0}</b> no Chorus Encore: {1}{2}": ("Every chart by <b>{0}</b> on Chorus Encore: {1}{2}",
                                                               "Todos los charts de <b>{0}</b> en Chorus Encore: {1}{2}"),
    "{0}\n\nFormatos: {1}\n{2}": ("{0}\n\nFormats: {1}\n{2}", "{0}\n\nFormatos: {1}\n{2}"),
    "Você quis dizer <a href='{0}' style='color:{1}; text-decoration:none'><b>{2}</b></a>? "
    "<span style='font-size:13px'>(clique para buscar)</span>":
        ("Did you mean <a href='{0}' style='color:{1}; text-decoration:none'><b>{2}</b></a>? "
         "<span style='font-size:13px'>(click to search)</span>",
         "¿Quisiste decir <a href='{0}' style='color:{1}; text-decoration:none'><b>{2}</b></a>? "
         "<span style='font-size:13px'>(haz clic para buscar)</span>"),
    "Baixando… {0} de {1}": ("Downloading… {0} of {1}", "Descargando… {0} de {1}"),
    "Baixando… {0}": ("Downloading… {0}", "Descargando… {0}"),
    "Abrir a pasta “{0}” no Explorer": ("Open the “{0}” folder in File Explorer", "Abrir la carpeta “{0}” en el Explorador"),
    "Já está na biblioteca: {0}": ("Already in the library: {0}", "Ya está en la biblioteca: {0}"),
    # Importar playlist
    "Abrir lista de músicas": ("Open song list", "Abrir lista de canciones"),
    "Importar": ("Import", "Importar"),
    "Lê a playlist do Spotify, Deezer ou YouTube pelo link": ("Reads the Spotify, Deezer or YouTube playlist from its link",
                                                             "Lee la playlist de Spotify, Deezer o YouTube desde el enlace"),
    "Abrir arquivo…": ("Open file…", "Abrir archivo…"),
    "Abrir uma lista do PC: CSV com colunas de título/artista (ex.: exportada de um serviço de músicas),\nTXT com uma música por "
    "linha no formato 'Artista - Título', ou JSON.":
        ("Open a list from your PC: CSV with title/artist columns (e.g. exported from a music service),\nTXT with one song "
         "per line as 'Artist - Title', or JSON.",
         "Abrir una lista del PC: CSV con columnas de título/artista (ej.: exportada de un servicio de música),\nTXT con una "
         "canción por línea con el formato 'Artista - Título', o JSON."),
    "Nenhuma lista carregada.": ("No list loaded.", "Ninguna lista cargada."),
    "Procurar charts": ("Find charts", "Buscar charts"),
    "Instalar marcadas": ("Install checked", "Instalar marcadas"),
    "Baixar o vídeo também": ("Download the video too", "Descargar también el video"),
    "Depois de instalar, procura o videoclipe, sincroniza com o áudio e comprime\n(preset escolhido na Central de "
    "vídeos). Só aplica quando tem certeza.":
        ("After installing, finds the music video, syncs it with the audio and compresses it\n(preset chosen in "
         "Videos). It is only applied when it is sure.",
         "Después de instalar, busca el videoclip, lo sincroniza con el audio y lo comprime\n(preset elegido en "
         "Videos). Solo se aplica cuando está seguro."),
    "Letra também": ("Lyrics too", "Letra también"),
    "Se o chart vier sem letra, procura a letra sincronizada no LRCLIB e grava no\nchart (romaji/pinyin para japonês "
    "e chinês). Só quando a gravação é a mesma.":
        ("If the chart has no lyrics, finds synced lyrics on LRCLIB and saves them in the\nchart (romaji/pinyin for "
         "Japanese and Chinese). Only when it is the same recording.",
         "Si el chart no trae letra, busca la letra sincronizada en LRCLIB y la guarda en el\nchart (romaji/pinyin "
         "para japonés y chino). Solo cuando es la misma grabación."),
    "Procura o que falta, instala os resultados claros com vídeo e letra, deixa os\nduvidosos para você e mostra um "
    "relatório no fim.":
        ("Finds what is missing, installs the clear results with video and lyrics, leaves the\nuncertain ones to "
         "you and shows a report at the end.",
         "Busca lo que falta, instala los resultados claros con video y letra, te deja\nlos dudosos a ti y muestra "
         "un informe al final."),
    "Preferências": ("Preferences", "Preferencias"),
    "Preferências: o que fazer além de instalar o chart (vídeo, letra)":
        ("Preferences: what to do besides installing the chart (video, lyrics)",
         "Preferencias: qué hacer además de instalar el chart (video, letra)"),
    "Limpar playlist": ("Clear playlist", "Borrar playlist"),
    "Tira a playlist e os resultados da tela (nada é apagado da biblioteca)":
        ("Clears the playlist and results from the screen (nothing is deleted from the library)",
         "Quita la playlist y los resultados de la pantalla (no se borra nada de la biblioteca)"),
    "Atualizar playlist": ("Refresh playlist", "Actualizar playlist"),
    "Monta a playlist de novo com os mesmos filtros: aparecem outras músicas do Chorus Encore":
        ("Builds the playlist again with the same filters: other songs from Chorus Encore show up",
         "Arma la playlist de nuevo con los mismos filtros: aparecen otras canciones de Chorus Encore"),
    "Marca todas as músicas que têm chart encontrado (para baixar todas de uma vez)":
        ("Checks every song with a chart found (to download them all at once)",
         "Marca todas las canciones con chart encontrado (para descargarlas todas de una vez)"),
    "Gerar com IA as sem chart": ("Make AI charts for the rest", "Crear con IA las que no tienen chart"),
    "Manda para o Gerador de charts IA todas as músicas que nenhuma fonte tem.\nLá você escolhe o áudio de cada uma; "
    "a lista aparece nas duas páginas.":
        ("Sends every song that no source has to the AI Chart Maker.\nThere you choose the audio for each one; the "
         "list shows on both pages.",
         "Envía al creador de charts con IA todas las canciones que ninguna fuente tiene.\nAllí eliges el audio de "
         "cada una; la lista aparece en las dos páginas."),
    "Encontrar músicas relacionadas": ("Find related songs", "Encontrar canciones relacionadas"),
    "Completa a lista com músicas dos mesmos artistas e de artistas parecidos (Deezer),\naté 100 músicas. Só quando "
    "você clica.":
        ("Fills the list with songs by the same and similar artists (Deezer),\nup to 100 songs. Only when you click.",
         "Completa la lista con canciones de los mismos artistas y de artistas parecidos (Deezer),\nhasta 100 "
         "canciones. Solo cuando haces clic."),
    "Clique em uma opção para ver tudo sobre ela no cartão": ("Click an option to see everything about it on the card",
                                                              "Haz clic en una opción para ver todo sobre ella en la tarjeta"),
    "Trocar para o chart selecionado": ("Switch to the selected chart", "Cambiar al chart seleccionado"),
    "Troca o chart escolhido desta música pelo selecionado na lista acima e marca a música;\ndepois clique em "
    "“Instalar marcadas”.":
        ("Replaces this song's chosen chart with the one selected in the list above and checks the song;\nthen "
         "click “Install checked”.",
         "Cambia el chart elegido de esta canción por el seleccionado en la lista de arriba y marca la canción;\n"
         "después haz clic en “Instalar marcadas”."),
    "Gerar chart com IA…": ("Make a chart with AI…", "Crear chart con IA…"),
    "Nenhuma fonte tem chart desta música.\nAbre o Gerador de charts IA com o título e o artista preenchidos.":
        ("No source has a chart for this song.\nOpens the AI Chart Maker with the title and artist filled in.",
         "Ninguna fuente tiene chart de esta canción.\nAbre el creador de charts con IA con el título y el artista "
         "ya completados."),
    "Outras opções encontradas:": ("Other options found:", "Otras opciones encontradas:"),
    "Cole o link da playlist e clique em Importar.": ("Paste the playlist link and click Import.",
                                                      "Pega el enlace de la playlist y haz clic en Importar."),
    "O programa compara com a sua biblioteca, procura o melhor chart de cada música que falta\n(guitarra nas 4 "
    "dificuldades primeiro) e instala só o que você marcar.":
        ("The program compares it with your library, finds the best chart for each missing song\n(guitar in all 4 "
         "difficulties first) and installs only what you check.",
         "El programa la compara con tu biblioteca, busca el mejor chart de cada canción que falta\n(primero "
         "guitarra en las 4 dificultades) e instala solo lo que marques."),
    "Preferir charts com as 4 dificuldades (Fácil, Médio, Difícil e Expert)":
        ("Prefer charts with all 4 difficulties (Easy, Medium, Hard and Expert)",
         "Preferir charts con las 4 dificultades (Fácil, Medio, Difícil y Experto)"),
    "Adicionar letras sincronizadas": ("Add synced lyrics", "Agregar letras sincronizadas"),
    "Gerar charts com IA quando não houver nenhum (disponível na Etapa 5)":
        ("Make AI charts when there is none (available in Stage 5)",
         "Crear charts con IA cuando no haya ninguno (disponible en la etapa 5)"),
    "Iniciar": ("Start", "Iniciar"),
    "Aviso: só é possível ler as 100 primeiras músicas da playlist.":
        ("Note: only the first 100 songs of the playlist can be read.",
         "Aviso: solo se pueden leer las primeras 100 canciones de la playlist."),
    "Aceita links do Spotify, do Deezer e do YouTube.": ("Accepts Spotify, Deezer and YouTube links.",
                                                         "Acepta enlaces de Spotify, Deezer y YouTube."),
    "Cole o link da playlist": ("Paste the playlist link", "Pega el enlace de la playlist"),
    "Ao instalar:": ("When installing:", "Al instalar:"),
    "Retomar lista anterior ({0} por resolver)": ("Resume previous list ({0} left)",
                                                 "Retomar la lista anterior ({0} pendientes)"),
    "{0} música(s) da lista ainda não estão na biblioteca. O programa vai procurar as charts, instalar só os "
    "resultados claros (nota 85 ou mais) e deixar os duvidosos para você conferir. Músicas já instaladas são "
    "ignoradas. Se uma falhar, as outras continuam; sem vídeo ou sem letra a música é instalada do mesmo jeito.":
        ("{0} song(s) from the list are not in the library yet. The program will find the charts, install only the "
         "clear results (score 85 or more) and leave the uncertain ones for you to check. Songs already installed "
         "are skipped. If one fails, the others go on; without a video or lyrics the song is installed anyway.",
         "{0} canción(es) de la lista todavía no están en la biblioteca. El programa va a buscar los charts, "
         "instalar solo los resultados claros (nota 85 o más) y dejarte los dudosos para revisar. Las canciones ya "
         "instaladas se omiten. Si una falla, las demás siguen; sin video o sin letra la canción se instala igual."),
    "Adicionar videoclipe ({0})": ("Add music video ({0})", "Agregar videoclip ({0})"),
    "<b>{0}</b> · {1} músicas": ("<b>{0}</b> · {1} songs", "<b>{0}</b> · {1} canciones"),
    "Ver todas as músicas de {0} que têm chart": ("See every song by {0} that has a chart",
                                                 "Ver todas las canciones de {0} que tienen chart"),
    # Biblioteca
    "Todas as situações": ("Any status", "Todas las situaciones"),
    "Com erro (o jogo rejeita)": ("With errors (the game rejects them)", "Con error (el juego las rechaza)"),
    "Pelo gênero do song.ini (Anime inclui J-Rock e J-Pop)": ("By the song.ini genre (Anime includes J-Rock and J-Pop)",
                                                              "Por el género del song.ini (Anime incluye J-Rock y J-Pop)"),
    "Todos os artistas": ("All artists", "Todos los artistas"),
    "Só as músicas destes artistas (marque um ou mais)": ("Only songs by these artists (check one or more)",
                                                          "Solo las canciones de estos artistas (marca uno o más)"),
    "Qualquer dificuldade": ("Any difficulty", "Cualquier dificultad"),
    "Só as músicas que têm uma destas dificuldades de guitarra (marque uma ou mais)":
        ("Only songs with one of these guitar difficulties (check one or more)",
         "Solo las canciones que tienen una de estas dificultades de guitarra (marca una o más)"),
    "Inverter a ordem": ("Reverse order", "Invertir el orden"),
    "Corrigir títulos para o jogo": ("Fix titles for the game", "Corregir títulos para el juego"),
    "Romaji para títulos em japonês, que o jogo mostraria como '?'. Usa as músicas selecionadas, ou todas as que "
    "precisam se nenhuma estiver selecionada.":
        ("Romaji for Japanese titles, which the game would show as '?'. Uses the selected songs, or every song that "
         "needs it if none is selected.",
         "Romaji para los títulos en japonés, que el juego mostraría como '?'. Usa las canciones seleccionadas, o "
         "todas las que lo necesiten si no hay ninguna seleccionada."),
    "Adicionar letras": ("Add lyrics", "Agregar letras"),
    "Procura a letra sincronizada no LRCLIB e grava no chart (em romaji quando é japonês\nou chinês). Usa as "
    "selecionadas, ou todas sem letra se nenhuma estiver selecionada.\nSó envia título, artista e duração. Pode ser "
    "desfeito no Histórico.":
        ("Finds synced lyrics on LRCLIB and saves them in the chart (in romaji for Japanese\nor Chinese). Uses the "
         "selected songs, or every song without lyrics if none is selected.\nOnly the title, artist and length are "
         "sent. Can be undone in History.",
         "Busca la letra sincronizada en LRCLIB y la guarda en el chart (en romaji si es japonés\no chino). Usa las "
         "seleccionadas, o todas las que no tienen letra si no hay ninguna seleccionada.\nSolo envía título, "
         "artista y duración. Se puede deshacer en el Historial."),
    "Abrir pasta": ("Open folder", "Abrir carpeta"),
    "Toca a música no player do menu lateral": ("Plays the song in the side menu player",
                                                "Reproduce la canción en el reproductor del menú lateral"),
    "Consertar notas sobrepostas": ("Fix overlapping notes", "Arreglar notas superpuestas"),
    "O jogo rejeita um notes.mid com uma nota que começa antes da anterior (mesma altura) terminar.\nO conserto "
    "encerra a nota anterior nesse ponto; nenhuma nota é removida. Com prévia, backup e desfazer.":
        ("The game rejects a notes.mid with a note that starts before the previous one (same pitch) ends.\nThe fix "
         "ends the previous note at that point; no note is removed. With preview, backup and undo.",
         "El juego rechaza un notes.mid con una nota que empieza antes de que termine la anterior (misma altura).\n"
         "El arreglo termina la nota anterior en ese punto; no se quita ninguna nota. Con vista previa, copia de "
         "seguridad y deshacer."),
    "Ações em massa": ("Bulk actions", "Acciones en lote"),
    "Para as músicas selecionadas (duas ou mais) ou, sem seleção, todas as que os filtros mostram.":
        ("For the selected songs (two or more) or, with nothing selected, every song the filters show.",
         "Para las canciones seleccionadas (dos o más) o, sin selección, todas las que muestran los filtros."),
    "Filtros": ("Filters", "Filtros"),
    "Gênero, artista e dificuldade": ("Genre, artist and difficulty", "Género, artista y dificultad"),
    "Limpar filtros": ("Clear filters", "Borrar filtros"),
    "Lê a pasta da biblioteca de novo (só leitura). O que o programa salva já aparece sozinho; use para músicas "
    "copiadas para a pasta por fora.":
        ("Reads the library folder again (read-only). What the program saves shows up by itself; use this for "
         "songs copied into the folder some other way.",
         "Vuelve a leer la carpeta de la biblioteca (solo lectura). Lo que guarda el programa aparece solo; úsalo "
         "para canciones copiadas a la carpeta por otro medio."),
    "Pesquisar por título, artista, álbum, charter ou pasta…": ("Search by title, artist, album, charter or folder…",
                                                                "Buscar por título, artista, álbum, charter o carpeta…"),
    "Editar metadados…": ("Edit metadata…", "Editar metadatos…"),
    "Abrir pasta no Explorer": ("Open folder in File Explorer", "Abrir carpeta en el Explorador"),
    "Selecionar todas as {0} filtradas": ("Select all {0} filtered", "Seleccionar las {0} filtradas"),
    "{0} músicas {1}": ("{0} songs {1}", "{0} canciones {1}"),
    "Consertar notas sobrepostas…": ("Fix overlapping notes…", "Arreglar notas superpuestas…"),
    "Adicionar letras ({0})": ("Add lyrics ({0})", "Agregar letras ({0})"),
    "Corrigir títulos para o jogo ({0})": ("Fix titles for the game ({0})", "Corregir títulos para el juego ({0})"),
    "Com {0}": ("With {0}", "Con {0}"),
    "Ordenar por: {0}": ("Sort by: {0}", "Ordenar por: {0}"),
    "Músicas com coração que ainda não estão na biblioteca: ouça, procure a chart ou gere com IA":
        ("Hearted songs not in the library yet: listen, find a chart or make one with AI",
         "Canciones con corazón que todavía no están en la biblioteca: escúchalas, busca el chart o créalo con IA"),
}
