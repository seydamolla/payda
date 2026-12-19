import { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import { File } from 'expo-file-system';
import * as ImagePicker from 'expo-image-picker';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import type { RootStackParamList } from '../../app/navigation/types';
import { useProjectWorkflow } from '../../app/providers/ProjectWorkflowContext';
import { colors, radius, spacing } from '../../core/theme/tokens';
import {
  estimatePdfPageCountFromBytes,
  MAX_PAGES_PER_SELECTION,
  validateSingleSourceFile,
} from '../../core/validation/fileLimits';
import { findForbiddenTerms } from '../../core/validation/terminologyGuard';
import type { Block } from '../../domain/models';
import { ScreenContainer } from '../../shared/components/ScreenContainer';
import { WorkshopStepKey } from '../../shared/components/StepProgressBar';
import { EditedImageResult, ImageEditorModal } from './ImageEditorModal';

type Props = NativeStackScreenProps<RootStackParamList, 'Sources'>;

export function SourcesScreen({ navigation }: Props) {
  const { project, isLoading, addTextSource, uploadFileSource, saveSourceBlocks } =
    useProjectWorkflow();

  const [pastedText, setPastedText] = useState('');
  const [localError, setLocalError] = useState<string | null>(null);
  const [editingImage, setEditingImage] = useState<{
    uri: string;
    name: string;
    mimeType: string;
    width: number;
    height: number;
    sizeBytes?: number;
  } | null>(null);

  const [editableBlocksBySource, setEditableBlocksBySource] = useState<Record<string, Block[]>>({});

  useEffect(() => {
    if (!project) return;
    const mapped: Record<string, Block[]> = {};
    for (const src of project.sources) {
      mapped[src.id] = src.blocks.map((b) => ({ ...b }));
    }
    setEditableBlocksBySource(mapped);
  }, [project]);

  const handleNavigateStep = (step: WorkshopStepKey) => {
    navigation.navigate(step);
  };

  if (!project) {
    return (
      <ScreenContainer currentStep="Sources" onNavigateStep={handleNavigateStep}>
        <View style={styles.card}>
          <Text style={styles.title}>Önce Çalışma Oluşturun</Text>
          <Text style={styles.subtitle}>
            Kaynak ekleyebilmek için 1. adımda bir çalışma başlatmanız gerekir.
          </Text>
          <TouchableOpacity
            style={styles.primaryBtn}
            onPress={() => navigation.navigate('NewProject')}
          >
            <Text style={styles.primaryBtnText}>1. Adıma Dön</Text>
          </TouchableOpacity>
        </View>
      </ScreenContainer>
    );
  }

  const handleAddText = async () => {
    const trimmed = pastedText.trim();
    if (!trimmed) {
      setLocalError('Yapıştırılan metin boş olamaz.');
      return;
    }
    const forbidden = findForbiddenTerms(trimmed);
    if (forbidden.length > 0) {
      setLocalError(
        `Kaynak metinde yasaklı ifade tespit edildi (${forbidden.join(', ')}). Lütfen temizleyin.`
      );
      return;
    }
    setLocalError(null);
    const ok = await addTextSource(trimmed);
    if (ok) {
      setPastedText('');
    }
  };

  const openImageSource = async (useCamera: boolean) => {
    setLocalError(null);
    const permission = useCamera
      ? await ImagePicker.requestCameraPermissionsAsync()
      : await ImagePicker.requestMediaLibraryPermissionsAsync();

    if (!permission.granted) {
      setLocalError(
        useCamera
          ? 'Kamera izni verilmediği için fotoğraf çekilemiyor.'
          : 'Galeri erişim izni verilmedi.'
      );
      return;
    }

    const result = useCamera
      ? await ImagePicker.launchCameraAsync({ mediaTypes: ['images'], quality: 0.9 })
      : await ImagePicker.launchImageLibraryAsync({
          mediaTypes: ['images'],
          allowsMultipleSelection: false,
          quality: 0.9,
        });

    if (result.canceled || !result.assets[0]) return;
    const asset = result.assets[0];
    const name = asset.fileName ?? `kaynak-${Date.now()}.jpg`;

    const check = validateSingleSourceFile({
      uri: asset.uri,
      name,
      mimeType: asset.mimeType ?? 'image/jpeg',
      sizeBytes: asset.fileSize,
      pageCount: 1,
    });

    if (!check.valid || !check.normalizedMime) {
      setLocalError(check.errorMessage ?? 'Görsel doğrulanamadı.');
      return;
    }

    setEditingImage({
      uri: asset.uri,
      name,
      mimeType: check.normalizedMime,
      width: asset.width,
      height: asset.height,
      sizeBytes: asset.fileSize,
    });
  };

  const handleConfirmEditedImage = async (edited: EditedImageResult) => {
    if (!editingImage) return;
    const fileObj = new File(edited.uri);
    const fileSize = fileObj.exists ? fileObj.size : editingImage.sizeBytes;
    const check = validateSingleSourceFile({
      uri: edited.uri,
      name: editingImage.name,
      mimeType: 'image/jpeg',
      sizeBytes: fileSize,
      pageCount: 1,
    });

    if (!check.valid) {
      setEditingImage(null);
      setLocalError(check.errorMessage ?? 'Düzenlenen görsel 10 MB sınırını aşıyor.');
      return;
    }

    const targetName = editingImage.name.replace(/\.\w+$/, '.jpg');
    setEditingImage(null);
    await uploadFileSource({
      kind: 'image',
      uri: edited.uri,
      name: targetName,
      mime_type: 'image/jpeg',
      size_bytes: fileSize ?? undefined,
      page_count: 1,
      contrast_preset: edited.contrastPreset,
    });
  };

  const handlePickPdf = async () => {
    setLocalError(null);
    const picked = await DocumentPicker.getDocumentAsync({
      type: 'application/pdf',
      copyToCacheDirectory: true,
      multiple: false,
    });

    if (picked.canceled || !picked.assets[0]) return;
    const asset = picked.assets[0];

    let detectedPages: number | undefined;
    try {
      const pdfFile = new File(asset.uri);
      if (pdfFile.exists && (asset.size ?? pdfFile.size) <= 10 * 1024 * 1024) {
        const textContent = await pdfFile.text();
        detectedPages = estimatePdfPageCountFromBytes(textContent);
      }
    } catch {
      detectedPages = undefined;
    }

    const check = validateSingleSourceFile({
      uri: asset.uri,
      name: asset.name,
      mimeType: asset.mimeType ?? 'application/pdf',
      sizeBytes: asset.size,
      pageCount: detectedPages,
    });

    if (!check.valid) {
      setLocalError(check.errorMessage ?? 'PDF dosyası kurallara uymuyor.');
      return;
    }

    await uploadFileSource({
      kind: 'pdf',
      uri: asset.uri,
      name: asset.name,
      mime_type: 'application/pdf',
      size_bytes: asset.size,
      page_count: detectedPages ?? 1,
    });
  };

  const updateBlockField = (
    sourceId: string,
    blockId: string,
    patch: Partial<Block>
  ) => {
    setEditableBlocksBySource((prev) => ({
      ...prev,
      [sourceId]: (prev[sourceId] ?? []).map((blk) =>
        blk.id === blockId ? { ...blk, ...patch } : blk
      ),
    }));
  };

  const allBlocksConfirmed =
    project.sources.length > 0 &&
    project.sources.every((src) => {
      const list = editableBlocksBySource[src.id] ?? src.blocks;
      return list.some((b) => b.included && b.teacher_confirmed);
    });

  return (
    <ScreenContainer currentStep="Sources" onNavigateStep={handleNavigateStep}>
      <View style={styles.card}>
        <Text style={styles.title}>2. Kaynak Ekleme ve Doğrulama</Text>
        <Text style={styles.subtitle}>
          Metin yapıştırın veya JPG, PNG, WebP, PDF yükleyin. Sınırlar: en fazla 10 MB ve seçim başına en fazla {MAX_PAGES_PER_SELECTION} sayfa.
        </Text>

        <Text style={styles.label}>Metin Yapıştır</Text>
        <TextInput
          style={styles.textArea}
          value={pastedText}
          onChangeText={setPastedText}
          multiline
          placeholder="Ders kitabından veya etkinlikten soruları/parçayı buraya yapıştırın (öğrenci adı olmadan)..."
          placeholderTextColor={colors.textMuted}
        />
        <TouchableOpacity
          style={styles.primaryBtn}
          onPress={() => void handleAddText()}
          disabled={isLoading}
        >
          <Text style={styles.primaryBtnText}>Metni Kaynak Olarak Ekle</Text>
        </TouchableOpacity>

        <View style={styles.uploadRow}>
          <TouchableOpacity
            style={styles.uploadBtn}
            onPress={() => void openImageSource(true)}
            disabled={isLoading}
          >
            <Text style={styles.uploadBtnText}>Kamera (Kırp/Düzenle)</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.uploadBtn}
            onPress={() => void openImageSource(false)}
            disabled={isLoading}
          >
            <Text style={styles.uploadBtnText}>Galeri (JPG/PNG/WebP)</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.uploadBtn}
            onPress={() => void handlePickPdf()}
            disabled={isLoading}
          >
            <Text style={styles.uploadBtnText}>PDF Seç (≤5 sf)</Text>
          </TouchableOpacity>
        </View>

        {localError ? <Text style={styles.errorText}>{localError}</Text> : null}
        {isLoading ? <ActivityIndicator style={styles.loader} color={colors.primary} /> : null}
      </View>

      {project.sources.map((src, sIdx) => {
        const blocks = editableBlocksBySource[src.id] ?? src.blocks;
        return (
          <View key={src.id} style={styles.card}>
            <Text style={styles.sectionTitle}>
              Kaynak #{sIdx + 1} ({src.kind.toUpperCase()}
              {src.filename ? ` • ${src.filename}` : ''})
            </Text>

            {blocks.map((blk) => (
              <View key={blk.id} style={styles.blockCard}>
                <View style={styles.blockHeader}>
                  <Text style={styles.blockMeta}>
                    Blok #{blk.order}
                    {blk.page_number ? ` • Sayfa ${blk.page_number}` : ''}
                  </Text>
                  <View style={styles.switchGroup}>
                    <Text style={styles.switchLabel}>Dahil</Text>
                    <Switch
                      value={blk.included}
                      onValueChange={(val) =>
                        updateBlockField(src.id, blk.id, { included: val })
                      }
                    />
                  </View>
                </View>

                <TextInput
                  style={styles.blockInput}
                  multiline
                  value={blk.text}
                  onChangeText={(text) =>
                    updateBlockField(src.id, blk.id, {
                      text,
                      teacher_confirmed: false,
                    })
                  }
                />

                <TouchableOpacity
                  style={[
                    styles.confirmToggle,
                    blk.teacher_confirmed && styles.confirmToggleActive,
                  ]}
                  onPress={() =>
                    updateBlockField(src.id, blk.id, {
                      teacher_confirmed: !blk.teacher_confirmed,
                    })
                  }
                >
                  <Text
                    style={[
                      styles.confirmToggleText,
                      blk.teacher_confirmed && styles.confirmToggleTextActive,
                    ]}
                  >
                    {blk.teacher_confirmed
                      ? '✓ Öğretmen Tarafından Onaylandı'
                      : 'Metni Kontrol Ettim, Onayla'}
                  </Text>
                </TouchableOpacity>
              </View>
            ))}

            <TouchableOpacity
              style={styles.saveBlocksBtn}
              onPress={() =>
                void saveSourceBlocks(
                  src.id,
                  blocks.map((b) => ({
                    id: b.id,
                    text: b.text,
                    order: b.order,
                    included: b.included,
                    teacher_confirmed: b.teacher_confirmed,
                  }))
                )
              }
              disabled={isLoading}
            >
              <Text style={styles.saveBlocksText}>Blok Değişikliklerini Sunucuya Kaydet</Text>
            </TouchableOpacity>
          </View>
        );
      })}

      <TouchableOpacity
        style={[styles.nextBtn, !allBlocksConfirmed && styles.nextBtnMuted]}
        onPress={() => navigation.navigate('GoalsSupports')}
      >
        <Text style={styles.nextBtnText}>
          {allBlocksConfirmed
            ? '3. Adıma Geç: Hedef ve Destek Tercihleri'
            : 'Devam Et (En az bir bloğu onaylamanız önerilir)'}
        </Text>
      </TouchableOpacity>

      <ImageEditorModal
        visible={Boolean(editingImage)}
        imageUri={editingImage?.uri ?? null}
        initialWidth={editingImage?.width ?? 1000}
        initialHeight={editingImage?.height ?? 1000}
        onCancel={() => setEditingImage(null)}
        onConfirm={(edited) => void handleConfirmEditedImage(edited)}
      />
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.lg,
    marginBottom: spacing.lg,
  },
  title: {
    fontSize: 19,
    fontWeight: '700',
    color: colors.text,
  },
  subtitle: {
    fontSize: 13,
    color: colors.textMuted,
    marginTop: 4,
    lineHeight: 18,
  },
  label: {
    fontSize: 13,
    fontWeight: '600',
    color: colors.text,
    marginTop: spacing.md,
    marginBottom: spacing.xs,
  },
  textArea: {
    minHeight: 100,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.background,
    padding: spacing.md,
    textAlignVertical: 'top',
    fontSize: 14,
    color: colors.text,
  },
  primaryBtn: {
    backgroundColor: colors.primary,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    alignItems: 'center',
    marginTop: spacing.md,
  },
  primaryBtnText: {
    color: '#FFFFFF',
    fontWeight: '700',
    fontSize: 14,
  },
  uploadRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginTop: spacing.md,
  },
  uploadBtn: {
    flexGrow: 1,
    backgroundColor: colors.surfaceAlt,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm + 2,
    paddingHorizontal: spacing.sm,
    alignItems: 'center',
  },
  uploadBtnText: {
    color: colors.primary,
    fontWeight: '700',
    fontSize: 12,
  },
  errorText: {
    color: colors.errorText,
    fontSize: 12,
    fontWeight: '600',
    marginTop: spacing.md,
  },
  loader: {
    marginTop: spacing.md,
  },
  sectionTitle: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.text,
    marginBottom: spacing.md,
  },
  blockCard: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    backgroundColor: colors.background,
    marginBottom: spacing.md,
  },
  blockHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.sm,
  },
  blockMeta: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.textMuted,
  },
  switchGroup: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
  },
  switchLabel: {
    fontSize: 12,
    color: colors.text,
  },
  blockInput: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
    padding: spacing.sm,
    fontSize: 13,
    color: colors.text,
    minHeight: 72,
    textAlignVertical: 'top',
  },
  confirmToggle: {
    marginTop: spacing.sm,
    borderRadius: radius.sm,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    paddingVertical: spacing.sm,
    alignItems: 'center',
  },
  confirmToggleActive: {
    backgroundColor: colors.accentLight,
    borderColor: colors.accent,
  },
  confirmToggleText: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.text,
  },
  confirmToggleTextActive: {
    color: colors.accent,
    fontWeight: '700',
  },
  saveBlocksBtn: {
    backgroundColor: colors.accent,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    alignItems: 'center',
  },
  saveBlocksText: {
    color: '#FFFFFF',
    fontWeight: '700',
    fontSize: 13,
  },
  nextBtn: {
    backgroundColor: colors.primary,
    borderRadius: radius.md,
    paddingVertical: spacing.md + 2,
    alignItems: 'center',
  },
  nextBtnMuted: {
    backgroundColor: colors.textMuted,
  },
  nextBtnText: {
    color: '#FFFFFF',
    fontWeight: '700',
    fontSize: 14,
  },
});
