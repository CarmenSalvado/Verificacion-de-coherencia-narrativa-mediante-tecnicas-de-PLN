// Spanish and English UI messages. {n} is a count, {x} is a literal value such as a file path.
const messages = [
  ["Coherencia narrativa", "Narrative coherence"],
  ["Biblioteca de novelas", "Novel library"],
  ["Explorar datos", "Explore data"],
  ["Datos", "Data"],
  ["Preparar la novela", "Prepare the novel"],
  ["Preparar", "Prepare"],
  ["Evaluar la copia", "Evaluate the copy"],
  ["Evaluar", "Evaluate"],
  ["+ Añadir novela", "+ Add novel"],
  ["Modelo", "Model"],
  ["Lista de novelas", "Novel list"],
  ["Cargando novelas…", "Loading novels…"],
  ["— hechos", "— facts"],
  ["— ejemplos contrafactuales", "— CFs"],
  ["Trabajo de fin de grado · USC", "Undergraduate thesis · USC"],
  ["Selecciona una novela para consultar su análisis o pulsa «Añadir novela» para importar un archivo de texto. En «Modelo» puedes conectar tu proveedor de IA.", "Select a novel to explore its analysis or choose “Add novel” to import a text file. Use “Model” to connect your AI provider."],
  ["Hechos", "Facts"],
  ["Ejemplos contrafactuales", "Counterfactuals"],
  ["Capítulos", "Chapters"],
  ["Lector", "Reader"],
  ["Mapa narrativo", "Story map"],
  ["Grafo", "Graph"],
  ["Evaluación", "Evaluation"],
  ["Todos", "All"],
  ["Argumental", "Plot-based"],
  ["Capítulo", "Chapter"],
  ["Tipo", "Type"],
  ["Sujeto", "Subject"],
  ["Buscar", "Search"],
  ["Buscar evidencias…", "Search evidence…"],
  ["✕ Limpiar", "✕ Clear"],
  ["Buscar nodos", "Search nodes"],
  ["Grado mín.", "Min. degree"],
  ["Quitar selección", "Clear focus"],
  ["Descargar SVG", "Download SVG"],
  ["Acercar", "Zoom In"],
  ["Alejar", "Zoom Out"],
  ["Ajustar a la pantalla", "Fit to Screen"],
  ["01 / Preparación", "01 / Preparation"],
  ["Prepara una copia de prueba", "Prepare a test copy"],
  ["Introduce contradicciones a propósito para comprobar si el modelo las descubre. Tu novela original se conserva.", "Introduce contradictions on purpose to see whether the model spots them. Your original novel stays intact."],
  ["Novela", "Novel"],
  ["Elegir varias", "Select multiple"],
  ["Actualizar biblioteca", "Refresh library"],
  ["Factual · Datos y personajes", "Factual · Facts and characters"],
  ["Por ejemplo, cambiar el color de los ojos de un personaje.", "For example, change a character’s eye colour."],
  ["Argumental · Trama y acontecimientos", "Plot-based · Story and events"],
  ["Por ejemplo, usar una llave que se perdió en una escena anterior.", "For example, use a key that was lost in an earlier scene."],
  ["Detener", "Stop"],
  ["Detalles técnicos", "Technical details"],
  ["Registro de preparación", "Preparation log"],
  ["Ir al final", "Scroll to end"],
  ["Copiar", "Copy"],
  ["Cerrar", "Close"],
  ["02 / Evaluación", "02 / Evaluation"],
  ["¿Qué contradicciones encuentra el modelo?", "Which contradictions can the model spot?"],
  ["Prueba con un capítulo de la copia. Después podrás ampliar la lectura o comparar métodos.", "Start with one chapter of the copy. You can read more chapters or compare methods later."],
  ["Revisar ejecución", "Review before running"],
  ["Ver el capítulo en el lector →", "Open chapter in reader →"],
  ["Comando ejecutado", "Executed command"],
  ["Registro de ejecución", "Run log"],
  ["Limpiar", "Clear"],
  ["Resultados por método", "Results by method"],
  ["Biblioteca · TXT", "Library · TXT"],
  ["Añadir novela", "Add novel"],
  ["Selecciona un TXT en UTF-8. Se guardará una copia local. El original quedará intacto.", "Choose a UTF-8 TXT file. A local copy will be saved and the original will stay intact."],
  ["Archivo de la novela", "Novel file"],
  ["Identificador del libro", "Book ID"],
  ["mi_novela", "my_novel"],
  ["Cancelar", "Cancel"],
  ["Revisar capítulos", "Review chapters"],
  ["Configuración", "Settings"],
  ["Modelo y conexión", "Model and connection"],
  ["URL base de la API", "API base URL"],
  ["Servidor local", "Local server"],
  ["Clave de API", "API key"],
  ["Opcional para servidores locales", "Optional for local servers"],
  ["La clave que introduzcas solo se usa en esta sesión. Al cambiar de servidor se borra del formulario.", "Your key is used only for this session. Changing servers clears it from the form."],
  ["ID del modelo", "Model ID"],
  ["Consultar modelos", "List models"],
  ["Al ejecutar, se enviará texto de la novela al servidor indicado.", "Running this step will send text from the novel to the selected server."],
  ["Archivos de salida", "Output files"],
  ["Guardar registros y textos enviados al modelo", "Save logs and text sent to the model"],
  ["Ver nombres y ubicaciones", "View file names and locations"],
  ["Guardar en esta sesión", "Save for this session"],

  ["No se pudieron cargar los datos", "Failed to load data"],
  ["Novelas", "Novels"],
  ["hechos", "facts"],
  ["ejemplos contrafactuales", "counterfactuals"],
  ["{n} hechos", "{n} facts"],
  ["{n} ejemplos contrafactuales", "{n} counterfactuals"],
  ["{n} capítulos", "{n} chapters"],
  ["{n} entidades", "{n} entities"],
  ["Cap. {n}", "Ch. {n}"],
  ["Capítulo {n}", "Chapter {n}"],
  ["Ningún hecho coincide con los filtros actuales", "No facts match the current filters"],
  ["{n} hechos en {n} capítulos", "{n} facts across {n} chapters"],
  ["Expandir todo", "Expand all"],
  ["Contraer todo", "Collapse all"],
  ["Evidencia", "Evidence"],
  ["Persistencia", "Persistence"],
  ["Valor narrativo", "Narrative value"],
  ["No se encontraron ejemplos contrafactuales", "No counterfactuals found"],
  ["argumental", "plot-based"],
  ["No hay capítulos disponibles", "No chapters available"],
  ["Detectores", "Detectors"],
  ["cambio introducido", "introduced change"],
  ["cambios introducidos", "introduced changes"],
  ["aviso del modelo", "model alert"],
  ["avisos del modelo", "model alerts"],
  ["Cargando el capítulo…", "Loading chapter…"],
  ["Copia con cambios de datos", "Copy with factual changes"],
  ["Copia con cambios de trama", "Copy with plot changes"],
  ["Texto original", "Original text"],
  ["No se pudo leer este capítulo.", "Could not read this chapter."],
  ["Sin avisos", "No alerts"],
  ["Cambios introducidos", "Introduced changes"],
  ["No se han introducido cambios en este capítulo.", "No changes were made to this chapter."],
  ["Avisos del modelo", "Model alerts"],
  ["Sin corrección propuesta", "No correction suggested"],
  ["No hay avisos visibles en este capítulo.", "There are no visible alerts in this chapter."],
  ["Avisos sin posición exacta", "Alerts without an exact location"],
  ["Sin fragmento asociado", "No linked passage"],
  ["No hay resúmenes RAPTOR para esta novela.", "No RAPTOR summaries are available for this novel."],
  ["RAPTOR · memoria narrativa", "RAPTOR · narrative memory"],
  ["La historia de un vistazo", "The story at a glance"],
  ["Explora la historia desde la visión general hasta los pasajes originales que la sustentan.", "Move from the broad narrative picture to the original passages that support it."],
  ["Manuscrito hasta", "Manuscript through"],
  ["CAP", "CH"],
  ["Abriendo la memoria narrativa…", "Opening the narrative memory…"],
  ["Edición actual", "Current edition"],
  ["Hasta el capítulo {n}", "Through chapter {n}"],
  ["resúmenes de apoyo", "supporting summaries"],
  ["pasajes originales", "source passages"],
  ["Panoramas narrativos", "Narrative panoramas"],
  ["Cada panorama reúne una parte amplia de la historia. Ábrelo para consultar sus resúmenes y pasajes originales.", "Each panorama groups a broad part of the story. Open one to inspect its summaries and source passages."],
  ["No se pudo cargar el resumen RAPTOR.", "Could not load the RAPTOR summary."],
  ["Panorama narrativo", "Narrative panorama"],
  ["{n} pasajes originales", "{n} source passages"],
  ["Resúmenes de apoyo", "Supporting summaries"],
  ["{n} bloques · {n} pasajes originales", "{n} blocks · {n} source passages"],
  ["Pasaje original", "Source passage"],
  ["Resumen de apoyo", "Supporting summary"],
  ["{n} pasajes", "{n} passages"],
  ["No se pudo cargar D3. Comprueba la conexión y recarga la página.", "Could not load D3. Check your connection and reload."],
  ["No hay datos para el grafo", "No graph data"],
  ["{n} nodos · {n} aristas", "{n} nodes · {n} edges"],
  ["sujeto", "subject"],
  ["objeto", "object"],
  ["mixto", "mixed"],
  ["periférico", "peripheral"],
  ["entrantes", "incoming"],
  ["salientes", "outgoing"],
  ["Ver hechos", "View facts"],
  ["Leer cap. {n}", "Read ch. {n}"],
  ["Sin capítulos", "No chapters"],
  ["Relaciones frecuentes", "Frequent relations"],
  ["Sin relaciones", "No relations"],
  ["Conectado con", "Connected to"],
  ["Sin vecinos visibles", "No visible neighbors"],
  ["Hechos destacados", "Highlighted facts"],
  ["No hay hechos para este nodo", "No facts for this node"],

  ["Anotar los hechos", "Record facts"],
  ["El modelo anotará quién es cada personaje, qué objetos tiene y cómo se relaciona con los demás.", "The model will record who each character is, what they own and how they relate to others."],
  ["Guardar hechos en MongoDB", "Save facts to MongoDB"],
  ["Resumir la historia", "Summarise the story"],
  ["El modelo resumirá lo que ha ocurrido hasta cada capítulo para poder seguir la trama.", "The model will summarise the story up to each chapter to help track the plot."],
  ["Desde el capítulo", "First chapter"],
  ["Guardar en MongoDB", "Save to MongoDB"],
  ["Crear una copia automática", "Create a copy automatically"],
  ["Se generarán y aplicarán cambios sin que los revises. El original se conservará.", "Changes will be generated and applied without your review. The original will stay intact."],
  ["Ruta de tripletas (opcional)", "Triples file path (optional)"],
  ["Usar filtros estrictos", "Use strict filters"],
  ["Proponer cambios", "Suggest changes"],
  ["El modelo buscará detalles que pueda cambiar a propósito. Después podrás elegir cuáles incluir.", "The model will look for details it can deliberately change. You can then choose which changes to include."],
  ["Crear una copia", "Create a copy"],
  ["Marca los cambios que quieras incluir en la copia de prueba. El original se conservará.", "Select the changes to include in the test copy. The original will stay intact."],
  ["Ruta del JSONL factual revisado", "Reviewed factual JSONL path"],
  ["El modelo propondrá alterar sucesos que entran en conflicto con lo que ya ocurrió.", "The model will suggest changes to events that contradict earlier parts of the story."],
  ["Cantidad de resúmenes relevantes", "Number of relevant summaries"],
  ["Máximo por capítulo", "Maximum per chapter"],
  ["Caracteres por fragmento", "Characters per passage"],
  ["Incluir fragmentos del texto original", "Include passages from the original text"],
  ["Leer RAPTOR desde MongoDB", "Read RAPTOR from MongoDB"],
  ["Carpeta RAPTOR local (opcional)", "Local RAPTOR folder (optional)"],
  ["Ruta del JSONL argumental revisado", "Reviewed plot JSONL path"],
  ["Buscar contradicciones", "Find contradictions"],
  ["Comprueba si el modelo descubre los cambios de la copia.", "Check whether the model spots the changes in the copy."],
  ["Alcance de la lectura", "Reading range"],
  ["p. ej., holmes", "e.g. holmes"],
  ["¿Qué quieres comprobar?", "What do you want to check?"],
  ["Ambas (factual y argumental)", "Both (factual and plot-based)"],
  ["Hasta el capítulo", "Last chapter"],
  ["El último", "Last"],
  ["Rutas y fuentes de datos", "Paths and data sources"],
  ["Carpeta de capítulos originales", "Original chapters folder"],
  ["Capítulos con cambios de datos", "Chapters with factual changes"],
  ["Registro de cambios de datos (.jsonl)", "Factual change log (.jsonl)"],
  ["Hechos guardados (.jsonl)", "Saved facts (.jsonl)"],
  ["Capítulos con cambios de trama", "Chapters with plot changes"],
  ["Registro de cambios de trama (.jsonl)", "Plot change log (.jsonl)"],
  ["Carpeta de resúmenes RAPTOR", "RAPTOR summaries folder"],
  ["Leer hechos de MongoDB", "Read facts from MongoDB"],
  ["Leer resúmenes de MongoDB", "Read summaries from MongoDB"],
  ["Guardar detecciones de datos en…", "Save factual detections to…"],
  ["Guardar detecciones de trama en…", "Save plot detections to…"],
  ["Factual · Cómo comprobar los datos", "Factual · How to check facts"],
  ["Leer los capítulos anteriores", "Read previous chapters"],
  ["Compara el texto completo con lo que ya se contó.", "Compare the full text with earlier chapters."],
  ["Consultar los hechos", "Look up facts"],
  ["Contrasta detalles con los datos que guardaste sobre la novela.", "Check details against the facts saved for this novel."],
  ["Buscar pasajes relevantes", "Find relevant passages"],
  ["Para cada fragmento, busca escenas anteriores relacionadas.", "Find related earlier scenes for each passage."],
  ["Buscar hechos relevantes", "Find relevant facts"],
  ["Consulta solo los datos relacionados con cada fragmento.", "Look up only facts related to each passage."],
  ["Argumental · Cómo comprobar la trama", "Plot-based · How to check the story"],
  ["Elegir resúmenes relacionados", "Select related summaries"],
  ["Usa las partes de la trama más cercanas al capítulo.", "Use the parts of the story most relevant to the chapter."],
  ["Leer todos los resúmenes", "Read all summaries"],
  ["Tiene en cuenta toda la historia resumida hasta ese momento.", "Consider the full story summarised up to that point."],
  ["Leer el texto original", "Read the original text"],
  ["Usa los capítulos anteriores completos, sin resúmenes.", "Use previous chapters in full, without summaries."],
  ["Incluir fragmentos originales", "Include original passages"],
  ["Parámetros de generación", "Generation settings"],
  ["Creatividad del modelo (temperatura)", "Model creativity (temperature)"],
  ["Límite de respuesta en tokens", "Response length limit in tokens"],
  ["Medir los aciertos", "Measure accuracy"],
  ["Compara los avisos con los cambios de datos que introdujiste.", "Compare alerts with the factual changes you introduced."],
  ["Archivos de entrada", "Input files"],
  ["Evaluación JSONL", "Evaluation JSONL"],
  ["Registro de cambios conocidos (opcional)", "Known change log (optional)"],
  ["Guardar detalles en un archivo .jsonl (opcional)", "Save details to a .jsonl file (optional)"],
  ["Dejar vacío para ver solo en pantalla", "Leave blank to display on screen only"],
  ["Opciones", "Options"],
  ["Mostrar tabla de métricas", "Show metrics table"],
  ["Agrupar por modo", "Group by method"],

  ["Copiado ✓", "Copied ✓"],
  ["No se pudieron cargar las opciones. Recarga la página.", "Could not load options. Reload the page."],
  ["Solo el capítulo inicial", "First chapter only"],
  ["Hasta el final", "To the end"],
  ["Elegir cómo comparar los capítulos", "Choose how to compare chapters"],
  ["Selecciona varios métodos si quieres comparar sus resultados. Cada método requiere más consultas al modelo.", "Select several methods to compare results. Each method requires additional model requests."],
  ["¿Cuántos cambios de datos se han encontrado?", "How many factual changes were found?"],
  ["Se compararán los avisos del modelo con los cambios conocidos. Los resultados son estimaciones automáticas.", "Model alerts will be compared with known changes. Results are automatic estimates."],
  ["Resultados históricos de {x}. Puedes cambiar el archivo de entrada.", "Past results from {x}. You can change the input file."],
  ["Se usará el archivo de evaluación seleccionado para esta novela.", "The selected evaluation file for this novel will be used."],
  ["Este cálculo se realiza en tu equipo y no consume consultas al modelo.", "This calculation runs locally and makes no model requests."],
  ["Falta una copia con cambios de datos.", "A copy with factual changes is missing."],
  ["Falta una copia con cambios de trama.", "A copy with plot changes is missing."],
  ["Preparar la copia →", "Prepare the copy →"],
  ["Elige al menos un método para cada tipo de comprobación.", "Select at least one method for each type of check."],
  ["Revisa el intervalo. Esta novela tiene {n} capítulos.", "Check the range. This novel has {n} chapters."],
  ["{n} seleccionadas", "{n} selected"],
  ["Añade una novela para empezar", "Add a novel to get started"],
  ["Usar una sola", "Use one novel"],
  ["✓ Disponible", "✓ Available"],
  ["Pendiente", "Pending"],
  ["Evaluar la copia →", "Evaluate the copy →"],
  ["Una lista de personajes, lugares y relaciones que podrás consultar en Datos.", "A list of characters, places and relationships you can explore in Data."],
  ["Resúmenes acumulados para recordar los sucesos de los capítulos anteriores.", "Cumulative summaries of events in earlier chapters."],
  ["Una copia con cambios automáticos y el registro de los cambios aplicados.", "A copy with automatic changes and a log of what changed."],
  ["Una lista de propuestas para revisar. Todavía no se modifica ningún capítulo.", "A list of suggestions to review. Chapters remain unchanged for now."],
  ["Una copia con los cambios elegidos y un registro para comprobar qué errores detecta el modelo.", "A copy with your selected changes and a log to check which errors the model spots."],
  ["Paso {n} de 3", "Step {n} of 3"],
  ["Qué obtendrás", "What you’ll get"],
  ["Aplicar las propuestas sin revisarlas", "Apply suggestions without reviewing them"],
  ["Falta el paso anterior.", "The previous step is missing."],
  ["Ir al paso {n}", "Go to step {n}"],
  ["Usar mi propio archivo de cambios", "Use my own changes file"],
  ["Opciones avanzadas", "Advanced options"],
  ["Revisar y continuar →", "Review and continue →"],
  ["Elige una sola novela para revisar sus cambios.", "Select one novel to review its changes."],
  ["Buscando propuestas…", "Looking for suggestions…"],
  ["Revisar archivo →", "Review file →"],
  ["Revisar selección ({n}) →", "Review selection ({n}) →"],
  ["No hay propuestas. Genera cambios en el paso 2 o usa tu archivo revisado.", "No suggestions yet. Generate changes in step 2 or use your reviewed file."],
  ["No se pudieron cargar las propuestas. Vuelve a abrir este paso.", "Could not load suggestions. Reopen this step."],
  ["Preparando…", "Preparing…"],
  ["No se pudo iniciar. Consulta los detalles técnicos.", "Could not start. Check the technical details."],
  ["Trabajando…", "Working…"],
  ["No hay conexión con el modelo. Comprueba la dirección en «Modelo» y que el servidor esté encendido.", "Cannot connect to the model. Check the address under “Model” and make sure the server is running."],
  ["El proveedor rechazó la clave. Revísala en «Modelo».", "The provider rejected the key. Check it under “Model”."],
  ["El proveedor ha limitado las consultas. Comprueba tu cuota antes de repetir la prueba.", "The provider has limited requests. Check your quota before trying again."],
  ["El texto supera el límite del modelo. Prueba a buscar pasajes relevantes o usar resúmenes.", "The text exceeds the model limit. Try finding relevant passages or using summaries."],
  ["No se pudo completar. Consulta los detalles técnicos.", "Could not finish. Check the technical details."],
  ["Proceso terminado.", "Process complete."],
  ["Proceso detenido. Puede haber resultados parciales.", "Process stopped. Results may be incomplete."],
  ["El proceso terminó sin generar datos. Comprueba el modelo y los detalles técnicos.", "The process ended without producing data. Check the model and technical details."],
  ["Continuar al siguiente paso →", "Continue to the next step →"],
  ["⚠ Selecciona un archivo de evaluación.", "⚠ Select an evaluation file."],
  ["Comprueba los números de capítulo.", "Check the chapter numbers."],
  ["⏳ Preparando…", "⏳ Preparing…"],
  ["✕ No se pudo iniciar. Abre los detalles técnicos.", "✕ Could not start. Open the technical details."],
  ["▶ Analizando…", "▶ Analysing…"],
  ["✕ No se pudo conectar al servidor local.", "✕ Could not connect to the local server."],
  ["Proceso detenido", "Process stopped"],
  ["✓ Análisis terminado", "✓ Analysis complete"],
  ["Análisis terminado", "Analysis complete"],
  ["{n} aviso", "{n} alert"],
  ["{n} avisos", "{n} alerts"],
  ["La precisión indica qué porcentaje de los avisos acertó. La cobertura indica qué porcentaje de los cambios se encontró. F1 combina ambas medidas.", "Precision shows the percentage of alerts that were correct. Recall shows the percentage of changes found. F1 combines both measures."],
  ["Método", "Method"],
  ["Lecturas", "Readings"],
  ["Cambios", "Changes"],
  ["Avisos", "Alerts"],
  ["Aciertos", "Correct alerts"],
  ["Falsas alarmas", "False alarms"],
  ["Sin detectar", "Missed"],
  ["Precisión", "Precision"],
  ["Cobertura", "Recall"],
  ["Fallos técnicos", "Technical errors"],
  ["En curso…", "Running…"],
  ["No se pudo completar la operación.", "Could not complete the operation."],
  ["Selecciona un fichero .txt.", "Select a .txt file."],
  ["El archivo supera los 30 MB.", "The file exceeds 30 MB."],
  ["Se detectó un solo capítulo. Para separar varios usa encabezados como CAPÍTULO 1 o CHAPTER I.", "One chapter detected. Use headings such as CAPÍTULO 1 or CHAPTER I to separate chapters."],
  ["{n} capítulos detectados.", "{n} chapters detected."],
  ["Se crearán estos archivos locales", "These local files will be created"],
  ["Importar novela", "Import novel"],
  ["Consultando el servidor…", "Contacting the server…"],
  ["{n} modelos disponibles. Selecciona uno en el campo Modelo.", "{n} models available. Choose one in the Model field."],
  ["No se encontraron modelos. Introduce el ID manualmente.", "No models found. Enter the ID manually."],
  ["Configuración de la sesión", "Session settings"],
  ["Comprobando archivos…", "Checking files…"],
  ["Ejecutar", "Run"],
  ["Si dejas el modelo vacío, se usará {x}.", "Leave the model blank to use {x}."],
  ["Sustituir", "Replace"],
  ["Crear", "Create"],
  ["Solo se mostrarán resultados en pantalla.", "Results will only appear on screen."],
  ["Se sustituirán archivos de trabajo existentes. Comprueba la lista antes de continuar.", "Existing working files will be replaced. Check the list before continuing."],
  ["Se crearán nuevos archivos de trabajo.", "New working files will be created."],
  ["Tu novela original se conserva.", "Your original novel stays intact."],
  ["También se escribirá en MongoDB.", "Data will also be written to MongoDB."],
  ["ID del modelo o valor por defecto", "Model ID or default"],

  ["Idioma", "Language"],
  ["Capítulo de la instantánea RAPTOR", "RAPTOR snapshot chapter"],
  ["Historia hasta el capítulo {n}", "Story through chapter {n}"],
  ["{n} conexiones", "{n} connections"],
  ["{n} relaciones", "{n} relations"],
  ["{n} cambio", "{n} change"],
  ["{n} cambios", "{n} changes"],
  ["Selecciona una novela de la biblioteca.", "Select a novel from the library."],
  ["Selecciona una sola novela para usar archivos propios o revisar cambios.", "Select one novel to use your own files or review changes."],
  ["Selecciona una novela.", "Select a book."],
  ["Comprueba el rango de capítulos.", "Check the chapter range."],
  ["Aplica los cambios factuales antes de evaluar. {x}", "Apply factual changes before evaluating. {x}"],
  ["Aplica los cambios argumentales antes de evaluar. {x}", "Apply plot changes before evaluating. {x}"],
  ["Extrae primero los hechos. {x}", "Record the facts first. {x}"],
  ["Genera primero los resúmenes RAPTOR. {x}", "Generate RAPTOR summaries first. {x}"],
  ["No se encuentra la entrada. {x}", "Input not found. {x}"],
  ["Elige al menos un modo de evaluación factual.", "Select at least one factual evaluation method."],
  ["Elige al menos un modo de evaluación argumental.", "Select at least one plot evaluation method."],
  ["No se encuentra el capítulo {n}. Revisa el intervalo elegido.", "Chapter {n} was not found. Check the selected range."],
  ["Falta el resumen del capítulo {n}. Empieza más adelante o elige leer el texto original.", "Chapter {n} has no summary. Start later or choose to read the original text."],
  ["Elige archivos distintos para los resultados de datos y de trama.", "Choose different files for factual and plot results."],
  ["Usa minúsculas, dígitos, guiones o guiones bajos para el identificador.", "Use lowercase letters, digits, hyphens or underscores for the book ID."],
  ["Elige un archivo de texto UTF-8 con contenido.", "Choose a non-empty UTF-8 text file."],
  ["Ya existe una novela con ese identificador. Elige otro.", "A novel with that ID already exists. Choose another."],
  ["No se encontró texto legible.", "No readable text found."],
  ["Introduce una URL base de la API sin credenciales ni parámetros de consulta.", "Enter an API base URL without credentials or query parameters."],
  ["Usa HTTPS para proveedores remotos con clave de API.", "Use HTTPS for remote providers with an API key."],
  ["No se pudieron consultar los modelos{x}. Comprueba la URL y la clave o introduce el modelo manualmente.", "Could not list models{x}. Check the URL and key or enter the model manually."],
  ["Marca al menos un cambio para crear la copia.", "Select at least one change to create the copy."],
  ["La lista ha cambiado. Vuelve a seleccionar los cambios.", "The list has changed. Select the changes again."],
  ["{x} tiene {n} capítulos. Elige un capítulo inicial entre 1 y {n}.", "{x} has {n} chapters. Choose a start chapter from 1 to {n}."],
  ["Extrae los hechos de {x} o indica un archivo de tripletas.", "Record facts for {x} or specify a triples file."],
  ["Genera primero los resúmenes RAPTOR de {x}.", "Generate RAPTOR summaries for {x} first."],
  ["Indica la ruta al JSONL revisado antes de aplicar cambios.", "Enter the reviewed JSONL path before applying changes."],
  ["Selecciona una evaluación existente o ejecuta primero la detección factual.", "Select an existing evaluation or run factual detection first."],
  ["Elige un archivo .jsonl fuera de las carpetas de referencia.", "Choose a .jsonl file outside the reference folders."],
  ["Selecciona archivos distintos para leer y guardar los resultados.", "Choose different files for reading and saving results."],
  ["Ejemplo contrafactual", "Counterfactual"],
  ["detección", "detection"]
];

