import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
  Modal,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@react-native-vector-icons/ionicons';
import { apiService } from '../../src/utils/api';
import { PATH_TEMPLATE, PathPhrase } from '../../src/utils/pathLevels';

interface Section {
  id: string;
  name: string;
  category_id: string;
  order: number;
  keywords: string[];
  pass_score: number;
  written_questions: { id: string; question: string; expected_answer: string }[];
  is_active: boolean;
  subtitle?: string;
  description?: string;
  phrases?: PathPhrase[];
  video_ids?: string[];
  intro_video_id?: string;
}

export default function AdminPathSections() {
  const [sections, setSections] = useState<Section[]>([]);
  const [categories, setCategories] = useState<any[]>([]);
  const [allVideos, setAllVideos] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [generatingId, setGeneratingId] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [phrasesId, setPhrasesId] = useState<string | null>(null);
  const [generatingPhrasesId, setGeneratingPhrasesId] = useState<string | null>(null);

  // Create/edit modal
  const [modalVisible, setModalVisible] = useState(false);
  const [editingSection, setEditingSection] = useState<Section | null>(null);
  const [formName, setFormName] = useState('');
  const [formCategoryId, setFormCategoryId] = useState('');
  const [formKeywords, setFormKeywords] = useState('');
  const [formPassScore, setFormPassScore] = useState('60');
  const [formSubtitle, setFormSubtitle] = useState('');
  const [formDescription, setFormDescription] = useState('');
  const [formVideoIds, setFormVideoIds] = useState<string[]>([]);
  const [videoSearch, setVideoSearch] = useState('');
  const [formIntroId, setFormIntroId] = useState('');
  const [introPickerOpen, setIntroPickerOpen] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [sectionsData, categoriesData, videosData] = await Promise.all([
        apiService.getPathSections(),
        apiService.getCategories(),
        apiService.getVideos().catch(() => []),
      ]);
      setSections(sectionsData);
      setCategories(categoriesData);
      setAllVideos(videosData || []);
    } catch (e) {
      console.error('Error loading sections:', e);
    } finally {
      setLoading(false);
    }
  };

  const openCreate = () => {
    setEditingSection(null);
    setFormName('');
    setFormCategoryId(categories[0]?.id || '');
    setFormKeywords('');
    setFormPassScore('60');
    setFormSubtitle('');
    setFormDescription('');
    setFormVideoIds([]);
    setVideoSearch('');
    setFormIntroId('');
    setIntroPickerOpen(false);
    setModalVisible(true);
  };

  const openEdit = (section: Section) => {
    setEditingSection(section);
    setFormName(section.name);
    setFormCategoryId(section.category_id);
    setFormKeywords((section.keywords || []).join(', '));
    setFormPassScore(String(section.pass_score));
    setFormSubtitle(section.subtitle || '');
    setFormDescription(section.description || '');
    setFormVideoIds(section.video_ids || []);
    setVideoSearch('');
    setFormIntroId(section.intro_video_id || '');
    setIntroPickerOpen(false);
    setModalVisible(true);
  };

  const saveSection = async () => {
    if (!formName.trim() || !formCategoryId) {
      Alert.alert('Faltan datos', 'Nombre y categoría son obligatorios');
      return;
    }
    const keywords = formKeywords.split(',').map(k => k.trim()).filter(Boolean);
    const passScore = Math.max(0, Math.min(100, parseInt(formPassScore, 10) || 60));
    setSaving(true);
    try {
      if (editingSection) {
        await apiService.updatePathSection(editingSection.id, {
          name: formName.trim(),
          category_id: formCategoryId,
          keywords,
          pass_score: passScore,
          subtitle: formSubtitle.trim(),
          description: formDescription.trim(),
          video_ids: formVideoIds,
          intro_video_id: formIntroId,
        });
      } else {
        await apiService.createPathSection({
          name: formName.trim(),
          category_id: formCategoryId,
          order: sections.length,
          keywords,
          pass_score: passScore,
          subtitle: formSubtitle.trim(),
          description: formDescription.trim(),
          video_ids: formVideoIds,
          intro_video_id: formIntroId,
        });
      }
      setModalVisible(false);
      await loadData();
    } catch (e) {
      Alert.alert('Error', 'No se pudo guardar la sección');
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = (section: Section) => {
    const doDelete = async () => {
      try {
        await apiService.deletePathSection(section.id);
        await loadData();
      } catch (e) {
        Alert.alert('Error', 'No se pudo eliminar');
      }
    };
    if (Platform.OS === 'web') {
      if (window.confirm(`¿Eliminar la sección "${section.name}"?`)) doDelete();
    } else {
      Alert.alert('Eliminar Sección', `¿Eliminar "${section.name}"?`, [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Eliminar', style: 'destructive', onPress: doDelete },
      ]);
    }
  };

  const generateQuestions = async (section: Section) => {
    if (!section.keywords?.length) {
      Alert.alert('Sin palabras clave', 'Agrega palabras clave a la sección primero (editar).');
      return;
    }
    setGeneratingId(section.id);
    try {
      await apiService.generateSectionQuestions(section.id);
      await loadData();
      setExpandedId(section.id);
    } catch (e) {
      Alert.alert('Error', 'No se pudieron generar las preguntas');
    } finally {
      setGeneratingId(null);
    }
  };

  const applyTemplate = (t: typeof PATH_TEMPLATE[number]) => {
    setFormName(t.name);
    setFormSubtitle(t.subtitle);
    setFormDescription(t.description);
    setFormKeywords(t.keywords.join(', '));
  };

  const generatePhrases = async (section: Section) => {
    if (!section.keywords?.length) {
      Alert.alert('Sin palabras clave', 'Agrega palabras clave a la sección primero (editar).');
      return;
    }
    setGeneratingPhrasesId(section.id);
    try {
      await apiService.generateSectionPhrases(section.id);
      await loadData();
      setPhrasesId(section.id);
    } catch (e) {
      Alert.alert('Error', 'No se pudieron generar las frases');
    } finally {
      setGeneratingPhrasesId(null);
    }
  };

  const updatePhrase = (section: Section, pId: string, field: 'en' | 'es' | 'atc' | 'pilot', value: string) => {
    setSections(prev => prev.map(s => s.id !== section.id ? s : {
      ...s,
      phrases: (s.phrases || []).map(p => p.id === pId ? { ...p, [field]: value } : p),
    }));
  };

  const removePhrase = (section: Section, pId: string) => {
    setSections(prev => prev.map(s => s.id !== section.id ? s : {
      ...s,
      phrases: (s.phrases || []).filter(p => p.id !== pId),
    }));
  };

  const savePhrases = async (section: Section) => {
    const current = sections.find(s => s.id === section.id);
    if (!current) return;
    setSaving(true);
    try {
      await apiService.updatePathSection(section.id, { phrases: current.phrases || [] });
      Alert.alert('Guardado', 'Frases actualizadas');
    } catch (e) {
      Alert.alert('Error', 'No se pudieron guardar las frases');
    } finally {
      setSaving(false);
    }
  };

  const updateQuestion = (section: Section, qId: string, field: 'question' | 'expected_answer', value: string) => {
    setSections(prev => prev.map(s => {
      if (s.id !== section.id) return s;
      return {
        ...s,
        written_questions: s.written_questions.map(q =>
          q.id === qId ? { ...q, [field]: value } : q
        ),
      };
    }));
  };

  const saveQuestions = async (section: Section) => {
    const current = sections.find(s => s.id === section.id);
    if (!current) return;
    setSaving(true);
    try {
      await apiService.updatePathSection(section.id, { written_questions: current.written_questions });
      Alert.alert('Guardado', 'Preguntas actualizadas');
    } catch (e) {
      Alert.alert('Error', 'No se pudieron guardar las preguntas');
    } finally {
      setSaving(false);
    }
  };

  const moveSection = async (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= sections.length) return;
    const reordered = [...sections];
    [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
    setSections(reordered);
    try {
      await Promise.all(
        reordered.map((s, i) => apiService.updatePathSection(s.id, { order: i }))
      );
    } catch (e) {
      loadData();
    }
  };

  const categoryName = (id: string) => categories.find(c => c.id === id)?.name || '—';

  const toggleVideo = (id: string) => {
    setFormVideoIds(prev => prev.includes(id) ? prev.filter(v => v !== id) : [...prev, id]);
  };

  const moveVideo = (id: string, direction: -1 | 1) => {
    setFormVideoIds(prev => {
      const i = prev.indexOf(id);
      const j = i + direction;
      if (i < 0 || j < 0 || j >= prev.length) return prev;
      const next = [...prev];
      [next[i], next[j]] = [next[j], next[i]];
      return next;
    });
  };

  const videoTags = (v: any) => {
    const tags: string[] = v.categories?.length ? v.categories : (v.category ? [v.category] : []);
    return tags.join(' · ') || 'Sin categoría';
  };

  // Picked videos first (in level order), then the rest: same-category ones before others
  const formCategoryName = categoryName(formCategoryId);
  const q = videoSearch.trim().toLowerCase();
  const pickedVideos = formVideoIds.map(id => allVideos.find(v => v.id === id)).filter(Boolean);
  const introVideo = formIntroId ? allVideos.find(v => v.id === formIntroId) : null;
  const pickIntro = (id: string) => {
    setFormIntroId(id);
    setFormVideoIds(prev => prev.filter(v => v !== id));
    setIntroPickerOpen(false);
  };
  const otherVideos = allVideos
    .filter(v => !formVideoIds.includes(v.id) && v.id !== formIntroId)
    .filter(v => !q || (v.title || '').toLowerCase().includes(q) || videoTags(v).toLowerCase().includes(q))
    .sort((a, b) => {
      const inCat = (v: any) => (v.category === formCategoryName || (v.categories || []).includes(formCategoryName)) ? 0 : 1;
      return inCat(a) - inCat(b);
    });

  const videosLabel = (section: Section) => {
    const n = section.video_ids?.length || 0;
    const vids = n > 0 ? `${n} video${n === 1 ? '' : 's'} elegido${n === 1 ? '' : 's'}` : 'videos por categoría';
    return section.intro_video_id ? `con clase · ${vids}` : vids;
  };

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#FF9800" />
      </View>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom']}>
      <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 100 }}>
        <Text style={styles.intro}>
          Crea los niveles que los alumnos desbloquean en orden. Cada nivel requiere completar
          sus videos y aprobar las evaluaciones escrita y de audio. Genera las frases clave con IA
          para el vocabulario y la práctica de escucha.
        </Text>

        {sections.length === 0 && (
          <View style={styles.emptyBox}>
            <Ionicons name="map-outline" size={48} color="#444" />
            <Text style={styles.emptyText}>No hay secciones creadas</Text>
          </View>
        )}

        {sections.map((section, index) => (
          <View key={section.id} style={styles.sectionCard}>
            <View style={styles.sectionHeader}>
              <View style={styles.orderCol}>
                <TouchableOpacity onPress={() => moveSection(index, -1)} style={styles.moveBtn}>
                  <Ionicons name="chevron-up" size={16} color="#888" />
                </TouchableOpacity>
                <Text style={styles.orderText}>{index + 1}</Text>
                <TouchableOpacity onPress={() => moveSection(index, 1)} style={styles.moveBtn}>
                  <Ionicons name="chevron-down" size={16} color="#888" />
                </TouchableOpacity>
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.sectionName}>{section.name}</Text>
                <Text style={styles.sectionMeta}>
                  {categoryName(section.category_id)} · Aprobar: {section.pass_score}% · {section.keywords?.length || 0} palabras clave · {section.phrases?.length || 0} frases · {videosLabel(section)}
                </Text>
                {!!section.subtitle && <Text style={styles.sectionMeta}>{section.subtitle}</Text>}
              </View>
              <TouchableOpacity style={styles.iconBtn} onPress={() => openEdit(section)}>
                <Ionicons name="pencil" size={18} color="#2196F3" />
              </TouchableOpacity>
              <TouchableOpacity style={styles.iconBtn} onPress={() => confirmDelete(section)}>
                <Ionicons name="trash" size={18} color="#F44336" />
              </TouchableOpacity>
            </View>

            <View style={styles.questionActions}>
              <TouchableOpacity
                style={styles.generateBtn}
                onPress={() => generateQuestions(section)}
                disabled={generatingId === section.id}
              >
                {generatingId === section.id ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <Ionicons name="sparkles" size={15} color="#fff" />
                )}
                <Text style={styles.generateBtnText}>
                  {section.written_questions?.length ? 'Regenerar preguntas (IA)' : 'Generar preguntas (IA)'}
                </Text>
              </TouchableOpacity>
              {section.written_questions?.length > 0 && (
                <TouchableOpacity
                  style={styles.expandBtn}
                  onPress={() => setExpandedId(expandedId === section.id ? null : section.id)}
                >
                  <Text style={styles.expandBtnText}>
                    {section.written_questions.length} preguntas
                  </Text>
                  <Ionicons
                    name={expandedId === section.id ? 'chevron-up' : 'chevron-down'}
                    size={14}
                    color="#FF9800"
                  />
                </TouchableOpacity>
              )}
            </View>

            {expandedId === section.id && section.written_questions?.length > 0 && (
              <View style={styles.questionsBox}>
                {section.written_questions.map((q, qIdx) => (
                  <View key={q.id} style={styles.questionItem}>
                    <Text style={styles.questionLabel}>Pregunta {qIdx + 1}</Text>
                    <TextInput
                      style={styles.questionInput}
                      value={q.question}
                      onChangeText={(t) => updateQuestion(section, q.id, 'question', t)}
                      multiline
                    />
                    <Text style={styles.questionLabel}>Respuesta esperada</Text>
                    <TextInput
                      style={styles.questionInput}
                      value={q.expected_answer}
                      onChangeText={(t) => updateQuestion(section, q.id, 'expected_answer', t)}
                      multiline
                    />
                  </View>
                ))}
                <TouchableOpacity
                  style={styles.saveQuestionsBtn}
                  onPress={() => saveQuestions(section)}
                  disabled={saving}
                >
                  {saving ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <Text style={styles.saveQuestionsBtnText}>Guardar preguntas</Text>
                  )}
                </TouchableOpacity>
              </View>
            )}

            <View style={styles.questionActions}>
              <TouchableOpacity
                style={[styles.generateBtn, { backgroundColor: '#B7791F' }]}
                onPress={() => generatePhrases(section)}
                disabled={generatingPhrasesId === section.id}
              >
                {generatingPhrasesId === section.id ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <Ionicons name="chatbubbles" size={15} color="#fff" />
                )}
                <Text style={styles.generateBtnText}>
                  {section.phrases?.length ? 'Regenerar frases (IA)' : 'Generar frases (IA)'}
                </Text>
              </TouchableOpacity>
              {(section.phrases?.length || 0) > 0 && (
                <TouchableOpacity
                  style={styles.expandBtn}
                  onPress={() => setPhrasesId(phrasesId === section.id ? null : section.id)}
                >
                  <Text style={styles.expandBtnText}>{section.phrases!.length} frases</Text>
                  <Ionicons name={phrasesId === section.id ? 'chevron-up' : 'chevron-down'} size={14} color="#FF9800" />
                </TouchableOpacity>
              )}
            </View>

            {phrasesId === section.id && (section.phrases?.length || 0) > 0 && (
              <View style={styles.questionsBox}>
                {section.phrases!.map((ph, pIdx) => (
                  <View key={ph.id} style={styles.questionItem}>
                    <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
                      <Text style={styles.questionLabel}>Frase {pIdx + 1} · {ph.facility}</Text>
                      <TouchableOpacity onPress={() => removePhrase(section, ph.id)} style={{ padding: 6 }}>
                        <Ionicons name="close-circle" size={18} color="#F44336" />
                      </TouchableOpacity>
                    </View>
                    <TextInput style={styles.questionInput} value={ph.en} onChangeText={(t) => updatePhrase(section, ph.id, 'en', t)} multiline />
                    <Text style={styles.questionLabel}>Significado (español)</Text>
                    <TextInput style={styles.questionInput} value={ph.es} onChangeText={(t) => updatePhrase(section, ph.id, 'es', t)} multiline />
                    <Text style={styles.questionLabel}>Ejemplo ATC</Text>
                    <TextInput style={styles.questionInput} value={ph.atc} onChangeText={(t) => updatePhrase(section, ph.id, 'atc', t)} multiline />
                    <Text style={styles.questionLabel}>Respuesta del piloto</Text>
                    <TextInput style={styles.questionInput} value={ph.pilot} onChangeText={(t) => updatePhrase(section, ph.id, 'pilot', t)} multiline />
                  </View>
                ))}
                <TouchableOpacity style={styles.saveQuestionsBtn} onPress={() => savePhrases(section)} disabled={saving}>
                  {saving ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.saveQuestionsBtnText}>Guardar frases</Text>}
                </TouchableOpacity>
              </View>
            )}
          </View>
        ))}
      </ScrollView>

      <TouchableOpacity style={styles.fab} onPress={openCreate}>
        <Ionicons name="add" size={28} color="#fff" />
      </TouchableOpacity>

      {/* Create/Edit Modal */}
      <Modal visible={modalVisible} transparent animationType="fade" onRequestClose={() => setModalVisible(false)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>
              {editingSection ? 'Editar Sección' : 'Nueva Sección'}
            </Text>
            <ScrollView>
              <Text style={styles.fieldLabel}>Plantilla (opcional): rellena los campos</Text>
              <View style={styles.categoryPicker}>
                {PATH_TEMPLATE.map((t, i) => (
                  <TouchableOpacity
                    key={t.name}
                    style={[styles.categoryOption, formName === t.name && styles.categoryOptionActive]}
                    onPress={() => applyTemplate(t)}
                  >
                    <Text style={[styles.categoryOptionText, formName === t.name && { color: '#fff' }]}>{i + 1}. {t.name}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <Text style={styles.fieldLabel}>Nombre</Text>
              <TextInput
                style={styles.fieldInput}
                value={formName}
                onChangeText={setFormName}
                placeholder="Ej: Nivel 1 - Ground Operations"
                placeholderTextColor="#555"
              />
              <Text style={styles.fieldLabel}>Subtítulo (línea corta en la ruta)</Text>
              <TextInput
                style={styles.fieldInput}
                value={formSubtitle}
                onChangeText={setFormSubtitle}
                placeholder="Taxi via, hold short, cross, follow"
                placeholderTextColor="#555"
              />
              <Text style={styles.fieldLabel}>Objetivo del nivel</Text>
              <TextInput
                style={[styles.fieldInput, { minHeight: 60 }]}
                value={formDescription}
                onChangeText={setFormDescription}
                placeholder="Entiende y lee de vuelta las instrucciones de Ground..."
                placeholderTextColor="#555"
                multiline
              />
              <Text style={styles.fieldLabel}>Categoría de videos</Text>
              <View style={styles.categoryPicker}>
                {categories.map(c => (
                  <TouchableOpacity
                    key={c.id}
                    style={[styles.categoryOption, formCategoryId === c.id && styles.categoryOptionActive]}
                    onPress={() => setFormCategoryId(c.id)}
                  >
                    <Text style={[styles.categoryOptionText, formCategoryId === c.id && { color: '#fff' }]}>
                      {c.name}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
              <Text style={styles.fieldLabel}>Video de clase (opcional)</Text>
              <Text style={styles.videoHint}>
                La explicación del nivel. El alumno la ve primero, a pantalla completa, en el paso "Clase". No sale en la lista general de videos.
              </Text>
              {introVideo ? (
                <View style={[styles.videoRow, styles.videoRowPicked]}>
                  <Ionicons name="school-outline" size={18} color="#FF9800" />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.videoTitle} numberOfLines={1}>{introVideo.title}</Text>
                    <Text style={styles.videoTags} numberOfLines={1}>{videoTags(introVideo)}</Text>
                  </View>
                  <TouchableOpacity onPress={() => setFormIntroId('')} style={styles.videoIconBtn}>
                    <Ionicons name="close-circle" size={18} color="#F44336" />
                  </TouchableOpacity>
                </View>
              ) : (
                <TouchableOpacity style={styles.videoRow} onPress={() => setIntroPickerOpen(!introPickerOpen)}>
                  <Ionicons name="school-outline" size={18} color="#888" />
                  <Text style={[styles.videoTitle, { flex: 1, color: '#aaa' }]}>
                    {formIntroId ? 'El video elegido ya no existe' : 'Elegir video de clase'}
                  </Text>
                  <Ionicons name={introPickerOpen ? 'chevron-up' : 'chevron-down'} size={16} color="#888" />
                </TouchableOpacity>
              )}
              {introPickerOpen && !introVideo && allVideos.map((v: any) => (
                <TouchableOpacity key={v.id} style={[styles.videoRow, { marginLeft: 16 }]} onPress={() => pickIntro(v.id)}>
                  <Ionicons name="radio-button-off" size={16} color="#FF9800" />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.videoTitle} numberOfLines={1}>{v.title}</Text>
                    <Text style={styles.videoTags} numberOfLines={1}>{videoTags(v)}</Text>
                  </View>
                </TouchableOpacity>
              ))}
              <Text style={styles.fieldLabel}>Videos del nivel</Text>
              <Text style={styles.videoHint}>
                Toca para añadir o quitar. Se muestran en este orden. Si no eliges ninguno, el nivel usa todos los videos publicados de la categoría.
              </Text>
              {pickedVideos.map((v: any, i: number) => (
                <View key={v.id} style={[styles.videoRow, styles.videoRowPicked]}>
                  <Text style={styles.videoNum}>{i + 1}</Text>
                  <TouchableOpacity style={{ flex: 1 }} onPress={() => toggleVideo(v.id)}>
                    <Text style={styles.videoTitle} numberOfLines={1}>{v.title}</Text>
                    <Text style={styles.videoTags} numberOfLines={1}>
                      {videoTags(v)}{v.is_published === false ? ' · No publicado' : ''}
                    </Text>
                  </TouchableOpacity>
                  <TouchableOpacity onPress={() => moveVideo(v.id, -1)} style={styles.videoIconBtn}>
                    <Ionicons name="chevron-up" size={16} color="#888" />
                  </TouchableOpacity>
                  <TouchableOpacity onPress={() => moveVideo(v.id, 1)} style={styles.videoIconBtn}>
                    <Ionicons name="chevron-down" size={16} color="#888" />
                  </TouchableOpacity>
                  <TouchableOpacity onPress={() => toggleVideo(v.id)} style={styles.videoIconBtn}>
                    <Ionicons name="close-circle" size={18} color="#F44336" />
                  </TouchableOpacity>
                </View>
              ))}
              {allVideos.length > 5 && (
                <TextInput
                  style={[styles.fieldInput, { marginTop: 6 }]}
                  value={videoSearch}
                  onChangeText={setVideoSearch}
                  placeholder="Buscar video..."
                  placeholderTextColor="#555"
                />
              )}
              {otherVideos.map((v: any) => (
                <TouchableOpacity key={v.id} style={styles.videoRow} onPress={() => toggleVideo(v.id)}>
                  <Ionicons name="add-circle-outline" size={18} color="#FF9800" />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.videoTitle} numberOfLines={1}>{v.title}</Text>
                    <Text style={styles.videoTags} numberOfLines={1}>
                      {videoTags(v)}{v.is_published === false ? ' · No publicado' : ''}
                    </Text>
                  </View>
                </TouchableOpacity>
              ))}
              {allVideos.length === 0 && <Text style={styles.videoHint}>No hay videos subidos.</Text>}
              <Text style={styles.fieldLabel}>Palabras clave (separadas por coma)</Text>
              <TextInput
                style={[styles.fieldInput, { minHeight: 60 }]}
                value={formKeywords}
                onChangeText={setFormKeywords}
                placeholder="cleared for takeoff, hold short, taxi via..."
                placeholderTextColor="#555"
                multiline
              />
              <Text style={styles.fieldLabel}>Puntaje mínimo para aprobar (%)</Text>
              <TextInput
                style={styles.fieldInput}
                value={formPassScore}
                onChangeText={setFormPassScore}
                keyboardType="number-pad"
                maxLength={3}
              />
            </ScrollView>
            <View style={styles.modalActions}>
              <TouchableOpacity style={styles.cancelBtn} onPress={() => setModalVisible(false)}>
                <Text style={styles.cancelBtnText}>Cancelar</Text>
              </TouchableOpacity>
              <TouchableOpacity style={styles.saveBtn} onPress={saveSection} disabled={saving}>
                {saving ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <Text style={styles.saveBtnText}>Guardar</Text>
                )}
              </TouchableOpacity>
            </View>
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
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#121212',
  },
  content: {
    flex: 1,
    padding: 16,
  },
  intro: {
    color: '#888',
    fontSize: 13,
    lineHeight: 19,
    marginBottom: 16,
  },
  emptyBox: {
    alignItems: 'center',
    padding: 40,
    gap: 12,
  },
  emptyText: {
    color: '#666',
    fontSize: 15,
  },
  sectionCard: {
    backgroundColor: '#1E1E1E',
    borderRadius: 12,
    padding: 14,
    marginBottom: 14,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  orderCol: {
    alignItems: 'center',
  },
  moveBtn: {
    padding: 2,
  },
  orderText: {
    color: '#FF9800',
    fontSize: 15,
    fontWeight: '700',
  },
  sectionName: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '600',
  },
  sectionMeta: {
    color: '#888',
    fontSize: 12,
    marginTop: 2,
  },
  iconBtn: {
    padding: 8,
  },
  questionActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    marginTop: 12,
  },
  generateBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#9C27B0',
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: 8,
    minHeight: 40,
  },
  generateBtnText: {
    color: '#fff',
    fontSize: 12,
    fontWeight: '600',
  },
  expandBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    padding: 8,
  },
  expandBtnText: {
    color: '#FF9800',
    fontSize: 12,
    fontWeight: '600',
  },
  questionsBox: {
    marginTop: 12,
    borderTopWidth: 1,
    borderTopColor: '#2A2A2A',
    paddingTop: 12,
  },
  questionItem: {
    marginBottom: 14,
  },
  questionLabel: {
    color: '#888',
    fontSize: 11,
    marginBottom: 4,
    marginTop: 6,
  },
  questionInput: {
    backgroundColor: '#2A2A2A',
    borderRadius: 8,
    padding: 10,
    color: '#fff',
    fontSize: 13,
    minHeight: 44,
    textAlignVertical: 'top',
  },
  saveQuestionsBtn: {
    backgroundColor: '#4CAF50',
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: 'center',
    minHeight: 44,
    justifyContent: 'center',
  },
  saveQuestionsBtnText: {
    color: '#fff',
    fontSize: 13,
    fontWeight: '600',
  },
  fab: {
    position: 'absolute',
    right: 20,
    bottom: 24,
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: '#FF9800',
    justifyContent: 'center',
    alignItems: 'center',
    elevation: 6,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.8)',
    justifyContent: 'center',
    padding: 20,
  },
  modalContent: {
    backgroundColor: '#1E1E1E',
    borderRadius: 16,
    padding: 20,
    maxHeight: '85%',
  },
  modalTitle: {
    color: '#fff',
    fontSize: 18,
    fontWeight: '700',
    marginBottom: 16,
  },
  fieldLabel: {
    color: '#888',
    fontSize: 12,
    marginBottom: 6,
    marginTop: 10,
  },
  fieldInput: {
    backgroundColor: '#2A2A2A',
    borderRadius: 10,
    padding: 12,
    color: '#fff',
    fontSize: 14,
  },
  videoHint: {
    color: '#666',
    fontSize: 12,
    marginBottom: 6,
  },
  videoRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#2A2A2A',
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 8,
    marginBottom: 6,
  },
  videoRowPicked: {
    borderWidth: 1,
    borderColor: '#FF9800',
  },
  videoNum: {
    color: '#FF9800',
    fontWeight: '700',
    fontSize: 13,
    width: 18,
    textAlign: 'center',
  },
  videoTitle: {
    color: '#fff',
    fontSize: 13,
  },
  videoTags: {
    color: '#777',
    fontSize: 11,
    marginTop: 2,
  },
  videoIconBtn: {
    padding: 4,
  },
  categoryPicker: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  categoryOption: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
    backgroundColor: '#2A2A2A',
  },
  categoryOptionActive: {
    backgroundColor: '#FF9800',
  },
  categoryOptionText: {
    color: '#888',
    fontSize: 13,
  },
  modalActions: {
    flexDirection: 'row',
    gap: 12,
    marginTop: 20,
  },
  cancelBtn: {
    flex: 1,
    padding: 13,
    borderRadius: 10,
    backgroundColor: '#2A2A2A',
    alignItems: 'center',
    minHeight: 46,
    justifyContent: 'center',
  },
  cancelBtnText: {
    color: '#888',
    fontSize: 14,
    fontWeight: '600',
  },
  saveBtn: {
    flex: 1,
    padding: 13,
    borderRadius: 10,
    backgroundColor: '#FF9800',
    alignItems: 'center',
    minHeight: 46,
    justifyContent: 'center',
  },
  saveBtnText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '700',
  },
});
