import { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import type { RootStackParamList } from '../../app/navigation/types';
import { useProjectWorkflow } from '../../app/providers/ProjectWorkflowContext';
import { colors, radius, spacing } from '../../core/theme/tokens';
import { findForbiddenTerms } from '../../core/validation/terminologyGuard';
import type { OutputLanguage } from '../../domain/models';
import { ScreenContainer } from '../../shared/components/ScreenContainer';
import { WorkshopStepKey } from '../../shared/components/StepProgressBar';
import { SAMPLE_WORKSHOP_DATA } from './sampleProject';

type Props = NativeStackScreenProps<RootStackParamList, 'NewProject'>;

const GRADE_LEVELS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];
const LANGUAGES: { code: OutputLanguage; label: string }[] = [
  { code: 'tr', label: 'Türkçe' },
  { code: 'en', label: 'İngilizce' },
  { code: 'de', label: 'Almanca' },
  { code: 'fr', label: 'Fransızca' },
  { code: 'ar', label: 'Arapça' },
];

export function NewProjectScreen({ navigation }: Props) {
  const {
    project,
    recentProjects, pendingProjects, offlineDraft,
    recentSubjects,
    isLoading,
    refreshProjectsList,
    loadProjectById,
    createNewProject,
    createSampleProject,
    deleteCurrentProject,
    resetWorkspace,
  } = useProjectWorkflow();

  const [subject, setSubject] = useState(project?.subject ?? '');
  const [gradeLevel, setGradeLevel] = useState<number>(project?.grade_level ?? 5);
  const [outputLanguage, setOutputLanguage] = useState<OutputLanguage>(
    project?.output_language ?? 'tr'
  );
  const [estimatedMinutes, setEstimatedMinutes] = useState(
    String(project?.estimated_minutes ?? 25)
  );
  const [questionCount, setQuestionCount] = useState(String(project?.question_count ?? 5));
  const [localValidationError, setLocalValidationError] = useState<string | null>(null);

  useEffect(() => {
    void refreshProjectsList();
  }, [refreshProjectsList, offlineDraft]);

  const handleNavigateStep = (step: WorkshopStepKey) => {
    navigation.navigate(step);
  };

  const handleCreate = async () => {
    const trimmedSubject = subject.trim();
    if (!trimmedSubject) {
      setLocalValidationError('Lütfen bir ders adı girin.');
      return;
    }

    const forbidden = findForbiddenTerms(trimmedSubject);
    if (forbidden.length > 0) {
      setLocalValidationError(
        `Ders adında uygunsuz veya etiketleyici ifade kullanılamaz: ${forbidden.join(', ')}`
      );
      return;
    }

    const minutesNum = Number.parseInt(estimatedMinutes, 10);
    const questionNum = Number.parseInt(questionCount, 10);

    if (Number.isNaN(minutesNum) || minutesNum < 5 || minutesNum > 180) {
      setLocalValidationError('Tahmini süre 5 ile 180 dakika arasında olmalıdır.');
      return;
    }

    if (Number.isNaN(questionNum) || questionNum < 1 || questionNum > 40) {
      setLocalValidationError('Soru sayısı 1 ile 40 arasında olmalıdır.');
      return;
    }

    setLocalValidationError(null);
    const created = await createNewProject({
      subject: trimmedSubject,
      grade_level: gradeLevel,
      output_language: outputLanguage,
      estimated_minutes: minutesNum,
      question_count: questionNum,
    });
    if (created) {
      navigation.navigate('Sources');
    }
  };

  const handleTrySample = async () => {
    setLocalValidationError(null);
    const created = await createSampleProject(SAMPLE_WORKSHOP_DATA);
    if (created) {
      navigation.navigate('Sources');
    }
  };

  return (
    <ScreenContainer currentStep="NewProject" onNavigateStep={handleNavigateStep}>
      <View style={styles.card}>
        <View style={styles.headerRow}>
          <View style={styles.headerTextWrap}>
            <Text style={styles.title}>Yeni Çalışma Başlat</Text>
            <Text style={styles.subtitle}>
              Boş bir atölye alanı oluşturun veya örnek senaryo ile akışı deneyin.
            </Text>
          </View>
          <TouchableOpacity
            style={styles.sampleBtn}
            onPress={() => void handleTrySample()}
            disabled={isLoading}
          >
            <Text style={styles.sampleBtnText}>Örnek dene</Text>
          </TouchableOpacity>
        </View>

        <Text style={styles.label}>Ders Adı</Text>
        <TextInput
          style={styles.input}
          value={subject}
          onChangeText={setSubject}
          placeholder="Örn: Matematik, Fen Bilimleri, Türkçe"
          placeholderTextColor={colors.textMuted}
        />

        {recentSubjects.length > 0 ? (
          <View style={styles.chipsWrap}>
            {recentSubjects.map((item) => (
              <TouchableOpacity
                key={item}
                style={[styles.chip, subject === item && styles.chipSelected]}
                onPress={() => setSubject(item)}
              >
                <Text style={[styles.chipText, subject === item && styles.chipTextSelected]}>
                  {item}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        ) : null}

        <Text style={styles.label}>Sınıf Düzeyi</Text>
        <View style={styles.chipsWrap}>
          {GRADE_LEVELS.map((grade) => (
            <TouchableOpacity
              key={grade}
              style={[styles.gradeChip, gradeLevel === grade && styles.chipSelected]}
              onPress={() => setGradeLevel(grade)}
            >
              <Text style={[styles.chipText, gradeLevel === grade && styles.chipTextSelected]}>
                {grade}. Sınıf
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        <Text style={styles.label}>Çıktı Dili</Text>
        <View style={styles.chipsWrap}>
          {LANGUAGES.map((lang) => (
            <TouchableOpacity
              key={lang.code}
              style={[styles.chip, outputLanguage === lang.code && styles.chipSelected]}
              onPress={() => setOutputLanguage(lang.code)}
            >
              <Text
                style={[styles.chipText, outputLanguage === lang.code && styles.chipTextSelected]}
              >
                {lang.label}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        <View style={styles.row}>
          <View style={styles.halfCol}>
            <Text style={styles.label}>Tahmini Süre (dk)</Text>
            <TextInput
              style={styles.input}
              value={estimatedMinutes}
              onChangeText={setEstimatedMinutes}
              keyboardType="number-pad"
              placeholder="25"
            />
          </View>
          <View style={styles.halfCol}>
            <Text style={styles.label}>Soru Sayısı</Text>
            <TextInput
              style={styles.input}
              value={questionCount}
              onChangeText={setQuestionCount}
              keyboardType="number-pad"
              placeholder="5"
            />
          </View>
        </View>

        {localValidationError ? (
          <Text style={styles.validationText}>{localValidationError}</Text>
        ) : null}

        <TouchableOpacity
          style={[styles.primaryButton, isLoading && styles.disabledButton]}
          onPress={() => void handleCreate()}
          disabled={isLoading}
        >
          {isLoading ? (
            <ActivityIndicator color="#FFFFFF" />
          ) : (
            <Text style={styles.primaryButtonText}>Çalışmayı Oluştur ve Kaynak Ekle</Text>
          )}
        </TouchableOpacity>

        {project ? (
          <View style={styles.activeBanner}>
            <Text style={styles.activeTitle}>
              Açık çalışma: {project.subject} ({project.grade_level}. Sınıf)
            </Text>
            <View style={styles.activeActions}>
              <TouchableOpacity
                style={styles.secondaryBtn}
                onPress={() => navigation.navigate('Sources')}
              >
                <Text style={styles.secondaryBtnText}>Çalışmaya Dön</Text>
              </TouchableOpacity>
              <TouchableOpacity style={styles.ghostDangerBtn} onPress={() => void deleteCurrentProject()}>
                <Text style={styles.ghostDangerText}>Sil</Text>
              </TouchableOpacity>
              <TouchableOpacity style={styles.ghostBtn} onPress={resetWorkspace}>
                <Text style={styles.ghostText}>Temizle</Text>
              </TouchableOpacity>
            </View>
          </View>
        ) : null}
      </View>

      {pendingProjects.length + recentProjects.length > 0 ? (
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Bekleyen ve son çalışmalar</Text>
          {[...pendingProjects, ...recentProjects.filter(p => !pendingProjects.some(d => d.id === p.id)).slice(0, 5)].map((item) => (
            <TouchableOpacity
              key={item.id}
              style={styles.projectRow}
              onPress={() => {
                void loadProjectById(item.id).then((loaded) => {
                  if (loaded) navigation.navigate('Sources');
                });
              }}
            >
              <View>
                <Text style={styles.projectTitle}>
                  {pendingProjects.includes(item) ? "Yerel taslak · " : ""}{item.subject} • {item.grade_level}. Sınıf
                </Text>
                <Text style={styles.projectMeta}>
                  {item.learning_goal || item.updated_at} · {item.question_count} soru • {item.estimated_minutes} dk • rev {item.rev}
                </Text>
              </View>
              <Text style={styles.openLink}>Aç</Text>
            </TouchableOpacity>
          ))}
        </View>
      ) : null}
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
  headerRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  headerTextWrap: {
    flex: 1,
  },
  title: {
    fontSize: 20,
    fontWeight: '700',
    color: colors.text,
  },
  subtitle: {
    fontSize: 13,
    color: colors.textMuted,
    marginTop: 4,
    lineHeight: 18,
  },
  sampleBtn: {
    backgroundColor: colors.accentLight,
    borderWidth: 1,
    borderColor: colors.accent,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
  sampleBtnText: {
    color: colors.accent,
    fontWeight: '700',
    fontSize: 12,
  },
  label: {
    fontSize: 13,
    fontWeight: '600',
    color: colors.text,
    marginTop: spacing.md,
    marginBottom: spacing.xs + 2,
  },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.background,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm + 2,
    fontSize: 14,
    color: colors.text,
  },
  chipsWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs + 2,
    marginTop: spacing.xs,
  },
  chip: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    backgroundColor: colors.surfaceAlt,
  },
  gradeChip: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.sm + 2,
    paddingVertical: spacing.xs + 2,
    backgroundColor: colors.surfaceAlt,
  },
  chipSelected: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  chipText: {
    fontSize: 12,
    color: colors.text,
    fontWeight: '500',
  },
  chipTextSelected: {
    color: '#FFFFFF',
    fontWeight: '700',
  },
  row: {
    flexDirection: 'row',
    gap: spacing.md,
  },
  halfCol: {
    flex: 1,
  },
  validationText: {
    color: colors.errorText,
    fontSize: 12,
    marginTop: spacing.md,
    fontWeight: '600',
  },
  primaryButton: {
    backgroundColor: colors.primary,
    borderRadius: radius.md,
    paddingVertical: spacing.md + 2,
    alignItems: 'center',
    marginTop: spacing.lg,
  },
  disabledButton: {
    opacity: 0.6,
  },
  primaryButtonText: {
    color: '#FFFFFF',
    fontSize: 15,
    fontWeight: '700',
  },
  activeBanner: {
    marginTop: spacing.lg,
    padding: spacing.md,
    borderRadius: radius.md,
    backgroundColor: colors.surfaceAlt,
    borderWidth: 1,
    borderColor: colors.border,
  },
  activeTitle: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.text,
    marginBottom: spacing.sm,
  },
  activeActions: {
    flexDirection: 'row',
    gap: spacing.sm,
    alignItems: 'center',
  },
  secondaryBtn: {
    backgroundColor: colors.accent,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  secondaryBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
  ghostDangerBtn: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
  ghostDangerText: {
    color: colors.errorText,
    fontSize: 12,
    fontWeight: '700',
  },
  ghostBtn: {
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.sm,
  },
  ghostText: {
    color: colors.textMuted,
    fontSize: 12,
    fontWeight: '600',
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.text,
    marginBottom: spacing.sm,
  },
  projectRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  projectTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: colors.text,
  },
  projectMeta: {
    fontSize: 12,
    color: colors.textMuted,
    marginTop: 2,
  },
  openLink: {
    color: colors.primary,
    fontWeight: '700',
    fontSize: 13,
  },
});
