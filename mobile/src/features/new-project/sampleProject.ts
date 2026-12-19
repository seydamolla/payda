import type { CreateProjectPayload } from '../../core/api/endpoints';
import { DEFAULT_SUPPORT_CONFIG } from '../../app/providers/ProjectWorkflowContext';

export const SAMPLE_WORKSHOP_DATA: {
  project: CreateProjectPayload;
  sampleText: string;
} = {
  project: {
    subject: 'Matematik',
    grade_level: 5,
    output_language: 'tr',
    estimated_minutes: 25,
    question_count: 4,
    learning_goal:
      'Öğrenci, paydaları eşit veya biri diğerinin katı olan iki kesri karşılaştırır ve günlük yaşam problemlerinde toplar.',
    support_preferences: DEFAULT_SUPPORT_CONFIG,
  },
  sampleText:
    'Bir fırında sabah yapılan böreğin 3/8’i öğlene kadar satılmıştır. Öğleden sonra ise aynı tepsiden 2/8 daha satılmıştır. Geriye tepsinin kaçta kaçı kalmıştır?\n\nEk Not: Kesirleri modelleyerek adım adım gösteriniz.',
};
