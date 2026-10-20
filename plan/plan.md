# Activar la voz del Entrenador ATC con ElevenLabs

Se conecta la API key de ElevenLabs que entregaste para que el controlador hable con voz realista y tu micrófono se transcriba a texto.
Esto enciende la capa de voz que ya estaba construida: el entrenador deja de ser solo texto y pasa a tener audio del controlador y comunicación hablada (PTT).

## Para quién es
Alumnos de AeroEnglish que entrenan comunicaciones ATC y quieren practicar escuchando y hablando por radio (no solo leyendo/escribiendo), con voces distintas según la dependencia (Ground, Tower, Approach, ATIS).

## Funcionalidad principal y experiencia
- **Voz del controlador (TTS)**: cada respuesta del ATC se reproduce con audio realista, con voces distintas por instalación (Ground, Tower, Approach, ATIS) usando las voces ya seleccionadas.
- **ATIS hablado**: el botón de ATIS reproduce el informe con voz, además del texto.
- **Hablar por radio (PTT + STT)**: con el botón "Toca para HABLAR / ENVIAR" grabas tu transmisión; se transcribe automáticamente a texto y se envía al controlador. El micrófono se pide solo cuando vas a usarlo.
- **Efecto de radio suave** sobre la voz del controlador (como ya estaba previsto), para dar sensación de transmisión por frecuencia.
- **Modo texto siempre disponible**: puedes seguir escribiendo en vez de hablar; si no hay micrófono o prefieres texto, el entrenador funciona igual.
- **Si la key falla o se queda sin saldo**: el entrenador no se rompe; vuelve automáticamente a modo texto y se avisa de que la voz no está disponible.

## User flow
1. El alumno abre el escenario de Llegada VFR y empieza la sesión.
2. Al obtener el ATIS y contactar a la torre, ahora **escucha** la voz del controlador además de verla (si el transcript está visible).
3. Para responder, mantiene/toca el botón de hablar, dice su transmisión y esta se transcribe y se envía.
4. Si el micrófono no está disponible o lo prefiere, usa el modo texto.
5. El resto (objetivos, instructor, mapa con cartas reales, debrief e historial) sigue igual.

## UI/UX feel
- Sin cambios visuales de fondo: la voz se integra en la experiencia actual del entrenador (estilo oscuro, colores por rol).
- El botón de hablar muestra claramente el estado (hablar / enviar / transcribiendo).
- Indicación discreta cuando la voz no está disponible y se cae a modo texto.

## Implementation phases

**Fase 1 (MVP — se construye ahora):**
- Conectar la API key de ElevenLabs en el backend y encender la capa de voz existente.
- Verificar de punta a punta: voz del controlador por instalación, ATIS hablado, grabación + transcripción (PTT→STT) y envío, con efecto de radio suave.
- Mantener el modo texto como alternativa y la caída automática a texto si la voz falla o no hay saldo.

**Fase 2 (después):**
- Ajuste fino de cada voz (estabilidad/estilo) y niveles del efecto de radio (apagado/suave/intenso).
- Reproducción/validación en dispositivo real (la voz y el micrófono se prueban mejor en el teléfono).

**Fase 3 (después):**
- Selección conmutable del proveedor de voz (ElevenLabs/OpenAI) desde configuración.
- Tráfico de radio de fondo y más realismo de audio.

## Assumptions (decisiones tomadas sin preguntar)
- Se usa la **API key de ElevenLabs que entregaste**; queda guardada solo en el backend y nunca se expone en la app ni en el código.
- Se **mantienen las voces ya elegidas** por instalación (Ground, Tower, Approach, ATIS); los identificadores quedan configurables para ajustarlos después.
- El **costo de uso de ElevenLabs corre por tu cuenta/key**.
- El **audio crudo de tu voz no se retiene** más allá de su transcripción; solo se guarda el texto para el historial (como ya estaba definido).
- La voz y el micrófono se validan plenamente en **dispositivo real**; la vista web cubre principalmente el modo texto.
- Para que esto llegue a producción y a los teléfonos habrá que **volver a desplegar y generar nuevos builds**.
- Si la key resultara inválida o sin saldo, el entrenador **sigue funcionando en modo texto** y se reporta; no se interrumpe la práctica.
