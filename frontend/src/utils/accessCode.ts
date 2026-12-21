/** Student access code helpers shared by the login screen (and covered by tests). */
import { API_URL } from './api';

/** What the student typed → how codes are stored: no spaces, upper case. */
export const normalizeAccessCode = (raw: string) => raw.replace(/\s+/g, '').toUpperCase();

/** A clear message for every way the student login can fail. */
export function describeLoginError(error: any): { title: string; message: string; clearSaved: boolean } {
  if (!API_URL) {
    return {
      title: 'Configuración incompleta',
      message: 'La app no tiene configurada la dirección del servidor. Contacta al soporte de AeroEnglish.',
      clearSaved: false,
    };
  }
  const status: number | undefined = error?.response?.status;
  if (!status) {
    return {
      title: 'Sin conexión con el servidor',
      message: 'No pudimos conectar con AeroEnglish. Revisa tu conexión a internet e inténtalo de nuevo en unos segundos.',
      clearSaved: false,
    };
  }
  const raw = error?.response?.data?.detail;
  const detail = typeof raw === 'string' ? raw : '';
  if (detail.includes('DEVICE_BLOCKED')) {
    return {
      title: 'Dispositivo Bloqueado',
      message: 'Este código de acceso ya está registrado en otro dispositivo.\n\nPor favor contacta al administrador para liberarlo.',
      clearSaved: true,
    };
  }
  if (detail.includes('ACCOUNT_INACTIVE')) {
    return {
      title: 'Cuenta Inactiva',
      message: 'Tu cuenta está inactiva.\n\nPor favor contacta al administrador para reactivarla.',
      clearSaved: true,
    };
  }
  if (detail.includes('CODE_EXPIRED') || /expired/i.test(detail)) {
    return {
      title: 'Código vencido',
      message: 'Tu código de acceso venció. Contacta a tu instructor para renovarlo.',
      clearSaved: true,
    };
  }
  if (status === 429) {
    return {
      title: 'Demasiados intentos',
      message: 'Hiciste muchos intentos seguidos. Espera unos minutos e inténtalo de nuevo.',
      clearSaved: false,
    };
  }
  if (status === 401 || status === 404) {
    return {
      title: 'Código no encontrado',
      message: 'Revisa que el código esté bien escrito: solo letras y números, sin espacios.',
      clearSaved: true,
    };
  }
  if (status === 422) {
    return { title: 'Código no válido', message: 'Escribe tu código de acceso (letras y números).', clearSaved: false };
  }
  return {
    title: 'Servidor no disponible',
    message: 'El servidor de AeroEnglish no respondió correctamente. Inténtalo de nuevo en unos minutos.',
    clearSaved: false,
  };
}
