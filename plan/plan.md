# Cartas reales FAA en el Entrenador ATC (mapa VFR seccional + área terminal)

El mapa esquemático del escenario de Llegada VFR se reemplaza por cartas aeronáuticas reales de la FAA de EE.UU.: al alejar el zoom se ve la carta VFR seccional y al acercar aparece la carta de área terminal (TAC), con tu avión y el tráfico moviéndose sobre la carta real.
El escenario se ancla a un aeropuerto real Clase D de EE.UU., manteniendo toda la mecánica de radio, objetivos, instructor y evaluación que ya existe.

## Para quién es
Alumnos de AeroEnglish que entrenan comunicaciones ATC y quieren practicar sobre cartas reales (como lo hace un piloto), ubicándose en un aeropuerto real mientras hablan por radio, leen instrucciones e integran el circuito.

## Funcionalidad principal y experiencia
- **Cartas reales de la FAA (gratuitas y de dominio público)**: carta VFR seccional y carta de área terminal (TAC) oficiales de EE.UU., mostradas como fondo del mapa del escenario.
- **Zoom multinivel estilo mapa real (3 niveles, como en tu grabación de referencia)**:
  - Muy **alejado** → **carta VFR seccional** (vista amplia de la zona).
  - Zoom **medio** → **carta de área terminal (TAC)** (más detalle alrededor del aeropuerto y su circuito).
  - Muy **acercado** → **diagrama de aeropuerto** oficial (pistas, calles de rodaje, rampas, terminal), como en el video.
  - Transición automática y fluida entre niveles según el zoom, centrada en tu avión.
- **Tu avión sobre la carta real**: símbolo de avión orientado al rumbo, centrado, con una **estela** que marca su recorrido; el avión se mueve por su ruta en coordenadas reales (posición, rumbo, altitud, velocidad) y el tráfico del escenario se distingue claramente.
- **Barra superior de datos (HUD)**: tiempo transcurrido con control de **aceleración de tiempo** (ej. 1x/4x/16x), velocidad (KTS), altitud (ALT), rumbo (HDG) y la **frecuencia activa** sintonizada.
- **Tarjeta de vuelo (flight strip)**: tarjeta con aeropuerto actual, tipo de operación (ej. "Llegada VFR"), letra de ATIS y pista en uso.
- **Aeropuerto real Clase D**: el escenario de Llegada VFR se ubica en un aeropuerto real de EE.UU. que esté cubierto tanto por la carta seccional como por la TAC (propuesta: **Van Nuys — KVNY**, en el área terminal de Los Ángeles; es un aeropuerto Clase D muy usado por aviación general). La torre, frecuencias, pista e información se alinean con ese aeropuerto real.
- **Controles de mapa**: zoom y desplazamiento con el dedo, botón para **centrar en tu avión** (abajo a la derecha, como en el video), y una etiqueta visible de qué carta se está mostrando (Seccional / Terminal / Diagrama) y su fecha de vigencia.
- **Rótulo de uso**: aviso claro de que es **material de entrenamiento** y no debe usarse para navegación real.
- **Resto del entrenador sin cambios**: radio y transpondedor funcionales, objetivos, log de comunicaciones, instructor, modos guiado/evaluación, debrief e historial siguen funcionando igual; solo cambia el mapa de este escenario.
- **Rendimiento en el teléfono**: la carta se descarga por mosaicos y solo se incluye el área alrededor del aeropuerto/circuito (no todo EE.UU.), para que cargue rápido.

## Flujo del usuario
1. El alumno abre el escenario de **Llegada VFR** (ahora en el aeropuerto real Clase D).
2. En la sesión ve la carta VFR real con su avión encima; empieza alejado (carta seccional).
3. A medida que se acerca al aeropuerto o hace zoom, el mapa cambia a la carta de área terminal con más detalle.
4. Sintoniza la radio, contacta a la torre, integra el circuito y sigue los objetivos mientras su avión avanza sobre la carta real.
5. Puede desplazar el mapa, hacer zoom y centrar en su avión en cualquier momento.
6. Al terminar, recibe el debrief con la evaluación, igual que hoy.

