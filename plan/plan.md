# Mejoras al Simulador ATC (Entrenador ATC)

Se mejora el simulador de comunicaciones del Entrenador ATC con un primer escenario en tierra, cartas oficiales de la FAA que aparecen al acercar el mapa, y varios arreglos de usabilidad.
Todo ocurre dentro del Entrenador ATC actual; el simulador clásico no se toca.

## Para quién es
Estudiantes de inglés aeronáutico que practican fraseología y comunicaciones con torre/tierra en la app AeroEnglish, usando el aeropuerto de entrenamiento Van Nuys (KVNY).

## Funciones y experiencia (todo esto se construye ahora)

1. **Primer escenario en tierra — rodaje y despegue (sencillo)**
   - Nuevo escenario que queda como el **#1** del catálogo: el alumno arranca en la rampa, pide **permiso de rodaje a Tierra**, rueda a la pista, cambia a **Torre** y recibe la **autorización de despegue**.
   - El escenario de **llegada VFR** actual pasa a ser el **#2** (se mantiene jugable).

2. **Mapa enfocado desde el inicio**
   - El mapa abre ya **acercado y centrado** en el aeropuerto/avión, nítido. Se elimina la vista inicial lejana y borrosa.

3. **Carta oficial FAA al acercar**
   - Al acercar lo suficiente, el mapa cambia automáticamente a la **carta oficial de la FAA**:
     - **Diagrama de aeropuerto** cuando el ejercicio es en tierra.
     - **Carta de aproximación** cuando el ejercicio es de aproximación/llegada.
   - El avión se dibuja sobre la carta. La alineación es **aproximada** (la FAA no publica las coordenadas exactas de las esquinas de estas cartas), pero la carta se ve igual a la oficial.
   - Al alejar, el mapa vuelve a la vista seccional/terminal.

4. **Avión apuntando a su rumbo real**
   - El ícono del avión apunta en la **dirección (rumbo) real** del vuelo, no siempre hacia arriba.

5. **Botón de pausa en modo guiado**
   - En modo guiado se agrega un botón de **Pausa/Reanudar** para congelar el simulador unos segundos y poder leer o pensar la transmisión.

6. **"Probar micrófono" que sí prueba**
   - En el briefing, el botón graba **2–3 segundos** y te los **reproduce**, confirmando que el micrófono funciona antes de empezar. Nada se sube ni se guarda.

7. **Arreglo del teclado (micrófono → escribir)**
   - Al cambiar de hablar por micrófono a **escribir con el teclado**, el teclado se podrá **cerrar normalmente** (tocando fuera del campo o con un control de cerrar), y el campo de texto no queda tapado ni atascado.

## Flujo del usuario
1. Entra al Entrenador ATC y ve el catálogo: **#1 rodaje y despegue (tierra)**, **#2 llegada VFR**.
2. Abre el briefing, elige aeronave/callsign/modo y, si quiere, **prueba el micrófono**.
3. Comienza la sesión: el mapa abre **enfocado**; al acercar aparece la **carta oficial** correspondiente.
4. Se comunica con **Tierra** y luego **Torre** (por voz o texto), siguiendo los objetivos; puede **pausar** en modo guiado.
5. Termina y ve su **debrief/evaluación** como hoy.

## Sensación de UI/UX
- Se mantiene el estilo oscuro tipo cabina/radar actual, en español, con fraseología ATC en inglés.
- Controles grandes y claros (pausa, zoom, centrar, micrófono). La carta oficial se lee nítida y con la nota de "solo para entrenamiento".
- La voz sigue como está (con respaldo en texto si la voz no está disponible).

## Fases de implementación
- **Fase 1 (ahora, MVP):** los 6 puntos de arriba — escenario de tierra como #1, mapa enfocado, carta oficial FAA al acercar (diagrama de aeropuerto / aproximación), avión con rumbo real, botón de pausa en guiado, prueba real de micrófono, y el **arreglo del teclado** al pasar de micrófono a escribir.
- **Fase 2 (después):** activar más escenarios (seguimiento de tránsito, sin torre, circuito), carta de aproximación dedicada con su procedimiento, y guía del instructor más rica.
- **Fase 3 (después):** más aeropuertos, actualización automática del ciclo de cartas, alineación exacta de la carta si la FAA publica las coordenadas, y ajustes finos de voz.

## Supuestos
- **KVNY (Van Nuys)** sigue siendo el aeropuerto de entrenamiento para los escenarios actuales.
- El escenario de **llegada VFR** se conserva como #2 (no se elimina).
- Las cartas oficiales que se incluyen ahora son el **diagrama de aeropuerto de KVNY** y **una carta de aproximación de KVNY**, tomadas de los productos públicos de la FAA; la alineación sobre el mapa es aproximada.
- El mapa **cambia solo** a la carta oficial al acercar lo suficiente, y vuelve a la vista seccional/terminal al alejar.
- La **pausa** se muestra en modo guiado (y también funciona en evaluación, sin afectar la evaluación).
- La **prueba de micrófono** graba localmente ~3 s y reproduce; no se sube ni almacena audio.
- La interfaz permanece en **español**; la voz usa el servicio actual (ElevenLabs) con respaldo en texto.
- Estos cambios se verán en el teléfono **después de volver a desplegar y generar un nuevo build**; el micrófono, la voz y la carta sobre el mapa se validan completamente en un dispositivo real.
