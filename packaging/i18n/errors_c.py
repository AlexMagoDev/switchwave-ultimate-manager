"""Errors, notices and confirmations of the screens (pieces joined in the code included). pt: (en, es)."""

T = {
    "A internet caiu ou ficou lenta durante o download (tentei 4 vezes). Confira a conexão e tente de novo.":
        ("The internet dropped or got slow during the download (tried 4 times). Check the connection and try again.",
         "Internet se cayó o se puso lenta durante la descarga (lo intenté 4 veces). Revisa la conexión e inténtalo "
         "de nuevo."),
    "Não consegui baixar este vídeo (tentei 4 vezes). Tente de novo em alguns minutos ou escolha outro da lista.":
        ("Could not download this video (tried 4 times). Try again in a few minutes or choose another from the list.",
         "No pude descargar este video (lo intenté 4 veces). Inténtalo en unos minutos o elige otro de la lista."),
    "identificador de vídeo inválido": ("invalid video id", "identificador de video no válido"),
    "abertura sem créditos": ("creditless opening", "opening sin créditos"),
    "vídeo de letra": ("lyric video", "video con letra"),
    "O vídeo não foi baixado": ("The video was not downloaded", "El video no se descargó"),
    "link de vídeo inválido": ("invalid video link", "enlace de video no válido"),
    "A prévia não foi baixada": ("The preview was not downloaded", "La vista previa no se descargó"),
    "repetição longa": ("long loop", "repetición larga"),
    "versão alterada": ("altered version", "versión alterada"),
    "O áudio não foi baixado do YouTube": ("The audio was not downloaded from YouTube", "El audio no se descargó de "
                                                                                       "YouTube"),
    "edição de fã": ("fan edit", "edición de fan"),
    "vídeo de jogo/aula": ("gameplay/lesson video", "video de juego/clase"),
    "Link colado por você": ("Link you pasted", "Enlace que pegaste"),
    "escolhido por você": ("chosen by you", "elegido por ti"),
    "{0} não oferece download": ("{0} offers no download", "{0} no ofrece descarga"),
    "Clone Hero (.chart/.mid em .zip/.rar/.7z, links de Google Drive e outros) e outros jogos":
        ("Clone Hero (.chart/.mid in .zip/.rar/.7z, Google Drive links and others) and other games",
         "Clone Hero (.chart/.mid en .zip/.rar/.7z, enlaces de Google Drive y otros) y otros juegos"),
    "O robots.txt do site proíbe qualquer acesso automático (Disallow: /) e a API não é oficial. Procure no navegador "
    "e instale o arquivo baixado com “Instalar pacote do PC”.":
        ("The site's robots.txt forbids any automatic access (Disallow: /) and the API is not official. Search in the "
         "browser and install the downloaded file with “Install package from PC”.",
         "El robots.txt del sitio prohíbe cualquier acceso automático (Disallow: /) y la API no es oficial. Busca en "
         "el navegador e instala el archivo descargado con “Instalar paquete del PC”."),
    "Arquivos CON/rba de outros jogos; alguns posts têm versão para Clone Hero":
        ("CON/rba files of other games; some posts have a Clone Hero version",
         "Archivos CON/rba de otros juegos; algunos posts tienen versión para Clone Hero"),
    "Blog sem API de busca pública. Arquivos CON não abrem no Switch Hero; use só versões em "
    "notes.mid/notes.chart + song.ini.":
        ("Blog without a public search API. CON files do not open in Switch Hero; use only "
         "notes.mid/notes.chart + song.ini versions.",
         "Blog sin API de búsqueda pública. Los archivos CON no abren en Switch Hero; usa solo "
         "versiones en notes.mid/notes.chart + song.ini."),
    "identificador inválido": ("invalid id", "identificador no válido"),
    "Índice comunitário de charts de Clone Hero (enchor.us). Busca e download oficiais via API.":
        ("Community index of Clone Hero charts (enchor.us). Official search and download through the API.",
         "Índice comunitario de charts de Clone Hero (enchor.us). Búsqueda y descarga oficiales por API."),
    "Arquivo grande demais ({0} MB)": ("File too big ({0} MB)", "Archivo demasiado grande ({0} MB)"),
    "Arquivo grande demais": ("File too big", "Archivo demasiado grande"),
    "Somente HTTPS é permitido": ("Only HTTPS is allowed", "Solo se permite HTTPS"),
    "O servidor respondeu com erro {0}": ("The server answered with error {0}", "El servidor respondió con error {0}"),
    "Sem conexão com o servidor ({0})": ("No connection to the server ({0})", "Sin conexión con el servidor ({0})"),
    "O servidor demorou demais para responder": ("The server took too long to answer",
                                                 "El servidor tardó demasiado en responder"),
    "Resposta inesperada do servidor": ("Unexpected answer from the server", "Respuesta inesperada del servidor"),
    "Músicas que você já tem instaladas.": ("Songs you already have installed.", "Canciones que ya tienes instaladas."),
    "Também chamado: ": ("Also called: ", "También llamado: "),
    "Clique para ver as aberturas e encerramentos.": ("Click to see the openings and endings.",
                                                      "Haz clic para ver los openings y endings."),
    "Só Full (completa)": ("Full only", "Solo Full (completa)"),
    "Só TV Size (curta)": ("TV Size only (short)", "Solo TV Size (corta)"),
    "Episódios: {0}": ("Episodes: {0}", "Episodios: {0}"),
    "Clique na música para ver a chart e instalar": ("Click the song to see the chart and install",
                                                     "Haz clic en la canción para ver el chart e instalar"),
    "<br><span style='color:{0}'>Nenhuma fonte respondeu agora; tente de novo em alguns minutos ou adicione a música "
    "abaixo.</span>":
        ("<br><span style='color:{0}'>No source answered right now; try again in a few minutes or add the song "
         "below.</span>",
         "<br><span style='color:{0}'>Ninguna fuente respondió ahora; inténtalo en unos minutos o agrega la canción "
         "abajo.</span>"),
    "Adicionada por você": ("Added by you", "Agregada por ti"),
    "{0} músicas encontradas": ("{0} songs found", "{0} canciones encontradas"),
    "{0} músicas no álbum": ("{0} songs in the album", "{0} canciones en el álbum"),
    "Álbum — {0}{1}": ("Album — {0}{1}", "Álbum — {0}{1}"),
    " de {0}?\n\nO pacote é baixado para uma pasta temporária, conferido com as regras do Switch Hero e copiado para "
    "uma pasta NOVA na biblioteca; nenhuma pasta existente é alterada. Programas ou scripts dentro do pacote nunca são "
    "copiados nem executados.\nA instalação pode ser desfeita em “Histórico e restauração”.":
        (" by {0}?\n\nThe package is downloaded to a temporary folder, checked against Switch Hero's rules and copied "
         "to a NEW folder in the library; no existing folder is changed. Programs or scripts inside the package are "
         "never copied or run.\nThe install can be undone in “History and restore”.",
         " de {0}?\n\nEl paquete se descarga en una carpeta temporal, se revisa con las reglas de Switch Hero y se "
         "copia a una carpeta NUEVA en la biblioteca; no se cambia ninguna carpeta existente. Los programas o scripts "
         "dentro del paquete nunca se copian ni se ejecutan.\nLa instalación se puede deshacer en “Historial y "
         "restauración”."),
    "\n\nO vídeo de fundo não é baixado agora: ele será adicionado depois, já comprimido.":
        ("\n\nThe background video is not downloaded now: it will be added later, already compressed.",
         "\n\nEl video de fondo no se descarga ahora: se agregará después, ya comprimido."),
    "\n\nModo de simulação ligado: o pacote é baixado e conferido, mas nada é gravado na biblioteca.":
        ("\n\nSimulation mode on: the package is downloaded and checked, but nothing is saved to the library.",
         "\n\nModo de simulación activado: el paquete se descarga y se revisa, pero no se guarda nada en la "
         "biblioteca."),
    "Instalar as músicas de “{0}”?\n\nO pacote é aberto em uma pasta temporária; programas e scripts não são "
    "extraídos nem executados. Cada música é conferida com as regras do Switch Hero e vai para uma pasta NOVA; charts "
    "que já estão na biblioteca são puladas. Vídeos ficam para depois, comprimidos. Tudo pode ser desfeito em "
    "“Histórico e restauração”.":
        ("Install the songs of “{0}”?\n\nThe package is opened in a temporary folder; programs and scripts are not "
         "extracted or run. Each song is checked against Switch Hero's rules and goes to a NEW folder; charts already "
         "in the library are skipped. Videos come later, compressed. Everything can be undone in “History and "
         "restore”.",
         "¿Instalar las canciones de “{0}”?\n\nEl paquete se abre en una carpeta temporal; los programas y scripts no "
         "se extraen ni se ejecutan. Cada canción se revisa con las reglas de Switch Hero y va a una carpeta NUEVA; "
         "los charts que ya están en la biblioteca se omiten. Los videos quedan para después, comprimidos. Todo se "
         "puede deshacer en “Historial y restauración”."),
    "\n\nModo de simulação ligado: nada é gravado na biblioteca.": ("\n\nSimulation mode on: nothing is saved to the "
                                                                    "library.",
                                                                    "\n\nModo de simulación activado: no se guarda "
                                                                    "nada en la biblioteca."),
    "{0} de {1} música(s) ": ("{0} of {1} song(s) ", "{0} de {1} canción(es) "),
    "seriam instaladas (simulação).": ("would be installed (simulation).", "se instalarían (simulación)."),
    "Este mesmo chart já está na biblioteca, na pasta “{0}”.\n\nInstalar outra cópia mesmo assim? (Ela ficaria em "
    "uma pasta separada; nada é apagado.)":
        ("This same chart is already in the library, in the folder “{0}”.\n\nInstall another copy anyway? (It would "
         "go to a separate folder; nothing is deleted.)",
         "Este mismo chart ya está en la biblioteca, en la carpeta “{0}”.\n\n¿Instalar otra copia de todos modos? "
         "(Quedaría en una carpeta aparte; no se borra nada.)"),
    " na pasta “{0}”.": (" in the folder “{0}”.", " en la carpeta “{0}”."),
    "Não copiados:": ("Not copied:", "No copiados:"),
    "Tudo pronto: terminei os downloads e instalações que você pediu.": ("All done: I finished the downloads and "
                                                                         "installs you asked for.",
                                                                         "Todo listo: terminé las descargas e "
                                                                         "instalaciones que pediste."),
    "Cancelada pelo usuário": ("Cancelled by the user", "Cancelada por el usuario"),
    " ({0} itens que não são músicas ignorados)": (" ({0} items that are not songs skipped)",
                                                   " ({0} elementos que no son canciones omitidos)"),
    " (as 100 primeiras músicas)": (" (the first 100 songs)", " (las 100 primeras canciones)"),
    "{0}\n\nDestino: {1}\n\nNada é apagado. Arquivos substituídos no destino ganham antes uma cópia de segurança no PC. "
    "Se o cartão sair ou o Wi-Fi cair, a exportação para sem deixar arquivo pela metade com nome final; é só exportar "
    "de novo para continuar.":
        ("{0}\n\nDestination: {1}\n\nNothing is deleted. Files replaced at the destination are first backed up on "
         "the PC. If the card is removed or the Wi-Fi drops, the export stops without leaving half a file with its "
         "final name; just export again to continue.",
         "{0}\n\nDestino: {1}\n\nNo se borra nada. Los archivos reemplazados en el destino reciben antes una copia de "
         "seguridad en el PC. Si la tarjeta se quita o el Wi-Fi se cae, la exportación se detiene sin dejar archivos "
         "a medias con nombre final; basta con exportar de nuevo para continuar."),
    "\n\nModo de simulação: nada será copiado; só o relatório.": ("\n\nSimulation mode: nothing will be copied; only "
                                                                  "the report.",
                                                                  "\n\nModo de simulación: no se copiará nada; solo "
                                                                  "el informe."),
    "Simulação concluída": ("Simulation finished", "Simulación terminada"),
    "Exportação interrompida": ("Export stopped", "Exportación interrumpida"),
    "Exportação cancelada": ("Export cancelled", "Exportación cancelada"),
    "Exportação concluída": ("Export finished", "Exportación terminada"),
    "{0}: {1} arquivos de {2} músicas copiados.": ("{0}: {1} files of {2} songs copied.",
                                                   "{0}: {1} archivos de {2} canciones copiados."),
    " {0} com falha.": (" {0} failed.", " {0} con fallo."),
    ". Relatório salvo em {0}.": (". Report saved in {0}.", ". Informe guardado en {0}."),
    " Baixa o Python e o PyTorch certo para este PC ({0}), sem abrir janelas: o progresso aparece aqui. Pode levar "
    "alguns minutos.":
        (" Downloads Python and the right PyTorch for this PC ({0}), without opening windows: progress shows here. It "
         "may take a few minutes.",
         " Descarga Python y el PyTorch adecuado para este PC ({0}), sin abrir ventanas: el progreso aparece aquí. "
         "Puede tardar unos minutos."),
    "só CPU": ("CPU only", "solo CPU"),
    "placa NVIDIA, AMD recente ou CPU, conforme o que houver": ("NVIDIA card, recent AMD or CPU, whichever there is",
                                                                "tarjeta NVIDIA, AMD reciente o CPU, según lo que haya"),
    "Vem do GitHub oficial do projeto e fica só na pasta deste programa": ("Comes from the project's official GitHub "
                                                                           "and stays in this program's folder only",
                                                                           "Viene del GitHub oficial del proyecto y "
                                                                           "queda solo en la carpeta de este "
                                                                           "programa"),
    "{0} não foi instalado: {1}": ("{0} was not installed: {1}", "{0} no se instaló: {1}"),
    "\n\nFalta espaço no disco: o gerador precisa de cerca de 5,5 GB livres (3 GB na instalação e mais 2,5 GB no "
    "primeiro uso).":
        ("\n\nNot enough disk space: the chart maker needs about 5.5 GB free (3 GB to install and 2.5 GB more on first "
         "use).",
         "\n\nFalta espacio en el disco: el creador necesita unos 5,5 GB libres (3 GB en la instalación y 2,5 GB más "
         "en el primer uso)."),
    "Preparando a placa de vídeo…": ("Preparing the graphics card…", "Preparando la tarjeta de video…"),
    "A placa AMD não foi preparada: {0}": ("The AMD card was not prepared: {0}", "La tarjeta AMD no se preparó: {0}"),
    "Não gerar nada": ("Make nothing", "No crear nada"),
    "Áudio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a)": ("Audio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a)",
                                                      "Audio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a)"),
    "Gerar a chart de “{0}{1}” com IA?\n\n": ("Make the chart of “{0}{1}” with AI?\n\n",
                                             "¿Crear el chart de “{0}{1}” con IA?\n\n"),
    " Nada da sua biblioteca é apagado.": (" Nothing in your library is deleted.", " No se borra nada de tu biblioteca."),
    "\n\nModo de simulação: a chart é gerada e conferida, mas não é instalada.": ("\n\nSimulation mode: the chart is "
                                                                                  "made and checked, but not "
                                                                                  "installed.",
                                                                                  "\n\nModo de simulación: el chart se "
                                                                                  "crea y se revisa, pero no se "
                                                                                  "instala."),
    "\n\nDepois, as outras {0} músicas da lista são geradas sozinhas, uma por vez.":
        ("\n\nAfter that, the other {0} songs in the list are made on their own, one at a time.",
         "\n\nDespués, las otras {0} canciones de la lista se crean solas, una por vez."),
    "Gerando a chart de “{0}{1}”. ": ("Making the chart of “{0}{1}”. ", "Creando el chart de “{0}{1}”. "),
    "\nO vídeo vai ser baixado agora (Vídeos e Compressão).": ("\nThe video will be downloaded now (Music Videos).",
                                                               "\nEl video se descargará ahora (Videos y "
                                                               "compresión)."),
    "A chart gerada não foi instalada: {0}": ("The made chart was not installed: {0}",
                                              "El chart creado no se instaló: {0}"),
    " Gerando a próxima da lista…": (" Making the next one in the list…", " Creando la siguiente de la lista…"),
    "<b>Achei o áudio oficial de “{0}”.</b> Confira ouvindo a prévia e clique em <b>Usar este áudio</b>.":
        ("<b>Found the official audio of “{0}”.</b> Check it by listening to the preview and click <b>Use this "
         "audio</b>.",
         "<b>Encontré el audio oficial de “{0}”.</b> Revísalo escuchando la vista previa y haz clic en <b>Usar este "
         "audio</b>."),
    "<b>Não achei um áudio que seja com certeza “{0}”.</b> Estes têm o título parecido: selecione um, ouça a prévia "
    "de 30 s e use o que for a música certa.":
        ("<b>Did not find an audio that is surely “{0}”.</b> These have a similar title: select one, listen to the "
         "30 s preview and use the one that is the right song.",
         "<b>No encontré un audio que sea seguro “{0}”.</b> Estos tienen un título parecido: selecciona uno, escucha "
         "la vista previa de 30 s y usa el que sea la canción correcta."),
    "<b>Nada encontrado no YouTube para “{0}”.</b> Cole o link do vídeo certo abaixo ou escolha um arquivo seu.":
        ("<b>Nothing found on YouTube for “{0}”.</b> Paste the right video's link below or choose a file of your own.",
         "<b>No se encontró nada en YouTube para “{0}”.</b> Pega abajo el enlace del video correcto o elige un "
         "archivo tuyo."),
    "Usar este áudio": ("Use this audio", "Usar este audio"),
    "Usar e começar a gerar": ("Use and start making", "Usar y empezar a crear"),
    "Usar e ir para a próxima": ("Use and go to the next", "Usar e ir a la siguiente"),
    "Procurando chart de pessoas e o áudio no YouTube…": ("Looking for a human chart and the audio on YouTube…",
                                                          "Buscando un chart de personas y el audio en YouTube…"),
    "Procurando o áudio oficial no YouTube…": ("Looking for the official audio on YouTube…",
                                               "Buscando el audio oficial en YouTube…"),
    "Áudio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a *.aac *.wma *.aiff *.aif *.webm *.mka);;Todos os arquivos (*)":
        ("Audio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a *.aac *.wma *.aiff *.aif *.webm *.mka);;All files (*)",
         "Audio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a *.aac *.wma *.aiff *.aif *.webm *.mka);;Todos los archivos "
         "(*)"),
    "Música do YouTube": ("YouTube song", "Canción de YouTube"),
    "Conferindo {0} de {1}": ("Checking {0} of {1}", "Comprobando {0} de {1}"),
    "Gerando as dificuldades que faltam em {0} música{1}…": ("Making the missing difficulties in {0} song{1}…",
                                                            "Creando las dificultades que faltan en {0} "
                                                            "canción(es)…"),
    " (modo de simulação)": (" (simulation mode)", " (modo de simulación)"),
    "Simulação: ": ("Simulation: ", "Simulación: "),
    "Anime: {0} ({1} músicas)": ("Anime: {0} ({1} songs)", "Anime: {0} ({1} canciones)"),
    "Músicas relacionadas a: <b>": ("Songs related to: <b>", "Canciones relacionadas con: <b>"),
    "Ignorar já instaladas": ("Skip already installed", "Omitir ya instaladas"),
    "\n\nRelatório completo abaixo e na Central de tarefas.": ("\n\nFull report below and in Downloads.",
                                                               "\n\nInforme completo abajo y en Descargas."),
    "Instalar {0} música(s) na biblioteca?\n\nCada uma é baixada sem vídeo, conferida com as regras do Switch Hero e "
    "copiada para uma pasta nova. Programas ou scripts nunca são copiados. Se uma falhar, as outras continuam. Tudo "
    "pode ser desfeito em “Histórico e restauração”.":
        ("Install {0} song(s) in the library?\n\nEach one is downloaded without video, checked against Switch Hero's "
         "rules and copied to a new folder. Programs or scripts are never copied. If one fails, the others go on. "
         "Everything can be undone in “History and restore”.",
         "¿Instalar {0} canción(es) en la biblioteca?\n\nCada una se descarga sin video, se revisa con las reglas de "
         "Switch Hero y se copia a una carpeta nueva. Los programas o scripts nunca se copian. Si una falla, las demás "
         "siguen. Todo se puede deshacer en “Historial y restauración”."),
    "\n\nDepois de cada instalação o videoclipe é procurado e aplicado só quando é claramente o da música e sincroniza "
    "com o áudio ({0}); senão fica para escolher na Central de vídeos.":
        ("\n\nAfter each install the music video is searched for and applied only when it is clearly the song's and "
         "syncs with the audio ({0}); otherwise it is left for you to choose in Music Videos.",
         "\n\nDespués de cada instalación se busca el videoclip y se aplica solo cuando es claramente el de la canción "
         "y se sincroniza con el audio ({0}); si no, queda para elegir en Videos."),
    "\n\nSe o chart vier sem letra, a letra sincronizada é procurada no LRCLIB e gravada no chart (em romaji/pinyin "
    "quando é japonês ou chinês).":
        ("\n\nIf the chart has no lyrics, synced lyrics are looked for on LRCLIB and saved into the chart (in "
         "romaji/pinyin for Japanese or Chinese).",
         "\n\nSi el chart viene sin letra, se busca la letra sincronizada en LRCLIB y se guarda en el chart (en "
         "romaji/pinyin si es japonés o chino)."),
    "\n\nModo de simulação ligado: nada será gravado na biblioteca.": ("\n\nSimulation mode on: nothing will be saved "
                                                                       "to the library.",
                                                                       "\n\nModo de simulación activado: no se "
                                                                       "guardará nada en la biblioteca."),
    "fonte sem download": ("source without download", "fuente sin descarga"),
    "Simulação: o vídeo seria procurado depois da instalação": ("Simulation: the video would be searched for after the "
                                                                "install",
                                                                "Simulación: el video se buscaría después de la "
                                                                "instalación"),
    "Simulação: a letra seria procurada depois da instalação": ("Simulation: the lyrics would be searched for after the "
                                                                "install",
                                                                "Simulación: la letra se buscaría después de la "
                                                                "instalación"),
    "O mesmo chart já está na biblioteca": ("The same chart is already in the library",
                                            "El mismo chart ya está en la biblioteca"),
    "O chart já tem letra (preservada)": ("The chart already has lyrics (kept)", "El chart ya tiene letra (conservada)"),
    "Letra não adicionada: {0}": ("Lyrics not added: {0}", "Letra no agregada: {0}"),
    "{0} palavras em {1} frases, {2}, romanização {3}": ("{0} words in {1} lines, {2}, romanization {3}",
                                                         "{0} palabras en {1} frases, {2}, romanización {3}"),
    "Simulação: a letra seria adicionada ({0})": ("Simulation: the lyrics would be added ({0})",
                                                  "Simulación: la letra se agregaría ({0})"),
    "Baixando a letra de {0} música{1}…": ("Downloading the lyrics of {0} song{1}…",
                                           "Descargando la letra de {0} canción(es)…"),
    "{0} de {1} música(s) com letra adicionada.\n\n": ("{0} of {1} song(s) with lyrics added.\n\n",
                                                        "{0} de {1} canción(es) con letra agregada.\n\n"),
    "Letra excluída": ("Lyrics deleted", "Letra eliminada"),
    "Letra excluída de {0} música(s).": ("Lyrics deleted from {0} song(s).", "Letra eliminada de {0} canción(es)."),
    "Simulação: nada foi apagado.": ("Simulation: nothing was deleted.", "Simulación: no se borró nada."),
    "Simulação: seria aplicado ({0}, {1}p). ": ("Simulation: would be applied ({0}, {1}p). ",
                                               "Simulación: se aplicaría ({0}, {1}p). "),
    "Vídeo aplicado ({0}, {1}p). ": ("Video applied ({0}, {1}p). ", "Video aplicado ({0}, {1}p). "),
    "Nenhum vídeo encontrado": ("No video found", "No se encontró ningún video"),
    "Não aplicado: sincronização {0} — o vídeo pode ser de outra versão. Veja os vídeos encontrados e escolha um.":
        ("Not applied: sync {0} — the video may be another version. See the videos found and choose one.",
         "No aplicado: sincronización {0} — el video puede ser de otra versión. Mira los videos encontrados y elige "
         "uno."),
    "Vídeo: {0}": ("Video: {0}", "Video: {0}"),
    "Vídeo não aplicado: nenhum vídeo claramente certo": ("Video not applied: no clearly right video",
                                                          "Video no aplicado: ningún video claramente correcto"),
    "Vídeo não aplicado: nenhum vídeo claramente certo; escolha na Central de vídeos":
        ("Video not applied: no clearly right video; choose one in Music Videos",
         "Video no aplicado: ningún video claramente correcto; elige uno en Videos"),
    "; escolha na Central de vídeos": ("; choose one in Music Videos", "; elige uno en Videos"),
    "Vídeo falhou: {0}": ("Video failed: {0}", "El video falló: {0}"),
    "Baixando vídeo de {0} música{1}…": ("Downloading the video of {0} song{1}…", "Descargando el video de {0} "
                                                                                 "canción(es)…"),
    " (modo de simulação: nada será gravado)": (" (simulation mode: nothing will be saved)",
                                                " (modo de simulación: no se guardará nada)"),
    "Criar 3 amostras de “{0}” (360p, 480p e 720p)?\n\nCada uma vira uma música separada na biblioteca, com o nome "
    "marcado “[amostra …]”:\n{1}\n\nA música original não muda. Toque as três no console, escolha a qualidade e "
    "depois restaure este lote no Histórico para apagar as amostras.":
        ("Create 3 samples of “{0}” (360p, 480p and 720p)?\n\nEach one becomes a separate song in the library, named "
         "“[amostra …]”:\n{1}\n\nThe original song does not change. Play the three on the console, choose the "
         "quality and then restore this batch in History to delete the samples.",
         "¿Crear 3 muestras de “{0}” (360p, 480p y 720p)?\n\nCada una se vuelve una canción aparte en la biblioteca, "
         "con el nombre marcado “[amostra …]”:\n{1}\n\nLa canción original no cambia. Toca las tres en la consola, "
         "elige la calidad y después restaura este lote en Historial para borrar las muestras."),
    " O vídeo de origem tem menos que {0}p, então as amostras maiores não ficam melhores (nunca ampliamos).":
        (" The source video is below {0}p, so the bigger samples do not look better (we never upscale).",
         " El video de origen tiene menos de {0}p, así que las muestras mayores no se ven mejor (nunca ampliamos)."),
    "Simulação: seriam criadas": ("Simulation: would be created", "Simulación: se crearían"),
    "economia de {0}": ("saving {0}", "ahorro de {0}"),
    "Converter {0} vídeo{1} para {2}?\n\n{3} → cerca de {4} ({5})": ("Convert {0} video{1} to {2}?\n\n{3} → about {4} "
                                                                      "({5})",
                                                                      "¿Convertir {0} video(s) a {2}?\n\n{3} → unos "
                                                                      "{4} ({5})"),
    "Não aplicado: o vídeo atual já é menor que o comprimido": ("Not applied: the current video is already smaller "
                                                                "than the compressed one",
                                                                "No aplicado: el video actual ya es más pequeño que "
                                                                "el comprimido"),
    "Comprimir vídeo: {0}": ("Compress video: {0}", "Comprimir video: {0}"),
    "{0} vídeo(s) comprimido(s): {1} → {2}, economia de {3}.": ("{0} video(s) compressed: {1} → {2}, saving {3}.",
                                                                "{0} video(s) comprimido(s): {1} → {2}, ahorro de "
                                                                "{3}."),
    "\n{0} já eram menores e ficaram como estavam.": ("\n{0} were already smaller and stayed as they were.",
                                                     "\n{0} ya eran más pequeños y quedaron como estaban."),
    "\n{0} falharam (veja a coluna Situação).": ("\n{0} failed (see the Status column).",
                                                 "\n{0} fallaron (mira la columna Situación)."),
    "Simulação — nada foi gravado.\n": ("Simulation — nothing was saved.\n", "Simulación — no se guardó nada.\n"),
    "Escolher pasta": ("Choose folder", "Elegir carpeta"),
    "A ajuda não foi encontrada. Escreva para alexmagodev@gmail.com.": ("The help was not found. Write to "
                                                                        "alexmagodev@gmail.com.",
                                                                        "No se encontró la ayuda. Escribe a "
                                                                        "alexmagodev@gmail.com."),
    "<span style='font-size:17px; font-weight:700; color:#FCA5A5'>Sem prévia</span><br><span style='font-size:15px'>"
    "{0} não tem prévia de 30 s disponível":
        ("<span style='font-size:17px; font-weight:700; color:#FCA5A5'>No preview</span><br><span "
         "style='font-size:15px'>{0} has no 30 s preview available",
         "<span style='font-size:17px; font-weight:700; color:#FCA5A5'>Sin vista previa</span><br><span "
         "style='font-size:15px'>{0} no tiene vista previa de 30 s disponible"),
    ": indo para a próxima da lista.": (": going to the next one in the list.", ": pasando a la siguiente de la lista."),
    "A pasta não existe mais.": ("The folder no longer exists.", "La carpeta ya no existe."),
    "Excluir o chart “{0}”?\n\nA pasta inteira vai ser apagada do disco: chart, áudio, vídeo e letra.\n\nIsto NÃO "
    "pode ser desfeito.":
        ("Delete the chart “{0}”?\n\nThe whole folder will be deleted from the disk: chart, audio, video and "
         "lyrics.\n\nThis CANNOT be undone.",
         "¿Eliminar el chart “{0}”?\n\nLa carpeta entera se borrará del disco: chart, audio, video y letra.\n\nEsto NO "
         "se puede deshacer."),
    "com letra": ("with lyrics", "con letra"),
    "com vídeo": ("with video", "con video"),
    "Não instalada": ("Not installed", "No instalada"),
    " · {0}% de confiança": (" · {0}% confidence", " · {0}% de confianza"),
    "{0}% de confiança": ("{0}% confidence", "{0}% de confianza"),
    "Procurar charts desta música": ("Look for charts of this song", "Buscar charts de esta canción"),
    "Sem chart na biblioteca": ("No chart in the library", "Sin chart en la biblioteca"),
    "Ouvir prévia (30 s)": ("Listen to preview (30 s)", "Escuchar vista previa (30 s)"),
    "Uma tarefa por vez; ela continua enquanto você navega pelo programa.": ("One task at a time; it keeps going while "
                                                                             "you move around the program.",
                                                                             "Una tarea a la vez; sigue mientras "
                                                                             "navegas por el programa."),
    "Copia só o que é novo ou mudou. Nada é apagado no destino e as pontuações do jogo não são tocadas.":
        ("Copies only what is new or changed. Nothing is deleted at the destination and the game's scores are not "
         "touched.",
         "Copia solo lo nuevo o lo que cambió. No se borra nada en el destino y las puntuaciones del juego no se "
         "tocan."),
    "Programas gratuitos que algumas funções usam. O que faltar é baixado do site oficial e instalado com um clique, "
    "só para o SwitchWave.":
        ("Free programs some features use. Whatever is missing is downloaded from the official site and installed "
         "with one click, just for SwitchWave.",
         "Programas gratuitos que usan algunas funciones. Lo que falte se descarga del sitio oficial y se instala con "
         "un clic, solo para SwitchWave."),
    "Tudo o que o programa altera fica aqui, com backup. Restaurar devolve os arquivos como eram.":
        ("Everything the program changes stays here, with a backup. Restoring puts the files back as they were.",
         "Todo lo que el programa cambia queda aquí, con copia de seguridad. Restaurar devuelve los archivos como "
         "estaban."),
    "Capas que faltavam": ("Missing covers", "Portadas que faltaban"),
    "Capa de {0}": ("Cover of {0}", "Portada de {0}"),
    "não é imagem": ("not an image", "no es una imagen"),
    "e a última cópia boa foi recuperada": ("and the last good copy was recovered", "y se recuperó la última copia "
                                                                                    "buena"),
    "e um novo foi criado": ("and a new one was created", "y se creó uno nuevo"),
    "{0}\n\n{1}\n\nBackup antes; pode ser desfeito no Histórico.": ("{0}\n\n{1}\n\nBacked up first; can be undone in "
                                                                     "History.",
                                                                     "{0}\n\n{1}\n\nCopia de seguridad antes; se "
                                                                     "puede deshacer en Historial."),
    "\n\nModo de simulação: nada será gravado.": ("\n\nSimulation mode: nothing will be saved.",
                                                  "\n\nModo de simulación: no se guardará nada."),
    "Títulos legíveis no jogo ({0} músicas)": ("Titles readable in the game ({0} songs)",
                                               "Títulos legibles en el juego ({0} canciones)"),
    "Falharam (arquivo original intacto):": ("Failed (original file untouched):", "Fallaron (archivo original intacto):"),
    "Baixando vídeo…": ("Downloading video…", "Descargando video…"),
    "<b>Não achei com certeza o clipe de “{0}”.</b>": ("<b>Could not be sure which is the music video of “{0}”.</b>",
                                                      "<b>No encontré con seguridad el videoclip de “{0}”.</b>"),
    " Escolha um dos vídeos parecidos à direita ou cole o link do YouTube no campo.":
        (" Choose one of the similar videos on the right or paste the YouTube link in the field.",
         " Elige uno de los videos parecidos a la derecha o pega el enlace de YouTube en el campo."),
    "Trilha sonora de <b>{0}</b> (MusicBrainz): {1} músicas": ("Soundtrack of <b>{0}</b> (MusicBrainz): {1} songs",
                                                               "Banda sonora de <b>{0}</b> (MusicBrainz): {1} "
                                                               "canciones"),
    "Nenhuma trilha sonora encontrada para <b>{0}</b>.": ("No soundtrack found for <b>{0}</b>.",
                                                          "No se encontró banda sonora para <b>{0}</b>."),
    "Procura terminada: {0} de {1} com chart online.": ("Search finished: {0} of {1} with an online chart.",
                                                        "Búsqueda terminada: {0} de {1} con chart en línea."),
    "Nenhuma das marcadas tem chart online: dá para gerar com IA.": ("None of the checked has an online chart: they "
                                                                     "can be made with AI.",
                                                                     "Ninguna de las marcadas tiene chart en línea: se "
                                                                     "pueden crear con IA."),
    "o nome no jogo ainda tem caracteres que o jogo não mostra (ou está vazio)": ("the name in the game still has "
                                                                                  "characters the game does not show "
                                                                                  "(or is empty)",
                                                                                  "el nombre en el juego aún tiene "
                                                                                  "caracteres que el juego no muestra "
                                                                                  "(o está vacío)"),
    "<p><b>Modo de simulação ligado:</b> nada será gravado.</p>": ("<p><b>Simulation mode on:</b> nothing will be "
                                                                   "saved.</p>",
                                                                   "<p><b>Modo de simulación activado:</b> no se "
                                                                   "guardará nada.</p>"),
    "<p>Será feito backup de cada arquivo antes da alteração; tudo pode ser desfeito em <i>Histórico e "
    "restauração</i>. Só o song.ini é alterado; pastas não são renomeadas.</p>":
        ("<p>Each file is backed up before the change; everything can be undone in <i>History and restore</i>. Only "
         "song.ini changes; folders are not renamed.</p>",
         "<p>Se hará copia de seguridad de cada archivo antes del cambio; todo se puede deshacer en <i>Historial y "
         "restauración</i>. Solo cambia el song.ini; las carpetas no se renombran.</p>"),
    "<p>{0} música(s) não têm song.ini: um novo será criado.</p>": ("<p>{0} song(s) have no song.ini: a new one will "
                                                                    "be created.</p>",
                                                                    "<p>{0} canción(es) no tienen song.ini: se creará "
                                                                    "uno nuevo.</p>"),
    "<table cellpadding=4><tr><th align=left>Música</th><th align=left>Campo</th><th align=left>Atual</th><th "
    "align=left>Novo</th></tr>":
        ("<table cellpadding=4><tr><th align=left>Song</th><th align=left>Field</th><th align=left>Current</th><th "
         "align=left>New</th></tr>",
         "<table cellpadding=4><tr><th align=left>Canción</th><th align=left>Campo</th><th align=left>Actual</th><th "
         "align=left>Nuevo</th></tr>"),
    "Endereço mostrado no jogo, ex.: ": ("Address shown in the game, e.g. ", "Dirección que muestra el juego, ej.: "),
    "'>Prévia: nada foi gravado.</span>": ("'>Preview: nothing was saved.</span>", "'>Vista previa: no se guardó "
                                                                                   "nada.</span>"),
    "Usa a sua placa de vídeo ({0}): rápido.": ("Uses your graphics card ({0}): fast.",
                                                "Usa tu tarjeta de video ({0}): rápido."),
    "Usa o processador por enquanto. “Preparar para placa AMD” deixa bem mais rápido ({0}).":
        ("Uses the processor for now. “Prepare for AMD card” makes it much faster ({0}).",
         "Usa el procesador por ahora. “Preparar para tarjeta AMD” lo hace mucho más rápido ({0})."),
    "Usa o processador: a sua placa ({0}) não é aceita pela IA no Windows. Fica mais lento.":
        ("Uses the processor: your card ({0}) is not supported by the AI on Windows. It is slower.",
         "Usa el procesador: tu tarjeta ({0}) no es compatible con la IA en Windows. Es más lento."),
    "Usa o processador (nenhuma placa de vídeo compatível): fica mais lento.": ("Uses the processor (no compatible "
                                                                               "graphics card): it is slower.",
                                                                               "Usa el procesador (ninguna tarjeta de "
                                                                               "video compatible): es más lento."),
    "Não voltaram:\n": ("Not restored:\n", "No se restauraron:\n"),
    "<p>Escolha uma linha para ver os arquivos mudados.</p>": ("<p>Choose a row to see the changed files.</p>",
                                                               "<p>Elige una fila para ver los archivos cambiados.</p>"),
    "<p>Nenhuma alteração feita ainda.</p>": ("<p>No change made yet.</p>", "<p>Todavía no se hizo ningún cambio.</p>"),
    "Gênero do song.ini com “anime”, J-Rock, J-Pop ou outro gênero japonês (J-…), ou álbum com “anime”":
        ("song.ini genre with “anime”, J-Rock, J-Pop or another Japanese genre (J-…), or an album with “anime”",
         "Género del song.ini con “anime”, J-Rock, J-Pop u otro género japonés (J-…), o álbum con “anime”"),
    "Gênero do song.ini com rock, metal, punk, grunge ou hardcore": ("song.ini genre with rock, metal, punk, grunge or "
                                                                     "hardcore",
                                                                     "Género del song.ini con rock, metal, punk, "
                                                                     "grunge o hardcore"),
    "Gênero do song.ini com pop (exceto J-Pop, que conta como Anime)": ("song.ini genre with pop (except J-Pop, which "
                                                                        "counts as Anime)",
                                                                        "Género del song.ini con pop (excepto J-Pop, "
                                                                        "que cuenta como Anime)"),
    "O jogo rejeita esta música (veja o diagnóstico)": ("The game rejects this song (see the health check)",
                                                        "El juego rechaza esta canción (mira el diagnóstico)"),
    "Pronta para jogar": ("Ready to play", "Lista para jugar"),
    "Os demais gêneros e as músicas sem gênero no song.ini": ("The other genres and songs without a genre in song.ini",
                                                              "Los demás géneros y las canciones sin género en el "
                                                              "song.ini"),
    "sem vídeo": ("no video", "sin video"),
    "sem letra": ("no lyrics", "sin letra"),
    "Nenhuma música da biblioteca está neste grupo. ": ("No library song is in this group. ",
                                                        "Ninguna canción de la biblioteca está en este grupo. "),
    "\n\nTudo pode ser desfeito em “Histórico e restauração”.": ("\n\nEverything can be undone in “History and "
                                                                 "restore”.",
                                                                 "\n\nTodo se puede deshacer en “Historial y "
                                                                 "restauración”."),
    "Esse já era o chart escolhido": ("That was already the chosen chart", "Ese ya era el chart elegido"),
    "Chart trocado para {0} - {1}": ("Chart changed to {0} - {1}", "Chart cambiado a {0} - {1}"),
    ". A música está marcada: clique em “Instalar marcadas” para baixar.": (". The song is checked: click “Install "
                                                                           "checked” to download.",
                                                                           ". La canción está marcada: haz clic en "
                                                                           "“Instalar marcadas” para descargar."),
    "A internet caiu ou ficou lenta. Confira a conexão e tente de novo.": ("The internet dropped or got slow. Check "
                                                                           "the connection and try again.",
                                                                           "Internet se cayó o se puso lenta. Revisa "
                                                                           "la conexión e inténtalo de nuevo."),
    "O site recusou o pedido agora. Isso costuma passar sozinho: tente de novo em alguns minutos.":
        ("The site refused the request right now. It usually passes on its own: try again in a few minutes.",
         "El sitio rechazó la solicitud ahora. Suele pasarse solo: inténtalo de nuevo en unos minutos."),
    "Falta espaço no disco. Libere espaço e tente de novo.": ("Not enough disk space. Free some space and try again.",
                                                              "Falta espacio en el disco. Libera espacio e inténtalo "
                                                              "de nuevo."),
    "O Windows não deixou gravar o arquivo (talvez esteja aberto em outro programa). Feche-o e tente de novo.":
        ("Windows did not allow saving the file (maybe it is open in another program). Close it and try again.",
         "Windows no dejó guardar el archivo (quizá está abierto en otro programa). Ciérralo e inténtalo de nuevo."),
    "Algo deu errado nesta tarefa. Tente de novo; se continuar, mande um e-mail para alexmagodev@gmail.com contando o "
    "que fez (os detalhes ficam no arquivo erros.log).":
        ("Something went wrong in this task. Try again; if it keeps happening, email alexmagodev@gmail.com telling "
         "what you did (the details are in the erros.log file).",
         "Algo salió mal en esta tarea. Inténtalo de nuevo; si sigue pasando, escribe a alexmagodev@gmail.com "
         "contando qué hiciste (los detalles quedan en el archivo erros.log)."),
    "{0} sílabas": ("{0} syllables", "{0} sílabas"),
    "<h2 style='margin-bottom:2px'>{0}</h2><table>{1}</table><h3>Diagnóstico</h3><ul>{2}</ul>":
        ("<h2 style='margin-bottom:2px'>{0}</h2><table>{1}</table><h3>Health check</h3><ul>{2}</ul>",
         "<h2 style='margin-bottom:2px'>{0}</h2><table>{1}</table><h3>Diagnóstico</h3><ul>{2}</ul>"),
    "{0} — {1}\nSituação: {2}": ("{0} — {1}\nStatus: {2}", "{0} — {1}\nSituación: {2}"),
    "Vídeo: {0} · Letra: {1}\nSituação: {2}": ("Video: {0} · Lyrics: {1}\nStatus: {2}",
                                               "Video: {0} · Letra: {1}\nSituación: {2}"),
    "Favorita: clique para tirar": ("Favorite: click to remove", "Favorita: haz clic para quitar"),
    "Todos os gêneros": ("All genres", "Todos los géneros"),
    "<p style='color:{0}'>Selecione uma música para ver os detalhes.</p>": ("<p style='color:{0}'>Select a song to see "
                                                                            "the details.</p>",
                                                                            "<p style='color:{0}'>Selecciona una "
                                                                            "canción para ver los detalles.</p>"),
    "Baixar vídeos ({0} sem vídeo)": ("Download videos ({0} without video)", "Descargar videos ({0} sin video)"),
    "Adicionar letras ({0} sem letra)": ("Add lyrics ({0} without lyrics)", "Agregar letras ({0} sin letra)"),
    "Gerar dificuldades que faltam ({0})": ("Make missing difficulties ({0})", "Crear dificultades que faltan ({0})"),
    "Comprimir vídeos grandes ({0})": ("Compress big videos ({0})", "Comprimir videos grandes ({0})"),
    "<h3>{0} músicas selecionadas</h3><p>Espaço: {1}</p><p>Em lote: <i>Corrigir títulos para o jogo</i> e "
    "<i>Adicionar letras</i> (botões no topo ou clique com o botão direito).</p>":
        ("<h3>{0} songs selected</h3><p>Space: {1}</p><p>In batch: <i>Fix titles for the game</i> and <i>Add "
         "lyrics</i> (buttons at the top or right-click).</p>",
         "<h3>{0} canciones seleccionadas</h3><p>Espacio: {1}</p><p>En lote: <i>Corregir títulos para el juego</i> y "
         "<i>Agregar letras</i> (botones arriba o clic derecho).</p>"),
    "Adicionar vídeo": ("Add video", "Agregar video"),
    "Completar dificuldades com IA": ("Complete difficulties with AI", "Completar dificultades con IA"),
    "✓ {0} sílabas": ("✓ {0} syllables", "✓ {0} sílabas"),
    "Romaji / pinyin (o que o jogo consegue mostrar)": ("Romaji / pinyin (what the game can show)",
                                                        "Romaji / pinyin (lo que el juego puede mostrar)"),
    "<p style='color:{0}'>Selecione uma ou mais músicas.</p>": ("<p style='color:{0}'>Select one or more songs.</p>",
                                                                "<p style='color:{0}'>Selecciona una o más "
                                                                "canciones.</p>"),
    "<h3>{0} músicas selecionadas</h3><p>{1} sem letra.</p>": ("<h3>{0} songs selected</h3><p>{1} without lyrics.</p>",
                                                               "<h3>{0} canciones seleccionadas</h3><p>{1} sin "
                                                               "letra.</p>"),
    "<h3>Começo da letra gravada</h3><p>": ("<h3>Start of the saved lyrics</h3><p>", "<h3>Comienzo de la letra "
                                                                                     "guardada</h3><p>"),
    "Nenhuma pasta de biblioteca escolhida ainda.": ("No library folder chosen yet.",
                                                     "Todavía no se eligió ninguna carpeta de biblioteca."),
    "Músicas na biblioteca": ("Songs in the library", "Canciones en la biblioteca"),
    "Espaço ocupado": ("Space used", "Espacio ocupado"),
    "Espaço ocupado por vídeos": ("Space used by videos", "Espacio ocupado por videos"),
    "Sem as 4 dificuldades na guitarra": ("Without the 4 guitar difficulties", "Sin las 4 dificultades en la guitarra"),
    "Possíveis duplicatas": ("Possible duplicates", "Posibles duplicados"),
    "Títulos que o jogo não exibe certo": ("Titles the game does not show right", "Títulos que el juego no muestra "
                                                                                  "bien"),
    "Repetir esta música": ("Repeat this song", "Repetir esta canción"),
    " (toque uma música da biblioteca para usar a lista)": (" (play a library song to use the list)",
                                                            " (toca una canción de la biblioteca para usar la lista)"),
    "Esta música não tem arquivo de áudio para tocar.": ("This song has no audio file to play.",
                                                         "Esta canción no tiene archivo de audio para reproducir."),
    "<p style='color:{0}'>Você já tem uma música com este título e artista: {1}. Se o chart for o mesmo, a instalação "
    "é recusada.</p>":
        ("<p style='color:{0}'>You already have a song with this title and artist: {1}. If the chart is the same, the "
         "install is refused.</p>",
         "<p style='color:{0}'>Ya tienes una canción con este título y artista: {1}. Si el chart es el mismo, la "
         "instalación se rechaza.</p>"),
    "<p style='color:{0}'>Sem guitarra principal: só pode ser jogado se houver outra parte de 5 trastes.</p>":
        ("<p style='color:{0}'>No lead guitar: it can only be played if there is another 5-fret part.</p>",
         "<p style='color:{0}'>Sin guitarra principal: solo se puede jugar si hay otra parte de 5 trastes.</p>"),
    "<h2 style='margin-bottom:2px'>{0}</h2>{1}<table>{2}</table>{3}<h3>Confiança {4}%</h3><ul>{5}</ul>":
        ("<h2 style='margin-bottom:2px'>{0}</h2>{1}<table>{2}</table>{3}<h3>Confidence {4}%</h3><ul>{5}</ul>",
         "<h2 style='margin-bottom:2px'>{0}</h2>{1}<table>{2}</table>{3}<h3>Confianza {4}%</h3><ul>{5}</ul>"),
    "; “{0}” copiado para colar na busca do site.": ("; “{0}” copied to paste in the site's search.",
                                                     "; “{0}” copiado para pegar en la búsqueda del sitio."),
    "</b> (nome oficial do MusicBrainz quando existe, depois romaji automático).</span>":
        ("</b> (MusicBrainz official name when there is one, then automatic romaji).</span>",
         "</b> (nombre oficial de MusicBrainz cuando existe, después romaji automático).</span>"),
    "'>Também pesquisado como: <b>": ("'>Also searched as: <b>", "'>También buscado como: <b>"),
    " <span style='color:{0}'>(não jogável)</span>": (" <span style='color:{0}'>(not playable)</span>",
                                                      " <span style='color:{0}'>(no jugable)</span>"),
    "Próxima ›": ("Next ›", "Siguiente ›"),
    "<p style='margin:6px 0 2px'><b>Dificuldades</b> <span style='color:{0}'>(✔ = tem; número = notas)</span></p>"
    "<table cellspacing='0'><tr><th></th>{1}</tr>{2}</table>":
        ("<p style='margin:6px 0 2px'><b>Difficulties</b> <span style='color:{0}'>(✔ = has it; number = "
         "notes)</span></p><table cellspacing='0'><tr><th></th>{1}</tr>{2}</table>",
         "<p style='margin:6px 0 2px'><b>Dificultades</b> <span style='color:{0}'>(✔ = tiene; número = "
         "notas)</span></p><table cellspacing='0'><tr><th></th>{1}</tr>{2}</table>"),
    "Nenhuma chart com esse nome exato de artista.": ("No chart with that exact artist name.",
                                                      "Ningún chart con ese nombre exacto de artista."),
    "Sem chart": ("No chart", "Sin chart"),
    "Tocar a música da biblioteca": ("Play the library song", "Reproducir la canción de la biblioteca"),
    "Nenhuma fonte tem chart desta música. Ouça a prévia e, se quiser, marque e use <b>Gerar chart com IA as "
    "marcadas</b>.":
        ("No source has a chart for this song. Listen to the preview and, if you like, check it and use <b>Make AI "
         "charts for checked</b>.",
         "Ninguna fuente tiene chart de esta canción. Escucha la vista previa y, si quieres, márcala y usa <b>Crear "
         "chart con IA las marcadas</b>."),
    "sim (baixado sem o vídeo; ele será adicionado depois, comprimido)": ("yes (downloaded without the video; it will "
                                                                          "be added later, compressed)",
                                                                          "sí (descargado sin el video; se agregará "
                                                                          "después, comprimido)"),
    "Procurar charts para baixar: “{0}”": ("Look for charts to download: “{0}”", "Buscar charts para descargar: “{0}”"),
    "Avisos desta sessão": ("Notices from this session", "Avisos de esta sesión"),
    "Mais opções": ("More options", "Más opciones"),
    "Ver todas as charts de {0}": ("See all charts by {0}", "Ver todos los charts de {0}"),
    "Duração: ": ("Length: ", "Duración: "),
    "Ver todas as músicas do álbum {0}\n": ("See all songs of the album {0}\n", "Ver todas las canciones del álbum {0}\n"),
    "Gerar com IA as marcadas": ("Make AI charts for checked", "Crear con IA las marcadas"),
    "Salva como: {0}\nNome original (usado para achar o áudio): {1}": ("Saved as: {0}\nOriginal name (used to find the "
                                                                       "audio): {1}",
                                                                       "Guardada como: {0}\nNombre original (usado "
                                                                       "para encontrar el audio): {1}"),
    "um charter": ("a charter", "un charter"),
    "Nenhum relatório ainda. Use “Modo automático” em Importar Playlist.": ("No report yet. Use “Automatic mode” in "
                                                                           "Import Playlist.",
                                                                           "Todavía no hay informes. Usa “Modo "
                                                                           "automático” en Importar playlist."),
    "Espaço temporário: até {0} por vez.": ("Temporary space: up to {0} at a time.",
                                            "Espacio temporal: hasta {0} a la vez."),
    "Espaço temporário: até {0} por vez (as músicas são processadas uma de cada vez); livre em {1}: {2}.":
        ("Temporary space: up to {0} at a time (songs are processed one at a time); free on {1}: {2}.",
         "Espacio temporal: hasta {0} a la vez (las canciones se procesan de una en una); libre en {1}: {2}."),
    " ATENÇÃO: pouco espaço livre.": (" WARNING: little free space.", " ATENCIÓN: poco espacio libre."),
    "Do próprio programa": ("Built into the program", "Del propio programa"),
    "<span style='color:{0}'>Não instalado</span> — {1}": ("<span style='color:{0}'>Not installed</span> — {1}",
                                                           "<span style='color:{0}'>No instalado</span> — {1}"),
    "sem limite": ("no limit", "sin límite"),
    "nenhuma pasta escolhida": ("no folder chosen", "ninguna carpeta elegida"),
    "  (pasta própria dos vídeos)": ("  (the videos' own folder)", "  (carpeta propia de los videos)"),
    "{0}p (acima de 720p)": ("{0}p (above 720p)", "{0}p (más de 720p)"),
    "Não aplicado": ("Not applied", "No aplicado"),
    "Nome errado (o jogo só lê video.webm)": ("Wrong name (the game only reads video.webm)",
                                              "Nombre incorrecto (el juego solo lee video.webm)"),
    "Vídeo aplicado": ("Video applied", "Video aplicado"),
    "<p style='color:{0}'>Selecione músicas. O vídeo é procurado pelo nome original (japonês incluído) e pelo nome em "
    "romaji, sincronizado com o áudio do chart e comprimido em VP8 sem áudio. O vídeo anterior fica no backup.</p>":
        ("<p style='color:{0}'>Select songs. The video is searched by the original name (Japanese included) and the "
         "romaji name, synced with the chart's audio and compressed to VP8 without audio. The previous video stays in "
         "the backup.</p>",
         "<p style='color:{0}'>Selecciona canciones. El video se busca por el nombre original (japonés incluido) y "
         "por el nombre en romaji, se sincroniza con el audio del chart y se comprime en VP8 sin audio. El video "
         "anterior queda en la copia de seguridad.</p>"),
    "link colado por você": ("link you pasted", "enlace que pegaste"),
    "Vídeo do link colado": ("Video from the pasted link", "Video del enlace pegado"),
    "Vídeos (*.mp4 *.mkv *.webm *.mov *.avi *.m4v);;Todos (*)": ("Videos (*.mp4 *.mkv *.webm *.mov *.avi *.m4v);;All "
                                                                 "(*)",
                                                                 "Videos (*.mp4 *.mkv *.webm *.mov *.avi *.m4v);;Todos "
                                                                 "(*)"),
    "chartgen: cria a música para o jogo com IA. Ele escuta o áudio e escreve as notas (Fácil, Médio, Difícil e "
    "Expert). Com placa de vídeo leva poucos minutos; só com a CPU, bem mais.":
        ("chartgen: makes the song for the game with AI. It listens to the audio and writes the notes (Easy, Medium, "
         "Hard and Expert). With a graphics card it takes a few minutes; on the CPU alone, much longer.",
         "chartgen: crea la canción para el juego con IA. Escucha el audio y escribe las notas (Fácil, Medio, Difícil "
         "y Experto). Con tarjeta de video tarda pocos minutos; solo con la CPU, mucho más."),
    "■ Parar prévia": ("■ Stop preview", "■ Detener vista previa"),
    "▶ Ver prévia (30 s)": ("▶ Watch preview (30 s)", "▶ Ver vista previa (30 s)"),
    "▶ Ouvir prévia (30 s)": ("▶ Listen to preview (30 s)", "▶ Escuchar vista previa (30 s)"),
    "Essa música já está na sua biblioteca, não dá para marcar": ("This song is already in your library, it cannot be "
                                                                  "checked",
                                                                  "Esta canción ya está en tu biblioteca, no se puede "
                                                                  "marcar"),
    "Letra falhou: {0}": ("Lyrics failed: {0}", "La letra falló: {0}"),
    "Falhou: {0}": ("Failed: {0}", "Falló: {0}"),
}
