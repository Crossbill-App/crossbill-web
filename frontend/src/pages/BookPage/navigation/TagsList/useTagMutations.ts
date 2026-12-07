import { getGetBookDetailsQueryKey } from '@/api/generated/books/books.ts';
import { TagInBook } from '@/api/generated/model';
import {
  UpdateTagMutationVariables,
  useCreateOrUpdateTagGroup,
  useDeleteTagGroup,
  useUpdateTag,
} from '@/api/generated/tags/tags.ts';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

export const useTagMutations = (bookId: number) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const mutationErrorHandler = useMutationErrorHandler();
  const cache = useCacheEvents();
  const [isProcessing, setIsProcessing] = useState(false);

  const replaceBookTag = (tagId: number, update: (tag: TagInBook) => TagInBook) => {
    queryClient.setQueryData(getGetBookDetailsQueryKey(bookId), (old: unknown) => {
      if (!old || typeof old !== 'object') return old;
      const bookData = old as { tags: TagInBook[] };
      return {
        ...bookData,
        tags: bookData.tags.map((tag) => (tag.id === tagId ? update(tag) : tag)),
      };
    });
  };

  const updateTagMutation = useUpdateTag({
    mutation: {
      onMutate: async ({ tagId, data }: UpdateTagMutationVariables) => {
        await queryClient.cancelQueries({
          queryKey: getGetBookDetailsQueryKey(bookId),
        });
        const previousBook = queryClient.getQueryData(getGetBookDetailsQueryKey(bookId));
        const { tag_group } = data;
        if (tag_group) {
          replaceBookTag(tagId, (tag) => ({ ...tag, tag_group_id: tag_group.tag_group_id }));
        }
        return { previousBook };
      },
      onSuccess: (updatedTag: TagInBook) => {
        replaceBookTag(updatedTag.id, () => updatedTag);
      },
      onError: (
        error: unknown,
        _variables: unknown,
        context: { previousBook: unknown } | undefined
      ) => {
        if (context?.previousBook) {
          queryClient.setQueryData(getGetBookDetailsQueryKey(bookId), context.previousBook);
        }
        mutationErrorHandler(t('book.navigation.tags.errors.moveTag'))(error);
      },
    },
  });

  const createOrUpdateGroupMutation = useCreateOrUpdateTagGroup({
    mutation: {
      onSuccess: () => cache.tagsChanged(bookId),
      onError: mutationErrorHandler(t('book.navigation.tags.errors.saveTagGroup')),
    },
  });

  const deleteGroupMutation = useDeleteTagGroup({
    mutation: {
      onSuccess: () => cache.tagsChanged(bookId),
      onError: mutationErrorHandler(t('book.navigation.tags.errors.deleteTagGroup')),
    },
  });

  const moveTagToGroup = (tagId: number, newGroupId: number | null) => {
    updateTagMutation.mutate({
      bookId,
      tagId,
      data: { tag_group: { tag_group_id: newGroupId } },
    });
  };

  const handleEditSubmit = async (groupId: number, value: string) => {
    if (!value.trim()) {
      return;
    }

    setIsProcessing(true);
    try {
      await createOrUpdateGroupMutation.mutateAsync({
        data: {
          book_id: bookId,
          id: groupId,
          name: value.trim(),
        },
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const handleDeleteGroup = async (groupId: number) => {
    setIsProcessing(true);
    try {
      await deleteGroupMutation.mutateAsync({
        tagGroupId: groupId,
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const handleAddGroup = async (newGroupName: string, onSuccess: () => void) => {
    if (!newGroupName.trim()) {
      onSuccess();
      return null;
    }

    setIsProcessing(true);
    try {
      const created = await createOrUpdateGroupMutation.mutateAsync({
        data: {
          book_id: bookId,
          name: newGroupName.trim(),
        },
      });
      onSuccess();
      return created.id;
    } catch {
      return null;
    } finally {
      setIsProcessing(false);
    }
  };

  return {
    isProcessing,
    handleEditSubmit,
    handleAddGroup,
    handleDeleteGroup,
    moveTagToGroup,
  };
};