const language = document.getElementById('language');
const languageKey = 'tfg.language';
const translations = new Map();
const templates = [];

function compileMessages() {
  translations.clear();
  templates.length = 0;
  for (const [es, en] of messages) {
    const [source, target] = language.value === 'en' ? [es, en] : [en, es];
    if (!source.includes('{')) {
      translations.set(source, target);
      continue;
    }
    const pattern = source.split(/(\{[nx]\})/).map(part => {
      if (part === '{n}') return '(\\d+)';
      if (part === '{x}') return '(.*)';
      return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }).join('');
    templates.push([new RegExp('^' + pattern + '$'), target]);
  }
}

function uiText(text) {
  if (translations.has(text)) return translations.get(text);
  for (const [pattern, target] of templates) {
    const match = pattern.exec(text);
    if (match) {
      let i = 1;
      return target.replace(/\{[nx]\}/g, () => match[i++]);
    }
  }
  if (text.includes(' · ')) return text.split(' · ').map(uiText).join(' · ');
  return text;
}

// Keep forms, running jobs and reader selections intact. Only change labels, never control values.
const contentSelectors = [
  'script', 'style', 'title', '[translate=no]', 'code', '.terminal-body', '#models', '#prep-book',
  '#ei-libro', '#pipeline-books-grid', '.book-item-name', '#book-title', '.chapter-label', '.chapter-group-title', '#modal-body h3', '.reader-text',
  '.reader-model', '.reader-note.cf', '.reader-note b', '.raptor-panorama-text',
  '.fact-row', '.fact-detail-value', '.cf-summary-subject', '.cf-summary-rel', '.cf-summary-obj',
  '.cf-diff', '.cf-reason-text', '.proposals s', '.proposals ins', '.nodes', '.links',
  '.gtt-name', '.graph-inspector-head h3', '.graph-neighbor', '.graph-relation-row',
  '.graph-fact p', '.graph-fact small', '#filter-subject option:not([value=all])',
  '#filter-type option:not([value=all])'
].join(',');
const attributes = ['placeholder', 'aria-label', 'title'];

