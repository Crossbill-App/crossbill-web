import { BookSort, SortOrder } from '@/api/generated/model';
import {
  READING_STAGE_LABELS,
  READING_STAGES,
  type ReadingStageValue,
} from '@/components/readingStage/readingStages.ts';
import { i18n } from '@/i18n';

/** A stage to show, or `no_stage` for the books the reader has not set one on. */
export type StageFilterValue = ReadingStageValue | 'no_stage';

export const STAGE_FILTERS: readonly StageFilterValue[] = [...READING_STAGES, 'no_stage'];

export const BOOK_SORTS = Object.values(BookSort);

export const SORT_ORDERS = Object.values(SortOrder);

export const DEFAULT_SORT: BookSort = 'title';

const SORT_KINDS = {
  title: 'text',
  author: 'text',
  date_added: 'date',
  recent_activity: 'date',
} as const satisfies Record<BookSort, 'text' | 'date'>;

/** The direction a sort starts in: names from A, dates from the newest. */
export const naturalOrder = (sort: BookSort): SortOrder =>
  SORT_KINDS[sort] === 'date' ? 'desc' : 'asc';

export const stageFilterLabel = (stage: StageFilterValue): string =>
  stage === 'no_stage' ? i18n.t('library.listControls.noStage') : READING_STAGE_LABELS[stage];

export const sortLabel = (sort: BookSort): string => i18n.t(`library.listControls.sorts.${sort}`);

export const sortLabels = (): Record<BookSort, string> => ({
  title: sortLabel('title'),
  author: sortLabel('author'),
  date_added: sortLabel('date_added'),
  recent_activity: sortLabel('recent_activity'),
});

export const orderLabel = (sort: BookSort, order: SortOrder): string =>
  i18n.t(`library.listControls.directions.${SORT_KINDS[sort]}.${order}`);

/** Adds or removes a stage, keeping the list in display order so equal selections share a URL. */
export const toggleStage = (
  stages: StageFilterValue[],
  toggled: StageFilterValue
): StageFilterValue[] =>
  STAGE_FILTERS.filter((stage) => stages.includes(stage) !== (stage === toggled));

export const isStageFilter = (value: unknown): value is StageFilterValue =>
  STAGE_FILTERS.includes(value as StageFilterValue);

export const isBookSort = (value: unknown): value is BookSort =>
  BOOK_SORTS.includes(value as BookSort);

export const isSortOrder = (value: unknown): value is SortOrder =>
  SORT_ORDERS.includes(value as SortOrder);

export interface StageFilterProps {
  stages: StageFilterValue[];
  onStageToggle: (stage: StageFilterValue) => void;
}

export interface SortProps {
  sort: BookSort;
  order: SortOrder;
  /** Picking another field starts it in its natural direction. */
  onSortChange: (sort: BookSort) => void;
  onOrderChange: (order: SortOrder) => void;
}
