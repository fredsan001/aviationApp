# PRD — AeroEnglish (ATC Training App)

## Producto
App móvil Expo/React Native para aprender inglés aeronáutico y comunicaciones ATC. Creada por un piloto profesional. Dos roles:
- **Estudiante**: entra con código de acceso (emitido por el instructor), bloqueado a un dispositivo.
- **Admin/Instructor**: entra con contraseña; gestiona videos, categorías, códigos, alumnos, ruta de aprendizaje.

## Stack
- Frontend: Expo (expo-router), tabs estudiante (Videos, ATC Live, Práctica, Perfil), panel admin.
- Backend: FastAPI (`/app/backend/server.py`, ~2300 líneas) + MongoDB. Prefijo `/api`, puerto 8001.
- IA: OpenAI GPT-4o (simulador ATC), Whisper (transcripción) vía Emergent LLM Key. FFMPEG + PyDub para audio/efecto radio.

## Funcionalidades implementadas (confirmadas por testing)
- Biblioteca de videos con categorías (orden personalizable), subtítulos, traducción, A-B repeat.
- Simulador ATC con IA (escenarios, callsign/aeronave custom, audio con efecto radio).
- Listening test con evaluación IA e historial.
- Ruta de aprendizaje (learning path).
- ATC Live vía enlaces externos (Linking.openURL + expo-clipboard; NO WebView por Cloudflare).
- Códigos de acceso con bloqueo por dispositivo, liberación desde admin, historial de logins, perfil de alumno (email/teléfono/notas).
- Auto-login (SecureStore móvil / localStorage web), video introductorio en Home.

## App Store Readiness (Junio 2026 — COMPLETADO en esta sesión)
- ✅ `GET /api/privacy-policy` — política de privacidad pública (HTML, inglés).
- ✅ `GET /api/support` — página de soporte pública.
- ✅ Eliminación de cuenta (guideline 5.1.1v): `DELETE /api/student/{code}/account` borra progreso, resultados, historial, PII y dispositivo; desactiva el código. UI en Perfil → "Eliminar Cuenta y Datos" (confirmación doble).
- ✅ `icon.png` regenerado: 1024×1024, sin alpha (antes 512×513 RGBA — rechazo seguro).
- ✅ `splash-icon.png` creado (faltaba; causaba fallo en `npx expo prebuild` en Mac).
- ✅ `ITSAppUsesNonExemptEncryption: false` en app.json (solo HTTPS).
- ✅ Quitado toggle de notificaciones no funcional del Perfil (riesgo de review).
- ✅ Logout con confirmación funcional también en web.
- ✅ **Migración completa expo-av → expo-audio + expo-video** (expo-av desinstalado): index.tsx (IntroVideoView), player.tsx (useVideoPlayer + listeners, background playback), review.tsx (ReviewVideoItem), practice.tsx (useAudioRecorder x2, createAudioPlayer con base64 data URI). app.json: plugin expo-video con supportsBackgroundPlayback, plugin expo-audio con microphonePermission.
- ✅ **Código demo para Apple reviewer**: `AEROREVIEW` con `is_demo: true` — sin bloqueo de dispositivo (bypass en verify_access_code).
- ✅ Documento de envío listo para copiar/pegar: `/app/memory/app_store_submission.md` (descripción, keywords, notas de review, App Privacy, age rating, checklist).

## Iteración 4-5 (fixes + features post-TestFlight)
- ✅ **ffmpeg restaurado** vía `imageio-ffmpeg` (pip, persiste en deploys) — el fork había perdido ffmpeg del sistema y los videos subidos quedaban sin comprimir (.mov HEVC, duración 0, irreproducibles). Todos los ffmpeg/ffprobe/pydub apuntan a FFMPEG_PATH; compresión ahora usa `-pix_fmt yuv420p`. Videos existentes reprocesados a H.264/AAC MP4 con duraciones correctas (script one-off `/app/backend/reprocess_videos.py`).
- ✅ Audio del listening test/simulador: `setAudioModeAsync(allowsRecording:false)` antes de reproducir + espera de carga antes de seekTo/play (validación sonora real requiere dispositivo).
- ✅ Modal de edición de subtítulos con KeyboardAvoidingView (teclado tapaba el input).
- ✅ Membresías: admin ve "Membresía desde"/"Vence (X días)" y define vigencia (30/90/180/365/sin) → `PUT /api/access-codes/{id}/expiry`; verify devuelve `days_remaining`; banner de vencimiento al alumno cuando ≤7 días.
- ✅ Cuenta inactiva: login muestra modal "Cuenta Inactiva – contacta al administrador" (403 ACCOUNT_INACTIVE).
- ✅ ATC Live: 16 frecuencias, etiquetas en inglés (Tower/Approach/Center/Ground).
- ✅ Ocultar/publicar videos (toggle ojo en admin, `PUT /api/videos/{id}/toggle-publish`); ocultos invisibles para alumnos; badge "NUEVO" en videos publicados <7 días.
- Nota entorno de test: Playwright Chromium no decodifica H.264 — la reproducción en el <video> web no es validable headless (no es bug de la app).

