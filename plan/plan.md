# Repasos en segundo plano y radio ATC más realista

Los videos del botón "Repasos" siguen sonando con la app cerrada o la pantalla bloqueada, y se pueden pausar o continuar desde ahí.
En el Entrenador ATC: el audio se corta bien al cambiar de frecuencia, las voces son más rápidas, el avión avanza más rápido, la frecuencia equivocada se maneja como en la vida real y el tráfico se ve en el mapa.

## Para quién
Alumnos piloto hispanohablantes que repasan videos de fraseología y practican radio ATC en inglés.

## Funciones y experiencia principales

### 1. Repasos en segundo plano
- Al reproducir un video desde el botón "Repasos", el audio sigue sonando:
  - al salir de la app;
  - con la pantalla bloqueada.
- En la pantalla bloqueada y en el centro de control aparecen:
  - el título del video;
  - los botones de pausar y continuar.
- Al volver a la app, el video sigue en el mismo punto.

### 2. Cambio de frecuencia sin audio colgado
- Al cambiar de frecuencia se corta de inmediato todo lo que suena en la anterior: ATIS, respuesta del ATC o tráfico.
- Solo suena lo que corresponde a la frecuencia nueva.

### 3. Sugerencia de comunicar
- Aparece solo en la pestaña Mapa.
- Aparece una sola vez por paso de la sesión.
- Si se cierra o se usa, no vuelve a salir en ese paso.

### 4. Voces más rápidas y variadas
- El controlador habla todavía más rápido que ahora.
- Cada aeronave de tráfico tiene su propia voz y su propio ritmo, para distinguirlas entre sí.
- El ATIS/AWOS mantiene un ritmo claro para poder copiarlo.

### 5. Avión más rápido
- A velocidad normal, el avión avanza 3 veces más rápido que hoy.
- Un botón visible de velocidad sobre el mapa cambia entre 1x, 5x y 10x.

### 6. Frecuencia equivocada, como en la vida real
- **Frecuencia de otra estación** (ej.: llamas a Ground en la frecuencia de Torre): esa estación te responde con voz, por ejemplo: "Cessna 428AE, this is Van Nuys Tower, contact Ground on 121.7".
- **Frecuencia que no es de ninguna estación:** nadie responde, solo silencio.
- En el modo guiado, el instructor explica después en español qué pasó.

### 7. Tráfico en el mapa
- Las aeronaves que se oyen en la frecuencia aparecen en el mapa con su matrícula.
- Su posición coincide con lo que reportan:
  - en rodaje;
  - en el circuito;
  - llegando a 10 millas;
  - saliendo.
- Cuando una aeronave transmite, su ícono se resalta.
- Al terminar su maniobra, desaparece.

### 8. Cantidad de tráfico a elegir
- En el briefing, antes de iniciar, se elige el nivel de tráfico:
  - Sin tráfico.
  - Poco.
  - Medio.
  - Mucho.
- Viene preseleccionado según la experiencia del alumno: poco en las primeras sesiones y más después.

## Flujo del usuario
1. **Repasos:** el alumno abre un video desde el botón "Repasos", bloquea el teléfono y lo sigue escuchando. Lo pausa o lo continúa desde la pantalla bloqueada.
2. **Briefing ATC:** elige el escenario y el nivel de tráfico, y luego inicia la sesión.
3. **Sesión:**
   - Ve otras aeronaves en el mapa y las oye en la frecuencia.
   - Si llama en una frecuencia de otra estación, esa estación lo corrige. Si llama en una frecuencia vacía, no hay respuesta.
   - Cambia de frecuencia y el audio anterior se corta al instante.
   - Acelera el avión con el botón de velocidad cuando quiere avanzar.

## Sensación de UI/UX
- Se mantienen el estilo actual y la interfaz en español.
- Los controles de la pantalla bloqueada son los nativos del teléfono.
- El selector de tráfico usa cuatro opciones claras en el briefing.
- El botón de velocidad es compacto, va sobre el mapa y muestra la velocidad actual (1x / 5x / 10x).
- Los íconos de tráfico se distinguen del avión propio por color y llevan la matrícula al lado.

## Fases de implementación
- **Fase 1 (MVP, se construye ahora):** todo lo descrito arriba.
- **Fase 2:**
  - El ATC puede pedir "standby" o que el alumno espere.
  - El ATC avisa al alumno del tráfico cercano.
- **Fase 3:**
  - Estadísticas de frecuencias equivocadas, de veces que pisó la frecuencia y de veces que usó la sugerencia.
  - Más aeropuertos y escenarios.

## Supuestos
- **Requiere build nuevo:** el audio en segundo plano y los controles en la pantalla bloqueada solo funcionan en una versión nueva de la app, generada con Publish. No funcionan en Expo Go ni en la vista web.
- **Alcance de "Repasos":** el segundo plano aplica solo a los videos de "Repasos". El resto de los videos y el Listening Test no cambian.
- **Datos para revisión de tiendas:** se declara el permiso de reproducción en segundo plano que piden Apple y Google.
- **Velocidad de las voces:**
  - Controlador: aprox. 30% más rápido que la voz normal, hoy es 18%.
  - Pilotos de tráfico: entre 5% y 20% más rápidos, cada uno con un ritmo distinto.
- **Estación equivocada:** responde con su propia voz y nombre real (ej.: "Van Nuys Tower" o "State Ground"). La respuesta no hace avanzar los pasos del ejercicio.
- **En KVTA (sin torre):** una llamada en la frecuencia de Approach la responde Columbus Approach. Una llamada en una frecuencia vacía no tiene respuesta.
- **Tráfico en el mapa:**
  - Es aproximado y solo de ambiente.
  - Las posiciones salen de rutas predefinidas que coinciden con lo que cada aeronave dice.
  - No cambia las instrucciones que recibe el alumno.
- **Nivel "Sin tráfico":** desactiva tanto las voces como los íconos del tráfico.
- **Velocidad 1x:** equivale a 3 veces la velocidad actual. 10x es 10 veces esa nueva base.
- **Simulador clásico:** no se modifica.
