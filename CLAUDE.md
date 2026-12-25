# Radar Vial - notas para Claude Code

Herramienta del Laboratorio de Innovación del Observatorio Humanitario de Cruz Roja Argentina: detecta y
cuantifica las notas de prensa sobre siniestros viales en Argentina y las muestra en un dashboard estático
(`docs/`, GitHub Pages). **La unidad de análisis es el siniestro, no la nota**: diez notas sobre el mismo
choque son un evento con diez fuentes. Hermano del Radar Humanitario (`Desktop\NEWS-OCHRA`), del que toma
la carga de config, el historial y los lectores de feeds; acá no hay mails.

## Estado por etapas
1. Recolección: hecha y probada contra la red real (Google News + RSS + sitemaps, historial, resolución de
   links, descarga, comando `fuentes`).
2. Filtro y extracción: hecho, conectado en `diario` y `reprocesar`, probado con API simulada
   (`tests/test_pipeline.py`) y con la API real. Medición del 20-11-2026 contra las 20 notas anotadas: todos los
   campos coincidieron (USD 0,15 las 20 notas). Es preliminar: las anotaciones son borrador hecho por Claude y
   muchas aceptan alternativas; el equipo tiene que validarlas.
3. Geografía y eventos: hecho y conectado al final de `diario` y `reprocesar` (`pipeline.geo_y_eventos`);
   probado con datos reales: 380 fichas del 13 al 20-11-2026 -> 169 siniestros (77 con más de una fuente).
4. Dashboard: hecho (`docs/`, sitio estático) y probado en el navegador, en escritorio y en celular, con datos
   reales y con `demo`. `diario` y `reprocesar` publican en `docs/data/` (con `--sin-publicar`, en
   `salida/vista_previa/`).
5. Automatización y documentación: hecho. `.github/workflows/radar-vial.yml` (validado con actionlint, todavía
   sin correr en GitHub), README.md para Windows, METODOLOGIA.md. Falta: crear el repositorio, cargar el secreto
   y la primera corrida en Actions (ver Pendientes).

## Mapa del proyecto
- `config/config.yaml` - modelos, ventanas, límites, parámetros de red.
- `config/consultas.yaml` - términos que se cruzan con cada jurisdicción en Google News (una búsqueda por par,
  **sin OR**: Google News devuelve mucho menos con OR, medido el 19-11-2026), términos para las ciudades,
  búsquedas de contexto vial y palabras clave del prefiltro de los feeds y sitemaps de medios.
- `config/provincias.yaml` - las 24 jurisdicciones con id INDEC/Georef (verificados), `busqueda`, `ciudades`, alias.
- `config/fuentes.yaml` - catálogo de medios (lo genera `scripts/descubrir_fuentes.py`, se edita a mano):
  `feeds` (RSS), `sitemap` (sitemap de noticias, se lee si no hay feed), `activo`, `verificar`.
  `oficiales`: ANSV, ONG y organismos provinciales, solo como referencia (no se cuentan).
- `radar_vial/red.py` - sesión HTTP con timeout, reintentos y pausa por servidor.
- `radar_vial/recolectar.py` - arma las tareas (GN, RSS, sitemap), lee con ventana de 48 h, prefiltra los
  feeds de medios por palabras clave y fusiona la misma nota llegada por varias vías (`fusionar`).
- `radar_vial/dominios.py` - descubre feeds y sitemaps de noticias de cada dominio (caché en `data/cache/dominios.json`).
- `radar_vial/resolver.py` - URL original de los links de Google News (buscando el título en el sitemap y el RSS
  del medio), descarga con trafilatura respetando robots.txt, caché temporal de textos.
- `radar_vial/historial.py` - URL canónica, hash de título distintivo, estados y reintentos, 90 días.
- `radar_vial/pipeline.py` - `correr_diario`: recolectar -> historial -> filtro -> resolver y bajar (solo las
  relevantes) -> deduplicar por URL canónica -> extracción -> `data/notas.jsonl`. Tope por corrida
  (`limites.max_extraccion_por_corrida`): lo que no entra va a una cola en la caché temporal. `reprocesar`
  rehace fichas desde la caché de textos.
- `radar_vial/claude.py` - una llamada = un JSON con salida estructurada (`output_config.format`); esfuerzo por
  etapa; `cache_control` en el sistema; respaldo por rechazo (`fallbacks: "default"`) solo en Sonnet 5.5;
  tokens y costo estimado a `data/costos.jsonl` (precios en config.yaml).
- `radar_vial/filtrar.py` (Haiku, lotes de 40, solo título y bajada; ante la duda deja pasar) y
  `radar_vial/extraer.py` (Sonnet: confirma categoría y arma una ficha por siniestro; `choque_sin_detalle` se
  sumó a la lista de tipos porque muchas notas dicen solo "chocaron").
- `radar_vial/privacidad.py` - segunda red: detecta nombres en el texto original con los patrones de la prensa
  y los saca de la ficha; quita edades exactas del resumen.
- `radar_vial/auditoria.py` - dos CSV: muestra de fichas (`generar`) y de la agrupación (`generar_eventos`:
  siniestros fusionados "¿son el mismo?" y pares de la misma localidad y fecha "¿son distintos?").
