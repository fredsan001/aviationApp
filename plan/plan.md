# Entrenador ATC — Frecuencia limpia entre transmisiones y biblioteca de situaciones reales

La radio queda en silencio cuando nadie transmite, y el ruido de radio solo se oye mientras alguien habla.
El tráfico deja de ser genérico: sale al azar de una biblioteca de situaciones reales de un aeropuerto Clase D, varias a la vez, coherentes en el mapa y en la frecuencia. Además se corrige el cruce de transmisiones después de un "standby".

## Para quién
Alumnos piloto hispanohablantes que practican radio ATC en inglés en KVNY, KOSU y KVTA, en el teléfono con la app publicada.

## Funciones y experiencia principales

### 1. Silencio cuando nadie habla
- Se elimina el ruido de fondo continuo en todas las frecuencias: vacías, Ground, Torre, Aproximación, CTAF y ATIS.
- El efecto de radio existe solo mientras hay una transmisión:
  - voz de banda estrecha;
  - estática leve debajo de la voz;
  - "chhk" del silenciador al empezar y al terminar.
- El ATIS/ASOS conserva estática real mientras habla, y entre una repetición y otra queda en silencio.
- Las voces se entienden siempre por encima de la estática.

### 2. Corrección del cruce tras "standby"
- Cuando el ATC dice "standby", su respuesta completa no se superpone nunca con una transmisión del alumno.
- Si el alumno habla mientras espera:
  - la respuesta pendiente del ATC se reprograma para después;
  - la frecuencia no se cruza.
- En el modo guiado, el instructor explica en español que a un "standby" no se responde: se espera a que el ATC vuelva a llamar.
- Mientras hay una respuesta pendiente, el tráfico no transmite encima de ella. El ATC tampoco pregunta "did you copy?" por un "standby".

### 3. Biblioteca de situaciones reales (aeropuertos con torre)
Cada situación es una historia completa: se ve en el mapa y se oye en la frecuencia que corresponde en cada fase. Se eligen al azar y se combinan entre sí.
1. **Salida desde la rampa:**
   - pide rodaje en Ground con el ATIS;
   - recibe la ruta y lee de vuelta;
   - rueda hasta el punto de espera;
   - "monitor Tower";
   - "ready for departure";
   - despegue con viento;
   - "frequency change approved".
2. **Llegada con parada completa:**
   - llamada a 10 millas;
   - "enter left downwind, report midfield";
   - autorización de aterrizaje;
   - sale por una intersección real;
   - "turn left at Delta, contact Ground";
   - pide rodaje a la rampa.
3. **Ceder el paso:**
   - una aeronave sale de la pista mientras otra rueda hacia ella;
   - Ground: "hold position, give way to the Cherokee exiting at Delta";
   - lectura;
   - luego "continue taxi via Alpha".
4. **Cruce de pista:**
   - "hold short of runway 16R";
   - más tarde "cross runway 16R at Delta";
   - el avión cruza en el mapa.
5. **Circuitos de toque y despegue:**
   - "cleared for the option";
   - "number two, follow the Skyhawk on downwind";
   - "extend downwind";
   - vuelta tras vuelta.
6. **Motor y espera en pista** (KVNY con pistas paralelas): "runway 16L, line up and wait", seguido de la autorización de despegue.
7. **Go around:**
   - pista ocupada con una aeronave en final;
   - "go around, traffic on the runway";
   - reingresa al circuito.
8. **Lectura incorrecta corregida:**
   - el piloto se equivoca en la lectura;
   - el ATC: "negative, hold short of Alpha";
   - el piloto corrige.
9. **"Say again" y transmisión bloqueada:** dos aeronaves hablan a la vez y el ATC pide "say again".
10. **Pedidos en Ground:** "progressive taxi", combustible, "request taxi to the self-serve", aeronave nueva en el aeropuerto.
11. **Salida desde intersección:** "request departure from Alpha 3", "runway 16L at Alpha 3, cleared for takeoff".
12. **Llegada en tránsito o sobrevuelo:** aeronave que cruza el espacio Clase D con "transition" y "remain outside" cuando hay mucho tráfico.

### 4. Biblioteca para KVTA (sin torre, CTAF)
- Rodaje y salida con autoanuncios.
- Circuitos completos, con un anuncio en cada tramo.
- Llegada desde distintas direcciones con entrada a 45° al viento en cola.
- Coordinación entre pilotos: "I have you in sight, I'll follow you".
- Sobrevuelo del campo.
- Aeronave que despega mientras otra está en final larga y avisa que esperará.

### 5. Cantidad de situaciones según el nivel de tráfico
| Nivel | Situaciones a la vez |
|---|---|
| Sin tráfico | Ninguna |
| Poco | 1–2 |
| Medio | 2–3 |
| Mucho | 4–6, con frecuencia muy ocupada |

- Desde el inicio de la sesión ya hay situaciones en curso: un avión en la rampa, otro rodando y otro llegando.
- Las situaciones no se repiten seguidas. Sus aeronaves no chocan en el mapa ni ruedan en sentidos opuestos por la misma calle.

### 6. Fraseología real y variada
- Cada frase tiene varias versiones reales: estilos de controlador y de piloto, y matrícula abreviada tras el primer contacto.
- Se usan las calles de rodaje, pistas, puntos de espera y frecuencias reales de cada aeropuerto.

## Flujo del usuario
1. El alumno empieza en una frecuencia vacía: silencio.
2. Sintoniza el ATIS: oye el mensaje con estática real y silencio entre repeticiones.
3. Cambia a Ground: oye a un avión pedir rodaje y a otro recibir "hold position, give way".
4. Pide su rodaje. Si Ground dice "standby", espera, y la respuesta llega sin cruzarse con nadie.
5. En Torre oye circuitos, aterrizajes y salidas, y ve cada historia en el mapa.

## Sensación de UI/UX
- Sin cambios en pantallas ni controles. Mismo estilo e interfaz en español.
- En el mapa, cada aeronave muestra su matrícula y se resalta cuando transmite.

## Fases de implementación
- **Fase 1 (MVP, se construye ahora):**
  - silencio entre transmisiones;
  - estática solo al hablar;
  - corrección del cruce tras "standby";
  - biblioteca de situaciones reales para KVNY, KOSU y KVTA, ejecutadas al azar según el nivel de tráfico.
- **Fase 2:** el ATC da instrucciones de separación al alumno por el tráfico ("follow the Skyhawk", "extend downwind", "make a 360") y evalúa si las cumple.
- **Fase 3:**
  - Opción en el briefing de sonido "claro" o "LiveATC".
  - Más aeropuertos y escenarios, incluidos Clase C y B.

## Supuestos
- **Punto de partida:** se trabaja sobre la versión publicada actual y se descarta el plan anterior.
- **Frases fijas:** la biblioteca usa frases fijas basadas en la fraseología estándar de la FAA para Clase D (sin IA, como se eligió antes). Cada situación tiene varias versiones.
- **KOSU:** situaciones adaptadas a su único lado de pista activo (27L/9R). Las de pistas paralelas (line up and wait con tráfico en la paralela) solo aplican en KVNY.
- **Tráfico de ambiente:** no bloquea ni cambia las instrucciones del alumno. Algunas situaciones mencionan al alumno solo como información, por ejemplo "traffic, a Cessna holding short".
- **En el teléfono:** para ver el cambio hay que volver a pulsar **Publish**.
- **Simulador clásico:** no se modifica.
