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
    loadProjectById,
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
          <Button
            title="Yerel taslağı eşitle"
            disabled={isLoading}
            onPress={() => void syncLatestFromServer()}
          />
        ) : null}

        <View style={styles.privacyBanner}>
          <Text style={styles.privacyText}>{PRIVACY_NOTICE_TEXT}</Text>
        </View>

        <ErrorBanner
          error={lastError}
          onDismiss={clearError}
          onResolveConflict={project ? () => void loadProjectById(project.id) : undefined}
        />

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