- `radar_vial/geo.py` - Georef: localidad dentro de la provincia (prefiere nombre exacto e id corto: localidad,
  no barrio), si no departamento, si no centroide de provincia (`centro` propio para Tierra del Fuego). "La
  capital" -> `capital` de provincias.yaml. Sin provincia, se infiere (marcada `provincia_inferida` e
  `inferida_de`) si la localidad está en una sola provincia o en la del medio; si no hay localidad, de la
  provincia del medio (si las búsquedas no la contradicen) o de la única provincia por cuyas búsquedas de
  Google News llegó la nota (`provincias_busqueda`, guardado en cada nota). Caché en `data/cache/georef.json`.
  Se guarda en cada ficha (`geo`); las de nivel "ninguno" y las `pendiente` se reintentan en cada corrida
  (ver "Georef caída y corridas cortadas").
- `radar_vial/eventos.py` - `agrupar`: fichas en orden de publicación, candidatos de ±2 días (índice por fecha),
  `comparar` da (compatibles, puntaje). Reglas de conteo del 20-11-2026 (tras una revisión que encontró 6 de 41
  muertes duplicadas; quedaron 217 siniestros y 37): (1) nota de seguimiento = fecha aproximada posterior, hasta
  `DIAS_SEGUIMIENTO` (14): candidata solo con puntaje >= 3 y siempre por `Desempate`; (2) la provincia inferida no
  contradice (`_prov_segura`), con la misma exigencia; al consolidar gana la provincia confirmada; (3) los
  números son calles si la vía no es ruta ("Calles 19 y 46"); (4) localidad sin ubicar que contiene a la otra
  cuenta como la misma; (5) fallecidos = máximo entre notas completas, salvo que lo dé una sola nota y al menos 3
  notas completas publicadas después den una cifra menor (`_fallecidos`, 24-11-2026: una nota del choque fatal de la
  Panamericana del 21-11 quedó con fecha 22-11 y le pasaba 3 muertes al choque sin víctimas del día siguiente). Sin lugar y sin puntaje la comparación
  es `NEUTRA` (ni suma ni contradice). Contradicciones duras: provincias distintas, más de 1 día (2 si la fecha
  es aproximada), rutas con distinto número, km a más de 30 entre localidades distintas, dos esquinas distintas
  (cada una con 2 calles y ninguna en común; se ignoran palabras genéricas como bulevar o rotonda, el nombre de
  la localidad y errores de tipeo), dos fichas de una misma nota. `comparar_detalle` marca cada contradicción
  como absoluta (provincia, fecha, número de ruta, km lejanos en otra localidad) o tolerable (dos esquinas).
  `Evento.evaluar`: una absoluta con cualquier ficha deja afuera; una tolerable solo si contradice a la mayoría
  de las fichas del evento (una nota con una calle mal no bloquea), y cada una resta 1. Puntaje >= 4 con margen
  de 1 y ficha no débil: se fusiona; dudoso (o ficha solo de título): `Desempate`
  con Claude, que ve fichas y títulos (de la caché temporal); solo fusiona con seguridad alta o media; decisión
  guardada en `data/cache/decisiones_eventos.json`. `consolidar`: dato más completo, víctimas de la nota más
  reciente, tipo específico sobre "sin detalle". Se rehace todo en cada corrida y `asignar_ids` conserva ids
  (`ev_AAAAMMDD_<prov>_<hash>`). Salida: `data/eventos.jsonl`. Para revisar la agrupación: buscar eventos con
  fichas de localidades o vehículos distintos (fusión de más) y pares de eventos de la misma localidad y fecha
  (fusión faltante); así se encontraron los casos de Villa María, Canals, Posadas y Mocoretá del 20-11-2026.
- Tope por corrida (`max_extraccion_por_corrida`, 700 desde el 25-11-2026) con `cupo_contexto` (50) reservado
  para las notas de contexto (`pipeline.elegir_para_extraer`). Las notas con ficha de solo título (`previo`
  en `solo_titulo`) se reintentan **fuera del tope** (`reintentos` en el resumen): solo vuelven a la extracción si
  esta vez se consigue el texto. Con 400 y los reintentos adentro, la cola creció de 0 a 835 en cinco días (el
  25-11 los reintentos sin texto se llevaron 146 de los 400 lugares, porque la corrida cayó 8 h después de la
  anterior). El registro de la corrida dice cuántas postergadas son de siniestros y cuántas notas vencieron en la
  cola (`cargar_pendientes(log=...)`): si vencen siniestros seguido, el tope no alcanza.
- `tests/fixtures/notas_anotadas.yaml` - 20 notas reales (URL + anotación **borrador**, a validar por el equipo);
  `tests/medir_extraccion.py` baja los textos a la caché, extrae y reporta precisión por campo.

## Mediciones (20-11-2026)
- Primera corrida real (`diario --sin-publicar --tope 50`): 1.847 notas candidatas en 48 h; el filtro marcó 494
  siniestros y 182 de contexto (676 relevantes, 37%). Duración 12 min (unos 8 de recolección). Costo: filtro
  USD 0,05; extracción USD 0,30 por 49 notas (unos USD 0,006 por nota). 7 de 50 notas quedaron solo con título.
- El mismo siniestro llega por muchos medios (un choque en San Juan: unas 10 notas): la etapa de eventos es la
  que convierte notas en siniestros.
