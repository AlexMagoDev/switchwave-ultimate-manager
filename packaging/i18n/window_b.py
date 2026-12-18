"""Main window: dialogs and notices (part 2). Portuguese plurals come as suffix values ({1} = "s"): English uses them
the same way; Spanish writes "(es)" / "(s)" instead and ignores them. pt: (en, es)."""

T = {
    "Deu erro; atualizando {0} para a versão mais nova e tentando de novo…":
        ("Something failed; updating {0} to the newest version and trying again…",
         "Hubo un error; actualizando {0} a la versión más nueva e intentando de nuevo…"),
    "Placa AMD": ("AMD card", "Tarjeta AMD"),
    "Preparar o chartgen para gerar na placa AMD?\n\nBaixa o PyTorch da AMD (ROCm 7.2.1, do site oficial da AMD) e, "
    "se faltar, o Python 3.12 (python.org, com a assinatura conferida), num ambiente próprio dentro da pasta do "
    "chartgen. Nada do sistema é alterado. Precisa do driver da AMD 26.2.2 ou mais novo; se a placa não for aceita, "
    "o chartgen continua usando a CPU.":
        ("Set up chartgen to generate on the AMD card?\n\nDownloads AMD's PyTorch (ROCm 7.2.1, from AMD's official "
         "site) and, if missing, Python 3.12 (python.org, with its signature checked), in an environment of its own "
         "inside the chartgen folder. Nothing in the system is changed. Needs AMD driver 26.2.2 or newer; if the "
         "card is not accepted, chartgen keeps using the CPU.",
         "¿Preparar chartgen para crear en la tarjeta AMD?\n\nDescarga el PyTorch de AMD (ROCm 7.2.1, del sitio "
         "oficial de AMD) y, si falta, Python 3.12 (python.org, con la firma verificada), en un entorno propio "
         "dentro de la carpeta de chartgen. No se cambia nada del sistema. Necesita el controlador AMD 26.2.2 o más "
         "nuevo; si la tarjeta no es compatible, chartgen sigue usando la CPU."),
    "chartgen": ("chartgen", "chartgen"),
    "Não encontrei o chartgen instalado nessa pasta (procuro chartgen\\__main__.py e .venv\\Scripts\\python.exe). "
    "Rode o install.bat dele primeiro.":
        ("chartgen is not installed in that folder (I look for chartgen\\__main__.py and .venv\\Scripts\\python.exe). "
         "Run its install.bat first.",
         "No encontré chartgen instalado en esa carpeta (busco chartgen\\__main__.py y .venv\\Scripts\\python.exe). "
         "Ejecuta primero su install.bat."),
    "Das selecionadas, <b>{0}</b> {1} chart em nenhuma fonte. Colocar na fila para gerar com IA?":
        ("Of the selected songs, <b>{0}</b> have no chart in any source. Queue them to be made with AI?",
         "De las seleccionadas, <b>{0}</b> no tienen chart en ninguna fuente. ¿Ponerlas en la cola para crear con "
         "IA?"),
    "Áudio da música completa": ("Audio of the full song", "Audio de la canción completa"),
    "Gerar com IA": ("Make with AI", "Crear con IA"),
    "Já existe uma chart feita por pessoas": ("A chart made by people already exists", "Ya existe un chart hecho por personas"),
    "Gerar com IA — conferir os áudios": ("Make with AI — check the audio", "Crear con IA — revisar los audios"),
    "Modo automático": ("Auto mode", "Modo automático"),
    "Todas as músicas da lista já estão na biblioteca.": ("Every song in the list is already in the library.",
                                                         "Todas las canciones de la lista ya están en la biblioteca."),
    "Modo automático — relatório": ("Auto mode — report", "Modo automático — informe"),
    "Excluir letras": ("Delete lyrics", "Eliminar letras"),
    "Qualidade do vídeo: {0} — vale para todo “Baixar vídeo” do programa.":
        ("Video quality: {0} — applies to every “Download video” in the program.",
         "Calidad del video: {0} — vale para todo “Descargar video” del programa."),
    "Amostras de vídeo": ("Video samples", "Muestras de video"),
    "Converter vídeos": ("Convert videos", "Convertir videos"),
    "Relatório de compressão": ("Compression report", "Informe de compresión"),
    "Salvando em {0}": ("Saving to {0}", "Guardando en {0}"),
    "Procurando prévia · {0}": ("Looking for a preview · {0}", "Buscando vista previa · {0}"),
    "Chart “{0}” excluído.": ("Chart “{0}” deleted.", "Chart “{0}” eliminado."),
    "Ouvir": ("Listen", "Escuchar"),
    "Biblioteca não encontrada": ("Library not found", "Biblioteca no encontrada"),
    "O escaneamento falhou. Nenhum arquivo da biblioteca foi alterado.\nDetalhes em: {0}":
        ("The scan failed. No library file was changed.\nDetails in: {0}",
         "El escaneo falló. No se cambió ningún archivo de la biblioteca.\nDetalles en: {0}"),
    "Nenhuma música combina com esses filtros.": ("No song matches these filters.", "Ninguna canción coincide con estos filtros."),
    "Instalando {0} de {1}: {2}": ("Installing {0} of {1}: {2}", "Instalando {0} de {1}: {2}"),
    "A música não foi instalada.\n\n{0}\n\nNenhum arquivo da biblioteca foi alterado.":
        ("The song was not installed.\n\n{0}\n\nNo library file was changed.",
         "La canción no se instaló.\n\n{0}\n\nNo se cambió ningún archivo de la biblioteca."),
    "{0}: cancelado.": ("{0}: canceled.", "{0}: cancelado."),
    "Spotify": ("Spotify", "Spotify"),
    "{0} — {1} de {2}": ("{0} — {1} of {2}", "{0} — {1} de {2}"),
    "Para isto o programa precisa de {0} ({1}).\n\nBaixar e instalar agora? ({2}; do GitHub oficial, conferido, só na "
    "pasta deste programa, sem mexer no Windows.)":
        ("For this the program needs {0} ({1}).\n\nDownload and install it now? ({2}; from the official GitHub, "
         "checked, only in this program's folder, without touching Windows.)",
         "Para esto el programa necesita {0} ({1}).\n\n¿Descargarlo e instalarlo ahora? ({2}; del GitHub oficial, "
         "verificado, solo en la carpeta de este programa, sin tocar Windows.)"),
    "Salvar as charts geradas em": ("Save the generated charts to", "Guardar los charts creados en"),
    "{0} de {1} completadas": ("{0} of {1} completed", "{0} de {1} completadas"),
    "Dificuldades geradas: {0} de {1} música{2}.": ("Difficulties made: {0} of {1} song{2}.",
                                                    "Dificultades creadas: {0} de {1} canción(es)."),
    "Nenhuma música relacionada encontrada agora.": ("No related song found right now.",
                                                     "No se encontró ninguna canción relacionada por ahora."),
    "Sem prévia · {0}": ("No preview · {0}", "Sin vista previa · {0}"),
    "Não deu para apagar tudo: um arquivo da música ainda está aberto em outro programa. Feche-o e tente de novo."
    "\n\n{0}":
        ("Could not delete everything: a file of the song is still open in another program. Close it and try "
         "again.\n\n{0}",
         "No se pudo borrar todo: un archivo de la canción sigue abierto en otro programa. Ciérralo e inténtalo de "
         "nuevo.\n\n{0}"),
    "{0} vídeo{1} grande{2} selecionado{3}: escolha a qualidade e clique em “Converter marcadas”.":
        ("{0} large video{1} selected: choose the quality and click “Convert checked”.",
         "{0} video(s) grande(s) seleccionado(s): elige la calidad y haz clic en “Convertir marcadas”."),
    "Biblioteca reescaneada: {0} música{1} encontrada{2}.": ("Library rescanned: {0} song{1} found.",
                                                            "Biblioteca escaneada de nuevo: {0} canción(es) encontrada(s)."),
    "{0} capa{1} que faltava{2} na biblioteca foi encontrada e adicionada.":
        ("{0} missing cover{1} found and added to the library.",
         "{0} portada(s) que faltaba(n) en la biblioteca se encontró y agregó."),
    "Um arquivo de dados do programa estava danificado (por exemplo, por falha no disco). Ele foi guardado ao lado com "
    "“danificado” no nome {0}. Suas músicas e os backups não foram afetados.":
        ("A program data file was damaged (for example, by a disk failure). It was kept next to it with “danificado” "
         "in its name {0}. Your songs and backups were not affected.",
         "Un archivo de datos del programa estaba dañado (por ejemplo, por una falla del disco). Se guardó al lado "
         "con “danificado” en el nombre {0}. Tus canciones y las copias de seguridad no se vieron afectadas."),
    "Vídeo instalado: “{0}”.": ("Video installed: “{0}”.", "Video instalado: “{0}”."),
    "Você quis dizer “{0}”? Mostrando o que combina com isso.": ("Did you mean “{0}”? Showing what matches it.",
                                                               "¿Quisiste decir “{0}”? Mostrando lo que coincide."),
    "<b>Chart encontrada</b><br>{0}: use “Instalar na biblioteca” no cartão.":
        ("<b>Chart found</b><br>{0}: use “Install in library” on the card.",
         "<b>Chart encontrado</b><br>{0}: usa “Instalar en la biblioteca” en la tarjeta."),
    "<b>Chart online não encontrada!</b><br>{0}: tente criar com IA!":
        ("<b>No chart found online!</b><br>{0}: try making one with AI!",
         "<b>¡No se encontró chart en línea!</b><br>{0}: ¡prueba crearlo con IA!"),
    "“{0}” deu erro: o Chorus Encore não respondeu.": ("“{0}” failed: Chorus Encore did not answer.",
                                                      "“{0}” dio error: Chorus Encore no respondió."),
    "“{0}” pronta: {1} músicas.": ("“{0}” ready: {1} songs.", "“{0}” lista: {1} canciones."),
    "Não consegui abrir o álbum “{0}”: {1}": ("Could not open the album “{0}”: {1}", "No pude abrir el álbum “{0}”: {1}"),
    "Não achei o álbum “{0}” no catálogo do Deezer.": ("Could not find the album “{0}” in Deezer's catalog.",
                                                      "No encontré el álbum “{0}” en el catálogo de Deezer."),
    "{0}: nenhuma outra chart com guitarra jogável foi encontrada. Nenhum arquivo da biblioteca foi alterado.":
        ("{0}: no other chart with a playable guitar part was found. No library file was changed.",
         "{0}: no se encontró ningún otro chart con guitarra jugable. No se cambió ningún archivo de la biblioteca."),
    "Não deu para gerar esta música ({0}). Indo para a próxima da lista…":
        ("Could not make this song ({0}). Moving on to the next one in the list…",
         "No se pudo crear esta canción ({0}). Pasando a la siguiente de la lista…"),
    "Não consegui ler a lista.\n\n{0}": ("Could not read the list.\n\n{0}", "No pude leer la lista.\n\n{0}"),
    "Encontrei uma chart feita por pessoas para “{0} - {1}”{2}, em {3}.\n\nPrefere usar essa chart em vez de criar uma "
    "com IA?\n\nSim: ela é baixada e instalada.\nNão: a chart é criada com IA (chartgen).":
        ("I found a chart made by people for “{0} - {1}”{2}, on {3}.\n\nWould you rather use that chart instead of "
         "making one with AI?\n\nYes: it is downloaded and installed.\nNo: the chart is made with AI (chartgen).",
         "Encontré un chart hecho por personas para “{0} - {1}”{2}, en {3}.\n\n¿Prefieres usar ese chart en lugar "
         "de crear uno con IA?\n\nSí: se descarga y se instala.\nNo: el chart se crea con IA (chartgen)."),
    "{0} música{1} conferida{2}: entra{3} na fila depois da que está sendo gerada.":
        ("{0} song{1} checked: queued after the one being made.",
         "{0} canción(es) revisada(s): entra(n) en la cola después de la que se está creando."),
    "{0} (%v de %m)": ("{0} (%v of %m)", "{0} (%v de %m)"),
    "Não consegui usar o arquivo.\n\n{0}": ("Could not use the file.\n\n{0}", "No pude usar el archivo.\n\n{0}"),
    "Tirar a letra de {0} música{1}?\n\nAs notas não mudam e dá para desfazer no Histórico.":
        ("Remove the lyrics from {0} song{1}?\n\nThe notes do not change and you can undo it in History.",
         "¿Quitar la letra de {0} canción(es)?\n\nLas notas no cambian y se puede deshacer en el Historial."),
    "<b>A prévia pode ser de outra versão</b><br>Prévia do Deezer: {0} · chart: {1}. Confira também o nome do chart e "
    "o charter antes de instalar.":
        ("<b>The preview may be a different version</b><br>Deezer preview: {0} · chart: {1}. Also check the chart's "
         "name and charter before installing.",
         "<b>La vista previa puede ser de otra versión</b><br>Vista previa de Deezer: {0} · chart: {1}. Revisa "
         "también el nombre del chart y el charter antes de instalar."),
    "Sem prévia · {0} · próxima…": ("No preview · {0} · next…", "Sin vista previa · {0} · siguiente…"),
    "Nenhuma chart encontrada para {0}.": ("No chart found for {0}.", "No se encontró ningún chart para {0}."),
    "Não dá para excluir esta pasta: {0}": ("This folder cannot be deleted: {0}", "No se puede eliminar esta carpeta: {0}"),
    "A pasta da biblioteca não foi encontrada:\n{0}\n\nEla pode ter sido movida, renomeada ou excluída. Escolha a "
    "pasta de novo.":
        ("The library folder was not found:\n{0}\n\nIt may have been moved, renamed or deleted. Choose the folder "
         "again.",
         "No se encontró la carpeta de la biblioteca:\n{0}\n\nPuede que la hayan movido, renombrado o eliminado. "
         "Elige la carpeta de nuevo."),
    "Nada foi gravado: {0}": ("Nothing was saved: {0}", "No se guardó nada: {0}"),
    "O Chorus Encore não respondeu: {0}": ("Chorus Encore did not answer: {0}", "Chorus Encore no respondió: {0}"),
    "A busca no YouTube falhou: {0}": ("The YouTube search failed: {0}", "La búsqueda en YouTube falló: {0}"),
    "Áudio de {0}": ("Audio from {0}", "Audio de {0}"),
}
