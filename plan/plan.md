# Entrenador de Comunicaciones ATC (nuevo simulador AeroEnglish)

Reemplazo del simulador ATC actual por un entrenador con mapa de situación, radio y transpondedor funcionales, conversación por voz con el controlador e instructor, y una evaluación por evidencias al terminar.
La Fase 1 construye una experiencia vertical completa y comprobable (una sola operación: Llegada VFR en espacio aéreo Class D) de punta a punta; el resto de operaciones y herramientas llegan en fases posteriores.

## Para quién es
Alumnos de AeroEnglish que ya practican con videos y Listening Test y quieren entrenar comunicaciones ATC reales: hablar por radio, leer de vuelta instrucciones, usar el transpondedor y recibir una evaluación clara de su desempeño. También para el instructor/administrador, que más adelante podrá crear y ajustar escenarios.

## Funcionalidad principal y experiencia
- **Catálogo de escenarios**: tarjetas con nombre, objetivo, tipo de operación, entorno, aeropuerto de entrenamiento, dificultad, duración estimada, tu progreso y tu mejor resultado. En la Fase 1 hay un escenario jugable real (Llegada VFR Class D); los demás aparecen como "próximamente", no como terminados.
- **Briefing y configuración**: antes de empezar ves la misión, objetivos, posición inicial, pista, meteorología de entrenamiento, ATIS, frecuencias y criterios para terminar. Eliges tu aeronave y tu matrícula (callsign); esa configuración se conserva durante toda la sesión.
- **Chequeo de audio y micrófono**: se pide permiso de micrófono solo aquí (no al abrir cualquier pantalla), se prueba el audio y se ofrece modo de texto si no hay micrófono.
- **Sesión en vivo** con tres zonas:
  - **Mapa de situación** (diagrama esquemático del aeropuerto y el circuito, claramente rotulado como entorno de entrenamiento): tu avión se mueve por la ruta con el tiempo, con rumbo, altitud y velocidad; el tráfico del escenario se distingue de tu avión; zoom, desplazamiento y centrado; barra con tiempo, velocidad (kt), altitud (ft), rumbo y callsign.
  - **Radio y transpondedor funcionales**: frecuencia activa y standby, intercambio, ingreso de frecuencia y "autotune" (prepara en standby la frecuencia esperada), ATIS que se puede repetir; transpondedor de 4 dígitos, VFR e IDENT. Las comunicaciones van a la frecuencia realmente sintonizada: en una frecuencia incorrecta no responde el control correcto (silencio o aviso del instructor según el modo). Un "handoff" exige que tú sintonices la nueva frecuencia antes de contactar.
  - **Objetivos, log de comunicaciones e instructor**: lista de tareas con estado (pendiente, en curso, correcto, necesita corrección); historial de la conversación diferenciando piloto, control e instructor; comentarios del instructor ligados a cada transmisión.
- **Voz**: el controlador habla con voces realistas y distintas por instalación (Ground, Tower, Approach, ATIS). Hablas con botón PTT de dos toques (primer toque graba, segundo envía) y, en escritorio, con la barra espaciadora cuando no estás escribiendo en un campo. Siempre hay alternativa de texto. Repetir la última transmisión, ajustar volumen/velocidad y un efecto de radio suave.
- **Dos modos**: guiado (con ayudas y objetivos visibles) y evaluación (ayudas reducidas). Pedir ayuda o escribir en vez de hablar queda registrado para interpretar el resultado con justicia.
- **Debriefing (evaluación final)**: valoración global cualitativa y cuatro dimensiones — Procedimiento, Comprensión, Fraseología y Entrega (Delivery) — cada hallazgo con evidencia ligada a una transmisión u objetivo concreto. Métricas de ritmo, tiempo de respuesta y brevedad (con "N/A" cuando no hay datos suficientes, p. ej. si usaste texto). Transcripción anotada y recomendaciones de práctica. Se puede reabrir después de cerrar la app; repetir crea un intento nuevo sin borrar el anterior. Si un objetivo crítico falla, la valoración global lo refleja aunque lo demás esté bien.
- **Historial**: tus intentos con escenario, fecha, duración, resultado y acceso al debrief, con tu tendencia real (sin datos de ejemplo mezclados).
- **Reglas honestas de evaluación**: el servidor es la fuente de verdad. No se da una nota fija inventada si algo falla; se muestra "no disponible" y se puede reintentar. Silencio o audio no entendible no reciben automáticamente mala nota: se pide repetir. Salir de la sesión sin terminar pide confirmación y no la marca como "vuelo completado".

## Flujo del usuario
1. El alumno entra al apartado ATC y ve el catálogo.
2. Abre el escenario de Llegada VFR Class D y revisa el briefing; elige aeronave y callsign.
3. Pasa al chequeo de audio/micrófono (o elige modo texto).
4. Comienza la sesión: contacta por radio, lee de vuelta instrucciones, sintoniza frecuencias, ajusta el transpondedor y sigue los objetivos mientras su avión avanza por el circuito.
5. Al terminar, ve el debrief con la valoración, las cuatro dimensiones, la transcripción anotada y las recomendaciones.
6. El intento queda en su historial; puede repetirlo para mejorar sin perder los anteriores.