- Precisión contra las 20 notas anotadas (borrador): Sonnet 5.5 con esfuerzo medium, 1 diferencia en unos 180
  campos (USD 0,15); Haiku 5.5, 5 diferencias (USD 0,013). Se dejó Sonnet.
- Tercera corrida (`diario --si-no-corrio-hoy`, como en Actions): vació la cola (225) y extrajo 278 notas (83
  de siniestros, 160 de contexto gracias al cupo, 35 descartadas al leerlas), 76 solo con título; USD 1,68,
  22 min, sin errores. Quedaron 216 siniestros a partir de 473 fichas (90 con más de una fuente).
- Contexto: 162 notas -> 129 novedades con umbral 0,25 de parecido de resúmenes (0,35 dejaba duplicados, 0,20
  mezclaba novedades distintas). 68 de las 129 son partes de estado de rutas: tapan normas, controles y campañas.
- Ajustes de consigna que salieron de la corrida real: el resumen no habla de la nota; no se mencionan
  ocupaciones ni vínculos (si aparecen, `privacidad` marca la ficha "revisar"); una alcoholemia negativa no es
  un factor.

## Dashboard (docs/)
- `radar_vial/agregados.py` escribe `docs/data/`: `eventos.json` (últimos 31 días o todo desde el
  inicio del registro, campos vacíos omitidos, con `n_fuentes` pero **sin los enlaces**), `fuentes/AAAA-MM-DD.json`
  (los enlaces a las notas, un archivo por día del hecho: `{id: [[medio, url], ...]}`, hasta `MAX_FUENTES` = 6 por
  siniestro, que es lo que muestra la lista; se borran los de días que ya no se publican), `serie_diaria.json` (todo el histórico por día y provincia:
  siniestros, fallecidos, heridos y lo mismo solo de titulares), `resumen_semana.json` (7 días completos hasta
  ayer contra los 7 anteriores; los 2 últimos días "en carga"), `contexto.json` (agrupado entre medios por
  subtipo, provincia, fecha y parecido del resumen) y `meta.json` (provincias con población, oficiales).
- `docs/index.html` + `docs/assets/app.js` + `estilos.css`: sin backend. Chart.js 4.4.1 y Leaflet 1.9.4 desde
  cdnjs con hash de integridad (SRI); si se cambia la versión, recalcular el hash. Teselas Argenmap del IGN
  (TMS, `tms: true`). Mapa: `docs/data/provincias.geojson`, generado una vez con `scripts/preparar_mapa.py`
  (WFS del IGN simplificado; sin el sector antártico, que la proyección web no puede mostrar; hay una nota).
- Reglas del tablero: los textos de los datos van siempre con `textContent` (función `el`), nunca innerHTML;
  números con `Intl.NumberFormat("es-AR")`; texto chico en rojo con #C11F2A (AA), #E73743 solo para marcas
  de datos y filetes; un solo color de datos por gráfico; siniestros y fallecidos en gráficos separados (sin
  doble eje); cada gráfico tiene su tabla en "Ver datos"; casilla para excluir los siniestros solo de titulares.
- Mayúscula inicial en todo lo que se muestra (pedido del equipo, 20-11-2026): títulos y etiquetas sin la
  minúscula de los titulares de la marca (nada de `text-transform: lowercase`). `agregados` publica localidad,
  vía, resumen, organismo y medio con `texto.mayuscula_inicial`; `texto.nombre_medio` limpia los medios que se
  presentan con su dirección ("https://www.diarioya.ar/" -> "Diarioya.ar").
- Lectura honesta (revisión del 20-11-2026): las variaciones comparan solo días cerrados (hasta `corte` menos
  `dias_en_carga`) contra la misma cantidad de días anteriores, y con base menor a 20 (`BASE_MINIMA_PCT`) muestran
  la diferencia en cantidad, no en porcentaje; la semana en curso del histórico no se compara. El mapa no pinta la
  tasa con menos de 5 siniestros (`MIN_CASOS_TASA`) y avisa que el color depende de la cobertura de prensa. El
  rango personalizado se acota al calendario. Contexto vial con filtro por tipo y "Ver más".
- Pedidos del equipo (20-11-2026): en las tarjetas, flecha roja si sube y verde (#1A7F37) si baja (en siniestros
  subir es malo; el equipo lo pidió al revés y lo invirtió el mismo día). Filtro general de provincia (`estado.provincia`,
  `elegirProvincia`, `filaDia`): aplica a tarjetas, series, distribuciones, rutas, lista, contexto e histórico; el mapa
  sigue pintando todas, resalta y encuadra la elegida, y un clic en una provincia la elige. La lista de siniestros va
  plegada (`details.lista`) con filtros de tipo, vehículo, vía, víctimas fatales y cantidad de fuentes.
- "Siniestros por día" (`dibujarComposicion`, `graficoApilado`): barras apiladas en tres partes (con personas
  fallecidas, sin, y solo titular), a lo ancho, con el total arriba y su tabla. El equipo descartó el mismo día la
  versión con un punto por siniestro: prefieren barras. "Cuándo ocurren" (`tarjetaCuando`): grilla de día de la
  semana por franja horaria, armada con `el` (es una tabla, no necesita "Ver datos"); reemplazó a las dos barras.
  Solo cuenta desde `inicio_cobertura` y muestra debajo de cada día cuántas veces aparece en el período (24-11-2026: con
  el registro empezado un miércoles, lunes y martes parecían días tranquilos). En la escala del mapa cada color va
  pegado a su etiqueta (`.escala .item`, sin corte de renglón entre los dos).
