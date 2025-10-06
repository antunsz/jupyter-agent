import type { LucideIcon } from 'lucide-react';
import {
  FileText,
  Code2,
  BarChart3,
  Database,
  Brain,
  Terminal,
  Sparkles,
} from 'lucide-react';

export const DEFAULT_NOTEBOOK_ICON = 'file-text';

export type NotebookIconOption = {
  value: string;
  label: string;
  Icon: LucideIcon;
};

export const NOTEBOOK_ICON_MAP: Record<string, LucideIcon> = {
  'file-text': FileText,
  'code-2': Code2,
  'bar-chart-3': BarChart3,
  database: Database,
  brain: Brain,
  terminal: Terminal,
  sparkles: Sparkles,
};

export const NOTEBOOK_ICON_OPTIONS: NotebookIconOption[] = Object.entries(NOTEBOOK_ICON_MAP).map(
  ([value, Icon]) => ({
    value,
    Icon,
    label: value
      .split('-')
      .map((segment) => segment.charAt(0).toUpperCase() + segment.slice(1))
      .join(' '),
  }),
);

export function getNotebookIcon(icon?: string): LucideIcon {
  if (icon && NOTEBOOK_ICON_MAP[icon]) {
    return NOTEBOOK_ICON_MAP[icon];
  }

  return NOTEBOOK_ICON_MAP[DEFAULT_NOTEBOOK_ICON];
}