function translateNode(node) {
  if (node.nodeType === Node.TEXT_NODE) {
    const key = node.data.trim();
    if (!key || !/\p{L}/u.test(key)) return;
    let value;
    if (node.parentElement.closest('#reader-chapter')) {
      // Only the counter is UI text. The rest of the option is the chapter title.
      value = key.replace(/^(\d+ · )(\d+ (?:cambios?|changes?)) · /, (_, index, count) => index + uiText(count) + ' · ');
    } else if (node.parentElement.id === 'import-message') {
      const lines = key.split('\n');
      value = [...lines.slice(0, 2).map(uiText), ...lines.slice(2)].join('\n');
    } else {
      value = uiText(key);
    }
    if (key !== value) node.data = node.data.replace(key, () => value);
    return;
  }
  if (node.nodeType !== Node.ELEMENT_NODE || node.matches(contentSelectors)) return;
  for (const attr of attributes) {
    const original = node.getAttribute(attr);
    if (!original) continue;
    const value = uiText(original);
    if (value !== original) node.setAttribute(attr, value);
  }
  node.childNodes.forEach(translateNode);
}

function setLanguage() {
  document.documentElement.lang = language.value;
  compileMessages();
  translateNode(document.documentElement);
  document.title = uiText('Coherencia narrativa');
  document.querySelectorAll('.reader-cf[data-tip]').forEach(mark => {
    mark.dataset.tip = mark.dataset.tip.replace(/^(Ejemplo contrafactual|Counterfactual)(?=: )/gm, uiText('Ejemplo contrafactual'));
  });
}

try {
  if (localStorage.getItem(languageKey) === 'en') language.value = 'en';
} catch { /* Storage can be disabled. */ }
setLanguage();
language.onchange = () => {
  setLanguage();
  try { localStorage.setItem(languageKey, language.value); } catch { /* Session only. */ }
};

// The runner, reader and data tabs add their labels after asynchronous requests.
new MutationObserver(records => {
  for (const record of records) {
    if (!record.target.isConnected || record.target.closest(contentSelectors)) continue;
    if (record.type === 'attributes') translateNode(record.target);
    else record.addedNodes.forEach(node => {
      if (node.parentNode === record.target) translateNode(node);
    });
  }
}).observe(document.body, {subtree: true, childList: true, attributeFilter: attributes});