- Pantalla de acceso (pedido del equipo, 20-11-2026): `acceso()` en app.js compara el SHA-256 de lo que se escribe
  con `HUELLA_CLAVE` y recuerda el acceso en `localStorage`; recién ahí llama a `iniciar`. **Es una cortina, no
  seguridad**: el repositorio y `docs/data/` son públicos. La clave no se escribe en ningún archivo del repo (solo
  su huella); para cambiarla, reemplazar la huella. Protección real: repositorio privado y control de acceso del
  hosting.
- `inicio_cobertura` (config.yaml, 2026-11-18): desde cuándo registra el radar. Va en meta.json; el tablero no
  compara contra períodos que empiezan antes ("Sin datos completos"), pinta en gris los días y semanas previos y
  lo avisa. `resumen_semana.json` trae `periodo_completo` y `previo_completo`. La serie diaria tiene 6
  columnas (siniestros, fallecidos y heridos, y lo mismo solo de titulares) para que la casilla excluya todo.
- Población: INDEC, Censo 2022, resultados definitivos (total 45.892.285; el 46.044.703 que circula es el
  provisorio). Está en `config/provincias.yaml`.
- `python -m radar_vial demo` arma `salida/demo/` con siniestros ficticios (lugares reales, enlaces a
  example.org, aviso fijo de datos de ejemplo) y lo sirve en http://localhost:8000. `.claude/launch.json` tiene
  `radar-vial-demo` y `radar-vial-docs` (sirve docs/ en el puerto 8001) para la vista previa.
- Peso (26-11-2026, 3.526 siniestros desde el 18-10): los enlaces a las notas eran el 58% de `eventos.json` y el
  80% de lo que se descargaba (las direcciones de Google News no se comprimen). Se separaron por día: `eventos.json`
  pasó de 4,2 MB (1,6 MB comprimido) a 1,7 MB (0,26 MB), y la descarga inicial de datos quedó en 0,38 MB. La lista
  (`details.lista`, 20 filas por página) pide `data/fuentes/<día>.json` recién cuando está abierta y muestra ese día
  (`pedirFuentes`, `fuentesDe` en app.js; mediana 30 KB comprimido por día); mientras tanto, o si no llega, la celda
  muestra la cantidad ("3 fuentes"). app.js sigue aceptando eventos con `fuentes` adentro (datos viejos).
  `eventos.json` sin enlaces crece unos 7 KB comprimidos por día: revisar si pasa de 1 MB comprimido.

## Automatización (GitHub Actions)
- `.github/workflows/radar-vial.yml`: cron `17 9-21/2 * * *` (06:17 a 18:17 de Argentina, cada 2 h) con
  `diario --si-no-corrio-hoy`: corre una sola vez por día (`data/estado.json`, `radar_vial/estado.py`), porque
  los cron de GitHub llegan tarde o no llegan (lección del Radar Humanitario). Disparo manual: siempre corre, con
  `sin_publicar` y `tope` (los inputs entran por `env`, no pegados en el script; el tope se valida numérico).
- Pasos: pytest (y las mismas pruebas con el reloj adelantado, que solo avisan) -> caché de Actions de `data/cache/textos` (clave por corrida, restaura la última) -> diario (con
  límite propio de 75 min, antes de los 90 del job, para que los pasos siguientes alcancen a guardar) ->
  commit de `data/` (historial, notas, eventos, costos, estado y cachés públicas) y de `docs/data` si se publicó,
  con reintentos de push -> resumen de costos en la página de la corrida -> artefacto `salida/` (14 días) ->
  job `publicar` (Pages desde Actions: Settings > Pages > Source: GitHub Actions) solo si cambió `docs/data`.
- Secreto: `ANTHROPIC_API_KEY` (Settings > Secrets and variables > Actions). Nunca en el código ni en `.env.ejemplo`.
- Vercel (opcional): `vercel.json` sirve `docs/` sin instalar ni compilar; `ignoreCommand` evita redesplegar si
  `docs/` y `vercel.json` no cambiaron desde la última publicación de Vercel (`VERCEL_GIT_PREVIOUS_SHA`; sin
  publicación anterior, publica siempre). El proyecto en Vercel lo crea el equipo (Import del repositorio).
- Repositorio: `Sr4312/radar-vial`, **público** desde el 20-11-2026 (se creó privado; con el plan gratuito GitHub
  no permite Pages en privados y se pasó a público para publicar). Tablero: https://sr4312.github.io/radar-vial/.
  El job `publicar` corre si la variable del repositorio `PUBLICAR_PAGES` vale "true" (ya configurada) y la
  corrida publicó, o con el disparo manual `solo_publicar` (publica `docs/` sin correr el radar). No subir otros
  artefactos con `docs/` en la misma corrida: el 20-11-2026 `deploy-pages` falló con "No artifacts named
  github-pages" (el artefacto recién subido tardó en aparecer en la lista); el job reintenta una vez a los 30 s.
  No usar "Re-run failed jobs" en ese job: deja dos artefactos github-pages y falla; disparar `solo_publicar`.