## Iteración 6-7 (videos: formato ideal + auto-reparación)
- ✅ **MP4 fast path**: subir `.mp4` NO recomprime — solo remux `+faststart` (~2s, byte-exacto). Otros formatos (.mov/.avi/.webm) transcodifican a H.264/AAC 720p con preset veryfast. Hint verde en pantalla de subida con formato recomendado: **MP4 (H.264+AAC), 1280×720, 30fps**.
- ✅ **Auto-reparación** `resolve_video_file()` en stream y thumbnail: si el filename de la DB no existe en disco (p.ej. producción con referencias .mov tras redeploy), busca el mismo basename con otra extensión, lo sirve y corrige la DB automáticamente.
- ⚠️ ADVERTENCIA PENDIENTE de comunicar/resolver: `/app/backend/uploads` viaja con la imagen del deploy — videos subidos EN producción se pierden en el siguiente redeploy. Solución futura: migrar a Emergent Object Storage.

## Iteración 8-9 (Object Storage + 5 features)
- ✅ **Object Storage (Emergent) integrado**: los videos procesados se suben a almacenamiento persistente (`storage_path` en DB, ruta `aeroenglish/videos/...`); `resolve_video_file()` restaura archivos locales faltantes desde storage bajo demanda (stream + thumbnail) → soluciona pérdida de videos en producción K8s. Los 5 videos existentes migrados. Init en startup con EMERGENT_LLM_KEY + INTEGRATION_PROXY_URL.
- ✅ Admin puede reproducir videos (botón play → pantalla del player; markAsWatched se omite sin accessCode).
- ✅ Contador de subtítulos corregido: `subtitle_count` calculado con aggregation en GET /videos (antes siempre 0 porque subtitles no estaba en la projection).
- ✅ Transcripción Whisper con `timestamp_granularities=["word","segment"]` → subtítulos en trozos de 3-6s (corta en ≥6s o ≥3s con puntuación). Aplica a transcripciones NUEVAS; para las viejas usar "Regenerar subtítulos".
- ✅ Perfil alumno: chip de membresía (días restantes / sin vencimiento) + "Cambiar Código de Acceso" (modal, verifica código, cambia sesión y auto-login).
- ✅ Filtro multi-categoría: GET /videos?category=X matchea categoría principal O secundarias ($or con `categories`).
- ✅ Modo Repaso: selector de orden (Antiguos/Aleatorio con shuffle Fisher-Yates), botón pausa/play en modo auto, swipe al siguiente video con reproducción continua (scrollEnabled siempre).
- Nota: la herramienta search_replace ha fallado silenciosamente varias veces en esta sesión (reporta éxito sin persistir) — SIEMPRE verificar con grep después de editar.

## Iteración 10 (Radio Realism)
- ✅ **Efecto de radio realista** en la voz del ATC del simulador, calibrado con los videos reales de la DB (voz normalizada a -12 dBFS): band-pass 300-3000Hz doble pasada, narrowband 16kHz, compresión 6:1, drive, **estática de ruido blanco (-38dB) solo mientras habla el controlador**, crackles aleatorios y clicks de squelch al inicio/fin.
- ✅ **Bug preexistente corregido**: `pydub.from_mp3` requería ffprobe (no incluido en imageio-ffmpeg) → el efecto viejo SIEMPRE fallaba en silencio y devolvía voz limpia. Ahora `_decode_audio_bytes` decodifica vía ffmpeg CLI + stdlib wave.
- ✅ **Toggle "Radio Realism"**: card en la pantalla de escenarios del simulador + icono de radio en el header del cockpit. ON = filtros+estática, OFF = voz limpia. Param `radio_realism` en POST /api/atc/simulate (default true).
- Verificado: pytest 7/7, e2e frontend completo (tester corrigió un useState perdido por el tool flaky).

