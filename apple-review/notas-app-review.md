# App Review — AeroEnglish 1.2.5

Texto listo para pegar en App Store Connect. Reemplaza `<DEMO_CODE>` y `<REVIEW_PASSWORD>` con los
valores de `apple-review/credenciales-revision.local.txt` (archivo local, no está en GitHub).

## Sign-In Information

- **User name:** `<DEMO_CODE>`
- **Password:** `<REVIEW_PASSWORD>`

## Notes (inglés)

```
Thank you for reviewing AeroEnglish. Changes in 1.2.5:

1. Background audio (2.5.4): the app no longer declares the "audio" background mode.
   Audio and video now pause when the app goes to the background.

2. Student login (2.1a): fixed. Access codes are now accepted regardless of upper/lower
   case and spaces, and every error shows a clear message.

3. Demo accounts (all are ready, with content):
   - Student with progress: access code <DEMO_CODE>
     (launch screen -> type the code -> "Iniciar")
   - Student from zero: access code <DEMO_CODE>-0
   - Instructor/admin panel: launch screen -> "Acceso Administrador" -> password
     <REVIEW_PASSWORD>
     This review account can open every admin screen and create new student codes.
     To protect our real students' data it only lists demo codes and cannot delete or
     change course content.
   Demo codes never expire and are not locked to a device, so they work on several
   devices at the same time.

4. Support URL (1.5): <SUPPORT_URL>

5. Business model (2.1b): see the answers we sent in Resolution Center.

The microphone is used only for speaking practice (ATC simulator, listening test and
pronunciation practice): the recording is sent to our server for transcription and
evaluation and is not stored. Users can delete their account and all their data from
Profile -> "Eliminar Cuenta y Datos".
```

## Respuestas de modelo de negocio (2.1b) — revisar antes de enviar

Lo que muestra el código (versión 1.2.5):

- La app **no vende nada**: no hay In-App Purchase, ni Stripe (la librería aparece en
  `requirements.txt` pero no se usa), ni enlaces o botones para pagar.
- Al contenido se entra solo con un **código de acceso que entrega el instructor**. El instructor
  le pone una fecha de vencimiento a la membresía, y para renovarla la app solo dice "Contacta a tu
  instructor".
- **No se pueden crear cuentas de instructor ni de administrador dentro de la app.** Hay una sola
  cuenta de administrador: su contraseña se configura en el servidor, la usa solo el dueño y no
  tiene costo.

Borrador (en inglés). **Corrige lo que no aplique**; la parte del pago fuera de la app la sabes
tú:

```
1. Who are the users? Student pilots enrolled in the aviation English course taught by
   our instructor (flight-school students).
2. Where can users purchase features or content unlocked in the app? Nowhere in the app.
   The app has no purchases, prices or payment links.
3. What previously purchased services can a user access? Students receive an access code
   from their instructor as part of their aviation English course [paid directly to the
   instructor / included in their flight-school training — EDIT].
4. What paid content, subscriptions or features are unlocked without In-App Purchase?
   None inside the app. Access is granted by the instructor through an access code.
5. How do users obtain an account? Is there a fee? Students cannot sign up in the app; the
   instructor creates their access code. Instructor/admin accounts cannot be created in
   the app: there is a single administrator (the course owner), at no cost.
```

> Importante: si los alumnos le pagan al instructor por el acceso y Apple lo considera contenido
> digital que se consume en la app, Apple puede pedir In-App Purchase (guideline 3.1.1). Los casos
> que Apple suele aceptar sin IAP son la venta directa a escuelas u organizaciones para sus
> alumnos (3.1.3(c)) o los servicios uno a uno en tiempo real (3.1.3(d)). Responde según cómo
> cobras realmente.
