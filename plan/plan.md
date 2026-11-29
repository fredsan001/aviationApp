# Entrenador ATC — Más aeropuertos, cartas sin conexión y radio más realista

Mejora de la sesión guiada del Entrenador ATC: instrucciones paso a paso, ATIS que se escucha solo al sintonizarlo, tráfico de radio simulado, rodaje sobre la carta, nuevos aeropuertos (KOSU y KVTA no controlado), cartas en mejor resolución guardadas en el teléfono y voz del ATC con sonido de radio real.
El objetivo es que el alumno practique el flujo real de radio: sintonizar, escuchar, esperar su turno y comunicar.

## Para quién
Alumnos piloto hispanohablantes que practican fraseología ATC en inglés, tanto en aeropuertos con torre (KVNY, KOSU) como sin torre (KVTA).

## Funciones y experiencia principales

### 1. Elección de aeropuerto
- En el catálogo del Entrenador ATC se elige el aeropuerto antes del escenario:
  - **KVNY – Van Nuys (Clase D, con torre):** escenarios actuales de salida y llegada.
  - **KOSU – Ohio State University (Clase D, con torre):** escenarios nuevos de rodaje y despegue y de llegada VFR, con su propio ATIS, Ground, Torre, rutas de rodaje y cartas.
  - **KVTA – Newark-Heath (no controlado):** práctica nueva de aeropuerto sin torre.
- Cada aeropuerto usa sus frecuencias reales publicadas por la FAA.

### 2. Práctica en aeropuerto no controlado (KVTA)
- No hay controlador. El alumno sintoniza el AWOS/ASOS y la frecuencia CTAF.
- Hace autoanuncios en cada fase: rodaje, entrada a pista, despegue, tramos del circuito (viento cruzado, viento en cola, base, final) y pista libre.
- Otras aeronaves también se autoanuncian en la CTAF y el alumno debe tenerlas en cuenta.
- La evaluación revisa que los anuncios tengan el formato correcto: nombre del aeropuerto + "traffic", matrícula, posición, intención y nombre del aeropuerto al final.

### 3. Tarjeta de instrucciones al frente
- Al iniciar la sesión guiada aparece una tarjeta visible con el paso actual (ej.: "Sintoniza el ATIS en ___ y escucha la información").
- Avanza sola al completar cada paso; se puede minimizar y volver a abrir.

### 4. Radio que arranca fuera del ATIS
- La radio inicia en una frecuencia aleatoria que no corresponde a ninguna estación.
- La instrucción indica qué frecuencia de ATIS (o AWOS en KVTA) poner.

### 5. ATIS audible en bucle
- Al activar la frecuencia del ATIS, el mensaje suena por el altavoz del teléfono.
- Se repite continuamente mientras siga sintonizado.
- Se detiene de inmediato al cambiar de frecuencia (hoy sigue sonando, y esto se corrige).

### 6. Tráfico en frecuencia
- En Ground, Torre, Aproximación y CTAF se escuchan comunicaciones simuladas entre el ATC y otras aeronaves, o entre aeronaves en la CTAF.
- Mientras la frecuencia está ocupada, el alumno debe esperar a que quede libre para transmitir.
- Si transmite encima de otra comunicación, recibe un aviso de "frecuencia ocupada".
- La cantidad de tráfico depende de la dificultad: muy poco en las primeras sesiones y más a medida que sube el nivel.

### 7. Voz del ATC más realista
- Más distorsión de radio en todas las voces simuladas: sonido de banda estrecha tipo VHF, algo de estática, un clic al abrir y cerrar el micrófono y un leve ruido de fondo.
- El controlador habla más rápido, como en frecuencias reales con tráfico.
- Los otros pilotos llevan la misma distorsión y hablan a velocidad normal.
- El ATIS/AWOS conserva un ritmo claro para que se pueda copiar.

### 8. Teclado de frecuencia en standby
- Solo se aceptan 6 dígitos.
- Tras los 3 primeros, el punto se agrega solo (ej.: 121.700).
- Al escribir un séptimo dígito, se empieza una frecuencia nueva con ese dígito.

### 9. Sugerencia por inactividad
- Si es el turno del piloto y no transmite durante unos 12 segundos, aparece sobre el mapa un aviso: "Te sugerimos comunicar".
- El aviso incluye el botón "Mostrar qué debo decir", que muestra la frase modelo en inglés.
- No aparece mientras la frecuencia está ocupada.

### 10. Rodaje sobre la carta
- El avión deja de desplazarse de lado.
- Avanza por las calles de rodaje del diagrama del aeropuerto según la ruta que dio el ATC (o la que anunció el alumno en KVTA).
- Lleva el morro apuntando en la dirección de avance y gira en cada intersección hasta el punto de espera de la pista.

### 11. Carta seccional en mejor resolución
- Al alejarse se ve la carta seccional general.
- Al acercarse se cambia automáticamente a versiones de mayor resolución (carta de área terminal cuando exista y recortes detallados de la seccional).
- Los textos y símbolos se leen nítidos a cualquier zoom.

