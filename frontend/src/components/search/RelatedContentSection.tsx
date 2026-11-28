import type { ContentType } from '@/api/generated/model';
import { Carousel } from '@/components/carousel/Carousel.tsx';
import { CarouselItem } from '@/components/carousel/CarouselItem.tsx';
import type { GlobalSearchRow } from '@/components/search/globalSearchRows.ts';
import { RelatedContentCard } from '@/components/search/RelatedContentCard.tsx';
import { useRelatedItems } from '@/components/search/useRelatedItems.ts';
import { SectionTitle } from '@/components/typography/SectionTitle.tsx';
import { useSettings } from '@/context/SettingsContext.tsx';
import { Box } from '@mui/material';

interface RelatedContentSectionProps {
  title: string;
  rows: GlobalSearchRow[];
}

/**
 * Trailing strip of semantically related content: one ranking, every type.
 *
 * Renders nothing when there is nothing to relate — the feature being off, the
 * anchor not being embedded yet and every match scoring below the endpoint's
 * floor all arrive here as an empty list, and none of them is worth a heading
 * over an empty row.
 */
const RelatedContentSection = ({ title, rows }: RelatedContentSectionProps) => {
  if (rows.length === 0) return null;

  return (
    <Box sx={{ gap: 1, display: 'flex', flexDirection: 'column' }}>
      <SectionTitle component="h3">{title}</SectionTitle>
      <Carousel aria-label={title}>
        {rows.map((row) => (
          <CarouselItem key={row.key}>
            <RelatedContentCard row={row} />
          </CarouselItem>
        ))}
      </Carousel>
    </Box>
  );
};

interface RelatedContentStripProps {
  title: string;
  contentType: ContentType;
  contentId: number | undefined;
}

const LoadedRelatedContent = ({
  title,
  contentType,
  contentId,
}: RelatedContentStripProps & { contentId: number }) => (
  <RelatedContentSection title={title} rows={useRelatedItems({ contentType, contentId })} />
);

/**
 * The strip for one anchor, fetched only when embeddings are on and the anchor
 * exists: `content_id` is required, so without one the request cannot be honest.
 */
export const RelatedContentStrip = ({
  title,
  contentType,
  contentId,
}: RelatedContentStripProps) => {
  const { featureFlags } = useSettings();
  if (featureFlags?.embeddings !== true || contentId === undefined) return null;

  return <LoadedRelatedContent title={title} contentType={contentType} contentId={contentId} />;
};
