"""Modo Anime, Histórico, Central de Downloads, list columns and song states. pt: (en, es)."""

T = {
    # columns
    "Tipo": ("Type", "Tipo"),
    "Título": ("Title", "Título"),
    "Título original": ("Original title", "Título original"),
    "Artista": ("Artist", "Artista"),
    "Episódios": ("Episodes", "Episodios"),
    "Fonte": ("Source", "Fuente"),
    "Chart": ("Chart", "Chart"),
    "Duração": ("Length", "Duración"),
    "Chart escolhido": ("Chosen chart", "Chart elegido"),
    "Confiança": ("Match", "Confianza"),
    "Capa": ("Cover", "Portada"),
    "Álbum / Anime": ("Album / Anime", "Álbum / Anime"),
    "Status": ("Status", "Estado"),
    "Dificuldades": ("Difficulties", "Dificultades"),
    "Tamanho": ("Size", "Tamaño"),
    "Ano": ("Year", "Año"),
    # states
    "Chart encontrada": ("Chart found", "Chart encontrado"),
    "Na biblioteca": ("In library", "En la biblioteca"),
    "parecida: ": ("similar: ", "parecida: "),
    "Procurando…": ("Searching…", "Buscando…"),
    "Pendente": ("Pending", "Pendiente"),
    "Já na biblioteca": ("Already in library", "En biblioteca"),
    "Chart encontrado": ("Chart found", "Chart encontrado"),
    "Conferir": ("Check", "Revisar"),
    "Chart não encontrada": ("Chart not found", "Sin chart"),
    "Erro na busca": ("Search error", "Error en la búsqueda"),
    "Instalada": ("Installed", "Instalada"),
    "Falhou": ("Failed", "Falló"),
    "Na fila": ("Queued", "En cola"),
    "respondeu": ("answered", "respondió"),
    "sem resultados": ("no results", "sin resultados"),
    "indisponível": ("unavailable", "no disponible"),
    "desativado": ("turned off", "desactivado"),
    # Modo Anime
    "Modo anime": ("Anime mode", "Modo anime"),
    "Busque o anime e clique em uma temporada ou filme: as charts das músicas são procuradas na hora. Você pode "
    "escrever em romaji, inglês, japonês, espanhol, português, chinês ou coreano, porém se atente à grafia.":
        ("Search for the anime and click a season or movie: the charts for its songs are looked up right away. You "
         "can type in romaji, English, Japanese, Spanish, Portuguese, Chinese or Korean, but watch the spelling.",
         "Busca el anime y haz clic en una temporada o película: los charts de las canciones se buscan al instante. "
         "Puedes escribir en romaji, inglés, japonés, español, portugués, chino o coreano, pero cuida la ortografía."),
    "Pesquisar anime": ("Search anime", "Buscar anime"),
    "TV Size é o corte de ~1:30 usado na abertura do anime. “Full e TV Size” aceita as duas\nsem perder nota; "
    "escolhendo só uma, a outra fica com nota menor.":
        ("TV Size is the ~1:30 cut used in the anime's opening. “Full and TV Size” accepts both\nwithout losing "
         "score; if you pick only one, the other gets a lower score.",
         "TV Size es el corte de ~1:30 que se usa en la apertura del anime. “Full y TV Size” acepta las dos\nsin "
         "perder puntos; si eliges solo una, la otra queda con menos puntos."),
    "Baixar marcadas": ("Download checked", "Descargar marcadas"),
    "Baixa as marcadas que têm chart; as que não têm vão para o Gerar Chart (IA)":
        ("Downloads the checked songs that have a chart; the rest go to the AI Chart Maker",
         "Descarga las marcadas que tienen chart; las que no, van al creador de charts con IA"),
    "Enviar para Importar playlist": ("Send to Import Playlist", "Enviar a Importar playlist"),
    "Leva as músicas marcadas (ou todas, sem nenhuma marcada) para Importar playlist, sem instalar nada: lá você "
    "confere, escolhe e instala.":
        ("Takes the checked songs (or all of them, if none is checked) to Import Playlist without installing "
         "anything: there you check, choose and install.",
         "Lleva las canciones marcadas (o todas, si no hay ninguna marcada) a Importar playlist sin instalar nada: "
         "allí revisas, eliges e instalas."),
    "Gerar chart com IA": ("Make chart with AI", "Crear chart con IA"),
    "Manda só as músicas marcadas para o Gerador de charts IA (use quando nenhuma fonte tiver a chart).":
        ("Sends only the checked songs to the AI Chart Maker (use it when no source has the chart).",
         "Envía solo las canciones marcadas al creador de charts con IA (úsalo cuando ninguna fuente tenga el "
         "chart)."),
    "Procurar chart": ("Find chart", "Buscar chart"),
    "Procura de novo a chart das músicas marcadas (sem nenhuma marcada: de todas)":
        ("Searches again for the chart of the checked songs (with none checked: all of them)",
         "Vuelve a buscar el chart de las canciones marcadas (si no hay ninguna marcada: de todas)"),
    "Adicionar à lista": ("Add to list", "Agregar a la lista"),
    "+ Adicionar música que faltou": ("+ Add a missing song", "+ Agregar una canción que faltó"),
    "Temporadas e filmes": ("Seasons and movies", "Temporadas y películas"),
    "Cada temporada, filme ou OVA do anime; as músicas da direita vêm do que estiver selecionado":
        ("Each season, movie or OVA of the anime; the songs on the right come from the one selected",
         "Cada temporada, película u OVA del anime; las canciones de la derecha son de lo que esté seleccionado"),
    "Nome do anime (em romaji, inglês ou japonês)…": ("The anime's name (in romaji, English or Japanese)…",
                                                                "Nombre del anime (en romaji, inglés o japonés)…"),
    "Título de uma música que não apareceu": ("Title of a song that did not show up",
                                              "Título de una canción que no apareció"),
    "Nenhum anime encontrado com esse nome.": ("No anime found with that name.", "No se encontró ningún anime con ese nombre."),
    "<b style='font-size:15px'>{0}</b> {1} · {2} músicas ({3} aberturas, {4} encerramentos){5}":
        ("<b style='font-size:15px'>{0}</b> {1} · {2} songs ({3} openings, {4} endings){5}",
         "<b style='font-size:15px'>{0}</b> {1} · {2} canciones ({3} openings, {4} endings){5}"),
    "<span style='color:{0}'>{1}</span>": ("<span style='color:{0}'>{1}</span>", "<span style='color:{0}'>{1}</span>"),
    "Não encontrado. Você quis dizer <a href='{0}' style='color:{1}'><b>{2}</b></a>?":
        ("Not found. Did you mean <a href='{0}' style='color:{1}'><b>{2}</b></a>?",
         "No se encontró. ¿Quisiste decir <a href='{0}' style='color:{1}'><b>{2}</b></a>?"),
    # Histórico
    "Histórico e restauração": ("History and restore", "Historial y restauración"),
    "Tudo o que o programa mudou nas suas músicas, com cópia de antes. Escolha uma linha e clique em “Desfazer esta "
    "alteração” para voltar como estava.":
        ("Everything the program changed in your songs, with a copy from before. Pick a row and click “Undo this "
         "change” to put it back the way it was.",
         "Todo lo que el programa cambió en tus canciones, con una copia de antes. Elige una fila y haz clic en "
         "“Deshacer este cambio” para dejarla como estaba."),
    "Desfazer esta alteração": ("Undo this change", "Deshacer este cambio"),
    "Os arquivos voltam a ser como eram antes. Arquivos que você mudou depois não são tocados. Dá para desfazer o "
    "desfazer.":
        ("The files go back to how they were. Files you changed afterwards are left alone. The undo can be undone "
         "too.",
         "Los archivos vuelven a estar como antes. Los que cambiaste después no se tocan. También se puede deshacer "
         "el deshacer."),
    "Tudo o que o programa mudou, com cópia de antes. Escolha uma linha e clique em “Desfazer esta alteração”.":
        ("Everything the program changed, with a copy from before. Pick a row and click “Undo this change”.",
         "Todo lo que el programa cambió, con una copia de antes. Elige una fila y haz clic en “Deshacer este "
         "cambio”."),
    "Desfazer": ("Undo", "Deshacer"),
    "Desfeito em parte": ("Partly undone", "Deshecho en parte"),
    "Pronto: os arquivos voltaram a ser como eram.": ("Done: the files are back to how they were.",
                                                      "Listo: los archivos volvieron a estar como antes."),
    "Desfazer “{0}”? {1} arquivo(s) voltam a ser como eram antes.\nIsto também fica no histórico e pode ser "
    "desfeito.":
        ("Undo “{0}”? {1} file(s) go back to how they were.\nThis is also kept in History and can be undone.",
         "¿Deshacer “{0}”? {1} archivo(s) vuelven a estar como antes.\nEsto también queda en el historial y se "
         "puede deshacer."),
    "Data": ("Date", "Fecha"),
    "Descrição": ("Description", "Descripción"),
    "Arquivos": ("Files", "Archivos"),
    "Situação": ("Status", "Situación"),
    # Central de Downloads
    "Retomar a lista em “Importar Playlist”": ("Resume the list in “Import Playlist”",
                                              "Retomar la lista en “Importar playlist”"),
    "Uma tarefa roda por vez e continua enquanto você navega; se uma música falha, as outras continuam. A lista de "
    "importação é salva a cada passo e pode ser retomada depois de fechar o programa.":
        ("One task runs at a time and keeps going while you browse; if a song fails, the others go on. The import "
         "list is saved at every step and can be resumed after closing the program.",
         "Se ejecuta una tarea a la vez y sigue mientras navegas; si una canción falla, las demás continúan. La "
         "lista de importación se guarda en cada paso y se puede retomar después de cerrar el programa."),
    "Nenhuma lista de importação salva.": ("No saved import list.", "No hay ninguna lista de importación guardada."),
    "Relatórios do Modo automático e das exportações, guardados em {0}.":
        ("Reports from Auto mode and exports, saved in {0}.",
         "Informes del modo automático y de las exportaciones, guardados en {0}."),
    "{0} de {1}": ("{0} of {1}", "{0} de {1}"),
    "{0}. {1}  ·  começa quando a anterior terminar": ("{0}. {1}  ·  starts when the previous one finishes",
                                                       "{0}. {1}  ·  empieza cuando termine la anterior"),
    "Última lista: <b>{0}</b> — {1} músicas ({2}); {3} ainda por resolver.":
        ("Last list: <b>{0}</b> — {1} songs ({2}); {3} still to go.",
         "Última lista: <b>{0}</b> — {1} canciones ({2}); {3} todavía pendientes."),
    "{0} de {1} · calculando o tempo restante…": ("{0} of {1} · working out the time left…",
                                                  "{0} de {1} · calculando el tiempo restante…"),
    # YouTube preview
    "Baixa só um trecho de 30 s em uma pasta temporária e toca aqui no programa":
        ("Downloads only a 30 s clip into a temporary folder and plays it here in the program",
         "Descarga solo un fragmento de 30 s en una carpeta temporal y lo reproduce aquí en el programa"),
    "Abrir no YouTube": ("Open on YouTube", "Abrir en YouTube"),
    "Buscando o trecho no YouTube (alguns segundos)…": ("Getting the clip from YouTube (a few seconds)…",
                                                        "Buscando el fragmento en YouTube (unos segundos)…"),
    "Tocando a prévia": ("Playing the preview", "Reproduciendo la vista previa"),
    "{0}  Carregando a prévia…": ("{0}  Loading the preview…", "{0}  Cargando la vista previa…"),
    "Prévia indisponível agora ({0}). Tente de novo ou abra no YouTube.":
        ("Preview unavailable right now ({0}). Try again or open it on YouTube.",
         "Vista previa no disponible ahora ({0}). Inténtalo de nuevo o ábrela en YouTube."),
}

T.update({  # anime formats (Shown table)
    "série": ("series", "serie"),
    "série curta": ("short series", "serie corta"),
    "filme": ("movie", "película"),
    "OVA": ("OVA", "OVA"),
    "ONA": ("ONA", "ONA"),
    "especial": ("special", "especial"),
    "clipe": ("music video", "videoclip"),
})