## Sensación de UI/UX
- Estilo oscuro de alto contraste, inspirado en la composición de la referencia (OpusATC/Flight-Insight) pero con identidad y contenido propios de AeroEnglish: fondo casi negro azulado, paneles con bordes finos y esquinas suaves, tipografía clara con jerarquía marcada. Colores por rol: azul para ATC, cian para piloto, ámbar para instructor, verde para cumplimiento.
- En pantallas amplias, tres columnas: izquierda con misión/objetivos arriba y radio/transpondedor abajo; centro con el mapa; derecha con el log y el instructor.
- En móvil, una sola columna con barra inferior (Mapa, Radio, Logs y PTT); el botón PTT siempre alcanzable sin tapar el contenido; se respetan áreas seguras y teclado; controles táctiles grandes y legibles.
- El debrief muestra una puntuación global visual (anillo), las cuatro dimensiones y la transcripción anotada, con bloques por fase desplegables.

## Fases de implementación
**Fase 1 (MVP — se construye ahora):**
- Nuevo módulo ATC accesible desde el acceso actual al simulador, con el simulador viejo conservado detrás de una bandera para poder revertir; sin publicar a producción automáticamente.
- Un escenario jugable completo: **Llegada VFR Class D** en aeropuerto/entorno de entrenamiento ficticio claramente rotulado.
- Catálogo, briefing + configuración (aeronave y callsign), chequeo de audio/micrófono, sesión en vivo (mapa esquemático con avión en movimiento y tráfico, radio y transpondedor funcionales, objetivos, log, instructor), voz con ElevenLabs (TTS + transcripción) y alternativa de texto, modos guiado y evaluación, debrief real con las cuatro dimensiones e historial.
- Reglas verificables: frecuencia incorrecta sin respuesta correcta, handoff con sintonización manual, IDENT solo al accionarlo, readback evaluado contra la autorización emitida, sin notas inventadas.

**Fase 2 (después):**
- Escenarios adicionales con el mismo motor: Salida/Rodaje VFR Class D, Flight Following y Operación sin torre.
- Tutorial interactivo paso a paso, constructor de vuelos (parámetros compatibles), y panel de administración para crear/editar escenarios con validación y versionado.
- Tema claro con preferencia guardada, pulido de la experiencia móvil, tráfico de radio de fondo y niveles del efecto de radio (apagado/suave/intenso).

**Fase 3 (después):**
- Más clases de espacio aéreo (Class B/C), operaciones IFR y emergencias como paquetes de escenarios.
- Cartas/datos aeronáuticos reales si se dispone de una fuente con licencia vigente; tráfico más avanzado; analítica y tendencias más profundas; selección conmutable del proveedor de voz (ElevenLabs/OpenAI) desde configuración.

## Supuestos (decisiones tomadas sin preguntar)
- El nuevo entrenador **reemplaza** al simulador ATC actual, pero el anterior se conserva accesible internamente como camino de reversión; los cambios no se publican solos a producción.
- **Voz con ElevenLabs** como proveedor principal (síntesis y transcripción). El alumno/administrador aporta una **API key propia de ElevenLabs** (tiene costo por uso; la Emergent Key no aplica para ElevenLabs). Se elegirán voces realistas de ElevenLabs, distintas por instalación (Ground/Tower/Approach/ATIS), y los identificadores de voz serán configurables. No se usarán voces, logos, textos ni activos privados de OpusATC; "parecido a OpusATC" se refiere a la composición y a voces comparables, no a copiar sus activos.
- Entorno de entrenamiento **ficticio y claramente rotulado** (sin cartas ni coordenadas del mundo real en el MVP); mapa esquemático del aeropuerto y el circuito.
- La conversación ATC es en **inglés**; las explicaciones del instructor y la interfaz en **español** (opción de inglés en una fase posterior), sin mezclar idiomas de forma arbitraria.
- Protección por **código de acceso** como propietario de la sesión (validación en el servidor) en el MVP; la reforma completa de sesión/roles de toda la app queda para una fase posterior.
- Conjunto reducido de aeronaves tipo aviación general + callsign personalizado; **modos guiado y evaluación** en el MVP, modo libre después.
- Se **conservan** biblioteca de videos, subtítulos, favoritos, Listening Test, alumnos, códigos e historial; nada de eso se reconstruye ni se borra.
- El progreso del simulador es **independiente** de los contadores de videos.
- En el MVP se guarda la **transcripción** necesaria para el historial; el audio crudo no se retiene más allá de su procesamiento (política de retención ampliable después).
- El costo de uso de ElevenLabs corre por la **key del usuario**.
- Para ver esto en producción y en teléfonos habrá que **volver a desplegar y generar nuevos builds**; la voz/PTT y el micrófono se prueban en dispositivo real (la vista web solo valida parte del flujo).
