"""Home, top bar, notices, player, song cells and cards, extra programs. pt: (en, es)."""

T = {
    "Gerencie, adicione e personalize suas músicas para o Switch Hero.":
        ("Manage, add and customize your songs for Switch Hero.",
         "Administra, agrega y personaliza tus canciones para Switch Hero."),
    "Reescanear biblioteca": ("Rescan library", "Volver a escanear"),
    "Lê a pasta de novo para achar músicas novas ou alteradas (só leitura)":
        ("Reads the folder again to find new or changed songs (read-only)",
         "Vuelve a leer la carpeta para encontrar canciones nuevas o cambiadas (solo lectura)"),
    "Vídeo: —": ("Video: —", "Video: —"),
    "Qualidade dos vídeos baixados em qualquer lugar do programa.\n"
    "É a mesma escolha da aba Vídeos e Compressão: mudar aqui muda lá.":
        ("Quality of the videos downloaded anywhere in the program.\n"
         "It is the same setting as the Music Videos tab: changing it here changes it there.",
         "Calidad de los videos descargados en cualquier parte del programa.\n"
         "Es la misma opción de la pestaña Videos y compresión: si la cambias aquí, cambia allá."),
    "Mudar a pasta onde as músicas ficam (a biblioteca é lida de novo, só leitura)":
        ("Change the folder where your songs are (the library is read again, read-only)",
         "Cambiar la carpeta de tus canciones (la biblioteca se vuelve a leer, solo lectura)"),
    "Atualizar agora": ("Update now", "Actualizar ahora"),
    "Playlists por gênero": ("Playlists by genre", "Playlists por género"),
    "Músicas do Chorus Encore. Abrem em Importar playlist, para baixar algumas ou todas.":
        ("Songs from Chorus Encore. They open in Import Playlist, so you can download some or all of them.",
         "Canciones de Chorus Encore. Se abren en Importar playlist, para descargar algunas o todas."),
    "Minha Biblioteca": ("My Library", "Mi biblioteca"),
    "Adicionadas recentemente": ("Recently added", "Agregadas recientemente"),
    "Ver biblioteca completa": ("See full library", "Ver biblioteca completa"),
    "Escaneando a biblioteca… (só leitura)": ("Scanning the library… (read-only)",
                                             "Escaneando la biblioteca… (solo lectura)"),
    "Sua biblioteca aparece aqui depois do escaneamento.": ("Your library shows up here after the scan.",
                                                            "Tu biblioteca aparece aquí después del escaneo."),
    "Há versão nova de: <b>{0}</b>. Atualizar evita que downloads de vídeo parem de funcionar. Vem do GitHub "
    "oficial, com o arquivo conferido.":
        ("A new version is out for: <b>{0}</b>. Updating keeps video downloads working. It comes from the official "
         "GitHub, with the file checked.",
         "Hay una versión nueva de: <b>{0}</b>. Actualizar evita que las descargas de video dejen de funcionar. "
         "Viene del GitHub oficial, con el archivo verificado."),
    "Pesquisar músicas, artistas, animes…": ("Search songs, artists, anime…", "Buscar canciones, artistas, animes…"),
    "Busca geral": ("Search everything", "Búsqueda general"),
    "<b style='font-size:15px'>Avisos</b>&nbsp;&nbsp;<span style='color:gray'>os que apareceram no topo da "
    "janela</span>":
        ("<b style='font-size:15px'>Notifications</b>&nbsp;&nbsp;<span style='color:gray'>the ones shown at the top "
         "of the window</span>",
         "<b style='font-size:15px'>Avisos</b>&nbsp;&nbsp;<span style='color:gray'>los que aparecieron arriba en la "
         "ventana</span>"),
    "Cancelar esta tarefa": ("Cancel this task", "Cancelar esta tarea"),
    "Abrir a Central de Downloads e tarefas": ("Open Downloads and tasks", "Abrir Descargas y tareas"),
    "Nenhuma tarefa em andamento": ("No task running", "Ninguna tarea en curso"),
    "Limpar concluídas": ("Clear finished", "Borrar terminadas"),
    "Limpa a lista de tarefas concluídas e com erro desta sessão":
        ("Clears the finished and failed tasks of this session",
         "Borra de la lista las tareas terminadas y con error de esta sesión"),
    "Abrir a Central de Downloads (fila, concluídas, relatórios)":
        ("Open Downloads (queue, finished, reports)", "Abrir Descargas (cola, terminadas, informes)"),
    "Cancelar tarefa": ("Cancel task", "Cancelar tarea"),
    "Para a tarefa em andamento": ("Stops the running task", "Detiene la tarea en curso"),
    "Minimizar: fica só uma rodinha girando no canto enquanto a tarefa roda":
        ("Minimize: only a small spinning wheel stays in the corner while the task runs",
         "Minimizar: solo queda una ruedita girando en la esquina mientras la tarea avanza"),
    "Minimizar a Central de Downloads": ("Minimize Downloads", "Minimizar Descargas"),
    "Tarefa rodando em segundo plano: clique para ver": ("Task running in the background: click to see",
                                                         "Tarea en segundo plano: haz clic para verla"),
    "Nenhum aviso por enquanto.": ("No notifications yet.", "Todavía no hay avisos."),
    "Limpar avisos": ("Clear notifications", "Borrar avisos"),
    "na fila": ("queued", "en cola"),
    "{0}%  ({1} de {2})": ("{0}%  ({1} of {2})", "{0}%  ({1} de {2})"),
    "Capa da música tocando": ("Cover of the song playing", "Portada de la canción que suena"),
    "Posição da música": ("Song position", "Posición de la canción"),
    "Fechar o player (para a música)": ("Close the player (stops the song)", "Cerrar el reproductor (detiene la canción)"),
    "Volume": ("Volume", "Volumen"),
    "Volume: {0}%": ("Volume: {0}%", "Volumen: {0}%"),
    "Prévia · {0}": ("Preview · {0}", "Vista previa · {0}"),
    "Baixar vídeo": ("Download video", "Descargar video"),
    "Esta música está na biblioteca sem vídeo: procura e baixa o videoclipe na hora":
        ("This song is in the library without a video: finds and downloads the music video right away",
         "Esta canción está en la biblioteca sin video: busca y descarga el videoclip al instante"),
    "Esta música não tem prévia de 30 s": ("This song has no 30 s preview", "Esta canción no tiene vista previa de 30 s"),
    "Procurar chart online": ("Find chart online", "Buscar chart en línea"),
    "Procura de novo, em todas as fontes, uma chart feita por pessoas para as marcadas":
        ("Searches every source again for a chart made by people, for the checked songs",
         "Vuelve a buscar en todas las fuentes un chart hecho por personas para las marcadas"),
    "Tira da lista as músicas marcadas (nada é apagado do PC)":
        ("Removes the checked songs from the list (nothing is deleted from your PC)",
         "Quita de la lista las canciones marcadas (no se borra nada del PC)"),
    "Arraste para a lista ao lado": ("Drag to the list beside it", "Arrastra a la lista de al lado"),
    "Pôr na lista para gerar": ("Add to the list to make", "Agregar a la lista para crear"),
    "Buscar": ("Search", "Buscar"),
    "Busque uma música ou artista para ver até 15 resultados.":
        ("Search for a song or artist to see up to 15 results.",
         "Busca una canción o un artista para ver hasta 15 resultados."),
    "Carregando a prévia…": ("Loading the preview…", "Cargando la vista previa…"),
    "Sem prévia": ("No preview", "Sin vista previa"),
    "Arraste para cá as músicas da busca ao lado.": ("Drag songs here from the search beside it.",
                                                    "Arrastra aquí las canciones de la búsqueda de al lado."),
    "Nenhuma fonte tem chart desta música: o Gerador de charts IA cria uma.":
        ("No source has a chart for this song: the AI Chart Maker makes one.",
         "Ninguna fuente tiene chart de esta canción: el creador de charts con IA hace uno."),
    "Nome da música ou artista": ("Song or artist name", "Nombre de la canción o del artista"),
    "Tirar da lista": ("Remove from list", "Quitar de la lista"),
    "Instalar chart": ("Install chart", "Instalar chart"),
    "Chart feita por pessoas, de {0}: instala na biblioteca": ("Chart made by people, from {0}: installs in the library",
                                                               "Chart hecho por personas, de {0}: se instala en la biblioteca"),
    "Capa da música": ("Song cover", "Portada de la canción"),
    "Clique para ver a capa grande": ("Click to see the large cover", "Haz clic para ver la portada en grande"),
    "Fechar as informações": ("Close the details", "Cerrar la información"),
    "Qualidade do vídeo (clique para trocar)": ("Video quality (click to change)", "Calidad del video (haz clic para cambiarla)"),
    "Playlist {0}: abre em Importar playlist": ("{0} playlist: opens in Import Playlist",
                                               "Playlist {0}: se abre en Importar playlist"),
    "Playlist {0}": ("{0} playlist", "Playlist {0}"),
    "Gerador de charts IA só com o processador (sem placa de vídeo): bem mais lento":
        ("AI Chart Maker on the processor only (no graphics card): much slower",
         "Creador de charts con IA solo con el procesador (sin tarjeta de video): mucho más lento"),
    "Algumas funções usam programas gratuitos de outros projetos. O programa procura cada um no seu computador; o que "
    "faltar é instalado com um clique, baixado do GitHub oficial do projeto, conferido pela soma SHA-256 publicada e "
    "guardado só na pasta deste programa (<i>{0}</i>), sem precisar de administrador e sem mudar nada no Windows. A "
    "versão completa (zip) já traz FFmpeg, Deno e 7-Zip. Sem eles, o resto do programa funciona normalmente.":
        ("Some features use free programs from other projects. SwitchWave looks for each one on your computer; "
         "whatever is missing installs with one click, downloaded from the project's official GitHub, checked "
         "against its published SHA-256 sum and kept only in this program's folder (<i>{0}</i>), with no admin "
         "rights and no changes to Windows. The full version (zip) already includes FFmpeg, Deno and 7-Zip. "
         "Without them, the rest of the program works normally.",
         "Algunas funciones usan programas gratuitos de otros proyectos. SwitchWave busca cada uno en tu "
         "computadora; lo que falte se instala con un clic, descargado del GitHub oficial del proyecto, verificado "
         "con la suma SHA-256 publicada y guardado solo en la carpeta de este programa (<i>{0}</i>), sin permisos "
         "de administrador y sin cambiar nada en Windows. La versión completa (zip) ya incluye FFmpeg, Deno y "
         "7-Zip. Sin ellos, el resto del programa funciona con normalidad."),
    "<span style='color:{0}'>Pronto</span> — {1}.": ("<span style='color:{0}'>Ready</span> — {1}.",
                                                     "<span style='color:{0}'>Listo</span> — {1}."),
}

