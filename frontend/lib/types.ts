export type Page = {
  number: number;
  text: string;
  paragraphs: string[];
};

export type WarningItem = {
  page: number;
  kind: string;
  start: number;
  end: number;
};

export type Draft = {
  id: string;
  title: string;
  updatedAt: number;
  source: "image" | "pdf" | "text";
  file?: Blob;
  fileName?: string;
  raw: string;
  demoSelected?: boolean;
  pages: Page[];
  warnings: WarningItem[];
  method?: string;
};
