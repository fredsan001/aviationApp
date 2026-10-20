# Guardar videos en el teléfono (caché automática + sincronización)

Todos los videos (incluido el de introducción) se guardan automáticamente en el teléfono la primera vez que están disponibles, para que carguen al instante y se puedan ver aunque la conexión sea lenta o nula.
Cada vez que se abre la app, en segundo plano se compara con la base de datos para borrar los videos que ya no existen y actualizar los que cambiaron.

## Para quién es
Alumnos de AeroEnglish que entran varias veces a repasar los mismos videos de comunicaciones ATC y quieren que abran rápido, sin esperar carga desde internet cada vez.

## Funcionalidad principal y experiencia
- **Descarga automática**: los videos de la biblioteca y el video de introducción se guardan solos en el teléfono; el alumno no tiene que pulsar nada.
- **Reproducción local**: si el video ya está guardado, se reproduce desde el teléfono (apertura casi inmediata). Si aún no se guardó, se reproduce desde internet mientras termina de guardarse.
- **Sincronización al abrir la app**: cada vez que la app se abre o vuelve del segundo plano, compara los videos guardados con la base de datos:
  - **Borra** del teléfono los videos que ya no existen o fueron quitados por el admin.
  - **Actualiza** los videos que cambiaron en el servidor (vuelve a descargar la versión nueva).
  - **Descarga** los videos nuevos que todavía no estén guardados.
- **Funciona sin internet**: los videos ya guardados se ven sin conexión.
- **Espacio usado**: el alumno puede ver cuánto ocupan los videos guardados y limpiar todo si lo necesita.

## Flujo del usuario
1. El alumno abre la app.
2. En segundo plano la app guarda los videos disponibles y sincroniza con la base de datos (borra, actualiza, descarga).
3. El alumno abre cualquier video y carga al instante desde el teléfono.
4. El video de introducción también abre desde la copia local.
5. Si el admin cambia o elimina un video, la próxima vez que el alumno abra la app ese cambio se refleja automáticamente en su teléfono.

## Sensación de UI/UX
- La descarga y sincronización ocurren sin estorbar: un indicador discreto puede mostrar que se están actualizando videos.
- Marca sutil de "Guardado" / "Actualizando" en los videos.
- Coherente con el estilo visual actual de la app (mismos colores y tipografía).

## Fases de implementación
**Fase 1 (MVP — se construye ahora):**
- Guardado automático de todos los videos de la biblioteca y del video de introducción.
- Reproducción desde la copia local cuando existe; streaming como respaldo mientras se guarda.
- Sincronización al abrir la app y al volver del segundo plano: borrar, actualizar y descargar según la base de datos.
- Disponibilidad sin conexión y vista del espacio usado con opción de limpiar todo.

**Fase 2 (después):**
- Límite de caché configurable y limpieza automática de los videos menos usados cuando falte espacio.
- Priorizar la descarga de los videos de la sección actual del Path.

**Fase 3 (después):**
- Precarga en segundo plano programada (sin abrir la app) y reintentos inteligentes ante fallos de red.

## Supuestos (decisiones tomadas sin preguntar)
- La descarga es **automática** para todos los videos disponibles al alumno; no hay botón manual de descarga en esta fase.
- Los videos se guardan en el almacenamiento privado de la app; se pierden solo si el alumno limpia la caché o desinstala la app.
- La sincronización se dispara al abrir la app y al traerla a primer plano (no corre con la app completamente cerrada; eso es Fase 3).
- Para saber si un video "cambió", la app usa la información que ya entrega la base de datos (por ejemplo identificador, fecha de actualización o URL); si un video cambia manteniendo el mismo identificador, se detecta por su marca de actualización.
- Sin límite fijo de almacenamiento en el MVP; solo se muestra el espacio usado. La limpieza automática por falta de espacio es de la Fase 2.
- Los videos se guardan de a uno en segundo plano para no saturar la red ni la batería; los que aún no estén guardados se ven por streaming mientras tanto.
- Esta mejora es de la app cliente; para verla en producción el usuario deberá volver a desplegar y, para dispositivos, generar nuevos builds.
