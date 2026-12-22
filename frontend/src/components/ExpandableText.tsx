import { useResetOnChange } from '@/hooks/useResetOnChange.ts';
import { clampToLines, type LineCount } from '@/utils/clampToLines.ts';
import { Box, Button, type ButtonProps } from '@mui/material';
import { type ReactNode, type RefObject, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

interface ExpandableTextProps {
  text: string;
  lines: LineCount;
  children: ReactNode;
  toggleColor?: ButtonProps['color'];
}

/** Whether the clamped element hides some of `text`; measured only while collapsed. */
const useOverflows = (ref: RefObject<HTMLElement | null>, text: string, expanded: boolean) => {
  const [overflows, setOverflows] = useState(false);

  useEffect(() => {
    const element = ref.current;
    if (!element || expanded) return;

    const measure = () => setOverflows(element.scrollHeight > element.clientHeight);
    measure();

    const observer = new ResizeObserver(measure);
    observer.observe(element);

    // The clamp pins the element's height, so a web font swapping in changes
    // only the line count, which the observer cannot see: measure again then.
    let stale = false;
    void document.fonts.ready.then(() => {
      if (!stale) measure();
    });

    return () => {
      stale = true;
      observer.disconnect();
    };
  }, [ref, text, expanded]);

  return overflows;
};

export const ExpandableText = ({ text, lines, children, toggleColor }: ExpandableTextProps) => {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const clamped = useRef<HTMLDivElement>(null);
  const overflows = useOverflows(clamped, text, expanded);
  useResetOnChange([text], () => setExpanded(false));

  return (
    <>
      <Box ref={clamped} sx={expanded ? undefined : clampToLines(lines)}>
        {children}
      </Box>
      {(overflows || expanded) && (
        <Button
          variant="text"
          size="small"
          color={toggleColor}
          sx={{ px: 0 }}
          onClick={() => setExpanded(!expanded)}
          aria-expanded={expanded}
        >
          {expanded ? t('common.actions.showLess') : t('common.actions.showMore')}
        </Button>
      )}
    </>
  );
};