- Los textos de las notas no migran: los que se bajan en Actions viven solo en la caché de Actions, y los de esta
  computadora solo acá. `reprocesar` corrido localmente solo rehace las notas procesadas en la misma máquina;
  para rehacer lo procesado en Actions, correrlo desde un workflow (o esperar a la corrida diaria).

## Pendientes conocidos
- Corridas programadas del 21 al 25-11-2026 (revisión del 25-11): una por día, todas sin errores, de 21 a 31 min,
  de USD 1,6 a 2,5; Google News no bloquea desde las IP de Actions (2 o 3 errores en 388 búsquedas y feeds). GitHub
  dispara solo 1 o 2 de los 7 horarios y con horas de atraso (la del 25-11 llegó a la 01:17 de Argentina y dejó el
  día marcado). Entre corridas pasaron de 23 a 28 h, dentro de la ventana de 48 h: vigilar que no se acerquen a 48.
- Primera corrida con tope 700 (26-11-2026, manual): 48,5 min, USD 5,00 (695 extracciones USD 3,18; 440 desempates
  USD 1,76), 264 reintentos fuera del tope, cola de 835 a 698 (152 de siniestros). Seguir mirando que la cola baje
  y cuántas notas de contexto vencen ("Cola: N notas vencieron" en el registro).
- Decisiones de costo que esperan al equipo (ver "Optimización"): Batch API, desempates con Haiku, ficha con salida
  más corta, y más extracciones en paralelo si el nivel de la cuenta de la API lo permite.
- Un tercio de las notas queda solo con el título (935 de 2.824 el 26-11-2026; generan el 63% de los desempates).
  Causas vistas: medios sin feed ni sitemap de noticias (solo queda Bing), medios que responden 403 a lectores
  automáticos, medios que no responden desde las IP de Actions pero sí desde la oficina (diarionorte.com,
  alertaurbana.com.ar, libertaddigital.com.ar) y sitemaps generales o comprimidos (`.xml.gz`) que `dominios.descubrir`
  no lee (solo toma los que dicen "news" o "noticia"). Los reintentos casi no rescatan: unos 28 de 700 (4%).
- Validar las 20 notas de `tests/fixtures/notas_anotadas.yaml` (borrador) y medir la precisión de la agrupación
  con las planillas de `auditoria`.
- 16 medios con `verificar: true` en `config/fuentes.yaml` (entre ellos La Voz, que bloquea lectores automáticos).

## Optimización (26-11-2026, con las corridas del 20 al 26-11 en la mano)
- **Dónde se va la plata** (día normal, unos USD 2,35): extracción 73% (la salida, unos 270 tokens por nota, es el
  42% del total; la consigna de 5.000 tokens se lee de la caché), desempates 25% (casi todo entrada: unos 1.860
  tokens por consulta, hasta 6 candidatos con 3 fichas cada uno), filtro 2%. El razonamiento casi no pesa: la
  salida es la ficha. Precios confirmados en la documentación el 26-11-2026 (Batch API: 50% menos, acumulable con
  la caché).
- **Dónde se va el tiempo**: no se sabía por etapa; ahora el resumen trae `tiempos_min` (recolección, filtro,
  resolución, extracción, geografía y eventos, tablero) y el registro lo muestra. Lo medido por las marcas del
  registro: recolección 5 min, filtro 2 a 5, resolución y extracción 10 a 25, eventos 3 a 13.
- **Hecho**: (1) `ruta_y_km`, `palabras_via` y la normalización de localidades recuerdan sus resultados
  (`lru_cache`): la agrupación normalizaba 5,7 millones de veces los mismos textos; una pasada sobre 2.482 fichas
  bajó de 24 s a 6 s con el mismo resultado exacto (crecía 3 s por cada día de historia). (2) Los lotes del filtro
  van de a 4 (`filtros_en_paralelo`). (3) La primera extracción va sola y deja escrita la caché de la consigna
  (antes la escribían las 4 que arrancaban juntas). (4) Enlaces del tablero por día (ver Dashboard). (5) Pruebas
  sin fechas fijas y reloj adelantado (`tests/conftest.py`, `RADAR_VIAL_DIAS_ADELANTE`): el arreglo de la mañana
  había dejado otra fecha fija que iba a frenar las corridas entre el 16 y el 21-12. El workflow las corre a +10,
  +40 y +400 días como aviso, sin frenar.
- **Probado y descartado**: preguntar los desempates de a varios en la corrida diaria. Las preguntas de una ronda se
  arman sin saber qué se fusionó en esa ronda y parte queda vieja: simulado con los datos reales y respuestas
  ficticias, hasta 72% más consultas pagas (y el resultado puede diferir) para ahorrar unos 3 minutos. Queda en
  serie (`desempates_en_paralelo: 1`); el mecanismo vive en `eventos.adelantar_desempates` y lo usa `historico`.
  De paso se corrigió ahí un desperdicio: la decisión se anotaba con el ancla del candidato al momento de preguntar
  (ya con notas posteriores) y la pasada siguiente no la reconocía; 301 de 1.326 preguntas se repetían en cada
  ronda. Ahora se usa la `foto` del candidato de cuando le tocó a la ficha (`Desempate.foto`, `preguntar(vistos=)`).
