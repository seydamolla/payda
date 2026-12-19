import { validatedGoal } from '../../core/validation/learningGoal';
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
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import type { RootStackParamList } from '../../app/navigation/types';
import {
  DEFAULT_SUPPORT_CONFIG,
  useProjectWorkflow,
} from '../../app/providers/ProjectWorkflowContext';
import { colors, radius, spacing } from '../../core/theme/tokens';
import { findForbiddenTerms } from '../../core/validation/terminologyGuard';
import type { SupportOptionKey, VariantKind, VariantSupportConfig } from '../../domain/models';
import { ScreenContainer } from '../../shared/components/ScreenContainer';
import { WorkshopStepKey } from '../../shared/components/StepProgressBar';

type Props = NativeStackScreenProps<RootStackParamList, 'GoalsSupports'>;

const SUPPORT_OPTIONS: { key: SupportOptionKey; label: string; description: string }[] = [
  {
    key: 'short_sentences',
    label: 'Kısa cümle',
    description: 'Uzun ifadeleri sade, tek yargılı cümlelere böler.',
  },
  {
    key: 'wide_spacing',
    label: 'Geniş aralık',
    description: 'Satır ve soru arası boşlukları artırır.',
  },
  {
    key: 'step_by_step',
    label: 'İşlem basamakları',
    description: 'Çözüm sürecini numaralı adımlar halinde sunar.',
  },
  {
    key: 'hints',
    label: 'İpucu',
    description: 'Her sorunun altına yönlendirici kısa ipucu ekler.',
  },
  {
    key: 'glossary',
    label: 'Kavram sözlüğü',
    description: 'Metindeki temel terimler için mini sözlük oluşturur.',
  },
  {
    key: 'second_language',
    label: 'İkinci dil',
    description: 'Anahtar yönergeler için ikinci dil desteği ekler.',
  },
];

