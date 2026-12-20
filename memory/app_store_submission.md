# App Store Connect — Guía de Envío AeroEnglish (copiar y pegar)

> ⚠️ Reemplaza `https://TU-DOMINIO-PRODUCCION` por tu URL de producción después de publicar (botón Publish). Mientras tanto, la preview es: `https://skycomm-app.preview.emergentagent.com`

## 1. Información de la App
| Campo | Valor |
|---|---|
| Nombre | AeroEnglish - ATC Training |
| Subtítulo | Learn ATC Communications |
| Categoría principal | Education |
| Categoría secundaria | Reference |
| Precio | Gratis |

## 2. Descripción (English)
```
AeroEnglish is an aviation English training app created by a professional pilot, designed to help student pilots and aviation professionals master ATC (Air Traffic Control) communications in English.

FEATURES:
• Video Library — Curated lessons on aviation phraseology, organized by category, with interactive subtitles, translation, playback speed control and A-B repeat for effective learning through repetition.
• AI ATC Simulator — Practice realistic radio communications with an AI air traffic controller. Speak with your own voice, get transcribed, and receive responses with authentic radio effect audio.
• Listening Test — Train your ear with real ATC audio segments and get AI-powered feedback on your comprehension.
• Learning Path — Follow a structured route through the material, designed by an experienced pilot.
• Review Mode — Automatically replay watched lessons with configurable repetition to reinforce learning.
• Live ATC — Quick access to real-world ATC frequencies to listen to live controller-pilot communications.

Access to the app is provided through an access code issued by your instructor.
```

## 3. Keywords
```
aviation,ATC,pilot,english,radio,phraseology,ICAO,flight,communication,training
```

## 4. URLs
| Campo | Valor |
|---|---|
| Privacy Policy URL | `https://TU-DOMINIO-PRODUCCION/api/privacy-policy` |
| Support URL | `https://TU-DOMINIO-PRODUCCION/api/support` |

## 5. App Review Information (Notes para Apple)
```
I am a professional pilot and I created this app to share my own method for
teaching aviation English and ATC radio communications to more student pilots.

The app uses instructor-issued access codes instead of traditional accounts.
To review the app, please use this demo access code on the launch screen:

    ACCESS CODE: AEROREVIEW

This demo code is NOT device-locked, so it will work on any of your test
devices. Admin functionality is for instructors only and is not required to
review the student experience.

Users can delete their account and all associated data from:
Profile tab -> "Eliminar Cuenta y Datos".

The microphone is used only in the Practice tab (ATC Simulator and Listening
Test) to record the user's voice for transcription and AI evaluation.
```

## 6. App Privacy (cuestionario) — respuestas
**¿Recolecta datos?** → Sí

| Tipo de dato | ¿Se recolecta? | ¿Vinculado a identidad? | ¿Tracking? | Propósito |
|---|---|---|---|---|
| Contact Info → Name | Sí (lo ingresa el instructor) | Sí | No | App Functionality |
| Contact Info → Email Address | Sí (opcional, lo ingresa el instructor) | Sí | No | App Functionality |
| Contact Info → Phone Number | Sí (opcional) | Sí | No | App Functionality |
| User Content → Audio Data | Sí (grabaciones de voz para transcripción, no se almacenan) | No | No | App Functionality |
| Identifiers → Device ID | Sí (para vincular código a un dispositivo) | Sí | No | App Functionality |
| Usage Data → Product Interaction | Sí (progreso de videos y resultados de pruebas) | Sí | No | App Functionality |

- **Tracking (ATT):** NO — la app no rastrea usuarios entre apps/sitios de terceros. No requiere App Tracking Transparency.
- **Third parties:** El audio se envía a OpenAI únicamente para transcripción/evaluación (declararlo como procesamiento para App Functionality).

## 7. Clasificación por edades (Age Rating)
- Todas las preguntas de contenido (violencia, apuestas, contenido sexual, etc.): **None**
- Resultado esperado: **4+**
- Unrestricted Web Access: **No** (Live ATC abre enlaces en el navegador externo, no un browser embebido)

## 8. Screenshots requeridos
Genera con el simulador de Xcode (o iPhone real) en estas resoluciones:
- iPhone 6.9" (iPhone 16 Pro Max): 1320 × 2868 px — 3 a 10 capturas
- iPad 13" (por soportar iPad, `supportsTablet: true`): 2064 × 2752 px
Sugerencia de capturas: 1) Pantalla de inicio, 2) Biblioteca de videos, 3) Reproductor con subtítulos, 4) Simulador ATC, 5) Ruta de aprendizaje.

## 9. Checklist final antes de "Submit for Review"
- [ ] Backend desplegado a producción (Publish) y build apuntando a esa URL
- [ ] Build subido y procesado en App Store Connect (TestFlight)
- [ ] URLs de privacidad y soporte con dominio de producción
- [ ] Screenshots subidos
- [ ] App Privacy completado (tabla arriba)
- [ ] Age rating completado
- [ ] Notas de review con código AEROREVIEW pegadas
- [ ] Probar en TestFlight: login (códigos demo de `apple-review/`), video, micrófono del simulador

> Versión 1.0.7: notas de revisión y cuentas demo actualizadas en `apple-review/notas-app-review.md`.
