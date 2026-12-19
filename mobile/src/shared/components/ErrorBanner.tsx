import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { isPaydaApiError, PaydaApiError } from '../../core/api/errors';
import { colors, radius, spacing } from '../../core/theme/tokens';

interface ErrorBannerProps {
  error: PaydaApiError | string | null;
  onDismiss?: () => void;
  onRetry?: () => void;
  onResolveConflict?: () => void;
}

export function ErrorBanner({
  error,
  onDismiss,
  onRetry,
  onResolveConflict,
}: ErrorBannerProps) {
  if (!error) return null;

  const isApi = isPaydaApiError(error);
  const message = isApi ? error.userMessage : error;
  const isConflict = isApi && error.code === 'REVISION_CONFLICT';
  const isRetryable = isApi && error.isRetryable;

  return (
    <View style={[styles.container, isConflict ? styles.warningBox : styles.errorBox]}>
      <Text style={[styles.title, isConflict ? styles.warningText : styles.errorText]}>
        {isConflict
          ? 'Sürüm Çakışması (409)'
          : isApi && error.status
            ? `İşlem Uyarısı (${error.status})`
            : 'Bilgilendirme'}
      </Text>
      <Text style={[styles.message, isConflict ? styles.warningText : styles.errorText]}>
        {message}
      </Text>
      <View style={styles.actions}>
        {isConflict && onResolveConflict ? (
          <TouchableOpacity style={styles.primaryBtn} onPress={onResolveConflict}>
            <Text style={styles.primaryBtnText}>Sunucu Sürümünü Çek & Karşılaştır</Text>
          </TouchableOpacity>
        ) : null}
        {isRetryable && onRetry ? (
          <TouchableOpacity style={styles.secondaryBtn} onPress={onRetry}>
            <Text style={styles.secondaryBtnText}>Tekrar Dene</Text>
          </TouchableOpacity>
        ) : null}
        {onDismiss ? (
          <TouchableOpacity style={styles.dismissBtn} onPress={onDismiss}>
            <Text style={styles.dismissBtnText}>Kapat</Text>
          </TouchableOpacity>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.md,
    marginBottom: spacing.md,
  },
  errorBox: {
    backgroundColor: colors.errorBg,
    borderColor: colors.errorBorder,
  },
  warningBox: {
    backgroundColor: colors.warningBg,
    borderColor: colors.warningBorder,
  },
  title: {
    fontSize: 14,
    fontWeight: '700',
    marginBottom: spacing.xs,
  },
  message: {
    fontSize: 13,
    lineHeight: 18,
  },
  errorText: {
    color: colors.errorText,
  },
  warningText: {
    color: colors.warningText,
  },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
  primaryBtn: {
    backgroundColor: colors.primary,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radius.sm,
  },
  primaryBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '600',
  },
  secondaryBtn: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radius.sm,
  },
  secondaryBtnText: {
    color: colors.text,
    fontSize: 12,
    fontWeight: '600',
  },
  dismissBtn: {
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs + 2,
  },
  dismissBtnText: {
    color: colors.textMuted,
    fontSize: 12,
    fontWeight: '600',
  },
});
