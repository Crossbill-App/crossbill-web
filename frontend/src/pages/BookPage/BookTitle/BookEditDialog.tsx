import { useDeleteBook, useUpdateBook } from '@/api/generated/books/books.ts';
import { BookDetails } from '@/api/generated/model';
import { BookCover } from '@/components/BookCover.tsx';
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { ConfirmationDialog } from '@/components/dialogs/ConfirmationDialog.tsx';
import { RHFTextField } from '@/components/inputs/RHFTextField.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { DeleteIcon } from '@/theme/Icons.tsx';
import { Box, Button, Typography } from '@mui/material';
import { useNavigate } from '@tanstack/react-router';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';

const DESCRIPTION_MAX_LENGTH = 5000;

const seedDescription = (description: string | null | undefined) =>
  (description ?? '').slice(0, DESCRIPTION_MAX_LENGTH);

interface BookEditDialogProps {
  book: BookDetails;
  open: boolean;
  onClose: () => void;
}

export const BookEditDialog = ({ book, open, onClose }: BookEditDialogProps) => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const navigate = useNavigate();
  const mutationErrorHandler = useMutationErrorHandler();
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);

  const deleteBookMutation = useDeleteBook({
    mutation: {
      onSuccess: () => {
        cache.booksListChanged();
        onClose();
        navigate({ to: '/library' });
      },
      onError: mutationErrorHandler(t('book.editDialog.errors.deleteBook')),
    },
  });

  const handleDelete = () => {
    setDeleteConfirmOpen(true);
  };

  const handleConfirmDelete = () => {
    setDeleteConfirmOpen(false);
    deleteBookMutation.mutate({ bookId: book.id });
  };

  const isDeleting = deleteBookMutation.isPending;

  const {
    control,
    handleSubmit,
    reset,
    formState: { isDirty },
  } = useForm<{ description: string }>({
    defaultValues: { description: seedDescription(book.description) },
  });

  useEffect(() => {
    if (open) reset({ description: seedDescription(book.description) });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const updateBookMutation = useUpdateBook({
    mutation: {
      onSuccess: () => {
        cache.bookChanged(book.id);
        onClose();
      },
      onError: mutationErrorHandler(t('book.editDialog.errors.saveDescription')),
    },
  });

  const onSubmit = ({ description }: { description: string }) =>
    updateBookMutation.mutate({
      bookId: book.id,
      data: { description: description.trim() || null },
    });

  const isSaving = updateBookMutation.isPending;

  return (
    <CommonDialog
      open={open}
      onClose={onClose}
      maxWidth="sm"
      isLoading={isDeleting || isSaving}
      title={t('book.shared.manageBook')}
      footerActions={
        <Box sx={{ display: 'flex', gap: 1, width: '100%', justifyContent: 'flex-end' }}>
          <Button onClick={onClose} disabled={isSaving || isDeleting}>
            {t('common.actions.cancel')}
          </Button>
          <Button
            onClick={handleSubmit(onSubmit)}
            variant="contained"
            disabled={!isDirty || isSaving || isDeleting}
          >
            {isSaving ? t('common.status.saving') : t('common.actions.save')}
          </Button>
        </Box>
      }
    >
      <Box
        sx={{
          display: 'flex',
          flexDirection: 'column',
          gap: 3,
        }}
      >
        {/* Book Info Display */}
        <Box
          sx={{
            display: 'flex',
            flexDirection: { xs: 'column', sm: 'row' },
            gap: 2,
            alignItems: { xs: 'center', sm: 'flex-start' },
            mt: 3,
          }}
        >
          <BookCover
            coverFile={book.cover_file ?? null}
            title={book.title}
            blurhash={book.cover_blurhash}
            width="120px"
            height="180px"
            objectFit="cover"
            sx={{ borderRadius: 1 }}
          />
          <Box
            sx={{
              flex: 1,
              textAlign: { xs: 'center', sm: 'left' },
              width: { xs: '100%', sm: 'auto' },
            }}
          >
            <Typography variant="h6" gutterBottom>
              {book.title}
            </Typography>
            <Typography
              variant="body2"
              gutterBottom
              sx={{
                color: 'text.secondary',
              }}
            >
              {book.authors || t('common.fallbacks.unknownAuthor')}
            </Typography>
            {book.isbn && (
              <Typography
                variant="body2"
                gutterBottom
                sx={{
                  color: 'text.secondary',
                }}
              >
                {t('book.editDialog.isbn', { isbn: book.isbn })}
              </Typography>
            )}
            <Button
              onClick={handleDelete}
              color="error"
              size="small"
              startIcon={<DeleteIcon />}
              disabled={isDeleting || isSaving}
              sx={{ mt: 1 }}
            >
              {isDeleting ? t('common.status.deleting') : t('common.actions.delete')}
            </Button>
          </Box>
        </Box>

        <RHFTextField
          name="description"
          control={control}
          label={t('book.editDialog.description.label')}
          multiline
          minRows={4}
          maxRows={5}
          fullWidth
          disabled={isSaving}
          slotProps={{ htmlInput: { maxLength: DESCRIPTION_MAX_LENGTH } }}
          helperText={
            (book.description?.length ?? 0) > DESCRIPTION_MAX_LENGTH
              ? t('book.editDialog.description.helperShortened', { limit: DESCRIPTION_MAX_LENGTH })
              : t('book.editDialog.description.helper')
          }
        />
      </Box>

      <ConfirmationDialog
        open={deleteConfirmOpen}
        onClose={() => setDeleteConfirmOpen(false)}
        onConfirm={handleConfirmDelete}
        message={t('book.editDialog.deleteConfirm.message', { title: book.title })}
        confirmText={t('common.actions.delete')}
        confirmColor="error"
        isLoading={isDeleting}
      />
    </CommonDialog>
  );
};
