"""Errors and notices from the program's core (safe writing, tools, export, formats, generator, import).
Shown through tr_live(), which also finds texts with names in them. pt: (en, es)."""

T = {
    "Músicas encontradas: {0} em {1} s (somente leitura)": ("Songs found: {0} in {1} s (read-only)",
                                                           "Canciones encontradas: {0} en {1} s (solo lectura)"),
    "Espaço total: {0}": ("Total space: {0}", "Espacio total: {0}"),
    "Grupos de possíveis duplicatas: {0}": ("Groups of possible duplicates: {0}", "Grupos de posibles duplicados: {0}"),
    "indisponível há pouco (tentando de novo em alguns minutos)": ("unavailable a moment ago (trying again in a few "
                                                                   "minutes)",
                                                                   "no disponible hace poco (reintentando en unos "
                                                                   "minutos)"),
    "indisponível agora ({0})": ("unavailable now ({0})", "no disponible ahora ({0})"),
    "{0} música(s), {1} nova(s)": ("{0} song(s), {1} new", "{0} canción(es), {1} nueva(s)"),
    "Caminho fora da pasta autorizada: {0}": ("Path outside the allowed folder: {0}",
                                              "Ruta fuera de la carpeta autorizada: {0}"),
    "Links simbólicos não são modificados": ("Symbolic links are not changed", "Los enlaces simbólicos no se modifican"),
    "Pasta não encontrada: {0}": ("Folder not found: {0}", "Carpeta no encontrada: {0}"),
    "Não é um arquivo: {0}": ("Not a file: {0}", "No es un archivo: {0}"),
    "{0} apareceu depois da prévia; nada foi alterado": ("{0} appeared after the preview; nothing was changed",
                                                         "{0} apareció después de la vista previa; no se cambió nada"),
    "{0} sumiu depois da prévia; nada foi alterado": ("{0} disappeared after the preview; nothing was changed",
                                                      "{0} desapareció después de la vista previa; no se cambió nada"),
    "{0} mudou depois da prévia; nada foi alterado": ("{0} changed after the preview; nothing was changed",
                                                      "{0} cambió después de la vista previa; no se cambió nada"),
    "O conteúdo novo não passou na validação: {0}": ("The new content did not pass validation: {0}",
                                                     "El contenido nuevo no pasó la validación: {0}"),
    "Pouco espaço livre em {0}; nada foi alterado": ("Little free space on {0}; nothing was changed",
                                                     "Poco espacio libre en {0}; no se cambió nada"),
    "Falha ao verificar o backup; nada foi alterado": ("Could not verify the backup; nothing was changed",
                                                       "No se pudo comprobar la copia de seguridad; no se cambió nada"),
    "Falha ao verificar o arquivo novo; nada foi alterado": ("Could not verify the new file; nothing was changed",
                                                             "No se pudo comprobar el archivo nuevo; no se cambió nada"),
    "Erro ao gravar {0}: {1}; o arquivo original continua intacto": ("Error saving {0}: {1}; the original file is "
                                                                     "untouched",
                                                                     "Error al guardar {0}: {1}; el archivo original "
                                                                     "sigue intacto"),
    "{0} mudou; nada foi removido": ("{0} changed; nothing was removed", "{0} cambió; no se quitó nada"),
    "Falha ao verificar o backup; nada foi removido": ("Could not verify the backup; nothing was removed",
                                                       "No se pudo comprobar la copia de seguridad; no se quitó nada"),
    "Lote sem alterações": ("Batch without changes", "Lote sin cambios"),
    "Backup de {0} danificado": ("Backup of {0} damaged", "Copia de seguridad de {0} dañada"),
    "recriado (restauração de {0})": ("recreated (restored from {0})", "recreado (restauración de {0})"),
    "{0} não existe mais": ("{0} no longer exists", "{0} ya no existe"),
    "{0} foi alterado depois; não restaurado": ("{0} was changed later; not restored",
                                                "{0} se cambió después; no restaurado"),
    "restaurado de {0}": ("restored from {0}", "restaurado de {0}"),
    "Falha na criptografia do Windows (DPAPI)": ("Windows encryption (DPAPI) failed", "Falló el cifrado de Windows (DPAPI)"),
    "Armazenamento seguro disponível só no Windows": ("Secure storage is only available on Windows",
                                                      "El almacenamiento seguro solo está disponible en Windows"),
    "Não consegui consultar o GitHub ({0}). Confira a internet e tente de novo.":
        ("Could not reach GitHub ({0}). Check the internet and try again.",
         "No pude consultar GitHub ({0}). Revisa la conexión a internet e inténtalo de nuevo."),
    "A versão publicada não tem o arquivo esperado para Windows": ("The published version lacks the expected Windows "
                                                                   "file",
                                                                   "La versión publicada no tiene el archivo esperado "
                                                                   "para Windows"),
    "{0} não tem soma de verificação publicada; por segurança não foi instalado":
        ("{0} has no published checksum; it was not installed, for safety",
         "{0} no tiene suma de verificación publicada; por seguridad no se instaló"),
    "Endereço de download inesperado; nada foi baixado": ("Unexpected download address; nothing was downloaded",
                                                          "Dirección de descarga inesperada; no se descargó nada"),
    "O download de {0} falhou: {1}": ("The download of {0} failed: {1}", "La descarga de {0} falló: {1}"),
    "{0}: o arquivo baixado não confere com o publicado; foi descartado": ("{0}: the downloaded file does not match "
                                                                           "the published one; it was discarded",
                                                                           "{0}: el archivo descargado no coincide con "
                                                                           "el publicado; se descartó"),
    "O pacote de {0} não tem {1}": ("The {0} package does not have {1}", "El paquete de {0} no tiene {1}"),
    "Não consegui extrair o 7-Zip": ("Could not extract 7-Zip", "No pude extraer 7-Zip"),
    "O yt-dlp baixado não é o pacote esperado; nada foi trocado": ("The downloaded yt-dlp is not the expected "
                                                                   "package; nothing was replaced",
                                                                   "El yt-dlp descargado no es el paquete esperado; "
                                                                   "no se cambió nada"),
    "não enxergou a placa": ("did not see the card", "no detectó la tarjeta"),
    "Baixando o PyTorch para a placa NVIDIA…": ("Downloading PyTorch for the NVIDIA card…",
                                                "Descargando PyTorch para la tarjeta NVIDIA…"),
    "Baixando o PyTorch para a CPU…": ("Downloading PyTorch for the CPU…", "Descargando PyTorch para la CPU…"),
    "Baixando o PyTorch para a CPU": ("Downloading PyTorch for the CPU", "Descargando PyTorch para la CPU"),
    "Baixando o PyTorch para a placa NVIDIA": ("Downloading PyTorch for the NVIDIA card",
                                               "Descargando PyTorch para la tarjeta NVIDIA"),
    "Baixando o PyTorch da AMD": ("Downloading AMD PyTorch", "Descargando PyTorch de AMD"),
    "A instalação do gerador não chegou ao fim: {0}. Clique em Tentar de novo.":
        ("The chart maker install did not finish: {0}. Click Try again.",
         "La instalación del creador no terminó: {0}. Haz clic en Intentar de nuevo."),
    "Cancelado; rode de novo para continuar de onde parou": ("Cancelled; run it again to continue where it stopped",
                                                             "Cancelado; ejecútalo de nuevo para seguir donde se "
                                                             "quedó"),
    "O download do Python 3.12 falhou: {0}": ("The Python 3.12 download failed: {0}",
                                              "La descarga de Python 3.12 falló: {0}"),
    "O instalador do Python baixado não tem a assinatura da Python Software Foundation; nada foi instalado":
        ("The downloaded Python installer is not signed by the Python Software Foundation; nothing was installed",
         "El instalador de Python descargado no tiene la firma de la Python Software Foundation; no se instaló nada"),
    "O Python 3.12 não ficou pronto": ("Python 3.12 did not get ready", "Python 3.12 no quedó listo"),
    "Converte e comprime os vídeos": ("Converts and compresses the videos", "Convierte y comprime los videos"),
    "Instale o chartgen primeiro (Gerar Chart › Gerar áudio com IA)": ("Install chartgen first (AI Chart Maker › Make "
                                                                      "audio with AI)",
                                                                      "Instala chartgen primero (Crear chart › Crear "
                                                                      "audio con IA)"),
    "O PyTorch da AMD foi instalado, mas não enxergou a placa: ela não é aceita por ele ou o driver está antigo. "
    "Atualize o driver da AMD para a versão 26.2.2 ou mais nova (AMD Software: Adrenalin) e clique de novo; enquanto "
    "isso o chartgen usa a CPU.":
        ("AMD PyTorch was installed but did not see the card: the card is not supported or the driver is old. Update "
         "the AMD driver to 26.2.2 or newer (AMD Software: Adrenalin) and click again; until then chartgen uses the "
         "CPU.",
         "PyTorch de AMD se instaló, pero no detectó la tarjeta: no es compatible o el controlador es antiguo. "
         "Actualiza el controlador de AMD a la versión 26.2.2 o más nueva (AMD Software: Adrenalin) y haz clic de "
         "nuevo; mientras tanto chartgen usa la CPU."),
    "Abre músicas em pacotes .7z e .rar": ("Opens songs in .7z and .rar packages",
                                           "Abre canciones en paquetes .7z y .rar"),
    "Gerador de charts com IA": ("AI chart maker", "Creador de charts con IA"),
    "Baixa vídeos do YouTube (versão mais nova que a do programa)": ("Downloads YouTube videos (newer than the "
                                                                     "program's own)",
                                                                     "Descarga videos de YouTube (versión más nueva "
                                                                     "que la del programa)"),
    "Fora da biblioteca": ("Outside the library", "Fuera de la biblioteca"),
    "Não consegui ler a pasta no PC: {0}": ("Could not read the folder on the PC: {0}",
                                            "No pude leer la carpeta en el PC: {0}"),
    "No destino existe um arquivo com o nome desta pasta": ("The destination has a file with this folder's name",
                                                            "En el destino hay un archivo con el nombre de esta "
                                                            "carpeta"),
    "No destino, {0} é uma pasta": ("At the destination, {0} is a folder", "En el destino, {0} es una carpeta"),
    "Falta espaço no destino: precisa de {0} e há {1} livres (deixo {2} de folga)":
        ("Not enough space at the destination: needs {0}, {1} free (keeping {2} spare)",
         "Falta espacio en el destino: necesita {0} y hay {1} libres (dejo {2} de margen)"),
    "Não consegui guardar a cópia de segurança de {0}: {1}": ("Could not save the backup of {0}: {1}",
                                                             "No pude guardar la copia de seguridad de {0}: {1}"),
    "Exportação — {0}": ("Export — {0}", "Exportación — {0}"),
    "Comparação: ": ("Comparison: ", "Comparación: "),
    "Modo de simulação: nada foi copiado.": ("Simulation mode: nothing was copied.",
                                             "Modo de simulación: no se copió nada."),
    "Copiados: {0} arquivos ({1}) de {2} músicas, em {3} min {4} s.": ("Copied: {0} files ({1}) of {2} songs, in {3} "
                                                                       "min {4} s.",
                                                                       "Copiados: {0} archivos ({1}) de {2} "
                                                                       "canciones, en {3} min {4} s."),
    "Arquivos substituídos no destino: {0}, com cópia de segurança em {1}": ("Files replaced at the destination: {0}, "
                                                                             "backed up in {1}",
                                                                             "Archivos reemplazados en el destino: "
                                                                             "{0}, con copia de seguridad en {1}"),
    "Cancelada por você. O que já foi copiado está completo; rode de novo para continuar.":
        ("Cancelled by you. What was already copied is complete; run it again to continue.",
         "Cancelada por ti. Lo que ya se copió está completo; ejecútala de nuevo para continuar."),
    "Com falha (as outras seguiram):": ("Failed (the others went on):", "Con fallo (las demás siguieron):"),
    "Não exportadas:": ("Not exported:", "No exportadas:"),
    "Nada foi apagado no destino. Configurações, pontuações e progresso do jogo ficam fora da pasta songs e não foram "
    "tocados. Nomes de pasta iguais aos do PC: as pontuações continuam valendo.":
        ("Nothing was deleted at the destination. Game settings, scores and progress are outside the songs folder and "
         "were not touched. Folder names match the PC's, so scores still count.",
         "No se borró nada en el destino. Los ajustes, puntuaciones y progreso del juego están fuera de la carpeta "
         "songs y no se tocaron. Los nombres de carpeta son iguales a los del PC: las puntuaciones siguen valiendo."),
    "{0} músicas novas, {1} para atualizar, {2} já iguais no destino": ("{0} new songs, {1} to update, {2} already "
                                                                         "the same at the destination",
                                                                         "{0} canciones nuevas, {1} para actualizar, "
                                                                         "{2} ya iguales en el destino"),
    ", {0} com problema": (", {0} with a problem", ", {0} con problemas"),
    "; espaço livre no destino: {0}": ("; free space at the destination: {0}", "; espacio libre en el destino: {0}"),
    "Escolha a pasta de destino": ("Choose the destination folder", "Elige la carpeta de destino"),
    "A pasta de destino não existe (o cartão está conectado?)": ("The destination folder does not exist (is the card "
                                                                 "connected?)",
                                                                 "La carpeta de destino no existe (¿la tarjeta está "
                                                                 "conectada?)"),
    "Esta pasta tem as configurações e pontuações do Clone Hero; escolha a pasta Songs dentro dela":
        ("This folder has Clone Hero's settings and scores; choose the Songs folder inside it",
         "Esta carpeta tiene los ajustes y puntuaciones de Clone Hero; elige la carpeta Songs que está dentro"),
    "O destino não pode ser a própria biblioteca nem estar dentro dela": ("The destination cannot be the library itself "
                                                                          "or inside it",
                                                                          "El destino no puede ser la propia "
                                                                          "biblioteca ni estar dentro de ella"),
    "Escolha uma pasta, não a raiz do disco (no cartão: switch/switch-hero/songs)":
        ("Choose a folder, not the root of the drive (on the card: switch/switch-hero/songs)",
         "Elige una carpeta, no la raíz del disco (en la tarjeta: switch/switch-hero/songs)"),
    "Pasta do sistema não pode ser destino": ("A system folder cannot be the destination",
                                              "Una carpeta del sistema no puede ser el destino"),
    "Esta pasta tem os arquivos de configuração e pontuação do jogo; escolha a pasta songs dentro dela":
        ("This folder has the game's settings and score files; choose the songs folder inside it",
         "Esta carpeta tiene los archivos de ajustes y puntuación del juego; elige la carpeta songs que está dentro"),
    "Pasta Songs do Clone Hero": ("Clone Hero Songs folder", "Carpeta Songs de Clone Hero"),
    "Pasta de teste (não é a pasta Songs do Clone Hero)": ("Test folder (not Clone Hero's Songs folder)",
                                                           "Carpeta de prueba (no es la carpeta Songs de Clone Hero)"),
    "Cartão do Switch Hero: switch/switch-hero/songs": ("Switch Hero card: switch/switch-hero/songs",
                                                        "Tarjeta de Switch Hero: switch/switch-hero/songs"),
    "Pasta de teste (não é a pasta songs do Switch Hero num cartão)": ("Test folder (not Switch Hero's songs folder on "
                                                                       "a card)",
                                                                       "Carpeta de prueba (no es la carpeta songs de "
                                                                       "Switch Hero en una tarjeta)"),
    "(pasta switch)": ("(switch folder)", "(carpeta switch)"),
    "O cartão (ou a pasta de destino) não está mais acessível. A exportação parou; nada pela metade ficou com o nome "
    "final. Reconecte e exporte de novo para continuar.":
        ("The card (or the destination folder) is no longer reachable. The export stopped; nothing half-done kept its "
         "final name. Reconnect and export again to continue.",
         "La tarjeta (o la carpeta de destino) ya no está accesible. La exportación se detuvo; nada a medias quedó "
         "con el nombre final. Vuelve a conectarla y exporta de nuevo para continuar."),
    "Não consegui ler {0}: {1}": ("Could not read {0}: {1}", "No pude leer {0}: {1}"),
    "Não consegui criar a pasta {0}: {1}": ("Could not create the folder {0}: {1}", "No pude crear la carpeta {0}: {1}"),
    "{0} tem mais de 4 GB, o limite do cartão em FAT32": ("{0} is over 4 GB, the limit of a FAT32 card",
                                                          "{0} tiene más de 4 GB, el límite de la tarjeta en FAT32"),
    "{0}: o tamanho gravado não confere": ("{0}: the saved size does not match", "{0}: el tamaño guardado no coincide"),
    "ftp://{0}:{1} (pasta songs do Switch Hero)": ("ftp://{0}:{1} (Switch Hero songs folder)",
                                                   "ftp://{0}:{1} (carpeta songs de Switch Hero)"),
    "Não consegui conectar ao Switch em {0}:{1} ({2}). No jogo, abra o modo FTP e confira o endereço mostrado na tela; "
    "o PC e o Switch precisam estar na mesma rede.":
        ("Could not connect to the Switch at {0}:{1} ({2}). In the game, open FTP mode and check the address on "
         "screen; the PC and the Switch must be on the same network.",
         "No pude conectar con la Switch en {0}:{1} ({2}). En el juego, abre el modo FTP y revisa la dirección que "
         "aparece; el PC y la Switch tienen que estar en la misma red."),
    "A conexão com o Switch caiu ({0}). A exportação parou; o arquivo que estava indo ficou com nome temporário e é "
    "ignorado pelo jogo. Exporte de novo para continuar.":
        ("The connection to the Switch dropped ({0}). The export stopped; the file being sent kept a temporary name "
         "and the game ignores it. Export again to continue.",
         "Se cayó la conexión con la Switch ({0}). La exportación se detuvo; el archivo que se enviaba quedó con un "
         "nombre temporal y el juego lo ignora. Exporta de nuevo para continuar."),
    "Não consegui criar a pasta {0} no Switch: {1}": ("Could not create the folder {0} on the Switch: {1}",
                                                      "No pude crear la carpeta {0} en la Switch: {1}"),
    "{0}: o tamanho recebido pelo Switch não confere": ("{0}: the size the Switch received does not match",
                                                        "{0}: el tamaño recibido por la Switch no coincide"),
    ".chart sem 'Resolution' na seção [Song] — o Switch Hero rejeita": (".chart without 'Resolution' in [Song] — "
                                                                        "Switch Hero rejects it",
                                                                        ".chart sin 'Resolution' en la sección [Song] "
                                                                        "— Switch Hero lo rechaza"),
    "Nenhuma trilha de 5 trastes com notas": ("No 5-fret track with notes", "Ninguna pista de 5 trastes con notas"),
    "Chart maior que 64 MiB — o Switch Hero rejeita": ("Chart over 64 MiB — Switch Hero rejects it",
                                                       "Chart de más de 64 MiB — Switch Hero lo rechaza"),
    "Número inválido no chart: {0}": ("Invalid number in the chart: {0}", "Número no válido en el chart: {0}"),
    "Resolution inválida no .chart": ("Invalid Resolution in the .chart", "Resolution no válida en el .chart"),
    "BPM inválido no .chart": ("Invalid BPM in the .chart", "BPM no válido en el .chart"),
    "Tick MIDI fora do limite": ("MIDI tick out of range", "Tick MIDI fuera de rango"),
    "MIDI sem running status": ("MIDI without running status", "MIDI sin running status"),
    "Tempo MIDI inválido": ("Invalid MIDI tempo", "Tempo MIDI no válido"),
    "Evento de sistema MIDI não suportado pelo Switch Hero": ("MIDI system event not supported by Switch Hero",
                                                              "Evento de sistema MIDI no compatible con Switch Hero"),
    "Byte de dados MIDI inválido": ("Invalid MIDI data byte", "Byte de datos MIDI no válido"),
    "Notas MIDI não fechadas em {0} — o Switch Hero rejeita o chart": ("Unclosed MIDI notes in {0} — Switch Hero "
                                                                       "rejects the chart",
                                                                       "Notas MIDI sin cerrar en {0} — Switch Hero "
                                                                       "rechaza el chart"),
    "MIDI maior que 64 MiB — o Switch Hero rejeita": ("MIDI over 64 MiB — Switch Hero rejects it",
                                                      "MIDI de más de 64 MiB — Switch Hero lo rechaza"),
    "Inteiro MIDI de tamanho variável inválido": ("Invalid MIDI variable-length integer",
                                                  "Entero MIDI de longitud variable no válido"),
    "Cabeçalho MIDI ausente": ("Missing MIDI header", "Falta el encabezado MIDI"),
    "Cabeçalho MIDI inválido": ("Invalid MIDI header", "Encabezado MIDI no válido"),
    "Somente MIDI PPQN formato 0/1 é suportado pelo Switch Hero": ("Switch Hero only supports PPQN MIDI format 0/1",
                                                                   "Switch Hero solo admite MIDI PPQN formato 0/1"),
    "MIDI com trilhas demais": ("MIDI with too many tracks", "MIDI con demasiadas pistas"),
    "BPM inválido": ("Invalid BPM", "BPM no válido"),
    "Gerador pronto para usar.": ("Chart maker ready to use.", "Creador listo para usar."),
    "Instale uma vez. Depois, cada música leva poucos minutos com placa de vídeo, ou uns 20 min só com o processador.":
        ("Install it once. After that, each song takes a few minutes with a graphics card, or about 20 min on the "
         "processor alone.",
         "Instálalo una vez. Después, cada canción tarda pocos minutos con tarjeta de video, o unos 20 min solo con "
         "el procesador."),
    "Baixando o áudio do YouTube…": ("Downloading the audio from YouTube…", "Descargando el audio de YouTube…"),
    "Escolha um arquivo de áudio (mp3, ogg, opus, flac, wav ou m4a)": ("Choose an audio file (mp3, ogg, opus, flac, "
                                                                       "wav or m4a)",
                                                                       "Elige un archivo de audio (mp3, ogg, opus, "
                                                                       "flac, wav o m4a)"),
    "A geração passou de {0} min e foi interrompida": ("Making it took over {0} min and was stopped",
                                                       "La creación pasó de {0} min y se interrumpió"),
    "O chartgen terminou, mas não encontrei a pasta da música gerada": ("chartgen finished, but the made song's folder "
                                                                        "was not found",
                                                                        "chartgen terminó, pero no encontré la "
                                                                        "carpeta de la canción creada"),
    "Falta o FFmpeg para preparar o áudio. Instale em Programas extras.": ("FFmpeg is needed to prepare the audio. "
                                                                           "Install it in Extra Programs.",
                                                                           "Falta FFmpeg para preparar el audio. "
                                                                           "Instálalo en Programas extra."),
    "chartgen (gerado do áudio por IA)": ("chartgen (made from the audio by AI)", "chartgen (creado del audio con IA)"),
    "A separação passou de 40 min e foi interrompida": ("The separation took over 40 min and was stopped",
                                                        "La separación pasó de 40 min y se interrumpió"),
    "baixo e teclado: a chart da guitarra não tem o formato esperado": ("bass and keys: the guitar chart is not in "
                                                                        "the expected format",
                                                                        "bajo y teclado: el chart de guitarra no "
                                                                        "tiene el formato esperado"),
    "baixo e teclado: o chartgen não conseguiu separar os instrumentos": ("bass and keys: chartgen could not separate "
                                                                          "the instruments",
                                                                          "bajo y teclado: chartgen no pudo separar "
                                                                          "los instrumentos"),
    "{0}: a música quase não tem, não foi gerado": ("{0}: the song barely has it, not made",
                                                    "{0}: la canción casi no tiene, no se creó"),
    "{0}: não deu certo ({1})": ("{0}: did not work ({1})", "{0}: no funcionó ({1})"),
    "notes.chart em UTF-16 não é suportado para completar dificuldades": ("UTF-16 notes.chart is not supported for "
                                                                          "completing difficulties",
                                                                          "notes.chart en UTF-16 no se admite para "
                                                                          "completar dificultades"),
    "Nenhuma dificuldade a completar (ou falta a mais alta: precisa gerar do áudio)":
        ("No difficulty to complete (or the highest is missing: it must be made from the audio)",
         "Ninguna dificultad para completar (o falta la más alta: hay que crearla del audio)"),
    "As regras não produziram notas (chart vazio?)": ("The rules produced no notes (empty chart?)",
                                                      "Las reglas no produjeron notas (¿chart vacío?)"),
    "VLQ MIDI inválido": ("Invalid MIDI VLQ", "VLQ MIDI no válido"),
    "regras do chartgen (derivadas da dificuldade mais alta, feita por pessoas)":
        ("chartgen rules (derived from the highest, human-made difficulty)",
         "reglas de chartgen (derivadas de la dificultad más alta, hecha por personas)"),
    "As regras não produziram notas (trilha vazia?)": ("The rules produced no notes (empty track?)",
                                                       "Las reglas no produjeron notas (¿pista vacía?)"),
    "Pasta sem notes.chart ou notes.mid": ("Folder without notes.chart or notes.mid",
                                           "Carpeta sin notes.chart ni notes.mid"),
    "Não consegui ler o chart: {0}": ("Could not read the chart: {0}", "No pude leer el chart: {0}"),
    "Uma dificuldade existente mudaria; nada foi gravado": ("An existing difficulty would change; nothing was saved",
                                                           "Una dificultad existente cambiaría; no se guardó nada"),
    "A dificuldade gerada não foi lida como esperado; nada foi gravado": ("The made difficulty did not read back as "
                                                                          "expected; nothing was saved",
                                                                          "La dificultad creada no se leyó como se "
                                                                          "esperaba; no se guardó nada"),
    "O chart mudou depois da prévia; refaça": ("The chart changed after the preview; do it again",
                                               "El chart cambió después de la vista previa; vuelve a hacerlo"),
    "song.ini: marca de dificuldades geradas": ("song.ini: made-difficulties mark",
                                                "song.ini: marca de dificultades creadas"),
    "{0}: {1} (a partir do {2})": ("{0}: {1} (from {2})", "{0}: {1} (a partir de {2})"),
    "Simulação: seria instalada": ("Simulation: would be installed", "Simulación: se instalaría"),
    "nenhum chart com nota suficiente para instalar sozinho": ("no chart scored high enough to install on its own",
                                                               "ningún chart con nota suficiente para instalarse solo"),
    " (gerar com IA: Etapa 5)": (" (make with AI: Step 5)", " (crear con IA: Etapa 5)"),
    "Modo automático — {0}": ("Automatic mode — {0}", "Modo automático — {0}"),
    "Início: {0} · duração: {1} min {2} s": ("Start: {0} · length: {1} min {2} s", "Inicio: {0} · duración: {1} min {2} s"),
    "Opções: ": ("Options: ", "Opciones: "),
    " (SIMULAÇÃO: nada foi gravado)": (" (SIMULATION: nothing was saved)", " (SIMULACIÓN: no se guardó nada)"),
    "Já estavam na biblioteca (ignoradas)": ("Already in the library (skipped)", "Ya estaban en la biblioteca (omitidas)"),
    "Precisam de você (resultado duvidoso: confira na lista e instale)": ("Need you (unsure result: check the list and "
                                                                          "install)",
                                                                          "Te necesitan (resultado dudoso: revisa la "
                                                                          "lista e instala)"),
}