### 12. Cartas y datos guardados en el teléfono
- Cada aeropuerto se descarga una sola vez y queda guardado en el teléfono: cartas seccionales y terminales, diagrama del aeropuerto, cartas de aproximación y textos del escenario.
- Después no se vuelve a descargar y funciona sin conexión para ver las cartas.
- En el catálogo se ve si un aeropuerto ya está descargado, cuánto ocupa y un botón para borrarlo y liberar espacio.

### 13. Cartas en el briefing
- En la pantalla de briefing hay una sección "Cartas".
- Ahí se pueden abrir a pantalla completa, con zoom y desplazamiento:
  - Seccional.
  - Diagrama del aeropuerto.
  - Aproximación (si aplica).
- Así se estudian antes de empezar la sesión.

## Flujo del usuario
1. El alumno elige el aeropuerto. La primera vez se descargan sus cartas y datos, con una barra de progreso.
2. Elige el escenario y revisa el briefing con las cartas.
3. Inicia la sesión guiada y ve la tarjeta de instrucciones.
4. Sintoniza el ATIS o AWOS escribiendo los 6 dígitos y lo escucha en bucle.
5. Cambia a Ground o CTAF. El ATIS se calla y empieza a oír tráfico.
6. Espera a que la frecuencia quede libre y comunica (o hace su autoanuncio en KVTA). Si tarda, aparece la sugerencia sobre el mapa.
7. El avión rueda siguiendo las calles de la carta.
8. El flujo continúa con Torre y despegue, con la llegada, o con el circuito completo en KVTA, y termina con el resumen de la sesión.

## Sensación de UI/UX
- Selector de aeropuerto con tarjetas claras: código, nombre, tipo ("Con torre" / "No controlado") y estado de descarga.
- La tarjeta de instrucciones es compacta y no tapa los controles de radio.
- Indicador visual de "frecuencia ocupada" en la radio mientras hablan otros.
- El visor de cartas del briefing es a pantalla completa, con gestos de zoom y un botón claro para cerrar.
- Se mantiene el estilo visual actual de la app y la interfaz en español.

## Fases de implementación
- **Fase 1 (MVP, se construye ahora):**
  - Todo lo descrito arriba para KVNY, KOSU y KVTA.
  - Selector de aeropuerto y práctica no controlada en KVTA.
  - Cartas en mejor resolución, guardadas en el teléfono y visibles en el briefing.
  - Voz del ATC más rápida y con distorsión de radio.
- **Fase 2:** otras aeronaves visibles moviéndose en el mapa en sincronía con sus comunicaciones, y el ATC puede pedir al alumno "standby" o que espere de forma explícita.
- **Fase 3:** más aeropuertos y escenarios (incluido Clase C/B), actualización automática de cartas en cada ciclo FAA y estadísticas de cuántas veces el alumno pisó la frecuencia o necesitó la sugerencia.

## Supuestos
- **Frecuencias:** se usan las reales vigentes publicadas por la FAA para cada aeropuerto. En KVNY: ATIS 118.450 y Ground 121.700.
- **Escenarios de KOSU:** tiene los mismos dos escenarios que KVNY (salida y llegada VFR Clase D).
- **Escenario de KVTA:** tiene una práctica de salida, circuito y aterrizaje con autoanuncios.
- **Frecuencia de inicio:** es una frecuencia de aviación válida que no pertenece a ninguna estación del escenario.
- **Descarga de datos:** las cartas se descargan por aeropuerto la primera vez que se usan, en lugar de venir todas dentro de la app. Así la app no crece demasiado; después quedan guardadas en el teléfono.
- **Origen de las cartas:** se usan cartas FAA públicas, solo para entrenamiento, con alineación aproximada sobre el mapa. Se actualizan con nuevas versiones de la app, no de forma automática.
- **Mapa satelital de fondo:** sigue necesitando conexión. Las cartas FAA sí funcionan sin conexión.
- **Voces:** el ATIS, el ATC y el tráfico usan las voces de ElevenLabs ya integradas, con voces distintas para el controlador y los otros pilotos.
- **Distorsión y velocidad:** se aplican a todo el audio simulado. El controlador habla aprox. un 15–20% más rápido que hoy. Si la voz no está disponible, se muestra el texto en pantalla.
- **Niveles de tráfico:**
  - Primeras 2 sesiones: 1 comunicación ajena cada 40–60 s.
  - Nivel medio: cada 20–30 s.
  - Nivel alto: cada 10–15 s, a veces con intercambios encadenados.
- **Papel del tráfico:** es de ambiente y no cambia las instrucciones que recibe el alumno.
- **Sugerencia:** aparece tras unos 12 segundos de inactividad en el turno del piloto.
- **Alcance:** el simulador clásico no se modifica.
- **Sonido:** el audio suena por el altavoz del teléfono. Con la pantalla bloqueada o la app en segundo plano no suena.