- **Sin decidir, porque cambian costo o calidad** (ninguna se aplicó): Batch API para la extracción (la mitad de
  precio en el 73% de la cuenta; la corrida tendría que esperar el lote, sin plazo garantizado, y no admite el
  respaldo por rechazo); desempates con Haiku (el 25% de la cuenta pasaría a casi nada; hay que medir contra las
  decisiones de Sonnet); ficha con claves cortas o sin campos nulos (unos 100 tokens menos de salida por nota,
  10 a 14% de la cuenta; medir con `tests/medir_extraccion.py`); `extracciones_en_paralelo` de 4 a 8 (la extracción
  es la etapa más larga) si los límites de la cuenta lo permiten. Cualquier medición con la API cuesta plata: pedir
  el visto bueno antes.

## Estados del historial
`descartada`, `siniestro`, `contexto`, `duplicada`, `sin_texto` son finales. `solo_titulo` (ficha hecha solo con
el título porque no se encontró la URL o no se pudo bajar), `pendiente` (falló la extracción) y `sin_resolver`
se reintentan hasta 3 veces; si una corrida posterior consigue el texto, la ficha se rehace (mismo `id_nota`).

Reglas del historial y de la corrida (revisión del 20-11-2026; pruebas en `tests/test_pipeline.py`):
- Un registro es de una sola nota. Una duplicada **no** se registra con `historial.registrar` (con la clave canónica
  encontraría el registro de la original y lo pisaría: así se extrajo dos veces una nota de Bariloche): sus claves
  pasan a `alias` de la original (`agregar_alias`). Al cambiar una clave, la anterior queda de alias.
- `hash_titulo(titulo, sitio)`: por medio y solo `DIAS_HASH_TITULO` (7) días. Una nota ya vista conserva su `id_nota`
  aunque Google News la entregue con otro id; la cola se une a lo recolectado con `fusionar`.
- Corrida que se puede cortar: `guardar_avance` cada 25 extracciones y ante cualquier excepción; mientras corre, la
  cola incluye lo que se está procesando; al final vuelven a la cola las postergadas, las extracciones fallidas y
  las que el filtro no evaluó. La cola descarta lo de más de `DIAS_EN_COLA` (7). Escrituras con archivo temporal.
- `resumen["incompleta"]`: si falla más de la mitad de la recolección, del filtro o de la extracción, `diario` sale
  con error y no marca el día (el siguiente intento del cron la repite). Con `--tope` tampoco se marca.
- El cupo de contexto no pasa de un tercio del tope. En Actions la caché de textos se guarda aunque el job falle
  (`actions/cache/restore` + `actions/cache/save` con `always()`).

## Georef caída y corridas cortadas (10-12-2026)
- Qué pasó: Georef (apis.datos.gob.ar) dejó de responder el 6-12-2026 (error 522 a los 20 s, o nada). Cada consulta
  esperaba 25 s tres veces y las fallas no se guardan, así que tres corridas (dos el 6-12, una el 9-12) se quedaron
  en `geo.completar_notas` hasta que Actions cortó el paso a los 75 minutos. La pista: el registro termina en
  "Reintentos..." y las fichas de esa corrida quedan sin `geo`. No fueron los desempates.
- Qué se perdió: nada de lo pagado (las notas extraídas ya estaban guardadas), pero el gasto de esas corridas no
  quedó en `data/costos.jsonl` (unas 1.470 notas, estimado USD 7 a 8) y esos días no se agrupó ni se publicó. Las
  corridas del 7 y el 8-12 sí terminaron porque Georef respondía error rápido: dejaron unas 470 fichas a nivel
  provincia aunque tenían localidad.
- Arreglo en `geo.py`: 10 s por consulta y sin reintentos (`TIMEOUT_SEGUNDOS`); tras 3 fallas seguidas
  (`FALLAS_PARA_CORTAR`) no se consulta más en esa corrida (`Georef.caida`); un 4xx no cuenta como caída. La ficha
  resuelta con alguna consulta sin respuesta lleva `geo.pendiente` y se vuelve a mirar en cada corrida, igual que
  las de nivel "ninguno" y las de nivel "provincia" que tienen localidad o departamento (`_hay_que_mirar`: gratis
  si Georef ya había respondido, porque está en caché; comprobado que da lo mismo en 577 fichas). Medido con los
  datos reales y Georef caída: 33 s en vez de más de 50 min, 584 fichas pendientes.
- Presupuesto de tiempo: `limites.minutos_para_consultas` (60, contados desde el comienzo de la corrida). Pasado
  ese momento no se consulta a Georef ni se preguntan desempates (`Georef.limite`, `Desempate.limite`): lo dudoso
  queda como siniestro aparte, **sin anotar decisión**, y se pregunta en la corrida siguiente. La corrida publica y
  marca el día. El registro avisa ("casos dudosos quedaron sin preguntar", "Georef no responde") y el resumen trae
  `geo_pendientes`.
- Corrida cortada: las decisiones de desempate se guardan cada 25 (`Desempate.GUARDAR_CADA`) y al cortarse
  (`armar_eventos`, con archivo temporal); el costo se anota también si se corta en geografía, eventos o tablero
  (`interrumpida` y `etapa` en costos.jsonl). `diario` trata SIGTERM como Ctrl+C y el workflow lo lanza con
  `exec`, para que la señal de Actions llegue a Python. **Esto último no se probó en Actions**: lo que protege de
  verdad es que la corrida ya no se cuelga.
