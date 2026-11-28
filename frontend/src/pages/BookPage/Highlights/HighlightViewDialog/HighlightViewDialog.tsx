import { useDeleteHighlights } from '@/api/generated/highlights/highlights.ts';
import type { Bookmark, TagInBook } from '@/api/generated/model';
import { FadeInOut } from '@/components/animations/FadeInOut.tsx';
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';
import { ConfirmationDialog } from '@/components/dialogs/ConfirmationDialog.tsx';
import { ProgressBar } from '@/components/dialogs/ProgressBar.tsx';
import { useDialogHorizontalNavigation } from '@/components/dialogs/useDialogHorizontalNavigation.ts';
import { TagInput } from '@/components/inputs/TagInput.tsx';
import { SavedIndicator } from '@/components/SavedIndicator.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { useImmediateTagMutation } from '@/pages/BookPage/Highlights/HighlightViewDialog/hooks/useImmediateTagMutation.ts';
import type { HighlightDialogController } from '@/pages/BookPage/Highlights/hooks/useHighlightDialog.ts';
import { Box, Stack } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { HighlightContent } from '../../common/HighlightContent.tsx';
import { HighlightStylePopover } from './components/HighlightStylePopover.tsx';
import { HighlightTabs } from './components/HighlightTabs.tsx';
import { Toolbar } from './components/Toolbar.tsx';

interface HighlightViewDialogProps {
  controller: HighlightDialogController;
  bookId: number;
  availableTags: TagInBook[];
  bookmarksByHighlightId: Record<number, Bookmark>;
}

export const HighlightViewDialog = ({
  controller,
  bookId,
  availableTags,
  bookmarksByHighlightId,
}: HighlightViewDialogProps) => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const [isEditingStyle, setIsEditingStyle] = useState(false);
  const [labelAnchorEl, setLabelAnchorEl] = useState<HTMLElement | null>(null);

  // Callers render this dialog only while a highlight is active
  const highlight = controller.activeItem!;
  const open = controller.activeId !== null;

  const currentBookmark = bookmarksByHighlightId[highlight.id] ?? undefined;

  const { isProcessing, saveStatus, currentTags, updateTagList } = useImmediateTagMutation({
    bookId,
    highlightId: highlight.id,
    initialTags: highlight.tags,
  });

  const { hasNavigation, navigation } = useDialogHorizontalNavigation({
    currentIndex: controller.activeIndex,
    totalCount: controller.totalCount,
    onNavigate: controller.navigateToIndex,
  });

  const deleteHighlightMutation = useDeleteHighlights({
    mutation: {
      onSuccess: () => {
        cache.bookChanged(bookId);
        controller.close();
      },
      onError: mutationErrorHandler(t('highlights.viewDialog.errors.deleteHighlight')),
    },
  });

  const handleDelete = () => {
    setDeleteConfirmOpen(true);
  };

  const handleConfirmDelete = () => {
    setDeleteConfirmOpen(false);
    deleteHighlightMutation.mutate({
      bookId,
      data: { highlight_ids: [highlight.id] },
    });
  };

  const handleClose = () => {
    cache.tagsChanged(bookId);
    controller.close(highlight.id);
  };

  const handleLabelClick = () => {
    if (highlight.label?.highlight_style_id) {
      setIsEditingStyle(true);
    }
  };

  const isLoading = deleteHighlightMutation.isPending;

  const titleText = highlight.chapter ? `${highlight.chapter}` : t('common.entities.highlight');
  const title = <CommonDialogTitle>{titleText}</CommonDialogTitle>;

  // Shared content for both layouts
  const renderContent = () => (
    <Box key={highlight.id}>
      <Stack
        sx={{
          gap: 1,
        }}
      >
        <Box>
          <TagInput
            value={currentTags}
            onChange={updateTagList}
            availableTags={availableTags}
            isProcessing={isProcessing}
            disabled={isLoading}
          />
          <SavedIndicator status={saveStatus} sx={{ textAlign: 'right' }} />
        </Box>
        <HighlightTabs highlight={highlight} bookId={bookId} disabled={isLoading} />
      </Stack>
    </Box>
  );

  return (
    <CommonDialog
      open={open}
      onClose={handleClose}
      maxWidth="md"
      isLoading={isLoading}
      isPending={controller.isPending}
      contentKey={highlight.id}
      title={title}
      headerElement={
        hasNavigation ? (
          <ProgressBar currentIndex={controller.activeIndex} totalCount={controller.totalCount} />
        ) : undefined
      }
      navigation={navigation}
    >
      <FadeInOut ekey={highlight.id}>
        <HighlightContent
          highlight={highlight}
          onLabelClick={handleLabelClick}
          labelRef={setLabelAnchorEl}
          actions={
            <Toolbar
              highlightId={highlight.id}
              bookId={bookId}
              highlightText={highlight.text}
              bookmark={currentBookmark}
              onDelete={handleDelete}
              disabled={isLoading}
            />
          }
        />
      </FadeInOut>
      {renderContent()}

      <ConfirmationDialog
        open={deleteConfirmOpen}
        onClose={() => setDeleteConfirmOpen(false)}
        onConfirm={handleConfirmDelete}
        message={t('highlights.viewDialog.deleteConfirm.message')}
        confirmText={t('common.actions.delete')}
        confirmColor="error"
        isLoading={isLoading}
      />

      {highlight.label?.highlight_style_id && (
        <HighlightStylePopover
          anchorEl={labelAnchorEl}
          open={isEditingStyle && labelAnchorEl !== null}
          onClose={() => setIsEditingStyle(false)}
          styleId={highlight.label.highlight_style_id}
          currentLabel={highlight.label.text}
          bookId={bookId}
          highlightId={highlight.id}
        />
      )}
    </CommonDialog>
  );
};
