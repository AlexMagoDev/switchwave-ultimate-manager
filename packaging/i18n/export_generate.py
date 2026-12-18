"""Exportar para o Switch and Gerar Chart (IA). pt: (en, es)."""

T = {
    # Exportar
    "Nova": ("New", "Nueva"),
    "Atualizar": ("Update", "Actualizar"),
    "Igual (pula)": ("Same (skipped)", "Igual (se omite)"),
    "Não exporta": ("Not exported", "No se exporta"),
    "Exportar para o Switch": ("Export to Switch", "Exportar a la Switch"),
    "Primeiro o programa <b>compara</b> a biblioteca do PC com o destino (nada é copiado); depois copia só músicas "
    "novas e arquivos que mudaram. Nada é apagado no destino. As configurações, pontuações e o progresso do jogo "
    "ficam fora da pasta <i>songs</i> e nunca são tocados; os nomes das pastas não mudam, então as pontuações "
    "continuam valendo.":
        ("First the program <b>compares</b> your PC library with the destination (nothing is copied); then it copies "
         "only new songs and files that changed. Nothing is deleted at the destination. The game's settings, scores "
         "and progress live outside the <i>songs</i> folder and are never touched; folder names do not change, so "
         "your scores still count.",
         "Primero el programa <b>compara</b> la biblioteca del PC con el destino (no se copia nada); después copia "
         "solo las canciones nuevas y los archivos que cambiaron. No se borra nada en el destino. Los ajustes, las "
         "puntuaciones y el progreso del juego están fuera de la carpeta <i>songs</i> y nunca se tocan; los nombres "
         "de las carpetas no cambian, así que tus puntuaciones siguen valiendo."),
    "Cartão microSD ou pasta de teste": ("microSD card or test folder", "Tarjeta microSD o carpeta de prueba"),
    "FTP do jogo (Wi-Fi, sem tirar o cartão)": ("The game's FTP (Wi-Fi, without removing the card)",
                                                "FTP del juego (Wi-Fi, sin sacar la tarjeta)"),
    "Clone Hero no PC (pasta Songs)": ("Clone Hero on PC (Songs folder)", "Clone Hero en el PC (carpeta Songs)"),
    "Ex.: E:\\  (o programa acha switch\\switch-hero\\songs)": ("E.g. E:\\  (the program finds switch\\switch-hero\\songs)",
                                                               "Ej.: E:\\  (el programa encuentra switch\\switch-hero\\songs)"),
    "Procurar cartão": ("Find card", "Buscar tarjeta"),
    "No Switch Hero, abra o modo FTP: a tela mostra o endereço. PC e Switch na mesma rede. Por FTP o problema do “bit "
    "de arquivo” não acontece.":
        ("In Switch Hero, open FTP mode: the screen shows the address. PC and Switch on the same network. Over FTP "
         "the “archive bit” problem does not happen.",
         "En Switch Hero, abre el modo FTP: la pantalla muestra la dirección. PC y Switch en la misma red. Por FTP "
         "no ocurre el problema del “bit de archivo”."),
    "Biblioteca completa": ("Whole library", "Biblioteca completa"),
    "Só as selecionadas na Minha biblioteca": ("Only the ones selected in My Library",
                                               "Solo las seleccionadas en Mi biblioteca"),
    "Comparar (simulação)": ("Compare (simulation)", "Comparar (simulación)"),
    "Exportar": ("Export", "Exportar"),
    "Mostrar só o que muda": ("Show only what changes", "Mostrar solo lo que cambia"),
    "Mostrar todas": ("Show all", "Mostrar todas"),
    "Destino:": ("Destination:", "Destino:"),
    "Switch:": ("Switch:", "Switch:"),
    "porta": ("port", "puerto"),
    "O que exportar:": ("What to export:", "Qué exportar:"),
    "Como:": ("How:", "Cómo:"),
    "nenhum cartão encontrado": ("no card found", "no se encontró ninguna tarjeta"),
    "Só as selecionadas na Minha biblioteca ({0})": ("Only the ones selected in My Library ({0})",
                                                     "Solo las seleccionadas en Mi biblioteca ({0})"),
    "<span style='color:{0}'>{1}</span>: {2}": ("<span style='color:{0}'>{1}</span>: {2}",
                                                "<span style='color:{0}'>{1}</span>: {2}"),
    "Música": ("Song", "Canción"),
    "Arquivos a copiar": ("Files to copy", "Archivos a copiar"),
    # Gerar Chart (IA)
    "Guitarra": ("Guitar", "Guitarra"),
    "Geradas pelo programa": ("Made by the program", "Creadas por el programa"),
    "A IA ouve a música e cria as notas para o jogo, quando ninguém fez uma chart dela.":
        ("The AI listens to the song and writes the notes for the game, when nobody has made a chart for it.",
         "La IA escucha la canción y crea las notas para el juego, cuando nadie hizo un chart de ella."),
    "Gera só as dificuldades que faltam; o que já existe não muda e dá para desfazer no Histórico.":
        ("Makes only the missing difficulties; what already exists does not change and you can undo it in History.",
         "Crea solo las dificultades que faltan; lo que ya existe no cambia y se puede deshacer en el Historial."),
    "Quando a música tem o Expert (ou outra dificuldade mais alta) feito por pessoas e faltam as mais fáceis, o "
    "programa gera só as que faltam, com as regras do chartgen (calibradas em 800 charts humanas). O que já existe "
    "não muda; as dificuldades geradas ficam marcadas no song.ini e na lista. Não é a mesma coisa que uma chart "
    "feita por pessoas: teste antes e desfaça no Histórico se não gostar.":
        ("When a song has Expert (or another higher difficulty) made by people and the easier ones are missing, "
         "the program makes only the missing ones, with chartgen's rules (tuned on 800 human charts). What already "
         "exists does not change; the generated difficulties are marked in song.ini and in the list. It is not the "
         "same as a chart made by people: try it first and undo it in History if you do not like it.",
         "Cuando la canción tiene el Experto (u otra dificultad más alta) hecho por personas y faltan las más "
         "fáciles, el programa crea solo las que faltan, con las reglas de chartgen (calibradas con 800 charts "
         "humanos). Lo que ya existe no cambia; las dificultades creadas quedan marcadas en song.ini y en la lista. "
         "No es lo mismo que un chart hecho por personas: pruébalo antes y deshazlo en el Historial si no te gusta."),
    "Prévia": ("Preview", "Vista previa"),
    "Calcula as dificuldades da música selecionada sem gravar nada":
        ("Works out the difficulties of the selected song without saving anything",
         "Calcula las dificultades de la canción seleccionada sin guardar nada"),
    "Completar dificuldades das marcadas": ("Complete difficulties of checked", "Completar dificultades de las marcadas"),
    "Completa as dificuldades que faltam em todas as músicas marcadas na caixinha":
        ("Completes the missing difficulties in every song with its box checked",
         "Completa las dificultades que faltan en todas las canciones marcadas en la casilla"),
    "Marca a caixinha de todas as músicas da lista (como ela está filtrada)":
        ("Checks the box of every song in the list (as currently filtered)",
         "Marca la casilla de todas las canciones de la lista (tal como está filtrada)"),
    "Pasta do chartgen…": ("chartgen folder…", "Carpeta de chartgen…"),
    "Instalar o gerador…": ("Install the chart maker…", "Instalar el creador…"),
    "Baixa uma vez as bibliotecas de IA do gerador (Python e PyTorch para a sua placa ou CPU), sem janelas: o "
    "progresso aparece aqui.":
        ("Downloads the chart maker's AI libraries once (Python and PyTorch for your graphics card or CPU), with no "
         "windows: the progress shows here.",
         "Descarga una sola vez las bibliotecas de IA del creador (Python y PyTorch para tu tarjeta o CPU), sin "
         "ventanas: el progreso aparece aquí."),
    "Onde a música gerada é salva. Na biblioteca ela aparece no jogo.":
        ("Where the generated song is saved. In the library it shows up in the game.",
         "Dónde se guarda la canción creada. En la biblioteca aparece en el juego."),
    "Fora da biblioteca a música não aparece no jogo até você movê-la para lá.":
        ("Outside the library the song does not show up in the game until you move it there.",
         "Fuera de la biblioteca la canción no aparece en el juego hasta que la muevas allí."),
    "Gerar normal (recomendado)": ("Normal (recommended)", "Normal (recomendado)"),
    "Separa a guitarra e o piano da música (melhor transcrição) e transcreve a voz para a\nletra. Demora mais, mas a "
    "chart sai melhor.":
        ("Separates the guitar and piano from the song (better transcription) and transcribes the vocals for the\n"
         "lyrics. It takes longer, but the chart comes out better.",
         "Separa la guitarra y el piano de la canción (mejor transcripción) y transcribe la voz para la\nletra. "
         "Tarda más, pero el chart sale mejor."),
    "Modo rápido (qualidade menor)": ("Fast mode (lower quality)", "Modo rápido (menor calidad)"),
    "Separa os instrumentos com o Demucs (bem mais rápido) e pega a letra só no LRCLIB, sem\ntranscrever a voz. A "
    "chart fica menos refinada.":
        ("Separates the instruments with Demucs (much faster) and takes the lyrics only from LRCLIB, without\n"
         "transcribing the vocals. The chart is less polished.",
         "Separa los instrumentos con Demucs (mucho más rápido) y toma la letra solo de LRCLIB, sin\ntranscribir la "
         "voz. El chart queda menos pulido."),
    "Usar só a CPU": ("CPU only", "Usar solo la CPU"),
    "Sem placa NVIDIA ou AMD preparada o chartgen usa a CPU de qualquer jeito (bem mais lento).":
        ("Without a prepared NVIDIA or AMD card, chartgen uses the CPU anyway (much slower).",
         "Sin una tarjeta NVIDIA o AMD preparada, chartgen usa la CPU de todos modos (mucho más lento)."),
    "Preparar para placa AMD…": ("Set up for AMD card…", "Preparar para tarjeta AMD…"),
    "Instala o PyTorch da AMD (ROCm) num ambiente próprio do chartgen, para gerar na placa em vez da CPU.\nPrecisa do "
    "driver AMD 26.2.2 ou mais novo.":
        ("Installs AMD's PyTorch (ROCm) in chartgen's own environment, to generate on the card instead of the CPU.\n"
         "Needs AMD driver 26.2.2 or newer.",
         "Instala el PyTorch de AMD (ROCm) en un entorno propio de chartgen, para crear en la tarjeta en lugar de la "
         "CPU.\nNecesita el controlador AMD 26.2.2 o más nuevo."),
    "Gerar de um arquivo de áudio no PC": ("Make from an audio file on your PC", "Crear desde un archivo de audio del PC"),
    "Escolha um arquivo de áudio seu (mp3, wav, flac, ogg, m4a…). Ele entra na lista;\nclique duas vezes no nome ou "
    "no artista para mudar como a música será salva.":
        ("Choose one of your audio files (mp3, wav, flac, ogg, m4a…). It goes into the list;\ndouble-click the name or "
         "artist to change how the song will be saved.",
         "Elige un archivo de audio tuyo (mp3, wav, flac, ogg, m4a…). Entra en la lista;\nhaz doble clic en el nombre "
         "o en el artista para cambiar cómo se guardará la canción."),
    "Gerar as marcadas": ("Make checked", "Crear las marcadas"),
    "Gerar de um vídeo do YouTube": ("Make from a YouTube video", "Crear desde un video de YouTube"),
    "Cole o link de qualquer vídeo do YouTube: a chart é gerada do áudio dele.":
        ("Paste the link to any YouTube video: the chart is made from its audio.",
         "Pega el enlace de cualquier video de YouTube: el chart se crea con su audio."),
    "Gerar de áudio do PC": ("Make from PC audio", "Crear desde audio del PC"),
    "Gerar do YouTube": ("Make from YouTube", "Crear desde YouTube"),
    "Na busca só aparecem músicas que não têm chart. Arraste para “Para gerar” ou clique em +; clique duas vezes no "
    "nome para mudar como será salva.":
        ("The search shows only songs that have no chart. Drag them to “To make” or click +; double-click the name "
         "to change how it will be saved.",
         "En la búsqueda solo aparecen canciones sin chart. Arrástralas a “Para crear” o haz clic en +; haz doble "
         "clic en el nombre para cambiar cómo se guardará."),
    "Baixar o vídeo junto": ("Download the video too", "Descargar también el video"),
    "Quando a chart ficar pronta, baixa o vídeo da música.": ("When the chart is ready, downloads the song's video.",
                                                             "Cuando el chart esté listo, descarga el video de la canción."),
    "Gerar também baixo e teclado": ("Also make bass and keys", "Crear también bajo y teclado"),
    "Também cria baixo e teclado, quando a música tem. Demora mais.":
        ("Also makes bass and keys, when the song has them. It takes longer.",
         "También crea bajo y teclado, cuando la canción los tiene. Tarda más."),
    "Antes da primeira vez, instale o gerador (uma vez só).": ("Before the first time, install the chart maker (just once).",
                                                              "Antes de la primera vez, instala el creador (una sola vez)."),
    "Gerar áudio com IA (chartgen)": ("Make from audio with AI (chartgen)", "Crear desde audio con IA (chartgen)"),
    "Completar dificuldades": ("Complete difficulties", "Completar dificultades"),
    "Histórico: geradas por IA": ("History: made by AI", "Historial: creadas con IA"),
    "Filtrar por título ou artista…": ("Filter by title or artist…", "Filtrar por título o artista…"),
    "Cole aqui o link do YouTube e aperte Enter": ("Paste the YouTube link here and press Enter",
                                                   "Pega aquí el enlace de YouTube y pulsa Enter"),
    "Salvar em: {0}": ("Save to: {0}", "Guardar en: {0}"),
    "<span style='color:{0}'>{1}</span>&nbsp; {2}": ("<span style='color:{0}'>{1}</span>&nbsp; {2}",
                                                     "<span style='color:{0}'>{1}</span>&nbsp; {2}"),
    "Gerada em": ("Made on", "Creada el"),
    "Pasta no PC (clique para abrir)": ("Folder on PC (click to open)", "Carpeta en el PC (haz clic para abrir)"),
    "Para gerar": ("To make", "Para crear"),
}