## Sensación de UI/UX
- Inspirada en tu grabación de referencia (estilo OpusATC): la carta ocupa toda la pantalla como mapa real, con una **barra superior** de datos (tiempo + aceleración, KTS, ALT, HDG, frecuencia) y una **tarjeta de vuelo** anclada abajo a la izquierda.
- Símbolo de avión nítido orientado al rumbo con **estela** de recorrido; tu avión en cian y el tráfico en rojo, coherente con el estilo oscuro actual del entrenador.
- Panel inferior con la **instrucción/objetivo actual** y la lista de tareas marcables (igual que hoy, sobre la carta).
- Botón **centrar en avión** abajo a la derecha; etiqueta discreta arriba con la carta vigente (Seccional / Terminal / Diagrama) y su fecha.
- Transición de carta suave al hacer zoom entre los tres niveles, sin parpadeo brusco.
- Controles táctiles grandes que no tapan la carta ni el botón de hablar/escribir.

## Fases de implementación
**Fase 1 (MVP — se construye ahora):**
- Reemplazar el mapa esquemático del escenario de Llegada VFR por la carta real de la FAA del aeropuerto real Clase D elegido, con **tres niveles** al hacer zoom: seccional (lejos) → área terminal/TAC (medio) → diagrama de aeropuerto (cerca), con transición automática.
- Avión propio y tráfico ubicados por coordenadas reales sobre la carta, con zoom, desplazamiento, estela y centrado en el avión.
- Barra superior (tiempo + aceleración, KTS, ALT, HDG, frecuencia) y tarjeta de vuelo; etiqueta de carta/vigencia y rótulo de "material de entrenamiento".
- Cobertura de cartas limitada al área del aeropuerto/circuito para buen rendimiento.

**Fase 2 (después):**
- Escenario de **rodaje/salida sobre el diagrama de aeropuerto** con ruta de taxi resaltada (como en tu grabación de referencia).
- Capa de carta IFR y control de opacidad de la carta.
- Más aeropuertos reales Clase D (cada escenario nuevo con su carta correspondiente).
- Actualización de las cartas cuando la FAA publica un nuevo ciclo (cada 56 días).

**Fase 3 (después):**
- Capas interactivas (espacios aéreos, radioayudas, fijos) encima de la carta.
- Modo "carta en sesión libre" fuera del escenario guiado.
- Posible soporte de cartas de otros países si se consigue una fuente con licencia vigente.

## Supuestos (decisiones tomadas sin preguntar)
- Se usan **únicamente cartas oficiales de la FAA de EE.UU.** (seccional VFR, área terminal/TAC y **diagrama de aeropuerto**), todas de dominio público y gratuitas; no se usan cartas de otros países en el MVP.
- El escenario de Llegada VFR Clase D **se ancla a un aeropuerto real de EE.UU.** que tenga los tres niveles de carta. Tu grabación de referencia usa **Easterwood (KCLL)**, pero KCLL **no** está bajo un área Clase B, así que **no tiene carta de área terminal (TAC)** (solo seccional + diagrama). Para que sí tengas "TAC al acercar" como pediste, se propone **Van Nuys (KVNY)**, dentro del área terminal de Los Ángeles (tiene seccional + TAC + diagrama). Si prefieres KCLL u otro aeropuerto, se ajusta (en aeropuertos sin TAC el zoom medio muestra la seccional con más acercamiento).
- El escenario ficticio actual ("Vega Field") **queda retirado** de este escenario y se sustituye por el aeropuerto real; los demás escenarios ("Próximamente") no se ven afectados.
- El cambio aplica **solo al mapa** de este escenario; la mecánica de radio, objetivos, instructor y evaluación no se altera.
- La cobertura de cartas se **limita al área alrededor del aeropuerto y su circuito** (no todo el país) para que el teléfono cargue rápido; funciona dentro de esa zona de entrenamiento.
- El MVP usa un **ciclo de carta vigente al momento de construir**; la actualización automática por ciclo FAA queda para una fase posterior.
- La **voz (ElevenLabs)** es independiente de este cambio y sigue pendiente de tu API key; el entrenador funciona en modo texto hasta que la actives.
- Para ver esto en producción y en teléfonos habrá que **volver a desplegar y generar nuevos builds**.
