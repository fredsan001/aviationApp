import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Image,
  Alert,
  AppState,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { router, useFocusEffect } from 'expo-router';
import { useAppStore } from '../../../src/store/appStore';
import { apiService } from '../../../src/utils/api';
import { videoCache, CacheStatus } from '../../../src/utils/videoCache';
import { Video, Category } from '../../../src/types';

interface VideoWithProgress extends Video {
  watched_count?: number;
  completed?: boolean;
  last_position?: number;
  ready_for_evaluation?: boolean;
  path_order?: number;
  is_path_exclusive?: boolean;
}

export default function StudentVideos() {
  const [videos, setVideos] = useState<VideoWithProgress[]>([]);
  const [pathVideos, setPathVideos] = useState<VideoWithProgress[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [watchedVideoIds, setWatchedVideoIds] = useState<Set<string>>(new Set());
  const [progressMap, setProgressMap] = useState<Map<string, any>>(new Map());
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [viewMode, setViewMode] = useState<'all' | 'path'>('all');
  const [pathSections, setPathSections] = useState<any[]>([]);
  const [cacheStatus, setCacheStatus] = useState<CacheStatus>({
    syncing: false,
    downloadingId: null,
    cachedIds: [],
    done: 0,
    total: 0,
  });
  
  const { clientName, accessCode, membershipDaysLeft } = useAppStore();

  // Offline video cache: subscribe to status, sync on mount and on app foreground
  useEffect(() => {
    const unsubscribe = videoCache.subscribe(setCacheStatus);
    videoCache.syncWithServer();
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') {
        videoCache.syncWithServer();
      }
    });
    return () => {
      unsubscribe();
      sub.remove();
    };
  }, []);

  const cachedIdSet = new Set(cacheStatus.cachedIds);

  // Special categories (Row 1)
  const specialCategories = [
    { id: '__watched__', name: 'Vistos', icon: 'eye', color: '#4CAF50' },
    { id: '__unwatched__', name: 'No Vistos', icon: 'eye-off', color: '#FF9800' },
    { id: '__ready__', name: 'A Evaluar', icon: 'school', color: '#9C27B0' },
  ];

  // Regular categories (Row 2)
  const regularCategories = [
    { id: 'all', name: 'Todos' },
    ...categories
  ];

  // Displayed videos based on view mode
  const displayedVideos = viewMode === 'path' 
    ? pathVideos
    : videos.filter(v => {
        // In "All" mode, hide videos that are path_exclusive
        const pathItem = pathVideos.find(pv => pv.id === v.id);
        return !pathItem?.is_path_exclusive;
      });

  const fetchData = async () => {
    try {
      // Fetch all categories first
      const categoriesData = await apiService.getCategories();
      setCategories(categoriesData);
      
      // Also fetch watched videos and progress to mark them
      let watchedIds = new Set<string>();
      let progressData = new Map<string, any>();
      
      if (accessCode) {
        const watched = await apiService.getWatchedVideos(accessCode);
        watchedIds = new Set(watched.map((v: VideoWithProgress) => v.id));
        setWatchedVideoIds(watchedIds);
        
        // Get full progress for ready_for_evaluation status
        const progress = await apiService.getProgress(accessCode);
        progress.forEach((p: any) => {
          progressData.set(p.video_id, p);
        });
        setProgressMap(progressData);
        
        // Fetch learning path videos
        try {
          const pathData = await apiService.getLearningPathVideos(accessCode);
          setPathVideos(pathData);
        } catch (e) {
          console.log('No learning path configured');
          setPathVideos([]);
        }

        // Fetch path sections (levels with evaluations)
        try {
          const sectionsData = await apiService.getStudentPathSections(accessCode);
          setPathSections(sectionsData.sections || []);
        } catch (e) {
          setPathSections([]);
        }
      }
      
      // Handle special categories
      if (selectedCategory === '__watched__') {
        const watchedVideos = await apiService.getWatchedVideos(accessCode);
        // Merge progress data
        const videosWithProgress = watchedVideos
          .filter((v: VideoWithProgress) => !v.is_processing && v.is_published !== false)
          .map((v: VideoWithProgress) => ({
          ...v,
          ready_for_evaluation: progressData.get(v.id)?.ready_for_evaluation || false
        }));
        setVideos(videosWithProgress);
      } else if (selectedCategory === '__unwatched__') {
        // Fetch all videos and filter out watched ones
        const allVideos = await apiService.getVideos();
        const unwatchedVideos = allVideos.filter((v: Video) => !v.is_processing && v.is_published !== false && !watchedIds.has(v.id));
        setVideos(unwatchedVideos);
      } else if (selectedCategory === '__ready__') {
        // Videos marked as ready for evaluation
        const allVideos = await apiService.getVideos();
        const readyVideos = allVideos.filter((v: Video) => {
          if (v.is_processing || v.is_published === false) return false;
          const progress = progressData.get(v.id);
          return progress?.ready_for_evaluation === true;
        }).map((v: Video) => ({
          ...v,
          ready_for_evaluation: true
        }));
        setVideos(readyVideos);
      } else {
        const videosData = await apiService.getVideos(selectedCategory || undefined);
        const videosWithProgress = videosData
          .filter((v: Video) => !v.is_processing && v.is_published !== false)
          .map((v: Video) => ({
            ...v,
            ready_for_evaluation: progressData.get(v.id)?.ready_for_evaluation || false
          }));
        setVideos(videosWithProgress);
      }
    } catch (error) {
      console.error('Error fetching data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useFocusEffect(
    useCallback(() => {
      fetchData();
    }, [selectedCategory, accessCode])
  );

  const onRefresh = () => {
    setRefreshing(true);
    fetchData();
  };

  const formatDuration = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const toggleReadyForEvaluation = async (videoId: string, currentState: boolean) => {
    if (!accessCode) return;
    
    try {
      await apiService.updateProgress(accessCode, videoId, {
        ready_for_evaluation: !currentState
      });
      
      // Update local state
      setVideos(prev => prev.map(v => 
        v.id === videoId ? { ...v, ready_for_evaluation: !currentState } : v
      ));
      
      // Update progress map
      setProgressMap(prev => {
        const newMap = new Map(prev);
        const existing = newMap.get(videoId) || {};
        newMap.set(videoId, { ...existing, ready_for_evaluation: !currentState });
        return newMap;
      });
    } catch (error) {
      console.error('Error updating ready status:', error);
    }
  };

  const renderVideo = ({ item, index }: { item: VideoWithProgress; index: number }) => {
    // Safety check for undefined items
    if (!item || !item.id) {
      return null;
    }
    
    const thumbnailUrl = apiService.getVideoThumbnailUrl(item.id);
    const isWatched = watchedVideoIds.has(item.id) || (item.watched_count && item.watched_count > 0);
    const isReady = item.ready_for_evaluation || progressMap.get(item.id)?.ready_for_evaluation;
    const isSaved = cachedIdSet.has(item.id);
    const isDownloading = cacheStatus.downloadingId === item.id;
    
    // "NUEVO" badge: published (or created) within the last 7 days AND not fully watched yet
    const newRefDate = item.published_at || item.created_at;
    const isCompleted = item.completed || progressMap.get(item.id)?.completed;
    const isNew = !!newRefDate && !isCompleted &&
      (Date.now() - new Date(newRefDate).getTime()) < 7 * 24 * 3600 * 1000;
    
    // Path mode: Check if video is unlocked
    // First video is always unlocked, others require previous video to be watched
    let isLocked = false;
    if (viewMode === 'path' && index > 0) {
      const previousVideo = displayedVideos[index - 1];
      if (previousVideo) {
        const previousWatched = watchedVideoIds.has(previousVideo.id) || 
                                (previousVideo.watched_count && previousVideo.watched_count > 0);
        isLocked = !previousWatched;
      }
    }
    
    const handlePress = () => {
      if (isLocked) {
        Alert.alert(
          'Video Bloqueado',
          'Debes ver el video anterior primero para desbloquear este video.',
          [{ text: 'Entendido', style: 'default' }]
        );
        return;
      }
      router.push({ pathname: '/student/player', params: { id: item.id } });
    };

    return (
      <TouchableOpacity
        style={[styles.videoCard, isLocked && styles.videoCardLocked]}
        onPress={handlePress}
        activeOpacity={isLocked ? 0.9 : 0.8}
      ><View style={styles.videoThumbnail}><Image
            source={{ uri: thumbnailUrl }}
            style={[styles.thumbnailImage, isLocked && styles.thumbnailLocked]}
            resizeMode="cover"
          />{isLocked ? (
            <View style={styles.lockedOverlay}>
              <Ionicons name="lock-closed" size={48} color="rgba(255,255,255,0.9)" />
            </View>
          ) : (
            <View style={styles.playIconOverlay}>
              <Ionicons name="play-circle" size={48} color="rgba(255,255,255,0.9)" />
            </View>
          )}<View style={styles.durationBadge}>
            <Text style={styles.durationText}>{formatDuration(item.duration)}</Text>
          </View>{(isSaved || isDownloading) && (
            <View style={styles.savedBadge}>
              {isDownloading ? (
                <ActivityIndicator size="small" color="#4CAF50" />
              ) : (
                <Ionicons name="cloud-done" size={13} color="#4CAF50" />
              )}
              <Text style={styles.savedBadgeText}>{isDownloading ? 'Guardando' : 'Guardado'}</Text>
            </View>
          )}{isNew && viewMode !== 'path' && (
            <View style={styles.newBadge}>
              <Ionicons name="sparkles" size={11} color="#fff" />
              <Text style={styles.newBadgeText}>NUEVO</Text>
            </View>
          )}{isWatched && !isLocked && (
            <View style={styles.watchedBadge}>
              <Ionicons name="checkmark-circle" size={16} color="#4CAF50" />
              <Text style={styles.watchedText}>Visto</Text>
            </View>
          )}{viewMode === 'path' && (
            <View style={[styles.pathOrderBadge, isLocked && styles.pathOrderBadgeLocked]}>
              <Text style={styles.pathOrderText}>{index + 1}</Text>
            </View>
          )}</View><View style={styles.videoInfo}>
          <Text style={[styles.videoTitle, isLocked && styles.videoTitleLocked]} numberOfLines={2}>
            {item.title || 'Sin título'}
          </Text>{viewMode !== 'path' && item.category ? (
            <Text style={styles.videoCategory}>{item.category}</Text>
          ) : null}{!isLocked ? (
            <React.Fragment>
              <View style={styles.videoMeta}>{(item.subtitle_count ?? item.subtitles?.length ?? 0) > 0 ? (
                  <View style={styles.subtitleBadge}>
                    <Ionicons name="text" size={12} color="#4CAF50" />
                    <Text style={styles.subtitleCount}>{item.subtitle_count ?? item.subtitles?.length ?? 0} segmentos</Text>
                  </View>
                ) : null}{item.watched_count && item.watched_count > 0 ? (
                  <View style={styles.watchCountBadge}>
                    <Ionicons name="eye" size={12} color="#2196F3" />
                    <Text style={styles.watchCountText}>{item.watched_count}x</Text>
                  </View>
                ) : null}</View>
              <TouchableOpacity
                style={[styles.readyCheckbox, isReady && styles.readyCheckboxActive]}
                onPress={(e) => {
                  e.stopPropagation();
                  toggleReadyForEvaluation(item.id, isReady || false);
                }}
              >
                <View style={[styles.checkbox, isReady && styles.checkboxChecked]}>
                  {isReady && <Ionicons name="checkmark" size={14} color="#fff" />}
                </View>
                <Text style={[styles.readyLabel, isReady && styles.readyLabelActive]}>
                  Listo para evaluación
                </Text>
              </TouchableOpacity>
            </React.Fragment>
          ) : null}</View>
      </TouchableOpacity>
    );
  };

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#2196F3" />
      </View>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom']}>
      {/* Header */}
      <View style={styles.header}>
        <View>
          <Text style={styles.welcomeText}>Bienvenido, {clientName}</Text>
          <Text style={styles.subtitleText}>Practica tu inglés aeronáutico</Text>
        </View>
        <TouchableOpacity
          style={styles.iconButton}
          onPress={() => router.push('/student/favorites')}
        >
          <Ionicons name="heart" size={24} color="#F44336" />
        </TouchableOpacity>
      </View>

      {/* Discreet offline-sync indicator */}
      {cacheStatus.syncing && (
        <View style={styles.syncBar}>
          <ActivityIndicator size="small" color="#4CAF50" />
          <Text style={styles.syncBarText}>
            {cacheStatus.total > 0
              ? `Guardando videos ${cacheStatus.done}/${cacheStatus.total}…`
              : 'Actualizando videos…'}
          </Text>
        </View>
      )}

      {/* View Mode Selector */}
      <View style={styles.viewModeContainer}>
        <TouchableOpacity
          style={[styles.viewModeButton, viewMode === 'all' && styles.viewModeButtonActive]}
          onPress={() => setViewMode('all')}
        >
          <Ionicons name="grid" size={18} color={viewMode === 'all' ? '#fff' : '#888'} />
          <Text style={[styles.viewModeText, viewMode === 'all' && styles.viewModeTextActive]}>Todos</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.viewModeButton, viewMode === 'path' && styles.viewModeButtonActive]}
          onPress={() => setViewMode('path')}
        >
          <Ionicons name="navigate" size={18} color={viewMode === 'path' ? '#fff' : '#888'} />
          <Text style={[styles.viewModeText, viewMode === 'path' && styles.viewModeTextActive]}>Path</Text>
        </TouchableOpacity>
      </View>

      {/* Categories - Only show in "All" mode */}
      {viewMode === 'all' && (
        <>
          {/* Special Categories (Row 1) */}
          <View style={styles.specialCategoriesRow}>
            {specialCategories.map((item) => {
              const isActive = selectedCategory === item.id;
              return (
                <TouchableOpacity
                  key={item.id}
                  style={[
                    styles.specialCategoryChip,
                    item.id === '__watched__' && styles.watchedChip,
                    item.id === '__watched__' && isActive && styles.watchedChipActive,
                    item.id === '__unwatched__' && styles.unwatchedChip,
                    item.id === '__unwatched__' && isActive && styles.unwatchedChipActive,
                    item.id === '__ready__' && styles.readyChip,
                    item.id === '__ready__' && isActive && styles.readyChipActive,
                  ]}
                  onPress={() => setSelectedCategory(isActive ? null : item.id)}
                >
                  <Ionicons 
                    name={item.icon as any} 
                    size={14} 
                    color={isActive ? '#fff' : item.color} 
                  />
                  <Text style={[
                    styles.specialCategoryText,
                    { color: isActive ? '#fff' : item.color }
                  ]}>
                    {item.name}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>

          {/* Regular Categories (Row 2) */}
          <View style={styles.categoriesContainer}>
            <FlatList
              horizontal
              data={regularCategories}
              renderItem={({ item }) => {
                const isActive = selectedCategory === item.name || (item.id === 'all' && !selectedCategory);
                
                return (
                  <TouchableOpacity
                    style={[
                      styles.categoryChip,
                      isActive && styles.categoryChipActive,
                    ]}
                    onPress={() => {
                      if (item.id === 'all') {
                        setSelectedCategory(null);
                      } else {
                        setSelectedCategory(item.name);
                      }
                    }}
                  >
                    <Text
                      style={[
                        styles.categoryChipText,
                        isActive && styles.categoryChipTextActive,
                      ]}
                    >
                      {item.name}
                    </Text>
                  </TouchableOpacity>
                );
              }}
              keyExtractor={(item) => item.id}
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.categoriesList}
            />
          </View>
        </>
      )}

      {/* Path Mode Info with Progress Bar (legacy path, only when no sections) */}
      {viewMode === 'path' && pathSections.length === 0 && pathVideos.length > 0 && (
        <View style={styles.pathInfoContainer}>
          <View style={styles.pathInfoBar}>
            <Ionicons name="navigate" size={16} color="#E91E63" />
            <Text style={styles.pathInfoText}>
              Ruta • {pathVideos.filter(v => watchedVideoIds.has(v.id) || (v.watched_count && v.watched_count > 0)).length}/{pathVideos.length} completados
            </Text>
          </View>
          <View style={styles.pathProgressBar}>
            <View 
              style={[
                styles.pathProgressFill, 
                { 
                  width: `${(pathVideos.filter(v => watchedVideoIds.has(v.id) || (v.watched_count && v.watched_count > 0)).length / pathVideos.length) * 100}%` 
                }
              ]} 
            />
          </View>
        </View>
      )}

      {/* Review Button - Only in "All" mode when there are watched videos */}
      {viewMode === 'all' && watchedVideoIds.size > 0 && (
        <TouchableOpacity
          style={styles.reviewButton}
          onPress={() => router.push('/student/review')}
        >
          <Ionicons name="repeat" size={18} color="#fff" />
          <Text style={styles.reviewButtonText}>Repaso ({watchedVideoIds.size} videos)</Text>
        </TouchableOpacity>
      )}

      {/* Membership expiry reminder */}
      {membershipDaysLeft !== null && membershipDaysLeft <= 7 && (
        <View style={styles.expiryBanner}>
          <Ionicons name="time-outline" size={18} color="#FF9800" />
          <Text style={styles.expiryBannerText}>
            {membershipDaysLeft <= 0
              ? 'Tu membresía vence hoy. Contacta a tu instructor para renovarla.'
              : `Tu membresía vence en ${membershipDaysLeft} día${membershipDaysLeft === 1 ? '' : 's'}. Contacta a tu instructor para renovarla.`}
          </Text>
        </View>
      )}

      {/* Videos / Path Sections */}
      {viewMode === 'path' && pathSections.length > 0 ? (
        <FlatList
          data={pathSections}
          keyExtractor={(s) => s.id}
          contentContainerStyle={styles.videosList}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor="#2196F3" />
          }
          renderItem={({ item: section, index: sIdx }) => {
            const totalVideos = section.videos.length;
            const videosDone = totalVideos > 0 ? section.videos_completed === totalVideos : true;
            return (
              <View style={[styles.sectionCard, !section.unlocked && styles.sectionCardLocked]}>
                <View style={styles.sectionHeader}>
                  <View style={[styles.sectionOrderBadge, section.completed && { backgroundColor: '#4CAF50' }]}>
                    {section.completed ? (
                      <Ionicons name="checkmark" size={16} color="#fff" />
                    ) : (
                      <Text style={styles.sectionOrderText}>{sIdx + 1}</Text>
                    )}
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.sectionName}>{section.name}</Text>
                    <Text style={styles.sectionMeta}>
                      {totalVideos > 0
                        ? `${section.videos_completed}/${totalVideos} videos · Aprobar con ${section.pass_score}%`
                        : `Sin videos · Aprobar con ${section.pass_score}%`}
                    </Text>
                  </View>
                  {!section.unlocked && (
                    <Ionicons name="lock-closed" size={22} color="#666" />
                  )}
                </View>

                {section.unlocked && (
                  <>
                    {section.videos.map((v: any) => (
                      <TouchableOpacity
                        key={v.id}
                        style={styles.sectionVideoRow}
                        onPress={() => router.push({ pathname: '/student/player', params: { id: v.id } })}
                      >
                        <Ionicons
                          name={v.completed ? 'checkmark-circle' : 'play-circle-outline'}
                          size={20}
                          color={v.completed ? '#4CAF50' : '#2196F3'}
                        />
                        <Text style={styles.sectionVideoTitle} numberOfLines={1}>{v.title}</Text>
                      </TouchableOpacity>
                    ))}

                    <View style={styles.sectionEvalRow}>
                      <TouchableOpacity
                        style={[
                          styles.sectionEvalBtn,
                          section.written_passed && styles.sectionEvalBtnPassed,
                          !videosDone && styles.sectionEvalBtnDisabled,
                        ]}
                        disabled={!videosDone || section.written_passed}
                        onPress={() => router.push({
                          pathname: '/student/section-eval',
                          params: { sectionId: section.id, type: 'written', name: section.name },
                        })}
                      >
                        <Ionicons
                          name={section.written_passed ? 'checkmark-circle' : 'create-outline'}
                          size={16}
                          color={section.written_passed ? '#4CAF50' : videosDone ? '#fff' : '#666'}
                        />
                        <Text style={[
                          styles.sectionEvalText,
                          section.written_passed && { color: '#4CAF50' },
                          !videosDone && { color: '#666' },
                        ]}>
                          Escrita
                        </Text>
                      </TouchableOpacity>
                      <TouchableOpacity
                        style={[
                          styles.sectionEvalBtn,
                          section.audio_passed && styles.sectionEvalBtnPassed,
                          !videosDone && styles.sectionEvalBtnDisabled,
                        ]}
                        disabled={!videosDone || section.audio_passed}
                        onPress={() => router.push({
                          pathname: '/student/section-eval',
                          params: { sectionId: section.id, type: 'audio', name: section.name },
                        })}
                      >
                        <Ionicons
                          name={section.audio_passed ? 'checkmark-circle' : 'headset-outline'}
                          size={16}
                          color={section.audio_passed ? '#4CAF50' : videosDone ? '#fff' : '#666'}
                        />
                        <Text style={[
                          styles.sectionEvalText,
                          section.audio_passed && { color: '#4CAF50' },
                          !videosDone && { color: '#666' },
                        ]}>
                          Audio
                        </Text>
                      </TouchableOpacity>
                    </View>
                    {!videosDone && (
                      <Text style={styles.sectionHint}>Completa todos los videos para desbloquear las evaluaciones</Text>
                    )}
                  </>
                )}
              </View>
            );
          }}
        />
      ) : viewMode === 'path' && pathVideos.length === 0 ? (
        <View style={styles.emptyContainer}>
          <Ionicons name="construct-outline" size={64} color="#FF9800" />
          <Text style={styles.emptyText}>Camino de aprendizaje en proceso</Text>
          <Text style={styles.emptySubtext}>
            Tu instructor está preparando las secciones del camino. Vuelve pronto.
          </Text>
        </View>
      ) : (
      <FlatList
        data={displayedVideos.filter(v => v && v.id)}
        renderItem={renderVideo}
        keyExtractor={(item) => item?.id || Math.random().toString()}
        contentContainerStyle={styles.videosList}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            tintColor="#2196F3"
          />
        }
        ListEmptyComponent={
          <View style={styles.emptyContainer}>
            <Ionicons 
              name={selectedCategory === '__watched__' ? "eye-off-outline" : "videocam-off-outline"} 
              size={64} 
              color="#444" 
            />
            <Text style={styles.emptyText}>
              {selectedCategory === '__watched__' 
                ? 'No has visto ningún video aún' 
                : 'No hay videos disponibles'}
            </Text>
            <Text style={styles.emptySubtext}>
              {selectedCategory === '__watched__'
                ? 'Los videos que veas aparecerán aquí'
                : 'Vuelve más tarde para nuevo contenido'}
            </Text>
          </View>
        }
      />
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  sectionCard: {
    backgroundColor: '#1E1E1E',
    borderRadius: 14,
    padding: 14,
    marginBottom: 14,
  },
  sectionCardLocked: {
    opacity: 0.55,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  sectionOrderBadge: {
    width: 30,
    height: 30,
    borderRadius: 15,
    backgroundColor: '#E91E63',
    justifyContent: 'center',
    alignItems: 'center',
  },
  sectionOrderText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '700',
  },
  sectionName: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
  },
  sectionMeta: {
    color: '#888',
    fontSize: 12,
    marginTop: 2,
  },
  sectionVideoRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingVertical: 10,
    paddingHorizontal: 4,
    borderBottomWidth: 1,
    borderBottomColor: '#2A2A2A',
  },
  sectionVideoTitle: {
    color: '#CCC',
    fontSize: 14,
    flex: 1,
  },
  sectionEvalRow: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 12,
  },
  sectionEvalBtn: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    backgroundColor: '#9C27B0',
    paddingVertical: 10,
    borderRadius: 8,
    minHeight: 44,
  },
  sectionEvalBtnPassed: {
    backgroundColor: 'rgba(76, 175, 80, 0.15)',
  },
  sectionEvalBtnDisabled: {
    backgroundColor: '#2A2A2A',
  },
  sectionEvalText: {
    color: '#fff',
    fontSize: 13,
    fontWeight: '600',
  },
  sectionHint: {
    color: '#666',
    fontSize: 11,
    textAlign: 'center',
    marginTop: 8,
  },
  container: {
    flex: 1,
    backgroundColor: '#121212',
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#121212',
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 16,
  },
  welcomeText: {
    color: '#fff',
    fontSize: 20,
    fontWeight: '600',
  },
  subtitleText: {
    color: '#888',
    fontSize: 14,
    marginTop: 4,
  },
  iconButton: {
    padding: 8,
    backgroundColor: '#1E1E1E',
    borderRadius: 8,
  },
  viewModeContainer: {
    flexDirection: 'row',
    marginHorizontal: 16,
    marginBottom: 12,
    backgroundColor: '#1E1E1E',
    borderRadius: 10,
    padding: 4,
  },
  viewModeButton: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 10,
    borderRadius: 8,
    gap: 6,
  },
  viewModeButtonActive: {
    backgroundColor: '#2196F3',
  },
  viewModeText: {
    color: '#888',
    fontSize: 14,
    fontWeight: '600',
  },
  viewModeTextActive: {
    color: '#fff',
  },
  specialCategoriesRow: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    marginBottom: 8,
    gap: 8,
  },
  specialCategoryChip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 20,
    gap: 6,
  },
  specialCategoryText: {
    fontSize: 13,
    fontWeight: '600',
  },
  categoriesContainer: {
    marginBottom: 8,
  },
  categoriesList: {
    paddingHorizontal: 16,
  },
  categoryChip: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    backgroundColor: '#1E1E1E',
    borderRadius: 20,
    marginRight: 8,
    flexDirection: 'row',
    alignItems: 'center',
  },
  categoryChipActive: {
    backgroundColor: '#2196F3',
  },
  categoryChipText: {
    color: '#888',
    fontSize: 14,
    fontWeight: '500',
  },
  categoryChipTextActive: {
    color: '#fff',
  },
  pathInfoContainer: {
    marginHorizontal: 16,
    marginVertical: 8,
  },
  pathInfoBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#1A1A2E',
    paddingVertical: 10,
    borderTopLeftRadius: 8,
    borderTopRightRadius: 8,
    gap: 8,
  },
  pathInfoText: {
    color: '#E91E63',
    fontSize: 14,
    fontWeight: '600',
  },
  pathProgressBar: {
    height: 6,
    backgroundColor: '#2A2A2A',
    borderBottomLeftRadius: 8,
    borderBottomRightRadius: 8,
    overflow: 'hidden',
  },
  pathProgressFill: {
    height: '100%',
    backgroundColor: '#E91E63',
  },
  reviewButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#9C27B0',
    marginHorizontal: 16,
    marginBottom: 12,
    paddingVertical: 12,
    borderRadius: 8,
    gap: 8,
  },
  reviewButtonText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '600',
  },
  videosList: {
    padding: 16,
  },
  videoCard: {
    backgroundColor: '#1E1E1E',
    borderRadius: 12,
    marginBottom: 16,
    overflow: 'hidden',
  },
  videoCardLocked: {
    opacity: 0.7,
  },
  videoThumbnail: {
    height: 180,
    backgroundColor: '#2A2A2A',
    position: 'relative',
  },
  thumbnailImage: {
    width: '100%',
    height: '100%',
    backgroundColor: '#2A2A2A',
  },
  thumbnailLocked: {
    opacity: 0.5,
  },
  playIconOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: 'rgba(0,0,0,0.3)',
  },
  lockedOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: 'rgba(0,0,0,0.6)',
  },
  durationBadge: {
    position: 'absolute',
    bottom: 8,
    right: 8,
    backgroundColor: 'rgba(0,0,0,0.8)',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 4,
  },
  newBadge: {
    position: 'absolute',
    top: 8,
    left: 8,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: '#E91E63',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  newBadgeText: {
    color: '#fff',
    fontSize: 10,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  savedBadge: {
    position: 'absolute',
    bottom: 8,
    left: 8,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: 'rgba(0,0,0,0.8)',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 12,
  },
  savedBadgeText: {
    color: '#4CAF50',
    fontSize: 11,
    fontWeight: '600',
  },
  syncBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    marginHorizontal: 16,
    marginBottom: 8,
    paddingVertical: 8,
    paddingHorizontal: 12,
    backgroundColor: 'rgba(76, 175, 80, 0.12)',
    borderRadius: 8,
  },
  syncBarText: {
    color: '#4CAF50',
    fontSize: 13,
    fontWeight: '500',
  },
  expiryBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: 'rgba(255, 152, 0, 0.12)',
    borderWidth: 1,
    borderColor: 'rgba(255, 152, 0, 0.4)',
    borderRadius: 10,
    marginHorizontal: 16,
    marginBottom: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  expiryBannerText: {
    flex: 1,
    color: '#FF9800',
    fontSize: 13,
    fontWeight: '500',
  },
  durationText: {
    color: '#fff',
    fontSize: 12,
    fontWeight: '600',
  },
  videoInfo: {
    padding: 12,
  },
  videoTitle: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
    marginBottom: 4,
  },
  videoTitleLocked: {
    color: '#888',
  },
  videoCategory: {
    color: '#888',
    fontSize: 14,
  },
  subtitleBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  subtitleCount: {
    color: '#4CAF50',
    fontSize: 12,
  },
  videoMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
    gap: 12,
  },
  watchedBadge: {
    position: 'absolute',
    top: 8,
    left: 8,
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: 'rgba(0,0,0,0.8)',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 12,
    gap: 4,
  },
  watchedText: {
    color: '#4CAF50',
    fontSize: 11,
    fontWeight: '600',
  },
  watchCountBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  watchCountText: {
    color: '#2196F3',
    fontSize: 12,
  },
  pathOrderBadge: {
    position: 'absolute',
    top: 8,
    right: 8,
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: '#E91E63',
    justifyContent: 'center',
    alignItems: 'center',
  },
  pathOrderBadgeLocked: {
    backgroundColor: '#666',
  },
  pathOrderText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '700',
  },
  watchedChip: {
    backgroundColor: '#1E3D1F',
    borderWidth: 1,
    borderColor: '#4CAF50',
  },
  watchedChipActive: {
    backgroundColor: '#4CAF50',
    borderColor: '#4CAF50',
  },
  watchedChipText: {
    color: '#4CAF50',
  },
  unwatchedChip: {
    backgroundColor: '#3D2F1F',
    borderWidth: 1,
    borderColor: '#FF9800',
  },
  unwatchedChipActive: {
    backgroundColor: '#FF9800',
    borderColor: '#FF9800',
  },
  unwatchedChipText: {
    color: '#FF9800',
  },
  readyChip: {
    backgroundColor: '#2D1F3D',
    borderWidth: 1,
    borderColor: '#9C27B0',
    flexDirection: 'row',
    alignItems: 'center',
  },
  readyChipActive: {
    backgroundColor: '#9C27B0',
    borderColor: '#9C27B0',
  },
  readyChipText: {
    color: '#9C27B0',
  },
  readyCheckbox: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 12,
    paddingVertical: 8,
    paddingHorizontal: 12,
    backgroundColor: '#2A2A2A',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#444',
  },
  readyCheckboxActive: {
    backgroundColor: '#2D1F3D',
    borderColor: '#9C27B0',
  },
  checkbox: {
    width: 20,
    height: 20,
    borderRadius: 4,
    borderWidth: 2,
    borderColor: '#666',
    marginRight: 10,
    justifyContent: 'center',
    alignItems: 'center',
  },
  checkboxChecked: {
    backgroundColor: '#9C27B0',
    borderColor: '#9C27B0',
  },
  readyLabel: {
    color: '#888',
    fontSize: 13,
    fontWeight: '500',
  },
  readyLabelActive: {
    color: '#9C27B0',
  },
  emptyContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingTop: 100,
  },
  emptyText: {
    color: '#666',
    fontSize: 18,
    marginTop: 16,
  },
  emptySubtext: {
    color: '#444',
    fontSize: 14,
    marginTop: 8,
  },
});
