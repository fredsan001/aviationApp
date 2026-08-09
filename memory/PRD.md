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

## Pendiente (usuario / próximas sesiones)
- ⚠️ **URL de backend de producción**: `EXPO_PUBLIC_BACKEND_URL` apunta a la URL preview. Antes del build final para App Store, el usuario debe publicar (botón Publish) y el build debe apuntar a la URL de producción persistente.
- Usuario debe: subir screenshots, completar App Privacy questionnaire, clasificación por edades, URLs de privacidad (`{prod}/api/privacy-policy`) y soporte (`{prod}/api/support`) en App Store Connect, credenciales de review (código de acceso demo).
- P1: validación en build nativo real (audio background, micrófono con expo-audio, video con expo-video, device-lock). La migración expo-av→expo-audio/video NO puede validarse completamente en web/Expo Go; requiere development/production build.
- P3: refactor server.py y practice.tsx (archivos gigantes).

## Credenciales de prueba
Ver `/app/memory/test_credentials.md` (admin: aero2024admin; estudiante: TESTSTU1).
