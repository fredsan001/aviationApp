import React, { useCallback, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useFocusEffect } from 'expo-router';
import { apiService } from '../../../src/utils/api';
import { tutorialRef, useTutorialScroll } from '../../../src/tutorial/targets';
import { LIVE_FEEDS, LiveFeed, getTypeColor, getTypeLabel, trainerFeeds } from '../../../src/utils/liveFeeds';

export default function ATCLiveScreen() {
  const [selectedType, setSelectedType] = useState<string | null>(null);
  const [training, setTraining] = useState<LiveFeed[]>([]);

  // Airports of the ATC trainer (the student can listen to the real controllers of the airports they practise)
  useFocusEffect(useCallback(() => {
    apiService.atcTrainerAirports().then((a) => setTraining(trainerFeeds(a))).catch(() => {});
  }, []));

  const liveScroll = useTutorialScroll('/student/atc-live');

  const filteredFeeds = selectedType
    ? LIVE_FEEDS.filter(feed => feed.type === selectedType)
    : LIVE_FEEDS;

  // Opens the in-app listening screen (LiveATC's own page inside the app)
  const handleOpenFeed = (feed: LiveFeed) => {
    router.push({ pathname: '/student/atc-listen' as any, params: feed.icao ? { icao: feed.icao } : { id: feed.id } });
  };

  const types = ['tower', 'approach', 'center', 'ground'] as const;

  const renderFeed = (feed: LiveFeed, index: number) => (
    <TouchableOpacity
      key={feed.id}
      ref={index === 0 && (feed.icao || !training.length) ? tutorialRef('live-feed') : undefined}
      testID={`live-feed-${feed.id}`}
      style={styles.feedCard}
      onPress={() => handleOpenFeed(feed)}
      activeOpacity={0.8}
    >
      <View style={styles.feedHeader}>
        <View style={[styles.liveIndicator, { backgroundColor: getTypeColor(feed.type) }]}>
          <View style={styles.liveDot} />
          <Text style={styles.liveText}>{feed.icao ? 'LIVEATC' : 'EN VIVO'}</Text>
        </View>
        <View style={[styles.typeBadge, { backgroundColor: getTypeColor(feed.type) + '30' }]}>
          <Text style={[styles.typeText, { color: getTypeColor(feed.type) }]}>
            {feed.icao ? 'Entrenador' : getTypeLabel(feed.type)}
          </Text>
        </View>
      </View>

      <Text style={styles.feedName}>{feed.name}</Text>

      <View style={styles.feedDetails}>
        <View style={styles.feedDetail}>
          <Ionicons name="location" size={14} color="#888" />
          <Text style={styles.feedDetailText}>{feed.location}</Text>
        </View>
        <View style={styles.feedDetail}>
          <Ionicons name="radio-outline" size={14} color="#888" />
          <Text style={styles.feedDetailText}>{feed.frequency}</Text>
        </View>
      </View>

      <View style={styles.listenButton}>
        <Ionicons name="headset" size={18} color="#fff" />
        <Text style={styles.listenButtonText}>Escuchar</Text>
      </View>
    </TouchableOpacity>
  );

  return (
    <SafeAreaView style={styles.container} edges={['bottom']}>
      <ScrollView {...liveScroll} style={styles.scrollView}>
        {/* Header */}
        <View style={styles.header}>
          <View style={styles.headerIcon}>
            <Ionicons name="radio" size={32} color="#2196F3" />
          </View>
          <Text style={styles.title}>ATC Live</Text>
          <Text style={styles.subtitle}>
            Escucha comunicaciones ATC en tiempo real sin salir de la app
          </Text>
        </View>

        {/* Airports of the ATC trainer */}
        {training.length > 0 && !selectedType && (
          <View style={styles.feedsContainer}>
            <Text style={styles.sectionLabel}>TUS AEROPUERTOS DE PRÁCTICA</Text>
            {training.map(renderFeed)}
          </View>
        )}

        {/* Filter Chips */}
        <View style={styles.filterContainer}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}>
            <TouchableOpacity
              style={[
                styles.filterChip,
                !selectedType && styles.filterChipActive,
              ]}
              onPress={() => setSelectedType(null)}
            >
              <Text style={[
                styles.filterChipText,
                !selectedType && styles.filterChipTextActive,
              ]}>Todos</Text>
            </TouchableOpacity>
            {types.map((type) => (
              <TouchableOpacity
                key={type}
                style={[
                  styles.filterChip,
                  selectedType === type && { backgroundColor: getTypeColor(type) },
                ]}
                onPress={() => setSelectedType(selectedType === type ? null : type)}
              >
                <Text style={[
                  styles.filterChipText,
                  selectedType === type && styles.filterChipTextActive,
                ]}>{getTypeLabel(type)}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>

        {/* Live Feeds */}
        <View style={styles.feedsContainer}>
          <Text style={styles.sectionLabel}>GRANDES AEROPUERTOS</Text>
          {filteredFeeds.map(renderFeed)}
        </View>

        {/* Info Card */}
        <View style={styles.infoCard}>
          <Ionicons name="information-circle" size={24} color="#2196F3" />
          <Text style={styles.infoText}>
            Las transmisiones ATC en vivo son proporcionadas por LiveATC.net y se muestran en su propia página.
            Escuchar comunicaciones reales te ayudará a familiarizarte con la fraseología estándar.
          </Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  sectionLabel: {
    color: '#9E9E9E',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    marginBottom: 10,
  },
  container: {
    flex: 1,
    backgroundColor: '#121212',
  },
  scrollView: {
    flex: 1,
  },
  header: {
    alignItems: 'center',
    padding: 24,
    paddingTop: 16,
  },
  headerIcon: {
    width: 64,
    height: 64,
    backgroundColor: '#1E1E1E',
    borderRadius: 32,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 16,
  },
  title: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 8,
  },
  subtitle: {
    fontSize: 14,
    color: '#888',
    textAlign: 'center',
    lineHeight: 20,
  },
  filterContainer: {
    paddingHorizontal: 16,
    marginBottom: 16,
  },
  filterChip: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    backgroundColor: '#1E1E1E',
    borderRadius: 20,
    marginRight: 8,
  },
  filterChipActive: {
    backgroundColor: '#2196F3',
  },
  filterChipText: {
    color: '#888',
    fontSize: 14,
    fontWeight: '500',
  },
  filterChipTextActive: {
    color: '#fff',
  },
  feedsContainer: {
    padding: 16,
    paddingTop: 0,
  },
  feedCard: {
    backgroundColor: '#1E1E1E',
    borderRadius: 16,
    padding: 16,
    marginBottom: 12,
  },
  feedHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  liveIndicator: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 12,
    gap: 6,
  },
  liveDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: '#fff',
  },
  liveText: {
    color: '#fff',
    fontSize: 10,
    fontWeight: 'bold',
  },
  typeBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
  },
  typeText: {
    fontSize: 12,
    fontWeight: '600',
  },
  feedName: {
    fontSize: 18,
    fontWeight: '600',
    color: '#fff',
    marginBottom: 8,
  },
  feedDetails: {
    flexDirection: 'row',
    gap: 16,
    marginBottom: 12,
  },
  feedDetail: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  feedDetailText: {
    color: '#888',
    fontSize: 13,
  },
  listenButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#2196F3',
    paddingVertical: 12,
    borderRadius: 10,
    gap: 8,
  },
  listenButtonText: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '600',
  },
  infoCard: {
    flexDirection: 'row',
    backgroundColor: '#1E1E1E',
    margin: 16,
    marginTop: 8,
    padding: 16,
    borderRadius: 12,
    gap: 12,
  },
  infoText: {
    flex: 1,
    color: '#888',
    fontSize: 13,
    lineHeight: 20,
  },
  // Confirmation Modal Styles
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.85)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  confirmModalContent: {
    backgroundColor: '#1E1E1E',
    borderRadius: 24,
    padding: 24,
    width: '100%',
    maxWidth: 360,
    alignItems: 'center',
    position: 'relative',
  },
  modalCloseButton: {
    position: 'absolute',
    top: 12,
    right: 12,
    zIndex: 10,
  },
  feedInfoContainer: {
    alignItems: 'center',
    marginTop: 16,
    marginBottom: 20,
  },
  feedTypeIconLarge: {
    width: 80,
    height: 80,
    borderRadius: 40,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 16,
  },
  feedNameLarge: {
    color: '#fff',
    fontSize: 20,
    fontWeight: '700',
    textAlign: 'center',
    marginBottom: 4,
  },
  feedLocationLarge: {
    color: '#888',
    fontSize: 14,
    textAlign: 'center',
    marginBottom: 12,
  },
  frequencyBadgeLarge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#4CAF5020',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 16,
    gap: 6,
  },
  frequencyTextLarge: {
    color: '#4CAF50',
    fontSize: 13,
    fontWeight: '600',
  },
  liveBadgeLarge: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 20,
    gap: 8,
    marginBottom: 16,
  },
  liveDotLarge: {
    width: 10,
    height: 10,
    borderRadius: 5,
    backgroundColor: '#fff',
  },
  liveTextLarge: {
    color: '#fff',
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 1,
  },
  modalInfoText: {
    color: '#888',
    fontSize: 13,
    textAlign: 'center',
    marginBottom: 24,
  },
  modalButtonsContainer: {
    flexDirection: 'row',
    gap: 12,
    width: '100%',
    marginBottom: 16,
  },
  copyButton: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#2196F320',
    paddingVertical: 14,
    borderRadius: 12,
    gap: 6,
    borderWidth: 1,
    borderColor: '#2196F350',
  },
  copyButtonText: {
    color: '#2196F3',
    fontSize: 15,
    fontWeight: '600',
  },
  openButton: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
    borderRadius: 12,
    gap: 8,
  },
  openButtonText: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '600',
  },
  secondaryActionsContainer: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 24,
    width: '100%',
  },
  secondaryButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingVertical: 8,
    paddingHorizontal: 12,
  },
  secondaryButtonText: {
    color: '#888',
    fontSize: 14,
  },
});
