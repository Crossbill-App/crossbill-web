import { CardList } from '@/components/CardList.tsx';
import { Box, Typography } from '@mui/material';
import { type ReactNode, useId } from 'react';

interface ReplySuggestionSectionProps {
  title: string;
  action?: ReactNode;
  /** One `li` for each suggestion. */
  children: ReactNode;
}

/** The suggestions of one kind that came with a reply, below it. */
export const ReplySuggestionSection = ({
  title,
  action,
  children,
}: ReplySuggestionSectionProps) => {
  const headingId = useId();

  return (
    <Box component="section" aria-labelledby={headingId}>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 1 }}>
        <Typography id={headingId} variant="subtitle2" sx={{ color: 'text.secondary' }}>
          {title}
        </Typography>
        {action}
      </Box>
      <CardList>{children}</CardList>
    </Box>
  );
};
