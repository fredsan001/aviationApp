# Entrenador ATC: corte inmediato de audio, tráfico con lógica real y radio estilo LiveATC

Al cambiar de frecuencia, el ATIS y cualquier otra transmisión se callan en el mismo instante en que se pulsa el botón ⇄.
El tráfico se mueve como en un aeropuerto real: rueda en un solo sentido, despega desde el punto de espera y se oye en Torre. El sonido de la frecuencia se parece al de LiveATC.

## Para quién
Alumnos piloto hispanohablantes que practican radio ATC en inglés en KVNY, KOSU y KVTA.

## Funciones y experiencia principales

### 1. Corte inmediato al cambiar de frecuencia
- Al pulsar ⇄, el audio de la frecuencia anterior se detiene al instante, sin segundos de cola:
  - ATIS/ASOS en bucle;
  - respuesta del ATC;
  - "standby";
  - avisos de tráfico;
  - tráfico de otras aeronaves.
- Si había una transmisión en camino, como la respuesta tras un "standby" o un tráfico que se estaba preparando, se descarta y no suena en la frecuencia nueva.
- El indicador de "frecuencia ocupada" se apaga en ese mismo momento.

### 2. Tráfico con ciclo de vida completo
Cada aeronave de tráfico sigue una historia coherente de principio a fin y no desaparece a mitad de camino.
- **Salida:**
  - rampa;
  - rodaje por la calle hacia la pista en uso;
  - punto de espera;
  - entrada a la pista;
  - despegue en la dirección de la pista;
  - ascenso y salida, hasta perderse a varias millas.
- **Llegada:**
  - a 10 millas;
  - entrada al circuito;
  - tramo de viento en cola, base y final;
  - aterrizaje en la pista en uso;
  - salida de la pista;
  - rodaje a la rampa por el camino de regreso.
- Desaparece solo al estacionar o al alejarse fuera del área.

### 3. Sin rodajes en sentido contrario
- La calle principal hacia la pista en uso se usa en un solo sentido mientras alguien rueda por ella.
- Una aeronave que vuelve a la rampa:
  - usa la calle de regreso; o
  - espera a que la calle quede libre, como si el ATC le dijera "give way".
- Dos aeronaves no ocupan la misma calle en sentidos opuestos.
- En el punto de espera hacen fila: si una ya espera, la siguiente se detiene detrás.
- Las aeronaves de tráfico no se superponen con el avión del alumno.

### 4. Cada fase se oye en la frecuencia correcta
- Las conversaciones del tráfico siguen sus fases reales:
  - pide rodaje en Ground;
  - pasa a Torre en el punto de espera;
  - recibe autorización de despegue en Torre;
  - a la llegada, llama a Torre;
  - tras aterrizar, Torre lo pasa a Ground.
- Cada transmisión se escucha solo si el alumno tiene sintonizada esa frecuencia, y en el momento en que ocurre la fase.
- Ejemplo: un avión pide rodaje en Ground. Si el alumno cambia a Torre cuando ese avión llega al punto de espera, oye "ready for departure" y la autorización de despegue. Luego ve el despegue en el mapa.
- En KVTA, sin torre, cada aeronave hace su autoanuncio en la CTAF en cada fase: rodaje, despegue, tramos del circuito y pista libre.

### 5. Sonido de frecuencia como LiveATC
- Voces apagadas de banda estrecha, con el timbre de una radio VHF.
- Estática de fondo continua mientras la frecuencia está sintonizada, aunque nadie hable.
- Silenciador (squelch): un "chhk" al empezar y al terminar cada transmisión.
- Variación por aeronave según la distancia:
  - las lejanas suenan más débiles, con más ruido y cortes breves;
  - las cercanas suenan más claras.
- Algún cruce ocasional de transmisiones: dos que se pisan con un chillido breve.
- El controlador suena siempre algo más fuerte y estable que los pilotos.
- El ATIS/AWOS conserva un ritmo y una claridad que permiten copiarlo.

## Flujo del usuario
1. El alumno inicia la sesión en la frecuencia del ATIS y lo oye en bucle con la estática de fondo.
2. Pulsa ⇄ para ir a Ground: el ATIS se calla de inmediato y empieza a oír Ground.
3. Ve otro avión rodar hacia la pista en el mismo sentido que él. Otro que vuelve a la rampa espera o usa otra calle.
4. Cambia a Torre y oye al avión que estaba en el punto de espera recibir la autorización de despegue. En el mapa lo ve despegar y alejarse.
5. Sigue su propio ejercicio con el tráfico y el sonido de una frecuencia real de fondo.

## Sensación de UI/UX
- Se mantienen el estilo actual y la interfaz en español.
- En el mapa:
  - las aeronaves de tráfico giran el morro en la dirección en que avanzan;
  - muestran su matrícula;
  - se resaltan cuando transmiten.
- Nada cambia en los controles de radio: ⇄, teclado de frecuencia y botón de velocidad.

## Fases de implementación
- **Fase 1 (MVP, se construye ahora):**
  - Corte inmediato del audio.
  - Ciclo de vida completo del tráfico, con fases en la frecuencia correcta, sin sentidos contrarios y con fila en el punto de espera.
  - Sonido estilo LiveATC con estática continua, squelch, variación por distancia y cruces ocasionales.
- **Fase 2:**
  - El ATC da instrucciones de separación al alumno por el tráfico: "follow the Skyhawk", "extend downwind".
  - El alumno debe cumplirlas.
- **Fase 3:**
  - Opción de nivel de realismo del sonido en el briefing: clara / LiveATC.
  - Más aeropuertos y escenarios, incluidos Clase C y B.

## Supuestos
- **Dónde se probó:** el alumno lo probó en Expo Go. Lo que se ve en Expo Go con el enlace de producción corresponde a la última versión publicada, que es anterior a los últimos arreglos. Para verlo en producción hay que volver a publicar con Publish después de este cambio.
- **Corte del audio:** se aplica también a la respuesta pendiente de un "standby" y a los avisos que estaban por sonar.
- **Velocidad:** las voces mantienen la velocidad actual (controlador ~60%, pilotos 25–45% más rápido). Solo cambia el timbre y el ambiente de la radio.
- **Estática de fondo:**
  - Es suave y no tapa las voces.
  - Se oye solo en frecuencias de estación. En el ATIS hay solo una estática muy leve y en una frecuencia vacía, siseo.
  - No suena en la vista web, donde el audio está desactivado.
- **Cruces de transmisión:** son raros (como máximo uno de vez en cuando con tráfico "Mucho") y nunca ocurren sobre las instrucciones dirigidas al alumno.
- **Rutas del tráfico:** son aproximadas, basadas en las calles principales de cada diagrama. El tráfico es de ambiente y no bloquea al alumno.
- **Desaparición:** una aeronave solo deja el mapa al estacionar o al salir unas 10 millas del aeropuerto.
- **Simulador clásico:** no se modifica.
