import React, { useState } from 'react';
import {
  ActivityIndicator,
  StyleSheet,
  Switch,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { File, Paths } from 'expo-file-system';
import * as Sharing from 'expo-sharing';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import type { RootStackParamList } from '../../app/navigation/types';
import { useProjectWorkflow } from '../../app/providers/ProjectWorkflowContext';
import { colors, radius, spacing } from '../../core/theme/tokens';
import type { ExportArtifact, ExportKind, VariantKind } from '../../domain/models';
import { ScreenContainer } from '../../shared/components/ScreenContainer';
import { WorkshopStepKey } from '../../shared/components/StepProgressBar';

type Props = NativeStackScreenProps<RootStackParamList, 'Export'>;

const EXPORT_TABS: { kind: ExportKind; title: string; subtitle: string }[] = [
  {
    kind: 'student_pdf',
    title: 'Öğrenci PDF',
    subtitle: 'Sadece öğrenci çalışma kağıdıdır; cevap anahtarı içermez.',
  },
  {
    kind: 'board',
    title: 'Tahta Görünümü',
    subtitle: 'Sınıf tahtasına yansıtma görünümü; cevap anahtarı içermez.',
  },
  {
    kind: 'teacher_key',
    title: 'Cevap Anahtarı',
    subtitle: 'Yalnızca öğretmene özel ayrı dosya ve görünümdür.',
  },
];

export function ExportScreen({ navigation }: Props) {
  const { project, exportsHistory, isLoading, createExport } = useProjectWorkflow();

  const [activeExportKind, setActiveExportKind] = useState<ExportKind>('student_pdf');
  const [selectedVariantForStudent, setSelectedVariantForStudent] =
    useState<VariantKind>('standard');
  const [standardCopies, setStandardCopies] = useState(20);
  const [supportedCopies, setSupportedCopies] = useState(4);
  const [previewConfirmed, setPreviewConfirmed] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const handleNavigateStep = (step: WorkshopStepKey) => {
    navigation.navigate(step);
  };

  if (!project) {
    return (
      <ScreenContainer currentStep="Export" onNavigateStep={handleNavigateStep}>
        <View style={styles.card}>
          <Text style={styles.title}>Çalışma Bulunamadı</Text>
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

  const standardPages =
    project.current_revision?.variants.find((v) => v.kind === 'standard')?.estimated_pages ?? 1;
  const supportedPages =
    project.current_revision?.variants.find((v) => v.kind === 'supported')?.estimated_pages ?? 1;
  const totalPagesToPrint = standardCopies * standardPages + supportedCopies * supportedPages;

  const adjustCopies = (
    setter: React.Dispatch<React.SetStateAction<number>>,
    delta: number
  ) => {
    setter((prev) => Math.max(0, Math.min(100, prev + delta)));
  };

  const handleGenerateExport = async () => {
    if (!previewConfirmed) {
      setLocalError('Çıktı oluşturmadan önce baskı önizleme onayını işaretlemelisiniz.');
      return;
    }
    setLocalError(null);
    const copyCount =
      activeExportKind === 'student_pdf'
        ? selectedVariantForStudent === 'standard'
          ? standardCopies
          : supportedCopies
        : 1;

    await createExport({
      kind: activeExportKind,
      variant_kind:
        activeExportKind === 'student_pdf' ? selectedVariantForStudent : undefined,
      copy_count: copyCount,
      preview_confirmed: previewConfirmed,
    });
  };

  const handleDownloadAndShare = async (artifact: ExportArtifact) => {
    setLocalError(null);
    try {
      const targetFile = new File(Paths.cache, artifact.filename);
      const downloaded = await File.downloadFileAsync(artifact.download_url, targetFile, {
        idempotent: true,
      });
      const canShare = await Sharing.isAvailableAsync();
      if (canShare) {
        await Sharing.shareAsync(downloaded.uri);
      }
    } catch (err) {
      setLocalError(
        err instanceof Error
          ? `Dosya indirilemedi: ${err.message}`
          : 'Dosya indirilirken bir hata oluştu.'
      );
    }
  };

  // Strictly filter preview & history by activeExportKind so teacher_key, student_pdf, and board never mix.
  const isolatedArtifacts = exportsHistory.filter((a) => a.kind === activeExportKind);
  const previewItems =
    project.current_revision?.variants.find((v) => v.kind === selectedVariantForStudent)
      ?.items ?? [];

  return (
    <ScreenContainer currentStep="Export" onNavigateStep={handleNavigateStep}>
      <View style={styles.card}>
        <Text style={styles.title}>5. Çıktı Alma</Text>
        <Text style={styles.subtitle}>
          Kopya sayılarını belirleyin, baskı önizlemeyi onaylayın ve birbirinden tamamen ayrı çıktıları indirin.
        </Text>

        <View style={styles.copyRow}>
          <View style={styles.copyBox}>
            <Text style={styles.copyLabel}>Standart Kopya ({standardPages} sf)</Text>
            <View style={styles.stepper}>
              <TouchableOpacity
                style={styles.stepBtn}
                onPress={() => adjustCopies(setStandardCopies, -1)}
              >
                <Text style={styles.stepBtnText}>-</Text>
              </TouchableOpacity>
              <Text style={styles.copyVal}>{standardCopies}</Text>
              <TouchableOpacity
                style={styles.stepBtn}
                onPress={() => adjustCopies(setStandardCopies, 1)}
              >
                <Text style={styles.stepBtnText}>+</Text>
              </TouchableOpacity>
            </View>
          </View>

          <View style={styles.copyBox}>
            <Text style={styles.copyLabel}>Destekli Kopya ({supportedPages} sf)</Text>
            <View style={styles.stepper}>
              <TouchableOpacity
                style={styles.stepBtn}
                onPress={() => adjustCopies(setSupportedCopies, -1)}
              >
                <Text style={styles.stepBtnText}>-</Text>
              </TouchableOpacity>
              <Text style={styles.copyVal}>{supportedCopies}</Text>
              <TouchableOpacity
                style={styles.stepBtn}
                onPress={() => adjustCopies(setSupportedCopies, 1)}
              >
                <Text style={styles.stepBtnText}>+</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>

        <View style={styles.totalPagesBanner}>
          <Text style={styles.totalPagesText}>
            Toplam Basılacak Sayfa: {totalPagesToPrint} sayfa
          </Text>
        </View>

        <View style={styles.previewConfirmRow}>
          <Text style={styles.previewConfirmLabel}>
            Baskı önizlemeyi kontrol ettim, sayfa düzenini onaylıyorum
          </Text>
          <Switch value={previewConfirmed} onValueChange={setPreviewConfirmed} />
        </View>
      </View>

      <View style={styles.tabRow}>
        {EXPORT_TABS.map((tab) => (
          <TouchableOpacity
            key={tab.kind}
            style={[styles.tabBtn, activeExportKind === tab.kind && styles.tabBtnActive]}
            onPress={() => setActiveExportKind(tab.kind)}
          >
            <Text
              style={[
                styles.tabBtnText,
                activeExportKind === tab.kind && styles.tabBtnTextActive,
              ]}
            >
              {tab.title}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      {activeExportKind === 'student_pdf' ? (
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Öğrenci PDF Çıktısı (student_pdf)</Text>
          <Text style={styles.subtitle}>{EXPORT_TABS[0].subtitle}</Text>

          <View style={styles.variantToggleRow}>
            <TouchableOpacity
              style={[
                styles.variantChip,
                selectedVariantForStudent === 'standard' && styles.variantChipActive,
              ]}
              onPress={() => setSelectedVariantForStudent('standard')}
            >
              <Text
                style={[
                  styles.variantChipText,
                  selectedVariantForStudent === 'standard' && styles.variantChipTextActive,
                ]}
              >
                Standart Sürüm
              </Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={[
                styles.variantChip,
                selectedVariantForStudent === 'supported' && styles.variantChipActive,
              ]}
              onPress={() => setSelectedVariantForStudent('supported')}
            >
              <Text
                style={[
                  styles.variantChipText,
                  selectedVariantForStudent === 'supported' && styles.variantChipTextActive,
                ]}
              >
                Destekli Sürüm
              </Text>
            </TouchableOpacity>
          </View>

          <View style={styles.previewSheet}>
            <Text style={styles.previewSheetHeader}>
              Baskı Önizleme ({selectedVariantForStudent === 'standard' ? 'Standart' : 'Destekli'})
            </Text>
            {previewItems.map((item) => (
              <Text key={item.id} style={styles.previewLine}>
                {item.order}. {item.prompt}
              </Text>
            ))}
          </View>
        </View>
      ) : null}

      {activeExportKind === 'board' ? (
        <View style={[styles.card, styles.boardCard]}>
          <Text style={styles.boardTitle}>Tahta Görünümü (board)</Text>
          <Text style={styles.boardSubtitle}>{EXPORT_TABS[1].subtitle}</Text>
          {previewItems.map((item) => (
            <View key={item.id} style={styles.boardQuestion}>
              <Text style={styles.boardQuestionText}>
                {item.order}. {item.prompt}
              </Text>
            </View>
          ))}
        </View>
      ) : null}

      {activeExportKind === 'teacher_key' ? (
        <View style={[styles.card, styles.teacherKeyCard]}>
          <Text style={styles.teacherKeyTitle}>
            Öğretmen Cevap Anahtarı (teacher_key — Ayrı Dosya)
          </Text>
          <Text style={styles.subtitle}>{EXPORT_TABS[2].subtitle}</Text>
          {(project.current_revision?.variants[0]?.items ?? []).map((item) => (
            <View key={item.id} style={styles.keyRow}>
              <Text style={styles.keyNum}>Soru {item.order} Yanıtı:</Text>
              <Text style={styles.keyVal}>
                {item.teacher_answer || 'Cevap anahtarı sunucu PDF/çıktısında oluşturulacak.'}
              </Text>
            </View>
          ))}
        </View>
      ) : null}

      <View style={styles.card}>
        {localError ? <Text style={styles.errorText}>{localError}</Text> : null}

        <TouchableOpacity
          style={[
            styles.primaryBtn,
            (!previewConfirmed || isLoading) && styles.disabledBtn,
          ]}
          onPress={() => void handleGenerateExport()}
          disabled={!previewConfirmed || isLoading}
        >
          {isLoading ? (
            <ActivityIndicator color="#FFFFFF" />
          ) : (
            <Text style={styles.primaryBtnText}>
              Seçili Çıktıyı Oluştur ({activeExportKind})
            </Text>
          )}
        </TouchableOpacity>

        {isolatedArtifacts.map((artifact) => (
          <View key={artifact.id} style={styles.artifactRow}>
            <View style={styles.artifactInfo}>
              <Text style={styles.artifactName}>{artifact.filename}</Text>
              <Text style={styles.artifactMeta}>
                {artifact.kind} • {artifact.page_count} sayfa • rev {artifact.rev}
              </Text>
            </View>
            <TouchableOpacity
              style={styles.downloadBtn}
              onPress={() => void handleDownloadAndShare(artifact)}
            >
              <Text style={styles.downloadBtnText}>İndir / Paylaş</Text>
            </TouchableOpacity>
          </View>
        ))}
      </View>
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
  copyRow: {
    flexDirection: 'row',
    gap: spacing.md,
    marginTop: spacing.md,
  },
  copyBox: {
    flex: 1,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    backgroundColor: colors.background,
  },
  copyLabel: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.text,
    marginBottom: spacing.sm,
  },
  stepper: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  stepBtn: {
    width: 34,
    height: 34,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepBtnText: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.primary,
  },
  copyVal: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.text,
  },
  totalPagesBanner: {
    marginTop: spacing.md,
    backgroundColor: colors.primaryLight,
    borderRadius: radius.sm,
    padding: spacing.sm + 2,
    alignItems: 'center',
  },
  totalPagesText: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.primary,
  },
  previewConfirmRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: spacing.md,
    gap: spacing.sm,
  },
  previewConfirmLabel: {
    flex: 1,
    fontSize: 13,
    fontWeight: '600',
    color: colors.text,
  },
  tabRow: {
    flexDirection: 'row',
    gap: spacing.xs + 2,
    marginBottom: spacing.md,
  },
  tabBtn: {
    flex: 1,
    paddingVertical: spacing.sm + 2,
    borderRadius: radius.sm,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    alignItems: 'center',
  },
  tabBtnActive: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  tabBtnText: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.text,
  },
  tabBtnTextActive: {
    color: '#FFFFFF',
    fontWeight: '700',
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.text,
  },
  variantToggleRow: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginTop: spacing.md,
  },
  variantChip: {
    flex: 1,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm,
    alignItems: 'center',
    backgroundColor: colors.surfaceAlt,
  },
  variantChipActive: {
    backgroundColor: colors.accent,
    borderColor: colors.accent,
  },
  variantChipText: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.text,
  },
  variantChipTextActive: {
    color: '#FFFFFF',
    fontWeight: '700',
  },
  previewSheet: {
    marginTop: spacing.md,
    padding: spacing.md,
    borderRadius: radius.sm,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.background,
  },
  previewSheetHeader: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.textMuted,
    marginBottom: spacing.sm,
  },
  previewLine: {
    fontSize: 13,
    color: colors.text,
    marginBottom: spacing.xs + 2,
    lineHeight: 19,
  },
  boardCard: {
    backgroundColor: colors.boardBg,
    borderColor: colors.boardBg,
  },
  boardTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.boardText,
  },
  boardSubtitle: {
    fontSize: 12,
    color: '#CBD5E1',
    marginTop: 4,
    marginBottom: spacing.md,
  },
  boardQuestion: {
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: '#1E293B',
  },
  boardQuestionText: {
    fontSize: 15,
    color: colors.boardText,
    lineHeight: 22,
  },
  teacherKeyCard: {
    backgroundColor: colors.teacherKeyBg,
    borderColor: colors.teacherKeyBorder,
  },
  teacherKeyTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.warningText,
  },
  keyRow: {
    marginTop: spacing.sm,
    padding: spacing.sm,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.teacherKeyBorder,
  },
  keyNum: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.warningText,
  },
  keyVal: {
    fontSize: 13,
    color: colors.text,
    marginTop: 2,
  },
  errorText: {
    color: colors.errorText,
    fontSize: 12,
    fontWeight: '600',
    marginBottom: spacing.sm,
  },
  primaryBtn: {
    backgroundColor: colors.primary,
    borderRadius: radius.md,
    paddingVertical: spacing.md + 2,
    alignItems: 'center',
  },
  disabledBtn: {
    opacity: 0.5,
  },
  primaryBtnText: {
    color: '#FFFFFF',
    fontWeight: '700',
    fontSize: 14,
  },
  artifactRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: spacing.md,
    paddingTop: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  artifactInfo: {
    flex: 1,
    marginRight: spacing.sm,
  },
  artifactName: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.text,
  },
  artifactMeta: {
    fontSize: 11,
    color: colors.textMuted,
    marginTop: 2,
  },
  downloadBtn: {
    backgroundColor: colors.accent,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  downloadBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
});
