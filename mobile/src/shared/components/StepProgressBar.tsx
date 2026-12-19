import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { colors, radius, spacing } from '../../core/theme/tokens';

export type WorkshopStepKey =
  | 'NewProject'
  | 'Sources'
  | 'GoalsSupports'
  | 'Review'
  | 'Export';

const STEPS: { key: WorkshopStepKey; number: number; label: string }[] = [
  { key: 'NewProject', number: 1, label: 'Başlangıç' },
  { key: 'Sources', number: 2, label: 'Kaynaklar' },
  { key: 'GoalsSupports', number: 3, label: 'Hedef/Destek' },
  { key: 'Review', number: 4, label: 'İnceleme' },
  { key: 'Export', number: 5, label: 'Çıktı' },
];

interface StepProgressBarProps {
  currentStep: WorkshopStepKey;
  hasProject: boolean;
  onNavigateStep: (step: WorkshopStepKey) => void;
}

export function StepProgressBar({
  currentStep,
  hasProject,
  onNavigateStep,
}: StepProgressBarProps) {
  return (
    <View style={styles.bar}>
      {STEPS.map((step) => {
        const isActive = step.key === currentStep;
        const isDisabled = !hasProject && step.key !== 'NewProject';
        return (
          <TouchableOpacity
            key={step.key}
            disabled={isDisabled}
            onPress={() => onNavigateStep(step.key)}
            style={[
              styles.stepItem,
              isActive && styles.stepItemActive,
              isDisabled && styles.stepItemDisabled,
            ]}
          >
            <Text style={[styles.stepNum, isActive && styles.stepNumActive]}>
              {step.number}
            </Text>
            <Text
              numberOfLines={1}
              style={[styles.stepLabel, isActive && styles.stepLabelActive]}
            >
              {step.label}
            </Text>
          </TouchableOpacity>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    backgroundColor: colors.surface,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.sm,
    gap: spacing.xs,
  },
  stepItem: {
    flex: 1,
    alignItems: 'center',
    paddingVertical: spacing.xs + 2,
    paddingHorizontal: 2,
    borderRadius: radius.sm,
    backgroundColor: colors.surfaceAlt,
  },
  stepItemActive: {
    backgroundColor: colors.primary,
  },
  stepItemDisabled: {
    opacity: 0.45,
  },
  stepNum: {
    fontSize: 11,
    fontWeight: '700',
    color: colors.textMuted,
  },
  stepNumActive: {
    color: '#FFFFFF',
  },
  stepLabel: {
    fontSize: 10,
    fontWeight: '600',
    color: colors.text,
    marginTop: 1,
  },
  stepLabelActive: {
    color: '#FFFFFF',
  },
});