export function GoalsAndSupportsScreen({ navigation }: Props) {
  const { project, activeJob, isLoading, saveGoalsAndGenerate } = useProjectWorkflow();

  const [learningGoal, setLearningGoal] = useState(project?.learning_goal ?? '');
  const [activeVariantTab, setActiveVariantTab] = useState<VariantKind>('supported');
  const [supportPrefs, setSupportPrefs] = useState<Record<VariantKind, VariantSupportConfig>>(
    project?.support_preferences ?? DEFAULT_SUPPORT_CONFIG
  );
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (project) {
      setLearningGoal(project.learning_goal);
      setSupportPrefs(project.support_preferences ?? DEFAULT_SUPPORT_CONFIG);
    }
  }, [project]);

  const handleNavigateStep = (step: WorkshopStepKey) => {
    navigation.navigate(step);
  };

  if (!project) {
    return (
      <ScreenContainer currentStep="GoalsSupports" onNavigateStep={handleNavigateStep}>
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

  const toggleSupport = (variant: VariantKind, key: SupportOptionKey, value: boolean) => {
    setSupportPrefs((prev) => ({
      ...prev,
      [variant]: {
        ...prev[variant],
        [key]: value,
      },
    }));
  };

  const handleGenerate = async () => {
    const trimmedGoal = validatedGoal(learningGoal);
    if (!trimmedGoal) {
      setLocalError('Öğrenme hedefi 5 ile 800 karakter arasında olmalı.');
      return;
    }

    const forbidden = findForbiddenTerms(trimmedGoal);
    if (forbidden.length > 0) {
      setLocalError(
        `Hedef metninde yasaklı ifade kullanılamaz: ${forbidden.join(', ')}`
      );
      return;
    }

    setLocalError(null);
    const ok = await saveGoalsAndGenerate({
      learning_goal: trimmedGoal,
      support_preferences: supportPrefs,
    });
    if (ok) {
      navigation.navigate('Review');
    }
  };

  const currentVariantConfig = supportPrefs[activeVariantTab];

  return (
    <ScreenContainer currentStep="GoalsSupports" onNavigateStep={handleNavigateStep}>
      <View style={styles.card}>
        <Text style={styles.title}>3. Hedef ve Destek Tercihleri</Text>
        <Text style={styles.subtitle}>
          Öğrenme hedefini yazın ve Standart ile Destekli sürümler için destek seçeneklerini belirleyin.
        </Text>

        <Text style={styles.label}>Öğrenci sonunda ne yapabilmeli?</Text>
        <TextInput
          style={styles.textArea}
          value={learningGoal}
          onChangeText={setLearningGoal}
          multiline
          placeholder="Örn: Öğrenci, verilen kesir problemini modele dönüştürerek adım adım çözebilmeli."
          placeholderTextColor={colors.textMuted}
        />

        <Text style={styles.label}>Sürüm Bazlı Destek Seçimleri</Text>
        <View style={styles.tabRow}>
          <TouchableOpacity
            style={[styles.tabBtn, activeVariantTab === 'standard' && styles.tabBtnActive]}
            onPress={() => setActiveVariantTab('standard')}
          >
            <Text
              style={[
                styles.tabBtnText,
                activeVariantTab === 'standard' && styles.tabBtnTextActive,
              ]}
            >
              Standart Sürüm
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.tabBtn, activeVariantTab === 'supported' && styles.tabBtnActive]}
            onPress={() => setActiveVariantTab('supported')}
          >
            <Text
              style={[
                styles.tabBtnText,
                activeVariantTab === 'supported' && styles.tabBtnTextActive,
              ]}
            >
              Destekli Sürüm
            </Text>
          </TouchableOpacity>
        </View>

        {SUPPORT_OPTIONS.map((opt) => (
          <View key={opt.key} style={styles.optionRow}>
            <View style={styles.optionTextWrap}>
              <Text style={styles.optionTitle}>{opt.label}</Text>
              <Text style={styles.optionDesc}>{opt.description}</Text>
            </View>
            <Switch
              value={currentVariantConfig[opt.key]}
              onValueChange={(val) => toggleSupport(activeVariantTab, opt.key, val)}
            />
          </View>
        ))}

        {localError ? <Text style={styles.errorText}>{localError}</Text> : null}

        {activeJob && (activeJob.status === 'QUEUED' || activeJob.status === 'RUNNING') ? (
          <View style={styles.jobCard}>
            <View style={styles.jobHeader}>
              <ActivityIndicator color={colors.primary} />
              <Text style={styles.jobTitle}>
                Üretim Sürüyor (%{activeJob.progress_percent})
              </Text>
            </View>
            <Text style={styles.jobStage}>
              {activeJob.stage_message ?? 'Sorular ve kontroller hazırlanıyor…'}
            </Text>
          </View>
        ) : null}

        <TouchableOpacity
          style={[styles.primaryBtn, isLoading && styles.disabledBtn]}
          onPress={() => void handleGenerate()}
          disabled={isLoading}
        >
          <Text style={styles.primaryBtnText}>
            {isLoading ? 'Sürümler Üretiliyor…' : 'Sürümleri Üret ve İncelemeye Geç'}
          </Text>
        </TouchableOpacity>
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
    fontWeight: '700',
    color: colors.text,
    marginTop: spacing.lg,
    marginBottom: spacing.xs + 2,
  },
  textArea: {
    minHeight: 88,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.background,
    padding: spacing.md,
    textAlignVertical: 'top',
    fontSize: 14,
    color: colors.text,
  },
  tabRow: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  tabBtn: {
    flex: 1,
    paddingVertical: spacing.sm + 2,
    borderRadius: radius.sm,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surfaceAlt,
    alignItems: 'center',
  },
  tabBtnActive: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  tabBtnText: {
    fontSize: 13,
    fontWeight: '600',
    color: colors.text,
  },
  tabBtnTextActive: {
    color: '#FFFFFF',
    fontWeight: '700',
  },
  optionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    gap: spacing.md,
  },
  optionTextWrap: {
    flex: 1,
  },
  optionTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: colors.text,
  },
  optionDesc: {
    fontSize: 12,
    color: colors.textMuted,
    marginTop: 2,
  },
  errorText: {
    color: colors.errorText,
    fontSize: 12,
    fontWeight: '600',
    marginTop: spacing.md,
  },
  jobCard: {
    marginTop: spacing.md,
    padding: spacing.md,
    backgroundColor: colors.primaryLight,
    borderRadius: radius.md,
  },
  jobHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  jobTitle: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.primary,
  },
  jobStage: {
    fontSize: 12,
    color: colors.text,
    marginTop: 4,
  },
  primaryBtn: {
    backgroundColor: colors.primary,
    borderRadius: radius.md,
    paddingVertical: spacing.md + 2,
    alignItems: 'center',
    marginTop: spacing.lg,
  },
  disabledBtn: {
    opacity: 0.6,
  },
  primaryBtnText: {
    color: '#FFFFFF',
    fontWeight: '700',
    fontSize: 14,
  },
});
