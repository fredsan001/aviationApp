# Arreglar el guardado de videos: caché en segundo plano, sin borrados, con reproducción inmediata

Se reemplaza el método actual (que compara con la base de datos y borra lo que no aparece) por un guardado seguro que nunca borra solo, trabaja en segundo plano y abre los videos al instante.
Con internet nunca debe salir "no disponible": si la copia guardada no está lista, se reproduce desde internet mientras se termina de guardar.

## Para quién es
Alumnos de AeroEnglish que entran varias veces a repasar los mismos videos (incluido el de introducción) en la app publicada, y quieren que abran rápido y sin errores de "no disponible".

## Causa del problema actual
- El método de hoy sincroniza "como espejo" de la base de datos: al abrir la app borra del teléfono todo video que no venga en la respuesta del servidor.
- Si esa consulta llega vacía o falla por un instante (arranque lento o parpadeo de red), el sistema cree que "no hay videos" y borra lo guardado; luego, al abrir un video, puede salir "no disponible" y además tarda.
- La disponibilidad hoy depende de esa comparación con la base de datos, en vez de depender simplemente de si el archivo ya está en el teléfono o si hay internet para reproducir.

## Método recomendado (lo que se construye)
- **Nunca borra solo**: los videos guardados se quedan en el teléfono hasta que tú uses "Limpiar". Se elimina por completo el borrado automático por comparación con la base de datos.
- **Reproducción inmediata (local primero, internet de respaldo)**: al abrir un video, si ya está guardado se reproduce al instante desde el teléfono; si no, se reproduce desde internet de una vez y, en paralelo, se va guardando en segundo plano para la próxima vez.
- **Disponibilidad real**: un video está disponible si está guardado **o** si hay internet. Con internet encendido nunca se muestra "no disponible"; si la copia local fallara, cae automáticamente a internet sin cortar la reproducción ni mostrar error.
- **Descarga en segundo plano y "atómica"**: las descargas ocurren sin bloquear la navegación ni la reproducción; cada video se guarda primero en una copia temporal y solo se "activa" como copia válida cuando está **100% descargado y verificado**. Si una descarga se interrumpe, no deja archivos a medias ni rompe la copia anterior.
- **Actualización segura cuando un video cambia**: si el admin cambia un video, se sigue viendo la copia anterior hasta que la nueva esté 100% descargada; recién entonces se reemplaza (sin quedar en un estado intermedio roto).
- **Carga rápida**: abrir la biblioteca y los videos no espera a que termine ninguna sincronización; todo el trabajo de guardado es en segundo plano.
- **Espacio y limpieza manual**: se mantiene la vista de cuánto ocupan los videos guardados y el botón "Limpiar todo" (único modo de borrar en esta fase).

## Qué pasa con los videos que el admin elimina
- En esta fase, los videos que el admin quite del servidor **no se borran solos** del teléfono (se conservan para que el repaso offline no se rompa). Se limpian cuando el alumno usa "Limpiar todo".
- La limpieza automática y selectiva de esos casos queda para una fase posterior (ver Fase 2), hecha de forma segura y solo cuando la consulta al servidor sea claramente exitosa.

## User flow
1. El alumno abre la app; no espera ninguna sincronización: la biblioteca carga de inmediato.
2. Abre un video: si está guardado, abre al instante desde el teléfono; si no, empieza por internet y se va guardando en segundo plano.
3. La próxima vez que abra ese video, ya está guardado y abre al instante.
4. Con internet, nunca ve "no disponible"; si la copia local fallara, el video sigue reproduciéndose desde internet sin que el alumno note el cambio.
5. El video de introducción se comporta igual (local si existe, internet si no).
6. En Perfil puede ver el espacio usado y limpiar todo si lo necesita.

## UI/UX feel
- Sin cambios visuales de fondo (mismo estilo oscuro y colores actuales).
- Indicación discreta de "Guardando…" en segundo plano y marca "Guardado" cuando la copia quedó lista; nada que bloquee la pantalla.
- Nunca se muestra una pantalla de error de "no disponible" mientras haya internet.

## Implementation phases

**Fase 1 (MVP — se construye ahora):**
- Quitar el borrado automático por comparación con la base de datos.
- Reproducción local-primero con respaldo a internet y sin pantalla de error cuando hay conexión.
- Descargas en segundo plano, atómicas (solo se activan al 100%) y que no bloquean la carga ni la navegación.
- Reemplazo seguro de un video solo cuando su nueva versión está completa.
- Disponibilidad basada en "archivo guardado o hay internet"; mantener vista de espacio y "Limpiar todo".

**Fase 2 (después):**
- Borrado automático **seguro y selectivo** de videos que el admin eliminó, aplicado solo cuando la consulta al servidor sea claramente exitosa (nunca con respuesta vacía o fallida), con un margen de confirmación.
- Límite de almacenamiento configurable y limpieza de los videos menos usados cuando falte espacio.
- Priorizar la descarga de los videos de la sección actual del Path.

**Fase 3 (después):**
- Reintentos inteligentes ante fallos de red y reanudación de descargas interrumpidas.
- Precarga programada en segundo plano (sin abrir la app).

## Assumptions (decisiones tomadas sin preguntar)
- En esta fase la app **no borra automáticamente** ningún video guardado; el único borrado es manual ("Limpiar todo"), según lo que pediste.
- Con internet, la disponibilidad está garantizada por el streaming; "no disponible" solo podría aparecer sin internet y sin copia guardada (caso que se maneja con un aviso claro, no como error).
- La descarga sigue siendo automática para los videos disponibles al alumno; no se agrega un botón manual de descarga en esta fase.
- Los videos se guardan en el almacenamiento privado de la app; se pierden solo si el alumno limpia la caché o desinstala.
- Se mantiene el comportamiento ya acordado del video de introducción y de la marca "Guardado/Guardando".
- Esta mejora es de la app cliente; para verla en la app publicada (FlightTest) y en los teléfonos habrá que **volver a desplegar y generar un nuevo build**.
- Si el problema de "no disponible" persistiera con internet incluso tras estos cambios, se revisará aparte si la app publicada está apuntando a un backend donde los videos no están presentes (persistencia de video en producción), que sería una causa distinta a la del guardado local.
