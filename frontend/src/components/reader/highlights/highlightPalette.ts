import type { HighlightLabelInBook, LabelableColor } from '@/api/generated/model';
import { LABEL_COLORS } from '@/utils/colorUtils.ts';

/** One colour a highlight can be made in, as the popover offers it. */
export interface HighlightColor {
  /** The name KOReader stores, which is what the server draws the highlight in. */
  device_color: LabelableColor;
  name: string;
  tint: string;
}

/** The nine KOReader colours, each wearing the label it has in the book where it has one. */
export const paletteFor = (labels: HighlightLabelInBook[]): HighlightColor[] =>
  LABEL_COLORS.flatMap((option) => {
    const device_color = option.device_color;
    if (!device_color) return [];
    const label = labels.find((candidate) => candidate.color === device_color);
    return [
      {
        device_color,
        name: label?.label || label?.global_label || option.name,
        tint: option.value,
      },
    ];
  });
