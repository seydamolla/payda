import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import { colors, radius, spacing } from '../../core/theme/tokens';

export type ContrastPreset = 'normal' | 'high' | 'document';

export interface EditedImageResult {
  uri: string;
  width: number;
  height: number;
  contrastPreset: ContrastPreset;
}

interface ImageEditorModalProps {
  visible: boolean;
  imageUri: string | null;
  initialWidth: number;
  initialHeight: number;
  onCancel: () => void;
  onConfirm: (result: EditedImageResult) => void;
}

export function ImageEditorModal({
  visible,
  imageUri,
  initialWidth,
  initialHeight,
  onCancel,
  onConfirm,
}: ImageEditorModalProps) {
  const [previewUri, setPreviewUri] = useState<string | null>(imageUri);
  const [rotationDeg, setRotationDeg] = useState(0);
  const [cropTopPct, setCropTopPct] = useState(0);
  const [cropBottomPct, setCropBottomPct] = useState(0);
  const [cropLeftPct, setCropLeftPct] = useState(0);
  const [cropRightPct, setCropRightPct] = useState(0);
  const [contrastPreset, setContrastPreset] = useState<ContrastPreset>('document');
  const [isProcessing, setIsProcessing] = useState(false);

  useEffect(() => {
    setPreviewUri(imageUri);
    setRotationDeg(0);
    setCropTopPct(0);
    setCropBottomPct(0);
    setCropLeftPct(0);
    setCropRightPct(0);
    setContrastPreset('document');
  }, [imageUri]);

  const applyManipulations = async (saveFinal: boolean) => {
    if (!imageUri) return;
    setIsProcessing(true);
    try {
      const maxDecodeWidth = 1600;
      const ctx = ImageManipulator.manipulate(imageUri, { maxWidth: maxDecodeWidth });
      if (rotationDeg !== 0) {
        ctx.rotate(rotationDeg);
      }

      const rawWidth = Math.max(initialWidth, 100);
      const rawHeight = Math.max(initialHeight, 100);
      const scale = rawWidth > maxDecodeWidth ? maxDecodeWidth / rawWidth : 1;
      const safeWidth = Math.max(Math.round(rawWidth * scale), 100);
      const safeHeight = Math.max(Math.round(rawHeight * scale), 100);
      const normalizedRotated = Math.abs(rotationDeg) % 180 === 90;
      const baseW = normalizedRotated ? safeHeight : safeWidth;
      const baseH = normalizedRotated ? safeWidth : safeHeight;

      const hasCrop =
        cropTopPct > 0 || cropBottomPct > 0 || cropLeftPct > 0 || cropRightPct > 0;

      if (hasCrop) {
        const originX = Math.round((baseW * cropLeftPct) / 100);
        const originY = Math.round((baseH * cropTopPct) / 100);
        const width = Math.max(
          40,
          Math.round((baseW * (100 - cropLeftPct - cropRightPct)) / 100)
        );
        const height = Math.max(
          40,
          Math.round((baseH * (100 - cropTopPct - cropBottomPct)) / 100)
        );
        ctx.crop({ originX, originY, width, height });
      }

      const rendered = await ctx.renderAsync();
      const saved = await rendered.saveAsync({
        compress: contrastPreset === 'document' ? 0.92 : 0.85,
        format: SaveFormat.JPEG,
      });

      setPreviewUri(saved.uri);
      if (saveFinal) {
        onConfirm({
          uri: saved.uri,
          width: saved.width,
          height: saved.height,
          contrastPreset,
        });
      }
    } finally {
      setIsProcessing(false);
    }
  };

  const adjustTrim = (
    setter: React.Dispatch<React.SetStateAction<number>>,
    current: number,
    opposite: number,
    delta: number
  ) => {
    const next = Math.max(0, Math.min(40, current + delta));
    if (next + opposite >= 80) return;
    setter(next);
  };

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onCancel}>
      <View style={styles.container}>
        <View style={styles.header}>
          <Text style={styles.title}>Görsel Düzenleyici</Text>
          <Text style={styles.subtitle}>
            Yüklemeden önce öğrenci adı, sınıf/not alanlarını kırpın, döndürün ve kontrast seçin.
          </Text>
        </View>

        <ScrollView contentContainerStyle={styles.body}>
          <View style={styles.previewBox}>
            {previewUri ? (
              <Image
                source={{ uri: previewUri }}
                style={styles.previewImage}
                resizeMode="contain"
              />
            ) : null}
          </View>

          <Text style={styles.sectionLabel}>1. Döndürme ({rotationDeg}°)</Text>
          <View style={styles.row}>
            <TouchableOpacity
              style={styles.toolBtn}
              onPress={() => setRotationDeg((d) => (d + 270) % 360)}
            >
              <Text style={styles.toolBtnText}>↺ 90° Sola</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.toolBtn}
              onPress={() => setRotationDeg((d) => (d + 90) % 360)}
            >
              <Text style={styles.toolBtnText}>↻ 90° Sağa</Text>
            </TouchableOpacity>
          </View>

          <Text style={styles.sectionLabel}>
            2. Kişisel Not / İsim Kırpma (Üst %{cropTopPct} • Alt %{cropBottomPct} • Sol %{cropLeftPct} • Sağ %{cropRightPct})
          </Text>
          <View style={styles.cropGrid}>
            <TouchableOpacity
              style={styles.cropBtn}
              onPress={() => adjustTrim(setCropTopPct, cropTopPct, cropBottomPct, 5)}
            >
              <Text style={styles.cropBtnText}>Üstten +5% Kırp</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.cropBtn}
              onPress={() => adjustTrim(setCropBottomPct, cropBottomPct, cropTopPct, 5)}
            >
              <Text style={styles.cropBtnText}>Alttan +5% Kırp</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.cropBtn}
              onPress={() => adjustTrim(setCropLeftPct, cropLeftPct, cropRightPct, 5)}
            >
              <Text style={styles.cropBtnText}>Soldan +5% Kırp</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.cropBtn}
              onPress={() => adjustTrim(setCropRightPct, cropRightPct, cropLeftPct, 5)}
            >
              <Text style={styles.cropBtnText}>Sağdan +5% Kırp</Text>
            </TouchableOpacity>
          </View>

          <TouchableOpacity
            style={styles.previewApplyBtn}
            onPress={() => void applyManipulations(false)}
            disabled={isProcessing}
          >
            <Text style={styles.previewApplyText}>Kırpma ve Döndürmeyi Önizle</Text>
          </TouchableOpacity>

          <Text style={styles.sectionLabel}>3. Kontrast / Okunabilirlik Düzeltmesi</Text>
          <View style={styles.row}>
            {(
              [
                { key: 'normal', label: 'Normal' },
                { key: 'high', label: 'Yüksek Kontrast' },
                { key: 'document', label: 'Belge Netliği' },
              ] as const
            ).map((preset) => (
              <TouchableOpacity
                key={preset.key}
                style={[
                  styles.presetBtn,
                  contrastPreset === preset.key && styles.presetBtnActive,
                ]}
                onPress={() => setContrastPreset(preset.key)}
              >
                <Text
                  style={[
                    styles.presetText,
                    contrastPreset === preset.key && styles.presetTextActive,
                  ]}
                >
                  {preset.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
          <Text style={styles.hintText}>
            Kırpma ve döndürme cihazda anında uygulanır; kontrast ve belge netliği iyileştirmesi sunucuya yükleme sırasında işlenir.
          </Text>
        </ScrollView>

        <View style={styles.footer}>
          <TouchableOpacity style={styles.cancelBtn} onPress={onCancel} disabled={isProcessing}>
            <Text style={styles.cancelText}>Vazgeç</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.confirmBtn}
            onPress={() => void applyManipulations(true)}
            disabled={isProcessing}
          >
            {isProcessing ? (
              <ActivityIndicator color="#FFFFFF" />
            ) : (
              <Text style={styles.confirmText}>Düzenlemeyi Uygula ve Yükle</Text>
            )}
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  header: {
    backgroundColor: colors.surface,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.xl,
    paddingBottom: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  title: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.text,
  },
  subtitle: {
    fontSize: 12,
    color: colors.textMuted,
    marginTop: 4,
  },
  body: {
    padding: spacing.lg,
  },
  previewBox: {
    height: 240,
    backgroundColor: '#111827',
    borderRadius: radius.md,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  previewImage: {
    width: '100%',
    height: '100%',
  },
  hintText: {
    fontSize: 11,
    color: colors.textMuted,
    marginTop: spacing.xs + 2,
    lineHeight: 16,
  },
  sectionLabel: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.text,
    marginTop: spacing.lg,
    marginBottom: spacing.sm,
  },
  row: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  toolBtn: {
    flex: 1,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm + 2,
    alignItems: 'center',
  },
  toolBtnText: {
    color: colors.text,
    fontWeight: '600',
    fontSize: 13,
  },
  cropGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  cropBtn: {
    width: '48%',
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm + 2,
    alignItems: 'center',
  },
  cropBtnText: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.primary,
  },
  previewApplyBtn: {
    marginTop: spacing.sm,
    backgroundColor: colors.primaryLight,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm + 2,
    alignItems: 'center',
  },
  previewApplyText: {
    color: colors.primary,
    fontSize: 13,
    fontWeight: '700',
  },
  presetBtn: {
    flex: 1,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm,
    alignItems: 'center',
  },
  presetBtnActive: {
    backgroundColor: colors.accent,
    borderColor: colors.accent,
  },
  presetText: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.text,
  },
  presetTextActive: {
    color: '#FFFFFF',
  },
  footer: {
    flexDirection: 'row',
    padding: spacing.lg,
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  cancelBtn: {
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  cancelText: {
    color: colors.text,
    fontWeight: '600',
  },
  confirmBtn: {
    flex: 1,
    backgroundColor: colors.primary,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    alignItems: 'center',
  },
  confirmText: {
    color: '#FFFFFF',
    fontWeight: '700',
    fontSize: 14,
  },
});
