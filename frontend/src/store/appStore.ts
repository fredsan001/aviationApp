import { create } from 'zustand';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { setAdminToken } from '../utils/api';

interface AppState {
  isAdmin: boolean;
  adminRole: 'admin' | 'review' | null;
  accessCode: string | null;
  clientName: string | null;
  membershipDaysLeft: number | null;
  setAdmin: (isAdmin: boolean, token?: string | null, role?: 'admin' | 'review' | null) => void;
  setAccessCode: (code: string | null, clientName?: string, daysLeft?: number | null) => void;
  loadStoredData: () => Promise<void>;
  logout: () => void;
}

export const useAppStore = create<AppState>((set) => ({
  isAdmin: false,
  adminRole: null,
  accessCode: null,
  clientName: null,
  membershipDaysLeft: null,
  
  setAdmin: (isAdmin: boolean, token?: string | null, role?: 'admin' | 'review' | null) => {
    const t = isAdmin ? token ?? null : null;
    set({ isAdmin, adminRole: isAdmin ? role ?? 'admin' : null });
    setAdminToken(t);
    AsyncStorage.setItem('isAdmin', isAdmin ? 'true' : 'false');
    if (t) {
      AsyncStorage.setItem('adminToken', t);
      AsyncStorage.setItem('adminRole', role ?? 'admin');
    } else {
      AsyncStorage.multiRemove(['adminToken', 'adminRole']);
    }
  },
  
  setAccessCode: (code: string | null, clientName?: string, daysLeft?: number | null) => {
    set({ accessCode: code, clientName: clientName || null, membershipDaysLeft: daysLeft ?? null });
    if (code) {
      AsyncStorage.setItem('accessCode', code);
      if (clientName) {
        AsyncStorage.setItem('clientName', clientName);
      }
    } else {
      AsyncStorage.removeItem('accessCode');
      AsyncStorage.removeItem('clientName');
    }
  },
  
  loadStoredData: async () => {
    try {
      const [isAdmin, accessCode, clientName, adminToken, adminRole] = await Promise.all([
        AsyncStorage.getItem('isAdmin'),
        AsyncStorage.getItem('accessCode'),
        AsyncStorage.getItem('clientName'),
        AsyncStorage.getItem('adminToken'),
        AsyncStorage.getItem('adminRole'),
      ]);
      // An admin session from an older version has no token: it must log in again.
      const admin = isAdmin === 'true' && !!adminToken;
      setAdminToken(admin ? adminToken : null);
      set({
        isAdmin: admin,
        adminRole: admin ? ((adminRole as 'admin' | 'review') || 'admin') : null,
        accessCode,
        clientName,
      });
    } catch (error) {
      console.error('Error loading stored data:', error);
    }
  },
  
  logout: () => {
    set({ isAdmin: false, adminRole: null, accessCode: null, clientName: null });
    setAdminToken(null);
    AsyncStorage.multiRemove(['isAdmin', 'accessCode', 'clientName', 'adminToken', 'adminRole']);
  },
}));
