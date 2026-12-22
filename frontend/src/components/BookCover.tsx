import { BookCoverIcon } from '@/theme/Icons.tsx';
import { coverUrl } from '@/utils/coverUrl.ts';
import { Box, type SxProps, type Theme } from '@mui/material';
import { useState, type CSSProperties } from 'react';
import { Blurhash } from 'react-blurhash';
import { useTranslation } from 'react-i18next';

/** Neutral gray fallback for books without a generated blurhash. */
const FALLBACK_BLURHASH = 'L6PZfSi_.AyE_3t7t7R**0o#DgR4';

const FILL: CSSProperties = { position: 'absolute', inset: 0, width: '100%', height: '100%' };

export interface BookCoverProps {
  coverFile: string | null;
  title: string;
  /**
   * Blurhash string for placeholder. Falls back to a neutral default if null.
   */
  blurhash?: string | null;
  width?: number | string | { xs?: number | string; sm?: number | string };
  height?: number | string | { xs?: number | string; sm?: number | string };
  sx?: SxProps<Theme>;
}

interface CoverIconProps {
  height: BookCoverProps['height'];
}

const CoverIcon = ({ height }: CoverIconProps) => (
  <Box
    sx={{
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      width: '100%',
      height: '100%',
      bgcolor: 'action.hover',
    }}
  >
    <BookCoverIcon
      sx={{ fontSize: (typeof height === 'number' ? height : 200) * 0.4, color: 'text.disabled' }}
    />
  </Box>
);

interface CoverImageProps {
  url: string;
  title: string;
  blurhash: string | null | undefined;
  onError: () => void;
}

/** The blurhash stays under the image, so the fade never shows the page behind. */
const CoverImage = ({ url, title, blurhash, onError }: CoverImageProps) => {
  const { t } = useTranslation();
  const [loaded, setLoaded] = useState(false);

  return (
    <>
      <Blurhash hash={blurhash || FALLBACK_BLURHASH} width="100%" height="100%" />
      <img
        // An image the browser already holds is complete here, before the first paint.
        ref={(image) => {
          if (image?.complete && image.naturalWidth > 0) setLoaded(true);
        }}
        src={url}
        alt={t('components.bookCover.alt', { title })}
        style={{
          ...FILL,
          objectFit: 'cover',
          opacity: loaded ? 1 : 0,
          transition: 'opacity 0.3s ease-in',
        }}
        onLoad={() => setLoaded(true)}
        onError={onError}
      />
    </>
  );
};

export const BookCover = ({
  coverFile,
  title,
  blurhash,
  width = '100%',
  height = 200,
  sx,
}: BookCoverProps) => {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const url = coverFile ? coverUrl(coverFile) : null;

  return (
    <Box
      className="book-cover"
      sx={{
        width,
        height,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        overflow: 'hidden',
        position: 'relative',
        ...sx,
      }}
    >
      {url && url !== failedUrl ? (
        <CoverImage
          key={url}
          url={url}
          title={title}
          blurhash={blurhash}
          onError={() => setFailedUrl(url)}
        />
      ) : (
        <CoverIcon height={height} />
      )}
    </Box>
  );
};
