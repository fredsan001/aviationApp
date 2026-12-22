import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Alert,
  Platform,
  Modal,
  ActivityIndicator,
  TextInput,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router } from 'expo-router';
import { useAppStore } from '../../../src/store/appStore';
import { apiService } from '../../../src/utils/api';
import { useTutorial } from '../../../src/tutorial/store';
import { tutorialRef, useTutorialScroll } from '../../../src/tutorial/targets';
import { videoCache } from '../../../src/utils/videoCache';
import * as SecureStore from 'expo-secure-store';

export default function ProfileScreen() {
  const { clientName, accessCode, membershipDaysLeft, logout, setAccessCode } = useAppStore();
  const [helpContent, setHelpContent] = useState('');
  const [helpModalVisible, setHelpModalVisible] = useState(false);
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [changeCodeVisible, setChangeCodeVisible] = useState(false);
  const [newCode, setNewCode] = useState('');
  const [confirmCode, setConfirmCode] = useState('');
  const [changingCode, setChangingCode] = useState(false);
  const [changeCodeError, setChangeCodeError] = useState('');
  const [cacheSize, setCacheSize] = useState(0);
  const [clearingCache, setClearingCache] = useState(false);
  const profileScroll = useTutorialScroll('/student/profile');

  // The tutorial goes over the screens, so the help window closes first
  const replayTutorial = () => {
    setHelpModalVisible(false);
    setTimeout(() => useTutorial.getState().replay(), 400);
  };

  useEffect(() => {
    loadHelpContent();
    refreshCacheSize();
    // Refresh the displayed size whenever a background sync finishes
    const unsubscribe = videoCache.subscribe((status) => {
      if (!status.syncing) refreshCacheSize();
    });
    return unsubscribe;
  }, []);

  const refreshCacheSize = async () => {
    try {
      const size = await videoCache.getCacheSize();
      setCacheSize(size);
    } catch {
      // ignore
    }
  };

  const performClearCache = async () => {
    setClearingCache(true);
    try {
      await videoCache.clearAll();
      await refreshCacheSize();
    } finally {
      setClearingCache(false);
    }
  };

  const handleClearCache = () => {
    const message = 'Se eliminarán los videos guardados en este teléfono. Se volverán a guardar automáticamente la próxima vez que los abras con conexión.';
    if (Platform.OS === 'web') {
      if (window.confirm(message)) performClearCache();
    } else {
      Alert.alert('Limpiar Videos Guardados', message, [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Limpiar', style: 'destructive', onPress: performClearCache },
      ]);
    }
  };

  const loadHelpContent = async () => {
    try {
      const settings = await apiService.getAppSettings();
      setHelpContent(settings.help_content || '');
    } catch (error) {
      console.error('Error loading help content:', error);
    }
  };

  const clearSavedAccessCode = async () => {
    try {
      if (Platform.OS === 'web') {
        localStorage.removeItem('saved_access_code');
      } else {
        await SecureStore.deleteItemAsync('saved_access_code');
      }
    } catch (error) {
      console.error('Error clearing saved access code:', error);
    }
  };

  const performLogout = async () => {
    await clearSavedAccessCode();
    logout();
    if (Platform.OS === 'web') {
      window.location.href = '/';
    } else {
      router.replace('/');
    }
  };

  const handleLogout = () => {
    const message = '¿Estás seguro que deseas cerrar sesión? Se eliminará tu código guardado.';
    if (Platform.OS === 'web') {
      if (window.confirm(message)) performLogout();
    } else {
      Alert.alert('Cerrar Sesión', message, [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Cerrar Sesión', style: 'destructive', onPress: performLogout },
      ]);
    }
  };

  const showHelp = () => {
    setHelpModalVisible(true);
  };

  const getStoredDeviceId = async (): Promise<string | undefined> => {
    try {
      if (Platform.OS === 'web') {
        return localStorage.getItem('device_id') || undefined;
      }
      return (await SecureStore.getItemAsync('device_id')) || undefined;
    } catch {
      return undefined;
    }
  };

  const handleChangeCode = async () => {
    const code = newCode.trim().toUpperCase();
    const confirm = confirmCode.trim().toUpperCase();
    if (!code || !accessCode) return;
    if (code !== confirm) {
      setChangeCodeError('Los códigos no coinciden. Verifica ambos campos.');
      return;
    }
    if (!/^[A-Z0-9-]{4,12}$/.test(code)) {
      setChangeCodeError('Usa de 4 a 12 letras, números o guiones.');
      return;
    }
    setChangingCode(true);
    setChangeCodeError('');
    try {
      const deviceId = await getStoredDeviceId();
      const result = await apiService.changeOwnAccessCode(accessCode, code, confirm, deviceId);
      // Save the new code for auto-login
      if (Platform.OS === 'web') {
        localStorage.setItem('saved_access_code', result.access_code);
      } else {
        await SecureStore.setItemAsync('saved_access_code', result.access_code);
      }
      setAccessCode(result.access_code, clientName, membershipDaysLeft);
      setChangeCodeVisible(false);
      setNewCode('');
      setConfirmCode('');
      const msg = `Tu nueva clave es: ${result.access_code}\nGuárdala en un lugar seguro.`;
      if (Platform.OS === 'web') {
        window.alert(`Clave cambiada. ${msg}`);
      } else {
        Alert.alert('Clave Cambiada', msg);
      }
    } catch (error: any) {
      const detail = error.response?.data?.detail || '';
      if (detail.includes('CODE_TAKEN')) {
        setChangeCodeError('Ese código no puede usarse. Elige otro diferente.');
      } else if (detail.includes('SAME_CODE')) {
        setChangeCodeError('La nueva clave debe ser diferente a la actual.');
      } else if (detail.includes('CODES_MISMATCH')) {
        setChangeCodeError('Los códigos no coinciden.');
      } else if (detail.includes('INVALID_FORMAT')) {
        setChangeCodeError('Usa de 4 a 12 letras, números o guiones.');
      } else if (detail.includes('DEVICE_BLOCKED')) {
        setChangeCodeError('Dispositivo no autorizado. Contacta al administrador.');
      } else if (detail.includes('ACCOUNT_INACTIVE')) {
        setChangeCodeError('Tu cuenta está inactiva. Contacta al administrador.');
      } else {
        setChangeCodeError('No se pudo cambiar la clave. Intenta de nuevo.');
      }
    } finally {
      setChangingCode(false);
    }
  };

  const performAccountDeletion = async () => {
    if (!accessCode) return;
    setDeletingAccount(true);
    try {
      await apiService.deleteStudentAccount(accessCode);
      await clearSavedAccessCode();
      logout();
      if (Platform.OS === 'web') {
        window.alert('Tu cuenta y todos tus datos han sido eliminados.');
        window.location.href = '/';
      } else {
        Alert.alert('Cuenta Eliminada', 'Tu cuenta y todos tus datos han sido eliminados.');
        router.replace('/');
      }
    } catch (error) {
      console.error('Error deleting account:', error);
      if (Platform.OS === 'web') {
        window.alert('No se pudo eliminar la cuenta. Intenta de nuevo.');
      } else {
        Alert.alert('Error', 'No se pudo eliminar la cuenta. Intenta de nuevo.');
      }
    } finally {
      setDeletingAccount(false);
    }
  };

  const handleDeleteAccount = () => {
    const message =
      'Esta acción es permanente. Se eliminarán tu perfil, progreso, resultados de pruebas e historial, y tu código de acceso quedará desactivado.\n\n¿Deseas continuar?';
    if (Platform.OS === 'web') {
      if (window.confirm(message)) performAccountDeletion();
    } else {
      Alert.alert('Eliminar Cuenta y Datos', message, [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Eliminar Todo', style: 'destructive', onPress: performAccountDeletion },
      ]);
    }
  };

  const getInitials = (name: string) => {
    return name
      .split(' ')
      .map(n => n[0])
      .join('')
      .toUpperCase()
      .slice(0, 2);
  };

  const menuItems = [
    {
      icon: 'heart',
      title: 'Favoritos',
      subtitle: 'Videos guardados',
      color: '#F44336',
      onPress: () => router.push('/student/favorites'),
    },
    {
      icon: 'key',
      title: 'Cambiar Clave de Acceso',
      subtitle: 'Cambia tu clave por una nueva',
      color: '#FF9800',
      onPress: () => { setChangeCodeError(''); setNewCode(''); setConfirmCode(''); setChangeCodeVisible(true); },
    },
    {
      icon: 'help-circle',
      title: 'Ayuda',
      subtitle: 'Tutorial de la app e información',
      color: '#2196F3',
      onPress: showHelp,
    },
    {
      icon: 'information-circle',
      title: 'Acerca de',
      subtitle: 'Versión 1.0.0',
      color: '#9C27B0',
      onPress: () => Alert.alert('AeroEnglish', 'Versión 1.0.0\n\nAplicación para el aprendizaje de comunicaciones aeronáuticas en inglés.'),
    },
  ];

  return (
    <SafeAreaView style={styles.container} edges={['bottom']}>
      <ScrollView {...profileScroll} style={styles.scrollView}>
        {/* Profile Header */}
        <View style={styles.profileHeader}>
          <View style={styles.avatarContainer}>
            <View style={styles.avatar}>
              <Text style={styles.avatarText}>
                {clientName ? getInitials(clientName) : 'US'}
              </Text>
            </View>
            <View style={styles.statusBadge}>
              <Ionicons name="checkmark" size={12} color="#fff" />
            </View>
          </View>
          <Text style={styles.profileName}>{clientName || 'Usuario'}</Text>
          <View style={styles.codeContainer}>
            <Ionicons name="key" size={14} color="#888" />
            <Text style={styles.codeText}>{accessCode}</Text>
          </View>
          <View style={[
            styles.membershipRow,
            membershipDaysLeft !== null && membershipDaysLeft <= 7 && styles.membershipRowWarning,
          ]}>
            <Ionicons
              name="time-outline"
              size={14}
              color={membershipDaysLeft !== null && membershipDaysLeft <= 7 ? '#FF9800' : '#4CAF50'}
            />
            <Text style={[
              styles.membershipText,
              membershipDaysLeft !== null && membershipDaysLeft <= 7 && styles.membershipTextWarning,
            ]}>
              {membershipDaysLeft === null
                ? 'Membresía sin vencimiento'
                : membershipDaysLeft <= 0
                  ? 'Membresía vence hoy'
                  : `Membresía: ${membershipDaysLeft} día${membershipDaysLeft === 1 ? '' : 's'} restantes`}
            </Text>
          </View>
        </View>

        {/* Stats Summary */}
        <View style={styles.statsCard}>
          <View style={styles.statItem}>
            <Text style={styles.statValue}>Activo</Text>
            <Text style={styles.statLabel}>Estado</Text>
          </View>
          <View style={styles.statDivider} />
          <View style={styles.statItem}>
            <Text style={styles.statValue}>Estudiante</Text>
            <Text style={styles.statLabel}>Tipo de Cuenta</Text>
          </View>
        </View>

        {/* Offline videos storage */}
        {Platform.OS !== 'web' && (
          <View style={styles.storageCard}>
            <View style={styles.storageInfo}>
              <View style={[styles.menuIconContainer, { backgroundColor: '#4CAF5020' }]}>
                <Ionicons name="cloud-done" size={22} color="#4CAF50" />
              </View>
              <View style={styles.menuTextContainer}>
                <Text style={styles.menuTitle}>Videos Guardados</Text>
                <Text style={styles.menuSubtitle}>
                  {videoCache.formatBytes(cacheSize)} en este teléfono
                </Text>
              </View>
            </View>
            <TouchableOpacity
              style={[styles.clearCacheBtn, (clearingCache || cacheSize <= 0) && { opacity: 0.5 }]}
              onPress={handleClearCache}
              disabled={clearingCache || cacheSize <= 0}
            >
              {clearingCache ? (
                <ActivityIndicator size="small" color="#F44336" />
              ) : (
                <Text style={styles.clearCacheText}>Limpiar</Text>
              )}
            </TouchableOpacity>
          </View>
        )}

        {/* Menu Items */}
        <View style={styles.menuContainer}>
          {menuItems.map((item, index) => (
            <TouchableOpacity
              key={index}
              ref={item.title === 'Ayuda' ? tutorialRef('profile-help') : undefined}
              style={styles.menuItem}
              onPress={item.onPress}
              activeOpacity={0.7}
            >
              <View style={[styles.menuIconContainer, { backgroundColor: item.color + '20' }]}>
                <Ionicons name={item.icon as any} size={22} color={item.color} />
              </View>
              <View style={styles.menuTextContainer}>
                <Text style={styles.menuTitle}>{item.title}</Text>
                <Text style={styles.menuSubtitle}>{item.subtitle}</Text>
              </View>
              <Ionicons name="chevron-forward" size={20} color="#666" />
            </TouchableOpacity>
          ))}
        </View>

        {/* Logout Button */}
        <TouchableOpacity testID="logout-button" style={styles.logoutButton} onPress={handleLogout}>
          <Ionicons name="log-out-outline" size={22} color="#F44336" />
          <Text style={styles.logoutText}>Cerrar Sesión</Text>
        </TouchableOpacity>

        {/* Delete Account Button (App Store requirement) */}
        <TouchableOpacity
          testID="delete-account-button"
          style={styles.deleteAccountButton}
          onPress={handleDeleteAccount}
          disabled={deletingAccount}
        >
          {deletingAccount ? (
            <ActivityIndicator size="small" color="#F44336" />
          ) : (
            <Ionicons name="trash-outline" size={18} color="#F44336" />
          )}
          <Text style={styles.deleteAccountText}>Eliminar Cuenta y Datos</Text>
        </TouchableOpacity>

        {/* Footer */}
        <View style={styles.footer}>
          <Text style={styles.footerText}>AeroEnglish © 2024</Text>
          <Text style={styles.footerSubtext}>Comunicaciones Aeronáuticas</Text>
        </View>
      </ScrollView>

      {/* Change Access Code Modal */}
      <Modal
        visible={changeCodeVisible}
        transparent
        animationType="fade"
        onRequestClose={() => setChangeCodeVisible(false)}
      >
        <View style={styles.changeCodeOverlay}>
          <View style={styles.changeCodeContent}>
            <Text style={styles.changeCodeTitle}>Cambiar Clave de Acceso</Text>
            <Text style={styles.changeCodeSubtitle}>
              Crea una nueva clave personal para tu cuenta. Tu progreso y membresía se mantienen.
            </Text>
            <TextInput
              style={styles.changeCodeInput}
              value={newCode}
              onChangeText={(t) => { setNewCode(t); setChangeCodeError(''); }}
              placeholder="NUEVA CLAVE"
              placeholderTextColor="#555"
              autoCapitalize="characters"
              autoCorrect={false}
              maxLength={12}
            />
            <TextInput
              style={styles.changeCodeInput}
              value={confirmCode}
              onChangeText={(t) => { setConfirmCode(t); setChangeCodeError(''); }}
              placeholder="CONFIRMAR NUEVA CLAVE"
              placeholderTextColor="#555"
              autoCapitalize="characters"
              autoCorrect={false}
              maxLength={12}
            />
            {changeCodeError ? (
              <Text style={styles.changeCodeErrorText}>{changeCodeError}</Text>
            ) : null}
            <View style={styles.changeCodeActions}>
              <TouchableOpacity
                style={styles.changeCodeCancelBtn}
                onPress={() => setChangeCodeVisible(false)}
              >
                <Text style={styles.changeCodeCancelText}>Cancelar</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.changeCodeConfirmBtn, (!newCode.trim() || !confirmCode.trim() || changingCode) && { opacity: 0.5 }]}
                onPress={handleChangeCode}
                disabled={!newCode.trim() || !confirmCode.trim() || changingCode}
              >
                {changingCode ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <Text style={styles.changeCodeConfirmText}>Cambiar</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Help Modal */}
      <Modal
        visible={helpModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => setHelpModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.helpModalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Ayuda</Text>
              <TouchableOpacity onPress={() => setHelpModalVisible(false)}>
                <Ionicons name="close" size={24} color="#fff" />
              </TouchableOpacity>
            </View>
            
            <TouchableOpacity style={styles.tutorialBtn} onPress={replayTutorial} testID="replay-tutorial" activeOpacity={0.85}>
              <Ionicons name="play-circle" size={22} color="#1A1204" />
              <Text style={styles.tutorialBtnText}>Ver el tutorial de la app</Text>
            </TouchableOpacity>
            <ScrollView style={styles.helpScrollView}>
              {helpContent ? (
                <Text style={styles.helpText}>{helpContent}</Text>
              ) : (
                <View style={styles.noHelpContainer}>
                  <Ionicons name="information-circle-outline" size={48} color="#666" />
                  <Text style={styles.noHelpText}>
                    No hay información de ayuda disponible.
                  </Text>
                  <Text style={styles.noHelpSubtext}>
                    Contacta a tu instructor para más información.
                  </Text>
                </View>
              )}
            </ScrollView>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#121212',
  },
  scrollView: {
    flex: 1,
  },
  profileHeader: {
    alignItems: 'center',
    padding: 24,
    paddingTop: 16,
  },
  avatarContainer: {
    position: 'relative',
    marginBottom: 16,
  },
  avatar: {
    width: 88,
    height: 88,
    borderRadius: 44,
    backgroundColor: '#2196F3',
    justifyContent: 'center',
    alignItems: 'center',
  },
  avatarText: {
    fontSize: 32,
    fontWeight: 'bold',
    color: '#fff',
  },
  statusBadge: {
    position: 'absolute',
    bottom: 4,
    right: 4,
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: '#4CAF50',
    justifyContent: 'center',
    alignItems: 'center',
    borderWidth: 3,
    borderColor: '#121212',
  },
  profileName: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 8,
  },
  codeContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#1E1E1E',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 16,
  },
  codeText: {
    color: '#888',
    fontSize: 13,
    fontWeight: '500',
  },
  statsCard: {
    flexDirection: 'row',
    backgroundColor: '#1E1E1E',
    marginHorizontal: 16,
    borderRadius: 16,
    padding: 20,
    marginBottom: 24,
  },
  statItem: {
    flex: 1,
    alignItems: 'center',
  },
  statDivider: {
    width: 1,
    backgroundColor: '#333',
  },
  statValue: {
    fontSize: 16,
    fontWeight: '600',
    color: '#4CAF50',
    marginBottom: 4,
  },
  statLabel: {
    fontSize: 12,
    color: '#888',
  },
  menuContainer: {
    paddingHorizontal: 16,
  },
  storageCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#1E1E1E',
    marginHorizontal: 16,
    borderRadius: 12,
    padding: 16,
    marginBottom: 8,
  },
  storageInfo: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
  },
  clearCacheBtn: {
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: 'rgba(244, 67, 54, 0.4)',
    minWidth: 76,
    alignItems: 'center',
  },
  clearCacheText: {
    color: '#F44336',
    fontSize: 14,
    fontWeight: '600',
  },
  menuItem: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#1E1E1E',
    padding: 16,
    borderRadius: 12,
    marginBottom: 8,
  },
  menuIconContainer: {
    width: 44,
    height: 44,
    borderRadius: 12,
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 14,
  },
  menuTextContainer: {
    flex: 1,
  },
  menuTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
    marginBottom: 2,
  },
  menuSubtitle: {
    fontSize: 13,
    color: '#888',
  },
  logoutButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginHorizontal: 16,
    marginTop: 16,
    padding: 16,
    backgroundColor: '#1E1E1E',
    borderRadius: 12,
    gap: 10,
  },
  logoutText: {
    color: '#F44336',
    fontSize: 16,
    fontWeight: '600',
  },
  deleteAccountButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginHorizontal: 16,
    marginTop: 12,
    padding: 14,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: 'rgba(244, 67, 54, 0.3)',
    gap: 8,
  },
  deleteAccountText: {
    color: '#F44336',
    fontSize: 14,
    fontWeight: '500',
  },
  membershipRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 8,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 14,
    backgroundColor: 'rgba(76, 175, 80, 0.1)',
  },
  membershipRowWarning: {
    backgroundColor: 'rgba(255, 152, 0, 0.12)',
  },
  membershipText: {
    color: '#4CAF50',
    fontSize: 13,
    fontWeight: '600',
  },
  membershipTextWarning: {
    color: '#FF9800',
  },
  changeCodeOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
    justifyContent: 'center',
    paddingHorizontal: 24,
  },
  changeCodeContent: {
    backgroundColor: '#1E1E1E',
    borderRadius: 16,
    padding: 24,
  },
  changeCodeTitle: {
    color: '#fff',
    fontSize: 18,
    fontWeight: '700',
    marginBottom: 8,
  },
  changeCodeSubtitle: {
    color: '#888',
    fontSize: 13,
    marginBottom: 16,
    lineHeight: 18,
  },
  changeCodeInput: {
    backgroundColor: '#2A2A2A',
    borderRadius: 10,
    paddingHorizontal: 16,
    paddingVertical: 14,
    marginBottom: 10,
    color: '#fff',
    fontSize: 18,
    letterSpacing: 3,
    textAlign: 'center',
    fontWeight: '700',
  },
  changeCodeErrorText: {
    color: '#F44336',
    fontSize: 13,
    marginTop: 10,
    textAlign: 'center',
  },
  changeCodeActions: {
    flexDirection: 'row',
    gap: 12,
    marginTop: 20,
  },
  changeCodeCancelBtn: {
    flex: 1,
    padding: 14,
    borderRadius: 10,
    backgroundColor: '#2A2A2A',
    alignItems: 'center',
  },
  changeCodeCancelText: {
    color: '#888',
    fontSize: 15,
    fontWeight: '600',
  },
  changeCodeConfirmBtn: {
    flex: 1,
    padding: 14,
    borderRadius: 10,
    backgroundColor: '#FF9800',
    alignItems: 'center',
  },
  changeCodeConfirmText: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '700',
  },
  footer: {
    alignItems: 'center',
    padding: 24,
    marginTop: 8,
  },
  footerText: {
    color: '#666',
    fontSize: 14,
  },
  footerSubtext: {
    color: '#444',
    fontSize: 12,
    marginTop: 4,
  },
  // Help Modal Styles
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
    justifyContent: 'flex-end',
  },
  helpModalContent: {
    backgroundColor: '#1E1E1E',
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    maxHeight: '80%',
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 20,
    borderBottomWidth: 1,
    borderBottomColor: '#333',
  },
  modalTitle: {
    color: '#fff',
    fontSize: 20,
    fontWeight: '600',
  },
  tutorialBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    minHeight: 50,
    marginHorizontal: 20,
    marginTop: 16,
    borderRadius: 12,
    backgroundColor: '#F5A524',
  },
  tutorialBtnText: {
    color: '#1A1204',
    fontSize: 16,
    fontWeight: '700',
  },
  helpScrollView: {
    padding: 20,
  },
  helpText: {
    color: '#ccc',
    fontSize: 15,
    lineHeight: 24,
  },
  noHelpContainer: {
    alignItems: 'center',
    paddingVertical: 40,
  },
  noHelpText: {
    color: '#888',
    fontSize: 16,
    marginTop: 16,
    textAlign: 'center',
  },
  noHelpSubtext: {
    color: '#666',
    fontSize: 14,
    marginTop: 8,
    textAlign: 'center',
  },
});
