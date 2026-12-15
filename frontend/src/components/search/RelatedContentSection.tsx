import type { ContentType } from '@/api/generated/model';
import { Carousel } from '@/components/carousel/Carousel.tsx';
import { CarouselItem } from '@/components/carousel/CarouselItem.tsx';
import { OptionalContent } from '@/components/dialogs/OptionalContent.tsx';
import { RelatedContentCard } from '@/components/search/RelatedContentCard.tsx';
import { useRelatedContent } from '@/components/search/useRelatedContent.ts';
import { SectionTitle } from '@/components/typography/SectionTitle.tsx';
import { useSettings } from '@/context/SettingsContext.tsx';
import { Box } from '@mui/material';

interface RelatedContentStripProps {
  title: string;
  contentType: ContentType;
  contentId: number | undefined;
}

/**
 * Trailing strip of semantically related content: one ranking, every type.
 *
 * Renders nothing when there is nothing to relate — every match scoring below
 * the endpoint's floor or the subject not being embedded yet arrive here as an
 * empty list, and none of them is worth a heading over an empty row.
 */
const RelatedContent = ({
  title,
  contentType,
  contentId,
}: RelatedContentStripProps & { contentId: number }) => {
  const rows = useRelatedContent({ contentType, contentId });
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

/**
 * The strip for one subject, fetched only when embeddings are on and the subject
 * exists: `content_id` is required, so without one the request cannot be honest.
 */
export const RelatedContentStrip = ({
  title,
  contentType,
  contentId,
}: RelatedContentStripProps) => {
  const { featureFlags } = useSettings();
  if (featureFlags?.embeddings !== true || contentId === undefined) return null;

  return (
    <OptionalContent>
      <RelatedContent title={title} contentType={contentType} contentId={contentId} />
    </OptionalContent>
  );
};
