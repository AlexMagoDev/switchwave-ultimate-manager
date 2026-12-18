"""Source of shum/assets/i18n/en.json and es.json (key = the Portuguese text in the code). Written by hand, for a
native reader: same meaning and tone, not word for word. Run: python packaging/i18n_tables.py"""

import json
from pathlib import Path

# pt: (en, es)
T = {
    # side menu
    "Início": ("Home", "Inicio"),
    "Biblioteca": ("Library", "Biblioteca"),
    "Explorar": ("Explore", "Explorar"),
    "Importar Playlist": ("Import Playlist", "Importar playlist"),
    "Modo Anime": ("Anime Mode", "Modo anime"),
    "Gerar Chart (IA)": ("AI Chart Maker", "Crear chart (IA)"),
    "Ferramentas": ("Tools", "Herramientas"),
    "Vídeos e Compressão": ("Music Videos", "Videos y compresión"),
    "Letras Sincronizadas": ("Synced Lyrics", "Letras sincronizadas"),
    "Central de Downloads": ("Downloads", "Descargas"),
    "Diagnóstico": ("Health Check", "Diagnóstico"),
    "Programas extras": ("Extra Programs", "Programas extra"),
    "Configurações": ("Settings", "Ajustes"),
    # first steps
    "Primeiros passos": ("Getting started", "Primeros pasos"),
    "Quatro passos para o SwitchWave funcionar (dá para mudar depois em Configurações).":
        ("Four steps to get SwitchWave ready (you can change them later in Settings).",
         "Cuatro pasos para dejar SwitchWave listo (puedes cambiarlos después en Ajustes)."),
    "Idioma do programa": ("Program language", "Idioma del programa"),
    "Para qual jogo são as músicas?": ("Which game are the songs for?", "¿Para qué juego son las canciones?"),
    "Pasta onde as músicas ficam": ("Folder where your songs are", "Carpeta donde están tus canciones"),
    "Programas extras (instale só o que for usar)": ("Extra programs (install only what you need)",
                                                     "Programas extra (instala solo lo que vayas a usar)"),
    "Escolher pasta…": ("Choose folder…", "Elegir carpeta…"),
    "Baixar charts não precisa de nenhum programa extra.": ("Downloading charts needs no extra program.",
                                                            "Para descargar charts no hace falta ningún programa extra."),
    "Instalar": ("Install", "Instalar"),
    "Instalado": ("Installed", "Instalado"),
    "Concluir": ("Done", "Listo"),
    "Nenhuma pasta escolhida": ("No folder chosen", "Ninguna carpeta elegida"),
    "Escolha o jogo e a pasta para concluir.": ("Choose the game and the folder to finish.",
                                                "Elige el juego y la carpeta para terminar."),
    "Necessário para baixar, converter e comprimir vídeos": ("Needed to download, convert and compress videos",
                                                             "Necesario para descargar, convertir y comprimir videos"),
    "Necessário para baixar vídeos do YouTube": ("Needed to download YouTube videos",
                                                 "Necesario para descargar videos de YouTube"),
    "Necessário para instalar pacotes .7z e .rar": ("Needed to install .7z and .rar packs",
                                                    "Necesario para instalar paquetes .7z y .rar"),
    "Necessário para criar charts com IA": ("Needed to make charts with AI", "Necesario para crear charts con IA"),
    "usado para baixar, converter e comprimir vídeos": ("used to download, convert and compress videos",
                                                       "se usa para descargar, convertir y comprimir videos"),
    "usado para baixar vídeos do YouTube": ("used to download YouTube videos", "se usa para descargar videos de YouTube"),
    "usado para instalar pacotes .7z e .rar": ("used to install .7z and .rar packs",
                                              "se usa para instalar paquetes .7z y .rar"),
    "usado para criar charts com IA": ("used to make charts with AI", "se usa para crear charts con IA"),
    # settings
    "Sobre o SwitchWave": ("About SwitchWave", "Acerca de SwitchWave"),
    "Geral": ("General", "General"),
    "Aparência": ("Appearance", "Apariencia"),
    "Vídeos e processamento": ("Videos and processing", "Videos y procesamiento"),
    "Aplicar configurações": ("Apply settings", "Aplicar ajustes"),
    "Salva e aplica todas as categorias de uma vez": ("Saves and applies every category at once",
                                                      "Guarda y aplica todas las categorías a la vez"),
    "Configurações salvas.": ("Settings saved.", "Ajustes guardados."),
    "Procurar…": ("Browse…", "Examinar…"),
    "Pasta das músicas": ("Songs folder", "Carpeta de canciones"),
    "Jogo e segurança": ("Game and safety", "Juego y seguridad"),
    "Jogo": ("Game", "Juego"),
    "Muda os avisos da biblioteca e o destino da exportação": ("Changes the library warnings and where songs are exported",
                                                               "Cambia los avisos de la biblioteca y el destino de la exportación"),
    "Mostrar os primeiros passos no Início": ("Show Getting started on the Home screen",
                                              "Mostrar los primeros pasos en Inicio"),
    "Modo de simulação: mostrar o que seria feito, sem gravar nada": ("Simulation mode: show what would be done, without saving anything",
                                                                      "Modo simulación: mostrar lo que se haría, sin guardar nada"),
    "Considerar vídeo grande acima de": ("Treat a video as large above", "Considerar grande un video de más de"),
    "Formato e qualidade de cada conversão são escolhidos na tela Vídeos e Compressão. As conversões se ajustam "
    "sozinhas: quando o PC está ocupado elas cedem a vez, e voltam à velocidade total quando ele libera.":
        ("Format and quality are chosen on the Music Videos screen. Conversions adjust on their own: when "
         "your PC is busy they step aside, and go back to full speed once it is free again.",
         "El formato y la calidad se eligen en la pantalla Videos y compresión. Las conversiones se ajustan solas: "
         "cuando el PC está ocupado ceden el paso y vuelven a toda velocidad cuando se libera."),
    "Idioma": ("Language", "Idioma"),
    "Ao trocar o idioma o programa reinicia sozinho.": ("The program restarts by itself when you change the language.",
                                                        "El programa se reinicia solo al cambiar el idioma."),
    "Tema": ("Theme", "Tema"),
    "Escuro": ("Dark", "Oscuro"),
    "Cinza": ("Gray", "Gris"),
    "Claro": ("Light", "Claro"),
    "Ao trocar o tema o programa reinicia sozinho, para todas as telas mudarem juntas.":
        ("The program restarts by itself when you change the theme, so every screen changes together.",
         "El programa se reinicia solo al cambiar el tema, para que todas las pantallas cambien a la vez."),
    "Frases do Início": ("Home greetings", "Saludos de Inicio"),
    "Masculino (Bem-vindo)": ("Masculine (Bem-vindo)", "Masculino (Bienvenido)"),
    "Feminino (Bem-vinda)": ("Feminine (Bem-vinda)", "Femenino (Bienvenida)"),
    "As frases de boas-vindas do Início, no masculino ou no feminino.":
        ("The welcome lines on the Home screen, in the masculine or feminine form.",
         "Los saludos de Inicio, en masculino o en femenino."),
    "Animação da palheta ao abrir o programa": ("Guitar pick animation when the program opens",
                                                "Animación de la púa al abrir el programa"),
    "Solo de guitarra junto com a animação": ("Guitar solo with the animation", "Solo de guitarra con la animación"),
    "Som dos avisos (uma nota de guitarra)": ("Notification sound (one guitar note)",
                                              "Sonido de los avisos (una nota de guitarra)"),
}

import runpy

for part in sorted((Path(__file__).resolve().parent / "i18n").glob("*.py")):  # one file per group of screens
    for k, v in runpy.run_path(str(part))["T"].items():
        assert k not in T or T[k] == v, k
        assert len(v) == 2 and all(v), k
        T[k] = v

out = Path(__file__).resolve().parents[1] / "shum" / "assets" / "i18n"
out.mkdir(parents=True, exist_ok=True)
for i, lang in enumerate(("en", "es")):
    (out / f"{lang}.json").write_text(json.dumps({k: v[i] for k, v in T.items()}, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
print(len(T), "textos")
