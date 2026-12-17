# Entrenador ATC — ATC atento, tráfico coherente e informe detallado

El ATC informa de tráfico cercano, pide "standby", insiste cuando el alumno no responde y lo llama a estar atento.
El tráfico se mueve con sentido y se acelera junto con el avión propio. El informe muestra los errores de radio. También se corrige el mapa y se revisa la app tras la actualización a SDK 58.

## Para quién
Alumnos piloto hispanohablantes que practican radio ATC en inglés en KVNY, KOSU y KVTA.

## Funciones y experiencia principales

### 1. Aviso de tráfico cercano (se evalúa)
- En Torre y Aproximación, el ATC avisa de tráfico relevante con posición, dirección, distancia y altitud. Ejemplo: "Cessna 428AE, traffic two o'clock, three miles, northbound, a Skyhawk at two thousand five hundred".
- El aviso coincide con una aeronave que se ve en el mapa.
- El alumno debe responder:
  - "traffic in sight", si la ve;
  - "looking for traffic", si aún no la ve.
- La respuesta se evalúa en el informe.
- En el modo guiado, el instructor explica en español la fraseología correcta.
- En KVTA, sin torre, no hay controlador que avise. Otras aeronaves anuncian su posición en la CTAF como hasta ahora.

### 2. "Standby" y pedido de espera
- Según el nivel de tráfico, el ATC a veces responde la llamada del alumno con "Cessna 428AE, standby". El resto de la respuesta llega unos segundos después.
- Con mucho tráfico, el ATC también puede pedir "hold your request" o "remain clear, I'll call you back".
- La frecuencia de esa respuesta depende del nivel elegido:
  - Sin tráfico: nunca.
  - Poco: rara vez.
  - Medio: a veces.
  - Mucho: con frecuencia.

### 3. El ATC insiste cuando el alumno no responde
- Si el ATC le da una instrucción al alumno y este no contesta mientras otra aeronave transmite, el ATC vuelve a llamarlo:
  - "Cessna 428AE, did you copy?"
  - o repite la instrucción.
- Si sigue sin responder tras otro intervalo de unos 25 s, el ATC le llama la atención: "Cessna 428AE, monitor the frequency, I've called you twice".
- Cada uno de estos casos queda registrado como "llamada sin responder" en el informe.

### 4. Informe con errores de radio
El informe final incluye una sección nueva, "Uso de la radio", con:
- Llamadas en frecuencia incorrecta: cuántas y en qué frecuencia.
- Veces que transmitió con la frecuencia ocupada.
- Sugerencias usadas: aviso de comunicar y "Mostrar qué debo decir".
- Llamadas del ATC sin responder.
- Respuestas a avisos de tráfico: correctas o incorrectas.

Estos datos también suman o restan en la evaluación general.

### 5. Tráfico coherente en el mapa
- Las aeronaves en rodaje circulan en el sentido correcto de la calle de rodaje, hacia la pista en uso o desde ella. No circulan en contra de quien sale.
- Las que aterrizan lo hacen en la pista en uso y en la misma dirección que el circuito.
- Las que salen despegan en la dirección de la pista en uso.
- Las aeronaves llegan, aterrizan y salen de la pista aunque el alumno esté en la frecuencia de Ground:
  - se ven en el mapa;
  - no se oyen, porque hablan en Torre.
- En Ground, se oye a las que ya aterrizaron cuando piden rodaje a la rampa.

### 6. El acelerador también acelera el tráfico
- El botón 1x / 5x / 10x acelera por igual al avión propio y a todas las demás aeronaves.

### 7. Comunicaciones más rápidas
- Controlador: aprox. 60% más rápido que la voz normal. Hoy es 30%.
- Pilotos de tráfico: entre 25% y 45% más rápidos, cada uno con un ritmo propio.
- Pausas entre transmisiones más cortas.
- El ATIS/AWOS mantiene un ritmo claro para poder copiarlo.

### 8. Mapa sin salirse de la sesión
- Al arrastrar el mapa, la pantalla ya no intenta volver a la página anterior.
- El gesto de volver con deslizamiento queda desactivado durante la sesión.
- Para salir se usa el botón ✕, que pide confirmación.

### 9. Revisión tras la actualización a SDK 58
- Se revisa todo el panel de administrador: inicio de sesión, videos, subida de videos, códigos de acceso y cualquier otra pantalla.
- Se revisa el Entrenador ATC completo: aeropuertos, briefing, cartas, sesión, radio, informe e historial.
- Se corrige cualquier fallo que aparezca.

## Flujo del usuario
1. El alumno elige el aeropuerto, el escenario y el nivel de tráfico en el briefing.
2. En Ground pide rodaje y ve aterrizar y salir aviones en el mapa, en el sentido correcto.
3. Si no responde a tiempo y otra aeronave habla, el ATC le pregunta "did you copy?". Si sigue sin responder, le pide estar atento.
4. En Torre recibe un aviso de tráfico, lo busca en el mapa y responde "traffic in sight" o "looking for traffic".
5. Con tráfico alto, a veces el ATC le dice "standby" antes de atenderlo.
6. Usa 5x o 10x para avanzar, y todo el tráfico se acelera igual.
7. Al terminar, el informe muestra la sección "Uso de la radio" con sus errores y aciertos.

## Sensación de UI/UX
- Se mantienen el estilo actual y la interfaz en español.
- La aeronave del aviso de tráfico parpadea brevemente en el mapa.
- La sección "Uso de la radio" del informe usa contadores claros, con color verde para lo correcto y naranja o rojo para lo incorrecto.

## Fases de implementación
- **Fase 1 (MVP, se construye ahora):** todo lo descrito arriba.
- **Fase 2:**
  - El ATC da instrucciones de separación: "extend downwind", "make a 360", "follow the Skyhawk".
  - El alumno debe cumplirlas.
- **Fase 3:**
  - Historial de progreso de los errores de radio a lo largo de las sesiones.
  - Más aeropuertos y escenarios, incluidos Clase C y B.

## Supuestos
- **Avisos de tráfico:**
  - Solo en escenarios con torre.
  - Como máximo uno o dos por sesión. Ninguno con "Sin tráfico".
  - En el modo evaluación también se califican, pero sin explicación del instructor.
- **"Standby":** retrasa la respuesta del ATC entre 5 y 10 s. No cambia el resultado del paso.
- **Llamada sin responder:**
  - Se considera así si el alumno no responde después de que otra aeronave transmite, o tras unos 25 s.
  - La llamada de atención llega tras un segundo intervalo similar sin respuesta.
- **Aeronaves en el mapa sin voz:** las que están en Torre se muestran estando en Ground, pero no se oyen. Al cambiar a Torre se oyen las nuevas transmisiones.
- **Tráfico y alumno:** el tráfico es de ambiente y no bloquea la pista ni la ruta del alumno.
- **Velocidad de las voces:** si a 60% alguna voz suena distorsionada, se baja hasta el punto más rápido que siga siendo entendible.
- **Informe:** los datos de radio se guardan junto a cada sesión y también aparecen en el historial.
- **Revisión SDK 58:** abarca solo el panel de administrador y el Entrenador ATC. El simulador clásico no se modifica.
