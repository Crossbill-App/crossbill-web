import type { Highlight } from '@/api/generated/model';
import { Collapsable } from '@/components/animations/Collapsable.tsx';
import { EmptyStateText } from '@/components/EmptyStateText.tsx';
import { StarredIcon } from '@/theme/Icons.tsx';
import { buildPreviewText } from '@/utils/highlightPreview.ts';
import { Box, Typography } from '@mui/material';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { SidebarListButton } from './SidebarListButton.tsx';
import { SidebarSectionHeader } from './SidebarSectionHeader.tsx';

const PREVIEW_WORDS = 5;

interface StarredHighlightListProps {
  allHighlights: Highlight[];
  onHighlightClick: (highlightId: number) => void;
  hideTitle?: boolean;
  filterActive?: boolean;
}

export const StarredHighlightList = ({
  allHighlights,
  onHighlightClick,
  hideTitle,
  filterActive = false,
}: StarredHighlightListProps) => {
  const { t } = useTranslation();
  const [isExpanded, setIsExpanded] = useState(true);
  const listId = useId();
  const effectiveIsExpanded = hideTitle ? true : isExpanded;

  const starredHighlights = allHighlights.filter((highlight) => highlight.starred);

  return (
    <Box
      sx={{
        flex: '1 1 auto',
        minHeight: 0,
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      {!hideTitle && (
        <SidebarSectionHeader
          icon={StarredIcon}
          title={t('common.labels.starred')}
          collapse={{
            isExpanded,
            onToggle: () => setIsExpanded((prev) => !prev),
            sectionLabel: t('book.navigation.starredHighlights.sectionLabel'),
            controlsId: listId,
          }}
        />
      )}

      <Collapsable isExpanded={effectiveIsExpanded}>
        {starredHighlights.length > 0 ? (
          <Box
            id={listId}
            component="ul"
            sx={{
              display: 'flex',
              flexDirection: 'column',
              gap: 0.5,
              flex: '1 1 auto',
              minHeight: 0,
              listStyle: 'none',
              p: 0,
              m: 0,
            }}
            aria-label={t('common.labels.starred')}
          >
            {starredHighlights.map((highlight) => (
              <Box component="li" key={highlight.id}>
                <SidebarListButton onClick={() => onHighlightClick(highlight.id)}>
                  <Typography
                    variant="body2"
                    sx={{
                      flex: 1,
                      minWidth: 0,
                      fontSize: '0.875rem',
                      color: 'text.primary',
                      lineHeight: 1.4,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {buildPreviewText(highlight.text, PREVIEW_WORDS)}
                  </Typography>
                </SidebarListButton>
              </Box>
            ))}
          </Box>
        ) : (
          <EmptyStateText>
            {filterActive
              ? t('book.navigation.starredHighlights.emptyFiltered')
              : t('book.navigation.starredHighlights.empty')}
          </EmptyStateText>
        )}
      </Collapsable>
    </Box>
  );
};
