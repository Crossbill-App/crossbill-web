import { isLabelableColor } from '@/utils/colorUtils.ts';
import { TextField } from '@mui/material';
import { useTranslation } from 'react-i18next';

interface LabelNameFieldProps {
  /** The colour being named, by the name KOReader stores. */
  color: string;
  /** The book's own label for the colour, as last saved. */
  bookLabel: string | null | undefined;
  /** The global label the colour falls back to while the book has none. */
  globalLabel: string | null | undefined;
  value: string;
  onChange: (value: string) => void;
  onBlur: () => void;
  onEnter: () => void;
  ariaLabel: string;
}

/**
 * The field that names a colour in one book. An unnamed colour shows the
 * global label it inherits and says so; a colour outside KOReader's nine
 * takes no label and says why.
 */
export const LabelNameField = ({
  color,
  bookLabel,
  globalLabel,
  value,
  onChange,
  onBlur,
  onEnter,
  ariaLabel,
}: LabelNameFieldProps) => {
  const { t } = useTranslation();

  const labelable = isLabelableColor(color);
  const inherited = labelable && !bookLabel && !value.trim() ? globalLabel : null;
  const inheritedHint = inherited ? t('components.labelNameField.inherited') : undefined;

  return (
    <TextField
      value={value}
      onChange={(event) => onChange(event.target.value)}
      onBlur={onBlur}
      onKeyDown={(event) => {
        if (event.key === 'Enter') {
          event.preventDefault();
          onEnter();
        }
      }}
      disabled={!labelable}
      placeholder={labelable ? inherited || t('common.placeholders.labelName') : undefined}
      helperText={labelable ? inheritedHint : t('components.labelNameField.notLabelable')}
      slotProps={{
        // The one explanation of a dead field should not be the faintest text around it.
        formHelperText: { sx: { '&.Mui-disabled': { color: 'text.secondary' } } },
        htmlInput: { 'aria-label': ariaLabel },
      }}
      size="small"
      fullWidth
    />
  );
};
