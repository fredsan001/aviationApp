# Arreglar el despliegue a producción: health check "Connection refused" y reinicios del backend

El backend tarda en aceptar peticiones al arrancar porque inicializa el almacén de
archivos con una llamada de red antes de quedar listo; eso hace fallar el health check
y reinicia el contenedor en bucle. Se corrige con un cambio de código mínimo.

## Para quién es
Para el titular de AeroEnglish que está publicando la app a producción (backend en
Kubernetes) y cuyo despliegue falla con errores de health check.

## Causa raíz (qué está pasando)
- En el arranque, el backend ejecuta un paso que inicializa el almacenamiento de videos
  (Emergent Object Storage) haciendo una **llamada HTTP de salida** con espera de hasta
  30 segundos.
- Ese paso corre **antes** de que el servidor empiece a responder. Mientras tanto, el
  verificador de salud (`GET /health`) recibe "Connection refused" (puerto 8001 todavía
  no acepta conexiones).
- Como la comprobación de salud falla en esa ventana, Kubernetes **reinicia** el
  contenedor y el ciclo se repite (se ve en los logs: proceso [23] → [24], y los
  "connect() failed (111: Connection refused)" seguidos de reinicios).
- El resto está bien: las variables de entorno de base de datos están presentes (el
  backend llega a responder 200), la conexión a MongoDB Atlas funciona por cadena de
  conexión, CORS y `/health` existen. No hay URLs ni puertos "hardcodeados"
  problemáticos y no se requieren cambios de Docker.

## El arreglo (un solo cambio de código, backend)
- Hacer que la inicialización del almacén de archivos **no bloquee el arranque**: en
  lugar de esperar la llamada de red durante el startup, se lanza en segundo plano.
- Resultado: el servidor queda **listo al instante**, responde `/health` de inmediato,
  el health check pasa y ya no hay reinicios en bucle.
- El almacenamiento sigue funcionando igual: ya se auto-inicializa bajo demanda la
  primera vez que se sube o se reproduce un video, así que mover el "calentamiento" a
  segundo plano no cambia ninguna funcionalidad ni la experiencia del usuario.
- No se modifica nada más: ni subida/descarga de videos, ni base de datos, ni rutas, ni
  la app móvil.

## Qué NO cambia
- No cambia ninguna funcionalidad visible de la app (videos, entrenador ATC, voz,
  caché offline, evaluaciones, etc.).
- No se tocan archivos de Docker ni variables de entorno protegidas.
- No cambia dónde se guardan los videos (siguen en Emergent Object Storage, con copia
  local temporal y metadatos en MongoDB).

## Cómo se verifica
- Tras el cambio, se comprueba (con el agente de pruebas) que el backend arranca, que
  `/health` responde de inmediato y que los endpoints principales siguen funcionando.
- Luego se puede reintentar el despliegue a producción desde el panel de Emergent.

## Fases
- **Fase 1 (ahora):** aplicar el cambio de código que hace no-bloqueante la
  inicialización del almacén en el arranque y verificar que el backend queda listo al
  instante. Reintentar el despliegue.
- **Fase 2 (si el despliegue aún fallara tras el cambio):** revisar otros posibles
  bloqueos de arranque (por ejemplo, tiempos de espera de la base de datos Atlas en la
  red de producción) y ajustar en consecuencia.
- **Fase 3 (opcional, más adelante):** generar los builds de iOS y Android y publicar
  en las tiendas. Fuera del alcance de hoy.

## Supuestos (decisiones tomadas sin preguntar)
- El objetivo es **solo desbloquear el despliegue** con cambios de código, sin tocar
  Docker ni funcionalidades.
- La causa principal es la inicialización bloqueante del almacén en el arranque; las
  variables de base de datos ya están configuradas correctamente en producción (el
  backend llega a responder 200 en los logs).
- El "calentamiento" del almacén puede pasar a segundo plano sin afectar al usuario,
  porque ya existe inicialización bajo demanda.
- Si tras aplicar el arreglo el despliegue sigue fallando, se pasa a la Fase 2 para
  descartar otras causas de arranque.