- Desempates: medido en seco el 10-12-2026, de 263 preguntas pendientes solo 10 eran repetidas (4%); crecen con las
  fichas nuevas (el 7-12 hubo 569 porque juntó las fichas de las dos corridas cortadas del 6-12), no por decisiones
  que no se reconocen. 223 de las 263 llevan el máximo de 6 candidatos. La agrupación en seco de 8.207 fichas tardó
  75 s en esta computadora: crece con la historia, mirar si pasa de unos minutos.

## Recuperación histórica (20-11-2026: del 18-10 al 17-11)
- `python -m radar_vial historico recolectar|procesar|eventos|tablero|estado`. Usa la **cuenta de Claude** con
  `claude -p` (`radar_vial/cuenta.py`, `ClaudeCuenta`, misma interfaz que `Claude.json`), no la API: corre en esta
  computadora, con el entorno sin `ANTHROPIC_API_KEY` y comprobando `apiKeySource == "none"` en cada llamada (si no,
  `AutenticacionNoEsCuenta` corta todo). Sin herramientas, plugins, MCP ni configuración (`--setting-sources ""`,
  carpeta vacía), y `--no-session-persistence` para que los textos con nombres no queden en el historial de Claude
  Code. No usar `--bare`: ignora la cuenta y solo acepta clave de API.
- Al límite de uso de la cuenta (`rate_limit_event` con `rejected`) levanta `LimiteCuenta`: `procesar` guarda y sale
  con código 3; se retoma con el mismo comando después de la hora de reinicio.
- Google News respeta `after:`/`before:`; con ventanas de 2 días devuelve más que con una semana (medido: Córdoba
  "choque", 50 notas en 2 días contra 36 en una semana). Solo búsquedas de siniestros; los feeds y sitemaps no
  sirven para fechas viejas. Las notas de contexto no se extraen.
- Archivos aparte: `data/historico/` (fichas, historial, siniestros, georef, decisiones, `uso_cuenta.jsonl` con
  tokens, no dólares) y `data/cache/historico/` (notas con títulos, fuera de git). `historico tablero` arma una vista
  en salida/historico/. **Desde el 24-11-2026 el tablero los suma** (pedido del equipo para la presentación, sin
  marcarlos distinto): `agregados.cargar_todos` toma los recuperados de `inicio_cobertura` (18-10) al día anterior a
  `inicio_diario` (18-11) y los del diario desde ahí (cada día de una sola fuente); `eventos.json` lleva todo desde el
  inicio (4 MB, 1,6 MB comprimido) y `meta.dias_eventos` los días publicados. Ojo: las muertes recuperadas están
  infladas por duplicados de solo titular (205 por semana en la del 19-10 contra 70 a 85 del diario; un mismo
  fallecido de Santa Fe del 2-11 aparecía en 8 siniestros de 8 medios). **Revisión manual del 24-11-2026**
  (`radar_vial/revision.py`, `data/historico/revision.json`, se aplica en `cargar_todos`): 564 siniestros recuperados
  con muertes leídos uno por uno; se excluyen 47 de otros países (con medio extranjero o masivos sin ubicar, con la
  provincia deducida del medio: "Córdoba" de Veracruz, Colombia o España, "Misiones" de Paraguay, "San Luis" Potosí),
  15 balances, 11 seguimientos o no choques, y se fusionan 73 duplicados. Muertes por semana: 205 -> 143 (19-10),
  163 -> 103, 161 -> 90, 110 -> 85. Si se rehace `historico eventos`, revisar que los ids sigan existiendo.
- Calidad menor que la del diario: muchas notas quedan solo con el título. Las fichas llevan `origen: "historico"`.
  Medido el 22-11-2026: 15.544 notas recolectadas, 6.628 de siniestros, 6.032 con fichas. **Bing Noticias solo
  encuentra notas de las últimas ~2 semanas**: las publicadas más de 14 días antes de la corrida no se resuelven
  (del 18-10 al 7-11, un 5% con texto; del 8-11 en adelante, la mitad). Las del 12 al 15-11 se volvieron a resolver al
  probar, las viejas no: es la ventana de Bing, no un error. Para otra recuperación, correr `procesar` en tandas a
  medida que pasan los días (o resolver las notas dentro de las 2 semanas) si se quiere texto completo.
- Desempates en paralelo (`historico.adelantar_desempates`): la agrupación va en serie y cada desempate con la
  cuenta tarda unos 4,5 s; con fichas de solo título son unos 5.000 casos (6 h y media en serie). Se agrupa en seco,
  se juntan las preguntas que no están en `decisiones_eventos.json` y se responden de a 4 (`Desempate.previa` y
  `Desempate.preguntar`, mismas reglas y consigna); se repite con las que aparecen al fusionar, y `armar_eventos`
  pregunta en serie lo que falte. Unos 30 casos por minuto.
- Informe: `scripts/analizar_historico.py [eventos.jsonl] [cifras.json]` y `scripts/generar_informe_historico.py
  cifras.json textos.json salida.html` (gráficos SVG, sin bibliotecas). La configuración `radar-vial-historico` de
  `.claude/launch.json` sirve `salida/historico/` en el puerto 8002. No comparar a través del 8-11: la mayor parte
  del cambio en cantidad es por la caída de notas con texto, no por los siniestros.