## Pendiente (usuario / próximas sesiones)
- ⚠️ **URL de backend de producción**: `EXPO_PUBLIC_BACKEND_URL` apunta a la URL preview. Antes del build final para App Store, el usuario debe publicar (botón Publish) y el build debe apuntar a la URL de producción persistente.
- Usuario debe: subir screenshots, completar App Privacy questionnaire, clasificación por edades, URLs de privacidad (`{prod}/api/privacy-policy`) y soporte (`{prod}/api/support`) en App Store Connect, credenciales de review (código de acceso demo).
- P1: validación en build nativo real (audio background, micrófono con expo-audio, video con expo-video, device-lock). La migración expo-av→expo-audio/video NO puede validarse completamente en web/Expo Go; requiere development/production build.
- P3: refactor server.py y practice.tsx (archivos gigantes).

## Credenciales de prueba
Ver `/app/memory/test_credentials.md` (admin: variable ADMIN_PASSWORD del backend; estudiante: TESTSTU1).

## Iteración 11 (Radio Realism v2 — recalibrado con audio real)
- Usuario reportó que la voz aún no sonaba real. Se analizaron los 5 videos ATC reales de la DB (script `/app/backend/analyze_audio.py`): energía pico en 300–800 Hz, rolloff fuerte >2.5 kHz, voz ~-11 dBFS, crest ~14 dB, estática ~19 dB bajo la voz.
- ✅ `apply_radio_effect` reescrito en `/app/backend/server.py`: spectral matching FFT (numpy) al perfil promedio medido, tanh drive (saturación transmisor), flutter AM sutil, nivelación a -11 dBFS, estática espectralmente moldeada a -19 dB con pads de 150ms, squelch bursts inicio/fin. pydub eliminado de esta ruta (numpy + wave + ffmpeg CLI de imageio_ffmpeg; NO usar ffprobe del sistema).
- Resultado e2e con TTS real: error medio de bandas 2.1 dB vs perfil real, crest 13.7–14.0, SNR 18. Testing agent iteración 11: 11/11 PASS backend, sin regresiones en /api/atc/* ni /api/videos.
- ⏳ Pendiente: confirmación perceptual del usuario escuchando en la app. Producción requiere redeploy.

## Iteración 12 (4 mejoras UI/UX + cambio de clave propio)
- ✅ Repaso: fix layout — items del FlatList ahora usan la altura medida del viewport (onLayout) para que el paging alinee; panel de controles reestructurado (Orden + Repetir en fila, botón Iniciar abajo, sin solapamiento).
- ✅ Video introductorio: título inferior eliminado, título de header centrado, botones -10s/+10s (player.seekBy) y "Rotar" (expo-screen-orientation, instalado; no-op en web con try/catch).
- ✅ Badge NUEVO: solo se muestra si el video es <7 días Y no está completado (progressMap.completed).
- ✅ Cambiar Clave de Acceso (perfil): ya no cambia de cuenta — el alumno cambia SU PROPIA clave. Nuevo endpoint POST /api/access-codes/change-own (validaciones: match, formato 4-12 alfanumérico/guión, unicidad 409, inactivo 403, device binding) y re-keying de user_progress/listening_test_results/login_history. Modal con dos inputs (nueva + confirmar). Playbook de integration_expert consultado.
- Testing agent iteración 12: backend 6/6 + frontend 4/4 PASS. TESTSTU1 restaurado.

## Iteración 13 (Path con secciones/evaluaciones + Simulador ATC realista)
- ✅ Repaso: eliminado header duplicado de expo-router (headerShown:false en student/_layout).
- ✅ Path Sections: admin crea secciones ordenadas (categoría + keywords + pass_score propio). IA genera 5 preguntas escritas (admin las edita). Alumno desbloquea secciones en orden: completar videos + aprobar eval escrita (IA califica) + eval de audio (escuchar/transcribir + grabar voz/Whisper). Sin secciones ni path legacy → "Camino en proceso". Endpoints: /api/path-sections/* . Pantallas: admin/path-sections.tsx, student/section-eval.tsx, sections UI en (tabs)/index.tsx.
- ✅ Simulador ATC: voz por instalación (Ground=echo, Tower=onyx, App/Dep/Center=ash, ATIS=fable); sintonizador COM1 en cabina (±1 MHz / ±0.025); frecuencia incorrecta + transmitir = silencio de radio (no_response, sin costo LLM); handoffs "contact X on 123.45" parseados actualizan frecuencia esperada por sesión; toggle Show Transcript (oculta texto ATC); sin instrucción inicial — el piloto hace el primer contacto.
- Testing agent iteración 13: backend 13/13 PASS + frontend 4/4 verificado. Cleanup completo.
- Nota: refactor de server.py (3164 líneas) pendiente como tarea futura.

## Offline Video Cache (Fase 1 MVP — Oct 2026)
- Guardado automático de todos los videos de biblioteca + video de introducción en almacenamiento privado de la app (expo-file-system v19, API nueva File/Directory/Paths; carpeta `aeroenglish_videos` en Paths.document). Módulo: `/app/frontend/src/utils/videoCache.ts`.
- Reproducción local-first: player usa `useVideoPlayer(null)` y hace `replaceAsync(localUri)` si hay copia; si no, stream como respaldo. Intro video en login también usa copia local si existe.
- Sincronización al abrir la app y al volver del foreground (AppState 'active') desde `(tabs)/index.tsx`: borra videos ya no publicados/eliminados, descarga nuevos/cambiados de a uno (secuencial). Firma de cambio = `id|created_at|duration` (re-subidas crean id nuevo).
- UI: banner discreto "Guardando videos x/y…" durante sync; badge "Guardado"/"Guardando" en tarjetas; en Perfil card "Videos Guardados" con espacio usado (MB/GB) + botón "Limpiar" (solo nativo; oculto en web).
- Manifest persistido en AsyncStorage (`video_cache_manifest_v1`). Descarga a `.part` y `move` a `.mp4` al éxito (evita archivos parciales). Todo no-op en web (streaming normal).
- NATIVO-ONLY: no se valida en web preview. Funciona en Expo Go (dispositivo real) y builds nativos. Requiere redeploy + nuevo build para producción/dispositivos.
- Verificado en web: sin regresiones en login/lista/player streaming/perfil; sin errores JS del módulo de caché. Error "Error al cargar el video" en player web es limitación pre-existente del navegador headless (ruta web <video>, no afectada por este cambio).
- Fase 2 (después): límite de caché configurable + limpieza automática LRU; priorizar sección actual del Path. Fase 3: precarga en background programada + reintentos.

## Entrenador ATC — Nuevo simulador (Fase 1 MVP — Oct 2026)
- Motor NUEVO e independiente en `/app/backend/atc_trainer.py` (router `/api/atc/trainer`, incluido en server.py tras el router principal). El simulador anterior queda intacto como "Simulador ATC (Clásico)" en la pestaña Práctica (bandera de reversión).
- Un escenario jugable completo: **Llegada VFR Clase D** en aeropuerto de entrenamiento ficticio "Vega Field (KVEG)", RWY 27, ATIS Bravo, frecuencias ATIS 127.250 / Ground 121.700 / Tower 118.300 / Approach 124.500. Otros escenarios como "Próximamente".
- Voz con **ElevenLabs** (TTS multilingual_v2 + STT scribe_v1). Voces por instalación: Ground=Josh, Tower=Adam, Approach=Daniel, ATIS=Rachel (voice IDs configurables en ELEVEN_VOICES). Key en backend/.env `ELEVENLABS_API_KEY` (VACÍA por ahora → voice_enabled=false → modo texto). Emergent Key NO aplica para ElevenLabs. En cuanto el usuario pegue la key, la voz y STT se activan solos.
- Director con LLM (gpt-4.1 vía Emergent key) devuelve JSON: ATC en inglés + instructor en español + estados de objetivos. Debrief con 4 dimensiones (Procedimiento/Comprensión/Fraseología/Entrega) + hallazgos con evidencia + transcripción anotada + recomendaciones + métricas.
- Reglas honestas: frecuencia incorrecta → no_response sin LLM (silencio / aviso del instructor en guiado); transmisión vacía/inentendible no penaliza; si el LLM de debrief falla → debrief_status "unavailable" (sin nota inventada) y se puede reintentar; Entrega/métricas de ritmo = "N/A" en modo texto. Salir sin terminar pide confirmación y no marca "completado".
- Endpoints: /config, /scenarios, /scenarios/{id}, POST /sessions, GET /sessions/{id}, /tune, /transponder, GET /sessions/{id}/atis, POST /sessions/{id}/transmit, POST /stt, POST /sessions/{id}/finish, GET /history/{code}, GET /debrief/{attempt_id}. Colecciones Mongo: atc_sessions_v2, atc_attempts_v2.
- Frontend: stack nuevo en `app/student/atc/` (index catálogo, briefing+config+chequeo audio, session con mapa esquemático + avión/tráfico en movimiento + HUD + radio COM1 activa/standby/swap/keypad/autotune/ATIS + transpondedor VFR/IDENT + objetivos + log con colores por rol + instructor + PTT dos toques / texto), debrief (anillo + 4 dimensiones + métricas + transcripción anotada), history. Entrada desde menú Práctica ("Entrenador ATC"). Tema oscuro alto contraste (azul ATC, cian piloto, ámbar instructor, verde cumplimiento).
- Validado: backend 18/18 pytest (iteración 14) + happy path completo; frontend web modo texto 100% de flujos (catálogo, briefing, sesión, radio, silencio por frecuencia errónea, round-trip con objetivos/ATC/instructor, debrief, history). PTT/voz/micrófono son NATIVO-ONLY (requieren key ElevenLabs + dispositivo real).
- Pendiente para ver en producción/teléfonos: pegar ElevenLabs key → redeploy + nuevos builds. Fase 2: más escenarios con el mismo motor, tutorial, admin de escenarios, tema claro, niveles de efecto de radio. Fase 3: Class B/C, IFR, emergencias, selección de proveedor de voz.

## Cartas FAA reales en el mapa del Entrenador ATC (Fase 1 — Oct 2026)
- El escenario Llegada VFR Clase D se ancló a un aeropuerto REAL: **Van Nuys (KVNY)** (área terminal de Los Ángeles). Coordenadas, pistas (16R/34L, 16L/34R), frecuencias (ATIS 118.450, Ground 121.700, Tower 119.300, Approach 134.200) y ruta (viento en cola izq pista 16L) en lat/lon reales en `atc_trainer.py` (dict VNY, VNY_ROUTE, VNY_TRAFFIC). Se retiró "Vega Field" de este escenario. Objetivos/radio/instructor/evaluación sin cambios.
- Mapa real con componente nuevo `/app/frontend/src/components/ChartMap.tsx`: slippy-map propio (Web Mercator, tiles XYZ) con fuentes OFICIALES FAA ArcGIS (dominio público): `VFR_Sectional` (lejos, z≤9) y `VFR_Terminal`/TAC (medio, z10–12). Nivel cercano (z≥13) usa TAC ampliado + overlay esquemático de pistas reales rotulado "Diagrama". URL tiles: https://tiles.arcgis.com/tiles/ssFJjBXIUyZDrSYZ/arcgis/rest/services/{SERVICE}/MapServer/tile/{z}/{y}/{x}. ChartBundle NO resuelve DNS en el entorno → se usa FAA ArcGIS.
- Transición automática de carta según zoom (badge "Seccional"/"Terminal (TAC)"/"Diagrama"), pan + pinch con PanResponder, botones +/- y botón "centrar en avión" (follow), avión cian orientado al rumbo con estela (trail), tráfico rojo, todo en coordenadas reales. Solo carga tiles visibles (rendimiento).
- session.tsx: usa ChartMap cuando `map_type==='faa_charts'` (geoAt interpola lat/lon/alt/hdg/spd), HUD con aceleración de tiempo (1x/4x/16x) + GS/ALT/HDG/FREQ activa, flight strip (ICAO/operación/ATIS/pista), rótulo "SOLO ENTRENAMIENTO — FAA charts". Mapa esquemático anterior queda como fallback para escenarios sin cartas.
- Verificado: backend devuelve geo/charts KVNY; frontend web muestra sectional real sobre LA, zoom-in cambia a TAC real (Burbank/airspace), FREQ correcta; radio KVNY (silencio en 121.700, respuesta "enter left downwind runway one six left" en 119.300) y objetivos avanzan. Tiles cargan en web y Expo Go (Image remota).
- Fase 2: escenario de rodaje sobre diagrama de aeropuerto, capa IFR + opacidad, más aeropuertos Clase D, actualización por ciclo FAA (56 días). Fase 3: capas interactivas (espacios/radioayudas/fijos), modo carta libre, cartas de otros países con licencia.

## Voz del Entrenador ATC activada con ElevenLabs (Fase 1 — Oct 2026)
- Se configuró `ELEVENLABS_API_KEY` (key real del usuario) en backend/.env → voice_enabled=True. La key solo vive en el backend; nunca se expone en la app ni en el código.
- Verificado end-to-end vía endpoints reales: /config voice_enabled=True; ATIS devuelve audio (TTS con efecto de radio, ~280KB); transmit devuelve audio del ATC por instalación; STT (/atc/trainer/stt, scribe_v1) transcribe audio correctamente ("Van Nuys Tower, Cessna four two eight, left downwind runway one six left"). TTS directo OK (77KB), modelo eleven_multilingual_v2, voces por facility (Ground=Josh/Tower=Adam/Approach=Daniel/ATIS=Rachel), efecto de radio aplicado sin crash.
- Frontend sin cambios de código (la capa ya estaba construida): con voice_enabled=True y en nativo, briefing ofrece prueba de micrófono y la sesión muestra el PTT (toca para hablar→transcribe→envía) + audio del ATC; en web permanece modo texto. Caída automática a texto si la key falla/sin saldo (synth_speech/transcribe devuelven None → 503 NO_VOICE_KEY manejado en UI).
- PTT/micrófono se validan plenamente en dispositivo real. Para producción/teléfonos: redeploy + nuevos builds. La key persiste en .env del backend tras redeploy.

## Caché de videos: guardado seguro en segundo plano, sin borrados (Fase 1 — Jun 2026)
- Bug resuelto: "no disponible" con internet + carga lenta. Causa: syncWithServer borraba (espejo) todo video local ausente en la respuesta del servidor; con respuesta vacía/lenta al arranque borraba la caché.
- /app/frontend/src/utils/videoCache.ts: QUITADO el borrado automático (solo clearAll manual). Cola de descargas en segundo plano (enqueue/processQueue) que no bloquea navegación/reproducción; syncWithServer ahora es idempotente y solo encola faltantes/cambiados. Descargas atómicas (.part→verificar→reemplazar .mp4; copia anterior intacta hasta completar). ensureCached(video) guarda el video abierto con PRIORIDAD (al frente de la cola). pauseQueue/resumeQueue: la cola se pausa mientras el reproductor está abierto (sin competir por ancho de banda) y reanuda al salir.
- /app/frontend/app/student/player.tsx: reproducción local-primero con CAÍDA SILENCIOSA a streaming si la copia local falla (nunca muestra "no disponible" con internet); solo muestra error si el stream también falla (offline real sin caché). Dispara ensureCached del video abierto; pausa/reanuda la cola en mount/unmount. Botón Reintentar ahora recarga de verdad (web: video.load(); nativo: replaceAsync(stream)).
- /app/frontend/app/index.tsx: ensureCached del video introductorio desde el login.
- Caché es NATIVE-ONLY (no-op en web). Verificado por testing_agent (iteración 15, 6/6 flujos web OK: login AEROREVIEW, biblioteca sin bloqueo, 4 videos reproducen, sin overlay de error). Comportamiento real de caché/offline requiere dispositivo real.
- Fase 2 (futuro): borrado selectivo seguro de videos que el admin eliminó (solo con respuesta exitosa), límite de almacenamiento + limpieza LRU, priorizar sección actual del Path. Fase 3: reintentos/reanudación y precarga programada.

## Fix de despliegue: health check "Connection refused" + reinicios en bucle (Jun 2026)
- Causa: el handler `@app.on_event("startup")` en /app/backend/server.py hacía `await run_in_threadpool(init_storage)` (POST saliente a Emergent Object Storage, timeout 30s) ANTES de que el server aceptara conexiones → `/health` daba "Connection refused" → Kubernetes reiniciaba el contenedor en bucle.
- Arreglo (1 línea de concepto): el warm-up del storage ahora corre en segundo plano con `asyncio.create_task(_warm_storage())`; el server queda listo al instante. El storage igual se auto-inicializa bajo demanda en la primera subida/reproducción, así que no cambia ninguna funcionalidad.
- Verificado: `/health` y `/api/health` responden 200 en ~11ms al arrancar; logs muestran "Application startup complete" y luego "Object storage initialized" (background); endpoints (verify, videos, stream 206, progress, etc.) OK. deployment_agent: sin bloqueadores (health probes 200 OK en producción). No se tocó Docker ni variables protegidas.

## Entrenador ATC — Mejoras Fase 1 (Jun 2026)
- Nuevo escenario #1 "Rodaje y Despegue — Clase D" (id vfr_departure_classd): rampa → ATIS → Ground 121.700 (rodaje vía Alpha, cruce 16R, hold short 16L) → handoff "contact Van Nuys Tower" → Tower 119.300 → despegue 16L. Llegada VFR queda #2 (sin cambios de fraseología).
- Backend /app/backend/atc_trainer.py: prompt director genérico por escenario (flow/critical), detección de handoff (_detect_handoff, por nombre de facility) que mueve active_facility/active_frequency; facility que responde = la sintonizada; route_holds (avión espera en rampa hasta lectura de rodaje y en hold-short hasta despegue); GET /api/atc/trainer/chart/{name} sirve PNG oficiales FAA (d-TPP ciclo 2612) en /app/backend/atc_charts (kvny_ad = Airport Diagram geo-referenciado con su retícula; kvny_ils16r = ILS 16R, alineación aproximada), 2559x3925.
- ChartMap: abre acercado/centrado en el avión (initial_zoom 15 tierra / 12 llegada), carta oficial al acercar (min_zoom 14/13), vuelve a TAC/Seccional al alejar, avión rota con rumbo (glyph airplane apunta 090°), zoom hasta 17, botones 44pt, aviso SOLO ENTRENAMIENTO legible.
- Sesión: botón Pausa/Reanudar (congela animación y reloj, no afecta evaluación); reloj independiente; mapa se mantiene montado entre pestañas; teclado: KeyboardAvoidingView, enviar con Enter, botón ocultar teclado, nav oculta al escribir, botón para volver a micrófono.
- Briefing: "Probar micrófono" graba 3 s y reproduce localmente (nada se sube), con manejo de permisos y botón Abrir Ajustes.
- Tests: iteration_16/17 OK. tests/test_iteration14_atc_trainer.py quedó desactualizado (espera el setup viejo).
- Pendiente: validar micrófono/voz/teclado en dispositivo real tras redeploy + nuevo build.

## Iteración 18 (Entrenador ATC Fase 1 — aeropuertos, cartas offline, radio realista)
- ✅ Selector de aeropuerto: KVNY, KOSU (State Ground/Tower, ATIS 121.35), KVTA (no controlado, ASOS 121.125 / CTAF 122.7). Datos en `backend/atc_data.py`.
- ✅ Paquetes offline por aeropuerto (`/api/atc/trainer/airports/{icao}/pack`, `src/utils/atcPack.ts`): seccional amplia+detalle, TAC (KVNY), diagrama/vista aérea, aproximación; descarga con progreso, tamaño y borrar. Generador: `backend/atc_charts/build_charts.py`.
- ✅ Briefing "Cartas" con visor a pantalla completa (zoom/pan).
- ✅ Sesión: tarjeta de instrucciones, frecuencia inicial aleatoria, ATIS/ASOS en bucle solo sintonizado, tráfico ambiente por nivel (low/medium/high), aviso "frecuencia ocupada", teclado COM de 6 dígitos con punto automático, sugerencia por inactividad (12 s), rodaje por calles con rumbo de avance.
- ✅ Audio: cadena VHF propia (`backend/atc_radio.py`), controlador ~18% más rápido, voces de pilotos distintas, caché en disco del tráfico.
- ✅ Guard backend: Ground nunca autoriza despegue (se reemplaza por hand-off a Torre).
- Pendiente: validar en dispositivo (audio, micrófono, descarga offline).

## Iteración 19 (Upgrade Expo SDK 54 → 58)
- expo ~58.1.0, react-native 0.88.1, react 19.3, expo-router 58, gesture-handler 3.3, reanimated 4.7, typescript 6.
- `@expo/vector-icons` → `@react-native-vector-icons/ionicons` (28 archivos). Quitadas deps `@react-navigation/*` (no usadas). Añadidos `expo-asset`, `@expo/log-box`.
- app.json: quitados `newArchEnabled` y `edgeToEdgeEnabled`; colores #000000; adaptive-icon recortado a 512×512.
- `app/+html.tsx`: SDK 58 inyecta scripts vía `useServerDocumentContext()` (headNodes/bodyNodes) — sin esto la web se quedaba en el spinner.
- ChartViewer migrado a API de hooks de Gesture Handler 3; `File.move()` ahora async (videoCache); `createAudioPlayer(src, {updateInterval})`; `StyleSheet.absoluteFillObject` → `absoluteFill`.
- Requiere nuevo build nativo (Publish) — Expo Go debe soportar SDK 58.

## Iteración 20 (Repasos en segundo plano + radio ATC realista)
- Repasos (review.tsx): `staysActiveInBackground`, metadata (título) y controles en pantalla bloqueada solo para el video activo; Android `FOREGROUND_SERVICE_MEDIA_PLAYBACK`. Requiere build nativo.
- Cambio de frecuencia corta al instante ATIS/ATC/tráfico (stopClip + timers).
- Sugerencia: solo en pestaña Mapa, una vez por paso.
- Voces: controlador 1.30x (ElevenLabs 1.2 + ffmpeg atempo), pilotos p1–p5 con voz y ritmo propios (1.05–1.20). ATIS 0.95.
- Avión: base 3x; botón de velocidad sobre el mapa 1x/5x/10x (atc-speed-btn).
- Frecuencia equivocada: otra estación responde con voz ("this is Van Nuys Tower, contact Ground on…"), frecuencia vacía = silencio; instructor explica en guiado. Approach: SoCal (KVNY) / Columbus (KOSU, KVTA).
- Tráfico en el mapa: `TRAFFIC_PATHS` por aeropuerto (taxi/parking/departing/inbound/pattern/overfly); íconos con matrícula, resaltados al transmitir, desaparecen al terminar.
- Briefing: selector de tráfico (Sin/Poco/Medio/Mucho), preseleccionado por `GET /api/atc/trainer/traffic-level/{code}`.

## Iteración 21 (Fix vista previa embebida en Emergent tras SDK 58)
- Causa: CorsMiddleware de Expo CLI 58 rechazaba Origin https://app.emergent.sh.
- Fix: `expo.extra.router.headOrigin = "https://app.emergent.sh"` en app.json (no tocar). Verificado (iteration_19).

## Iteración 22 (ATC atento, tráfico coherente, informe "Uso de la radio")
- Backend: `POST /sessions/{id}/advisory` (aviso de tráfico con reloj/millas/rumbo/altitud; pending_advisory evaluado en el siguiente transmit), `POST /nudge` (level1 "did you copy?"/repetición, level2 "monitor the frequency…"), `POST /stat` (busy_tx|hint_shown|phrase_shown). `radio_stats` en sesión → `radio` en attempt/debrief/history; ajuste de nota `_radio_adjust`.
- Standby/"hold your request" con probabilidad por nivel (none 0, low .08, medium .22, high .4), retraso 5–10 s.
- Tráfico: `silent=true` para aeronaves de Torre visibles en Ground sin voz; tráfico usa reloj simulado (1x/5x/10x × base 3).
- Voces: ATC 1.60 (TTS 1.2 + atempo), pilotos 1.25–1.45, pausas más cortas (cache v3).
- Sesión: swipe-back desactivado (Stack.Screen gestureEnabled false), BackHandler confirma salida, PanResponder del mapa no cede el gesto.

## Iteración 23 (corte inmediato, tráfico con ciclo de vida, sonido LiveATC)
- `swapFreq` corta sincrónicamente ATIS/clip/timers/busy y sube `freqToken`; toda reproducción asíncrona (respuesta tras standby, avisos, insistencias, tráfico) verifica el token.
- Tráfico: motor cliente `src/utils/atcTraffic.ts` (out→hold (fila, pista libre)→dep→fuera / arr→pista→salida→in con "give way" en el tramo compartido). Plan: `GET /sessions/{id}/traffic-plan` (`atc_data.traffic_plan`, rutas `_PLAN_PATHS`). Audio por fase: `POST /sessions/{id}/radio-clip` (solo si la frecuencia de esa fase está sintonizada).
- Sonido: `radioize` con banda 320–2400, nivel/ruido/cortes por distancia, controlador más fuerte, squelch "chhk", heterodino ocasional (high), estática continua `GET /static/{station|atis|empty}` en bucle (nativo).

## Iteración 24 (silencio entre transmisiones, fix standby, biblioteca de situaciones)
- Sin estática continua (efecto eliminado); entre líneas de tráfico silencio; ATIS con 2 s de silencio entre repeticiones (cache v5).
- Standby: `pendingReply` — la respuesta nunca se emite si el alumno/tráfico está transmitiendo (reintenta 2.5 s); si el alumno habla tras "standby" no se envía al ATC y en guiado el instructor explica; tráfico y "did you copy?" se suspenden mientras hay respuesta pendiente.
- Biblioteca (`atc_data._TOWERED/_CTAF`, `traffic_lines` con variantes): dep std/intersect/rberr/prog(give way)/cross(KVNY)/luaw(KVNY), arr full/saya/touchgo/goaround (ruta `loop`), ovf transit; CTAF dep std/wait, arr full/follow(45°)/touchgo, ovf. Plan: `events["kind:flavor"]`.
- Nivel: low 2 / medium 3 / high 6 aeronaves; semillas en curso al inicio; sin repetir sabor seguido.
- Fix iter22: `stopClip()` limpia `pendingReply` (cambio de frecuencia/pausa ya no bloquean la radio); la respuesta tras "standby" no aparece en Logs hasta que se emite; con el alumno estacionado en la rampa siguen apareciendo salidas (empiezan 100 m más adelante).
