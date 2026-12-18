"""Main window: buttons, dialogs and notices (part 1). pt: (en, es)."""

T = {
    "Histórico": ("History", "Historial"),
    "Diagnóstico da biblioteca": ("Library health check", "Diagnóstico de la biblioteca"),
    "Voltar (a página, busca ou lista anterior)": ("Back (to the previous page, search or list)",
                                                   "Atrás (a la página, búsqueda o lista anterior)"),
    "Avançar": ("Forward", "Adelante"),
    "Atualizar esta página (F5)": ("Refresh this page (F5)", "Actualizar esta página (F5)"),
    "Ajuda: abre o manual do programa": ("Help: opens the program's guide", "Ayuda: abre la guía del programa"),
    "Tentar de novo": ("Try again", "Intentar de nuevo"),
    "Fechar": ("Close", "Cerrar"),
    "Músicas sem chart": ("Songs without a chart", "Canciones sin chart"),
    "Ou cole aqui o link do YouTube da música certa (qualquer canal)":
        ("Or paste the YouTube link of the right song here (any channel)",
         "O pega aquí el enlace de YouTube de la canción correcta (cualquier canal)"),
    "Usar este link": ("Use this link", "Usar este enlace"),
    "Usar arquivo do PC…": ("Use a file from PC…", "Usar un archivo del PC…"),
    "Pasta de músicas para os vídeos": ("Songs folder for videos", "Carpeta de canciones para los videos"),
    "Escolha a pasta das músicas": ("Choose the songs folder", "Elige la carpeta de canciones"),
    "Ajuda — SwitchWave": ("Help — SwitchWave", "Ayuda — SwitchWave"),
    "Sim, excluir": ("Yes, delete", "Sí, eliminar"),
    "O reescaneamento deu erro. Nenhum arquivo foi alterado.": ("The rescan failed. No file was changed.",
                                                                "El nuevo escaneo falló. No se cambió ningún archivo."),
    "Erro no escaneamento": ("Scan error", "Error en el escaneo"),
    "Essas músicas não estão na pasta que a aba Vídeos lê (a pasta da biblioteca muda em Configurações).":
        ("These songs are not in the folder the Videos tab reads (the library folder is changed in Settings).",
         "Estas canciones no están en la carpeta que lee la pestaña Videos (la carpeta de la biblioteca se cambia "
         "en Ajustes)."),
    "Essa música não está na pasta que a aba Vídeos lê (a pasta da biblioteca muda em Configurações).":
        ("This song is not in the folder the Videos tab reads (the library folder is changed in Settings).",
         "Esta canción no está en la carpeta que lee la pestaña Videos (la carpeta de la biblioteca se cambia en "
         "Ajustes)."),
    "Escolha primeiro a pasta da biblioteca (Dashboard ou Configurações).":
        ("First choose the library folder (Home or Settings).",
         "Primero elige la carpeta de la biblioteca (Inicio o Ajustes)."),
    "7-Zip": ("7-Zip", "7-Zip"),
    "Para abrir .7z e .rar com segurança o melhor é o 7-Zip (cerca de 2 MB). Instalar agora?\n\nNão = tentar com o "
    "descompactador do Windows.":
        ("To open .7z and .rar safely, 7-Zip is best (about 2 MB). Install it now?\n\nNo = try with Windows' own "
         "extractor.",
         "Para abrir .7z y .rar de forma segura lo mejor es 7-Zip (unos 2 MB). ¿Instalarlo ahora?\n\nNo = intentar "
         "con el descompresor de Windows."),
    "Instalação": ("Installation", "Instalación"),
    "Importar lista": ("Import list", "Importar lista"),
    "A lista não tem músicas.": ("The list has no songs.", "La lista no tiene canciones."),
    "Programa necessário": ("Program needed", "Programa necesario"),
    "Biblioteca (aparece no jogo)": ("Library (shows up in the game)", "Biblioteca (aparece en el juego)"),
    "Outra pasta…": ("Another folder…", "Otra carpeta…"),
    "Pasta onde o chartgen foi instalado": ("Folder where chartgen is installed", "Carpeta donde se instaló chartgen"),
    "Gerar com IA — escolha o áudio": ("Make with AI — choose the audio", "Crear con IA — elige el audio"),
    "Áudio da música": ("Song audio", "Audio de la canción"),
    "Isso não parece um link do YouTube.": ("That does not look like a YouTube link.",
                                            "Eso no parece un enlace de YouTube."),
    "Espere terminar a instalação para fazer outra busca.": ("Wait for the installation to finish before searching again.",
                                                            "Espera a que termine la instalación para hacer otra búsqueda."),
    "Espere terminar a instalação desta temporada para abrir outra.":
        ("Wait for this season's installation to finish before opening another.",
         "Espera a que termine la instalación de esta temporada para abrir otra."),
    "Letras": ("Lyrics", "Letras"),
    "Esta música já tem letra no chart; ela é preservada.": ("This song already has lyrics in the chart; they are kept.",
                                                            "Esta canción ya tiene letra en el chart; se conserva."),
    "As músicas escolhidas já têm letra no chart.": ("The chosen songs already have lyrics in the chart.",
                                                     "Las canciones elegidas ya tienen letra en el chart."),
    "Selecione na lista as músicas com letra que quer limpar.": ("Select the songs with lyrics you want to clear.",
                                                                "Selecciona en la lista las canciones con letra que quieres borrar."),
    "Escolha primeiro a pasta da biblioteca.": ("First choose the library folder.",
                                                "Primero elige la carpeta de la biblioteca."),
    "Escolha primeiro a pasta das músicas (biblioteca ou pasta dos vídeos).":
        ("First choose the songs folder (library or videos folder).",
         "Primero elige la carpeta de canciones (biblioteca o carpeta de videos)."),
    "Isso não parece um link do YouTube (ex.: https://www.youtube.com/watch?v=…).":
        ("That does not look like a YouTube link (e.g. https://www.youtube.com/watch?v=…).",
         "Eso no parece un enlace de YouTube (ej.: https://www.youtube.com/watch?v=…)."),
    "As músicas selecionadas já têm vídeo. Use “Comprimir vídeo atual” para reduzir o tamanho.":
        ("The selected songs already have a video. Use “Compress current video” to make it smaller.",
         "Las canciones seleccionadas ya tienen video. Usa “Comprimir video actual” para reducir el tamaño."),
    "Baixo e teclado: cada música leva 2 a 3 vezes mais tempo.": ("Bass and keys: each song takes 2 to 3 times longer.",
                                                                 "Bajo y teclado: cada canción tarda de 2 a 3 veces más."),
    "Aplicando o tema…": ("Applying the theme…", "Aplicando el tema…"),
    "<b>Tema salvo</b><br>Há uma tarefa em andamento: o tema novo vale inteiro quando o programa for aberto de novo.":
        ("<b>Theme saved</b><br>A task is running: the new theme fully applies the next time the program opens.",
         "<b>Tema guardado</b><br>Hay una tarea en curso: el tema nuevo se aplica por completo la próxima vez que "
         "se abra el programa."),
    "Tema salvo: ele vale por inteiro quando o programa for aberto de novo.":
        ("Theme saved: it fully applies the next time the program opens.",
         "Tema guardado: se aplica por completo la próxima vez que se abra el programa."),
    "Feche e abra o programa para o tema novo valer em todas as telas.":
        ("Close and reopen the program for the new theme to apply on every screen.",
         "Cierra y abre el programa para que el tema nuevo se aplique en todas las pantallas."),
    "Excluir chart": ("Delete chart", "Eliminar chart"),
    "Modo de simulação: nada foi apagado.": ("Simulation mode: nothing was deleted.", "Modo simulación: no se borró nada."),
    "Digite o anime e escolha uma temporada (romaji, inglês, japonês…)":
        ("Type the anime and choose a season (romaji, English, Japanese…)",
         "Escribe el anime y elige una temporada (romaji, inglés, japonés…)"),
    "Nenhum vídeo grande nesta pasta.": ("No large video in this folder.", "No hay videos grandes en esta carpeta."),
    "Escolha uma pasta de biblioteca que exista.": ("Choose a library folder that exists.",
                                                    "Elige una carpeta de biblioteca que exista."),
    "Dados do programa": ("Program data", "Datos del programa"),
    "Consertar chart": ("Fix chart", "Arreglar chart"),
    "Prévia das alterações": ("Preview of the changes", "Vista previa de los cambios"),
    "Vídeo instalado": ("Video installed", "Video instalado"),
    "Esta música já tem vídeo. Substituir o vídeo?\n\nVocê vê os vídeos encontrados, pode abrir cada um no navegador "
    "e escolher, ou colar um link do YouTube.":
        ("This song already has a video. Replace it?\n\nYou will see the videos found, can open each one in the "
         "browser and choose, or paste a YouTube link.",
         "Esta canción ya tiene video. ¿Reemplazarlo?\n\nVerás los videos encontrados, puedes abrir cada uno en el "
         "navegador y elegir, o pegar un enlace de YouTube."),
    "Baixando vídeo de “{0}”…": ("Downloading video for “{0}”…", "Descargando el video de “{0}”…"),
    "Nenhuma música encontrada com esse texto.": ("No song found with that text.",
                                                  "No se encontró ninguna canción con ese texto."),
    "Todas as músicas desta busca já têm chart: baixe pelo Explorar.":
        ("Every song in this search already has a chart: download it from Explore.",
         "Todas las canciones de esta búsqueda ya tienen chart: descárgalas desde Explorar."),
    "Instalar pacote": ("Install pack", "Instalar paquete"),
    "Chart repetido": ("Duplicate chart", "Chart repetido"),
    "<b>{0}</b><br>Essa chart não tem guitarra jogável no Switch Hero. Procurando outra chart da mesma música…":
        ("<b>{0}</b><br>This chart has no guitar part playable in Switch Hero. Looking for another chart of the same "
         "song…",
         "<b>{0}</b><br>Este chart no tiene guitarra jugable en Switch Hero. Buscando otro chart de la misma "
         "canción…"),
    "<b>{0}</b><br>{1}": ("<b>{0}</b><br>{1}", "<b>{0}</b><br>{1}"),
    "Tarefa": ("Task", "Tarea"),
}
