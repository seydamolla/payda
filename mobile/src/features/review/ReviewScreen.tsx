import { useMemo, useState } from 'react';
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
import {
  findForbiddenTerms,
  formatCheckSummaryText,
} from '../../core/validation/terminologyGuard';
import type { Finding, Item, VariantKind } from '../../domain/models';
import { ScreenContainer } from '../../shared/components/ScreenContainer';
import { WorkshopStepKey } from '../../shared/components/StepProgressBar';

type Props = NativeStackScreenProps<RootStackParamList, 'Review'>;

export function ReviewScreen({ navigation }: Props) {
  const {
    project,
    offlineDraft,
    isOfflineMode,
    isLoading,
    updateRevisionItem,
    runChecks,
    reviewFinding,
    saveGoalsAndGenerate,
    approveProject,
  } = useProjectWorkflow();

  const [selectedVariant, setSelectedVariant] = useState<VariantKind>('standard');
  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [editingPrompt, setEditingPrompt] = useState('');
  const [findingRationales, setFindingRationales] = useState<Record<string, string>>({});
  const [localError, setLocalError] = useState<string | null>(null);

  const revision = project?.current_revision;

  const sourceBlockTextMap = useMemo(() => {
    const map: Record<string, string> = {};
    for (const src of project?.sources ?? []) {
      for (const blk of src.blocks) {
        map[blk.id] = blk.text;
      }
    }
    return map;
  }, [project?.sources]);

  const handleNavigateStep = (step: WorkshopStepKey) => {
    navigation.navigate(step);
  };

  if (!project) {
    return (
      <ScreenContainer currentStep="Review" onNavigateStep={handleNavigateStep}>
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

  const standardVariant = revision?.variants.find((v) => v.kind === 'standard');
  const supportedVariant = revision?.variants.find((v) => v.kind === 'supported');
  const activeVariant =
    selectedVariant === 'standard' ? standardVariant : supportedVariant;

  const openBlockingCount = (revision?.findings ?? []).filter(
    (f) => f.status === 'OPEN' && f.severity === 'blocking'
  ).length;

  const approveDisabled =
    isLoading ||
    isOfflineMode ||
    Boolean(offlineDraft?.is_dirty) ||
    openBlockingCount > 0 ||
    !revision;

  const startEditItem = (item: Item) => {
    setEditingItemId(item.id);
    setEditingPrompt(item.prompt);
    setLocalError(null);
  };

  const handleSaveItem = async (variantKind: VariantKind, item: Item) => {
    const forbidden = findForbiddenTerms(editingPrompt);
    if (forbidden.length > 0) {
      setLocalError(`Soru metninde yasaklı ifade kullanılamaz: ${forbidden.join(', ')}`);
      return;
    }
    const ok = await updateRevisionItem({
      variant_kind: variantKind,
      item_id: item.id,
      prompt: editingPrompt.trim(),
    });
    if (ok) {
      setEditingItemId(null);
    }
  };

  const handleToggleLock = async (variantKind: VariantKind, item: Item) => {
    await updateRevisionItem({
      variant_kind: variantKind,
      item_id: item.id,
      is_locked: !item.is_locked,
    });
  };

  const handleRegenerateItem = async (variantKind: VariantKind, item: Item) => {
    if (item.is_locked) {
      setLocalError('Kilitli soru yeniden üretilemez. Önce kilidi açın.');
      return;
    }
    await saveGoalsAndGenerate({
      learning_goal: project.learning_goal,
      support_preferences: project.support_preferences,
      regenerate_item_id: item.id,
      variant_kind: variantKind,
    });
  };

  const handleReviewFinding = async (
    finding: Finding,
    status: 'RESOLVED' | 'ACKNOWLEDGED'
  ) => {
    const rationale = (findingRationales[finding.id] ?? '').trim();
    if (!rationale) {
      setLocalError('Bulguyu kapatmak veya onaylamak için gerekçe yazmalısınız.');
      return;
    }
    setLocalError(null);
    await reviewFinding(finding.id, status, rationale);
  };

  const handleApprove = async () => {
    setLocalError(null);
    const ok = await approveProject();
    if (ok) {
      navigation.navigate('Export');
    }
  };

  return (
    <ScreenContainer currentStep="Review" onNavigateStep={handleNavigateStep}>
      <View style={styles.card}>
        <Text style={styles.title}>4. İnceleme ve Düzenleme</Text>
        <Text style={styles.checkSummary}>{formatCheckSummaryText(revision?.checks)}</Text>

        <View style={styles.rowGap}>
          <TouchableOpacity
            style={styles.secondaryBtn}
            onPress={() => void runChecks()}
            disabled={isLoading || !revision}
          >
            <Text style={styles.secondaryBtnText}>Kontrolleri Yeniden Çalıştır</Text>
          </TouchableOpacity>
          {project.status === 'APPROVED' ? (
            <TouchableOpacity
              style={styles.accentBtn}
              onPress={() => navigation.navigate('Export')}
            >
              <Text style={styles.accentBtnText}>Çıktı Ekranına Geç</Text>
            </TouchableOpacity>
          ) : null}
        </View>

        {localError ? <Text style={styles.errorText}>{localError}</Text> : null}
        {isLoading ? <ActivityIndicator style={styles.loader} color={colors.primary} /> : null}
      </View>

      {!revision ? (
        <View style={styles.card}>
          <Text style={styles.subtitle}>
            Henüz üretilmiş bir revizyon yok. 3. adımdan üretim başlatabilirsiniz.
          </Text>
          <TouchableOpacity
            style={styles.primaryBtn}
            onPress={() => navigation.navigate('GoalsSupports')}
          >
            <Text style={styles.primaryBtnText}>3. Adıma Git</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <>
          {revision.findings.length > 0 ? (
            <View style={styles.card}>
              <Text style={styles.sectionTitle}>
                Öğretmen İnceleme Bulguları ({revision.findings.length})
              </Text>
              {revision.findings.map((finding) => (
                <View key={finding.id} style={styles.findingBox}>
                  <View style={styles.findingHeader}>
                    <Text style={styles.findingCode}>
                      {finding.code} • {finding.severity.toUpperCase()}
                    </Text>
                    <Text style={styles.findingStatus}>{finding.status}</Text>
                  </View>
                  <Text style={styles.findingMsg}>{finding.message}</Text>

                  {finding.status === 'OPEN' ? (
                    <>
                      <TextInput
                        style={styles.rationaleInput}
                        value={findingRationales[finding.id] ?? ''}
                        onChangeText={(txt) =>
                          setFindingRationales((prev) => ({ ...prev, [finding.id]: txt }))
                        }
                        placeholder="Gerekçe yazın (ör: Öğretmen tarafından doğrulandı)"
                        placeholderTextColor={colors.textMuted}
                      />
                      <View style={styles.rowGap}>
                        <TouchableOpacity
                          style={styles.resolveBtn}
                          onPress={() => void handleReviewFinding(finding, 'RESOLVED')}
                        >
                          <Text style={styles.resolveBtnText}>Çözüldü (RESOLVED)</Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          style={styles.ackBtn}
                          onPress={() => void handleReviewFinding(finding, 'ACKNOWLEDGED')}
                        >
                          <Text style={styles.ackBtnText}>Biliniyor (ACKNOWLEDGED)</Text>
                        </TouchableOpacity>
                      </View>
                    </>
                  ) : finding.review_rationale ? (
                    <Text style={styles.rationaleNote}>
                      Gerekçe: {finding.review_rationale}
                    </Text>
                  ) : null}
                </View>
              ))}
            </View>
          ) : null}

          <View style={styles.card}>
            <Text style={styles.sectionTitle}>Sürüm ve Kaynak Parçası Karşılaştırması</Text>
            <Text style={styles.noteSmall}>
              Not: Öğretmen cevap anahtarı (teacher_key) bu inceleme ekranında birleştirilmez; 5. adımda ayrı sekme/dosya olarak sunulur.
            </Text>

            <View style={styles.tabRow}>
              <TouchableOpacity
                style={[styles.tabBtn, selectedVariant === 'standard' && styles.tabBtnActive]}
                onPress={() => setSelectedVariant('standard')}
              >
                <Text
                  style={[
                    styles.tabBtnText,
                    selectedVariant === 'standard' && styles.tabBtnTextActive,
                  ]}
                >
                  Standart ({standardVariant?.items.length ?? 0})
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.tabBtn, selectedVariant === 'supported' && styles.tabBtnActive]}
                onPress={() => setSelectedVariant('supported')}
              >
                <Text
                  style={[
                    styles.tabBtnText,
                    selectedVariant === 'supported' && styles.tabBtnTextActive,
                  ]}
                >
                  Destekli ({supportedVariant?.items.length ?? 0})
                </Text>
              </TouchableOpacity>
            </View>

            {activeVariant?.material_intro ? <Text style={styles.itemPrompt}>{activeVariant.material_intro}</Text> : null}
            {activeVariant?.second_language_note ? <Text style={styles.itemPrompt}>{activeVariant.second_language_note}</Text> : null}
            {(activeVariant?.items ?? []).map((item) => {
              const isEditing = editingItemId === item.id;
              return (
                <View key={item.id} style={styles.itemCard}>
                  <View style={styles.itemHeader}>
                    <Text style={styles.itemNum}>Soru {item.order}</Text>
                    <TouchableOpacity
                      style={[styles.lockBtn, item.is_locked && styles.lockBtnActive]}
                      onPress={() => void handleToggleLock(selectedVariant, item)}
                    >
                      <Text
                        style={[
                          styles.lockBtnText,
                          item.is_locked && styles.lockBtnTextActive,
                        ]}
                      >
                        {item.is_locked ? 'Kilitli (Korunuyor)' : 'Kilitle'}
                      </Text>
                    </TouchableOpacity>
                  </View>

                  {isEditing ? (
                    <>
                      <TextInput
                        style={styles.itemEditInput}
                        multiline
                        value={editingPrompt}
                        onChangeText={setEditingPrompt}
                      />
                      <View style={styles.rowGap}>
                        <TouchableOpacity
                          style={styles.primarySmallBtn}
                          onPress={() => void handleSaveItem(selectedVariant, item)}
                        >
                          <Text style={styles.primarySmallText}>Kaydet</Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          style={styles.secondaryBtn}
                          onPress={() => setEditingItemId(null)}
                        >
                          <Text style={styles.secondaryBtnText}>İptal</Text>
                        </TouchableOpacity>
                      </View>
                    </>
                  ) : (
                    <Text style={styles.itemPrompt}>{item.prompt}</Text>
                  )}
                  {(item.choices ?? []).map((choice, index) => (
                    <Text key={index} style={styles.itemPrompt}>{String.fromCharCode(65 + index)}) {choice}</Text>
                  ))}
                  {(item.hints ?? []).map((hint, index) => (
                    <Text key={index} style={styles.sourceRefText}>İpucu: {hint}</Text>
                  ))}
                  {(item.step_guides ?? []).map((step, index) => (
                    <Text key={index} style={styles.sourceRefText}>{step}</Text>
                  ))}

                  {item.source_refs.length > 0 ? (
                    <View style={styles.sourceRefBox}>
                      <Text style={styles.sourceRefTitle}>Kaynak Referansı (source_refs):</Text>
                      {item.source_refs.map((ref, idx) => (
                        <Text key={`${ref.block_id}-${idx}`} style={styles.sourceRefText}>
                          • Blok {ref.block_id}:{' '}
                          {ref.excerpt || sourceBlockTextMap[ref.block_id] || 'Bağlı kaynak'}
                        </Text>
                      ))}
                    </View>
                  ) : null}

                  <View style={styles.itemActions}>
                    {!isEditing ? (
                      <TouchableOpacity
                        style={styles.secondaryBtn}
                        onPress={() => startEditItem(item)}
                      >
                        <Text style={styles.secondaryBtnText}>Düzenle</Text>
                      </TouchableOpacity>
                    ) : null}
                    <TouchableOpacity
                      style={[styles.regenBtn, item.is_locked && styles.disabledBtn]}
                      onPress={() => void handleRegenerateItem(selectedVariant, item)}
                      disabled={item.is_locked || isLoading}
                    >
                      <Text style={styles.regenBtnText}>Tek Soruyu Yeniden Üret</Text>
                    </TouchableOpacity>
                  </View>
                </View>
              );
            })}
          </View>

          <View style={styles.card}>
            {isOfflineMode || offlineDraft?.is_dirty ? (
              <Text style={styles.offlineApproveNotice}>
                Çevrimdışı/yerel taslak durumunda onay yetkisi kapalıdır. Onaylamak için sunucu bağlantısı ve sürüm eşitliği gerekir.
              </Text>
            ) : null}

            <TouchableOpacity
              style={[styles.approveBtn, approveDisabled && styles.disabledBtn]}
              onPress={() => void handleApprove()}
              disabled={approveDisabled}
            >
              <Text style={styles.approveBtnText}>
                {project.status === 'APPROVED'
                  ? 'Onaylı • Çıktı Ekranına Geç'
                  : 'Çalışmayı Sunucuda Onayla (Approve)'}
              </Text>
            </TouchableOpacity>
          </View>
        </>
      )}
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
    marginTop: 6,
  },
  checkSummary: {
    marginTop: spacing.sm,
    fontSize: 13,
    fontWeight: '700',
    color: colors.primary,
    backgroundColor: colors.primaryLight,
    padding: spacing.sm + 2,
    borderRadius: radius.sm,
  },
  rowGap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginTop: spacing.md,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.text,
    marginBottom: spacing.sm,
  },
  noteSmall: {
    fontSize: 11,
    color: colors.textMuted,
    marginBottom: spacing.md,
  },
  errorText: {
    color: colors.errorText,
    fontSize: 12,
    fontWeight: '600',
    marginTop: spacing.sm,
  },
  loader: {
    marginTop: spacing.sm,
  },
  findingBox: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    backgroundColor: colors.background,
    marginBottom: spacing.md,
  },
  findingHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: spacing.xs,
  },
  findingCode: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.warningText,
  },
  findingStatus: {
    fontSize: 11,
    fontWeight: '700',
    color: colors.text,
  },
  findingMsg: {
    fontSize: 13,
    color: colors.text,
    marginBottom: spacing.sm,
  },
  rationaleInput: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.sm,
    fontSize: 12,
    color: colors.text,
  },
  rationaleNote: {
    fontSize: 12,
    color: colors.accent,
    fontWeight: '600',
  },
  resolveBtn: {
    backgroundColor: colors.accent,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  resolveBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
  ackBtn: {
    backgroundColor: colors.surfaceAlt,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  ackBtnText: {
    color: colors.text,
    fontSize: 12,
    fontWeight: '600',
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
  itemCard: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    backgroundColor: colors.background,
    marginBottom: spacing.md,
  },
  itemHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.sm,
  },
  itemNum: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.primary,
  },
  lockBtn: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.sm + 2,
    paddingVertical: 4,
    backgroundColor: colors.surface,
  },
  lockBtnActive: {
    backgroundColor: colors.warningBg,
    borderColor: colors.warningBorder,
  },
  lockBtnText: {
    fontSize: 11,
    fontWeight: '600',
    color: colors.text,
  },
  lockBtnTextActive: {
    color: colors.warningText,
    fontWeight: '700',
  },
  itemPrompt: {
    fontSize: 14,
    color: colors.text,
    lineHeight: 20,
  },
  itemEditInput: {
    borderWidth: 1,
    borderColor: colors.primary,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
    padding: spacing.sm,
    minHeight: 72,
    fontSize: 13,
    color: colors.text,
  },
  sourceRefBox: {
    marginTop: spacing.sm,
    padding: spacing.sm,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
  },
  sourceRefTitle: {
    fontSize: 11,
    fontWeight: '700',
    color: colors.textMuted,
    marginBottom: 2,
  },
  sourceRefText: {
    fontSize: 11,
    color: colors.text,
    lineHeight: 16,
  },
  itemActions: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
  primarySmallBtn: {
    backgroundColor: colors.primary,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  primarySmallText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
  secondaryBtn: {
    backgroundColor: colors.surfaceAlt,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  secondaryBtnText: {
    color: colors.text,
    fontSize: 12,
    fontWeight: '600',
  },
  regenBtn: {
    backgroundColor: colors.primaryLight,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  regenBtnText: {
    color: colors.primary,
    fontSize: 12,
    fontWeight: '700',
  },
  accentBtn: {
    backgroundColor: colors.accent,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.sm,
  },
  accentBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
  offlineApproveNotice: {
    fontSize: 12,
    color: colors.warningText,
    backgroundColor: colors.warningBg,
    padding: spacing.sm,
    borderRadius: radius.sm,
    marginBottom: spacing.md,
    fontWeight: '600',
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
  approveBtn: {
    backgroundColor: colors.accent,
    borderRadius: radius.md,
    paddingVertical: spacing.md + 2,
    alignItems: 'center',
  },
  approveBtnText: {
    color: '#FFFFFF',
    fontWeight: '700',
    fontSize: 15,
  },
  disabledBtn: {
    opacity: 0.5,
  },
});