## Comparación con la ANSV (10-12-2026)
- `scripts/comparar_ansv.py [carpeta_datos] [referencia.json] [carpeta_salida]` cruza `docs/data` con el informe
  preliminar de siniestralidad fatal de la ANSV (ene-sep 2026, datos al 5/11, sin CABA), transcripto a mano en
  `data/referencias/ansv_2026_ene-sep.json` (provincias y meses suman los totales). Escribe
  `salida/comparacion_ansv/index.html`; `radar-vial-comparacion` lo sirve en el puerto 8003. Para un informe nuevo:
  otro JSON con la misma forma y revisar los textos del script, que están escritos para estos datos.
- Los períodos no se superponen: ritmo por día (solo la corrida diaria) y proporciones sobre datos válidos (todo el
  registro), nunca totales; CABA afuera de los dos lados; provincias por siniestros fatales (la ANSV ajusta x1,3 las
  víctimas de Buenos Aires y Mendoza). Equivalencias: noche y madrugada = nocturno; rural = vías urbanas; atropello
  sin peatón = colisión; despiste se compara con choque.
- Resultado con los datos del 8-12: con texto 9,8 muertes por día contra 10,4 de la ANSV; con los de solo titulares,
  19,1. Horario casi igual (52% nocturno contra 53%); la prensa muestra más rutas nacionales y autopistas, y menos
  Tucumán y Buenos Aires. Muchas caídas de moto quedan como `despiste` (25 de 65). No se puede comparar el tipo de
  usuario de la víctima: la ficha registra vehículos, no quién murió.

## Decisiones que no hay que romper
- **Links de Google News**: no se decodifican con el servicio interno de Google (no documentado; el entorno lo
  bloqueó y es frágil). Se resuelven por título contra el sitemap de noticias o el RSS del propio medio y, si no
  aparece, buscando el título exacto en el RSS público de Bing Noticias (solo se acepta un resultado del mismo
  dominio y con el mismo título; `resolucion.bing` en config.yaml). Lo que no aparece queda `sin_resolver` y se
  reintenta (hasta 3 corridas). El filtro corre antes de resolver: solo se resuelven notas relevantes.
- **Privacidad**: el texto completo de las notas trae nombres de personas. Va solo a `data/cache/textos/`
  (gzip, 14 días, en `.gitignore`); en Actions se conserva con la caché de Actions, nunca en el repo. El
  historial guarda claves y estado, no títulos. El dashboard muestra el resumen propio y el nombre del medio
  como texto del link (los titulares pueden traer nombres).
- **Títulos genéricos** ("Murió un motociclista en un choque") no deduplican: `titulo_distintivo` exige 5
  palabras no genéricas. Preferimos procesar dos veces a fusionar dos siniestros distintos.
- **robots.txt** se respeta al bajar notas. Se lee lo que los medios publican para lectores automáticos
  (feeds, sitemaps). User-Agent honesto: `RadarVial/1.0 (Observatorio Humanitario - Cruz Roja Argentina)`.
- Mensajes de consola: `texto.log`, que reemplaza lo que la consola cp1252 de Windows no puede mostrar.

## Comandos
- `.venv\Scripts\python.exe -m radar_vial demo [--sin-servidor]` - tablero con datos ficticios en http://localhost:8000.
- `.venv\Scripts\python.exe -m radar_vial diario [--sin-publicar] [--tope N] [--si-no-corrio-hoy]` - corrida real
  (usa la API); `--tope` limita las notas que pasan a la extracción en esa corrida (el resto queda en la cola);
  los reintentos de notas con ficha de solo título van aparte y se extraen de nuevo si consiguen el texto.
- `.venv\Scripts\python.exe -m radar_vial reprocesar --desde AAAA-MM-DD [--sin-publicar]` - rehace fichas y
  eventos sin volver a bajar (textos de los últimos 14 días) y republica.
- `.venv\Scripts\python.exe -m radar_vial auditoria --n 30 [--dias 7]` - CSV en `salida/` para revisión manual.
- `.venv\Scripts\python.exe tests\medir_extraccion.py [--sin-api salida\medicion_extraccion_<fecha>.json]` -
  precisión por campo (usa la API salvo con `--sin-api`).
- `.venv\Scripts\python.exe -m radar_vial fuentes [--solo google|medios] [--muestra 15]` - diagnóstico.
- `.venv\Scripts\python.exe -m pytest -q` - pruebas sin red ni claves. Correrlas después de cada cambio. Con la
  variable de entorno `RADAR_VIAL_DIAS_ADELANTE=40` corren como si hoy fuera 40 días más tarde: hacerlo al tocar
  pruebas con fechas (una fecha fija frenó la corrida del 26-11-2026).
- `.venv\Scripts\python.exe scripts\preparar_mapa.py` - regenera `docs/data/provincias.geojson` (necesita shapely).
- `.venv\Scripts\python.exe scripts\descubrir_fuentes.py [dominio ...]` - descubrir feeds de medios nuevos
  (sin argumentos regenera `config/fuentes.yaml` a partir de la lista CANDIDATOS: pisa las ediciones a mano).
