import { ENV, mobileServer } from '../../core/config/env';
import React from 'react';
import { Button, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { colors, radius, spacing } from '../../core/theme/tokens';
import { PRIVACY_NOTICE_TEXT } from '../../core/validation/terminologyGuard';
import { useProjectWorkflow } from '../../app/providers/ProjectWorkflowContext';
import { ErrorBanner } from './ErrorBanner';
import { StepProgressBar, WorkshopStepKey } from './StepProgressBar';

interface ScreenContainerProps {
  currentStep: WorkshopStepKey;
  onNavigateStep: (step: WorkshopStepKey) => void;
  children: React.ReactNode;
}

export function ScreenContainer({
  currentStep,
  onNavigateStep,
  children,
}: ScreenContainerProps) {
  const {
    project,
    offlineDraft,
    isOfflineMode,
    isLoading,
    lastError,
    clearError,
    syncLatestFromServer,
    loadProjectById, comparison, compareDraft, saveDraftCopy,
  } = useProjectWorkflow();

  return (
    <SafeAreaView style={styles.safeArea} edges={['bottom']}>
      <StepProgressBar
        currentStep={currentStep}
        hasProject={Boolean(project)}
        onNavigateStep={onNavigateStep}
      />

      <ScrollView
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
      >
        <Text style={styles.privacyText}>
          Mobil sunucu · {mobileServer(ENV.apiBaseUrl) ?? 'Geçersiz API adresi'}{' '}
          Web materyalleri ayrı saklanır.
        </Text>
        {project ? (
          <View style={styles.statusStrip}>
            <Text style={styles.statusText}>
              {project.subject} • {project.grade_level}. Sınıf • rev {project.rev}
            </Text>
            <View
              style={[
                styles.badge,
                isOfflineMode || offlineDraft ? styles.offlineBadge : styles.onlineBadge,
              ]}
            >
              <Text style={styles.badgeText}>
                {isOfflineMode || offlineDraft
                  ? 'Yerel Taslak (Onay Yetkisi Yok)'
                  : project.status === 'APPROVED'
                    ? 'Onaylı'
                    : 'Sunucuyla Eşit'}
              </Text>
            </View>
          </View>
        ) : null}

        {project && offlineDraft?.is_dirty && offlineDraft.project_id === project.id ? (
          <View>
            <Text style={styles.privacyText}>
              Taslağın bu cihazda kayıtlı. Bağlantı geri geldiğinde sürümleri karşılaştırıp eşitle.
            </Text>
            <Button
              title="Yerel taslağı eşitle"
              disabled={isLoading}
              onPress={() => void syncLatestFromServer()}
            />
          </View>
        ) : null}

        <View style={styles.privacyBanner}>
          <Text style={styles.privacyText}>{PRIVACY_NOTICE_TEXT}</Text>
        </View>

        <ErrorBanner
          error={lastError}
          onDismiss={clearError}
          onResolveConflict={project ? () => void (offlineDraft ? compareDraft() : loadProjectById(project.id)) : undefined}
        />

        {project && offlineDraft?.project_id === project.id ? (
          <View>
            <Button title="Taslağı sunucuyla karşılaştır" onPress={() => void compareDraft()} />
            {comparison ? (
              <View>
                {[project, comparison].map((p, index) => (
                  <View key={index}>
                    <Text>{index ? 'Sunucu' : 'Yerel'} · rev {p.rev} · {p.learning_goal}</Text>
                    {p.sources.map(s => <Text key={s.id}>{s.blocks.map(b => b.text).join('\n')}</Text>)}
                  </View>
                ))}
                <Text>Kaynak metinleri kopyalanır. Eski taslak ve sunucu sürümü korunur.</Text>
                <Button title="Ayrı metin kopyası oluştur" onPress={() => void saveDraftCopy()} />
              </View>
            ) : null}
          </View>
        ) : null}
        {children}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.background,
  },
  scrollContent: {
    padding: spacing.lg,
    paddingBottom: spacing.xl * 2,
  },
  statusStrip: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    marginBottom: spacing.sm,
    gap: spacing.sm,
  },
  statusText: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.text,
    flex: 1,
  },
  badge: {
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
    borderRadius: radius.sm,
  },
  offlineBadge: {
    backgroundColor: colors.warningBg,
  },
  onlineBadge: {
    backgroundColor: colors.accentLight,
  },
  badgeText: {
    fontSize: 11,
    fontWeight: '700',
    color: colors.text,
  },
  privacyBanner: {
    backgroundColor: colors.primaryLight,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    marginBottom: spacing.md,
  },
  privacyText: {
    fontSize: 11,
    color: colors.primary,
    lineHeight: 16,
  },
});
