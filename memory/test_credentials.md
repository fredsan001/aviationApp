# Test Credentials - AeroEnglish

## Admin
- Login: Admin password on the landing screen ("Acceso Administrador")
- Password: value of ADMIN_PASSWORD in backend/.env (never write it in the repo: it is public)

## Student
- Login: Access code on the landing screen
- Access code: `TESTSTU1` (client name: "Test Student")
- Note: codes are device-locked. If "device blocked" appears, release device from admin panel (Códigos) or create a new code via POST /api/access-codes.

## Apple Review Demo Code
- Access code: `AEROREVIEW` (client name: "Apple Review Demo")
- Has `is_demo: true` → NOT device-locked, works on any device simultaneously. For Apple reviewers and testing.

## Key new endpoints (June 2026)
- `GET /api/privacy-policy` — public privacy policy HTML
- `GET /api/support` — public support page HTML
- `DELETE /api/student/{access_code}/account` — deletes all student data + deactivates code
