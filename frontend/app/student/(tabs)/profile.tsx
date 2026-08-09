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
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { useAppStore } from '../../../src/store/appStore';
import { apiService } from '../../../src/utils/api';
import * as SecureStore from 'expo-secure-store';

export default function ProfileScreen() {
  const { clientName, accessCode, logout } = useAppStore();
  const [helpContent, setHelpContent] = useState('');
  const [helpModalVisible, setHelpModalVisible] = useState(false);
  const [deletingAccount, setDeletingAccount] = useState(false);

  useEffect(() => {
    loadHelpContent();
  }, []);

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
      icon: 'help-circle',
      title: 'Ayuda',
      subtitle: 'Información y guías',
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
      <ScrollView style={styles.scrollView}>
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

        {/* Menu Items */}
        <View style={styles.menuContainer}>
          {menuItems.map((item, index) => (
            <TouchableOpacity
              key={index}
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
