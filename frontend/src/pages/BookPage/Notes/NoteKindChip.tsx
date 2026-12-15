import { Chip, type ChipProps } from '@mui/material';
import { useTranslation } from 'react-i18next';
import { noteKindOf } from './noteKinds';

interface NoteKindChipProps {
  /** The note's raw `kind`; anything unrecognised reads as "Other". */
  kind: string | null | undefined;
  sx?: ChipProps['sx'];
}

/** A note's kind, wherever it is shown. Renders nothing for a note without a kind. */
export const NoteKindChip = ({ kind, sx }: NoteKindChipProps) => {
  const { t } = useTranslation();
  return kind ? <Chip label={t(`notes.kinds.${noteKindOf(kind)}`)} sx={sx} /> : null;
};