T.update({
    "versão {0}": ("version {0}", "versión {0}"),
    "Adicionar Músicas": ("Add Songs", "Agregar canciones"),
    "Buscar e baixar": ("Search and download", "Buscar y descargar"),
    "Abre Explorar: busca no Chorus Encore e instala na biblioteca":
        ("Opens Explore: searches Chorus Encore and installs in the library",
         "Abre Explorar: busca en Chorus Encore e instala en la biblioteca"),
    "Spotify, Deezer, YouTube": ("Spotify, Deezer, YouTube", "Spotify, Deezer, YouTube"),
    "Abre Importar playlist: cole o link de uma playlist, álbum ou vídeo do Spotify, Deezer ou YouTube (sem login)":
        ("Opens Import Playlist: paste a link to a Spotify, Deezer or YouTube playlist, album or video (no login)",
         "Abre Importar playlist: pega el enlace de una playlist, álbum o video de Spotify, Deezer o YouTube "
         "(sin iniciar sesión)"),
    "Criar com IA": ("Make it with AI", "Crear con IA"),
    "Abre o Gerador de charts IA": ("Opens the AI Chart Maker", "Abre el creador de charts con IA"),
    "Vídeos": ("Videos", "Videos"),
    "Baixar e comprimir": ("Download and compress", "Descargar y comprimir"),
    "Abre a Central de vídeos e compressão": ("Opens Music Videos", "Abre Videos y compresión"),
})
