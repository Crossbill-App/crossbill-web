import { ShowMoreButton } from '@/components/buttons/ShowMoreButton.tsx';
import { useResetOnChange } from '@/hooks/useResetOnChange.ts';
import { clampToLines } from '@/utils/clampToLines.ts';
import { Box, type ButtonProps, type SxProps, type Theme } from '@mui/material';
import { type ReactNode, type RefObject, useEffect, useRef, useState } from 'react';

interface ExpandableTextProps {
  text: string;
  lines: number;
  children: ReactNode;
  sx?: SxProps<Theme>;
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

export const ExpandableText = ({ text, lines, children, sx, toggleColor }: ExpandableTextProps) => {
  const [expanded, setExpanded] = useState(false);
  const clamped = useRef<HTMLDivElement>(null);
  const overflows = useOverflows(clamped, text, expanded);
  // A route keeps its page mounted across a param change, so new text can
  // arrive in an expanded instance.
  useResetOnChange([text], () => setExpanded(false));

  return (
    <>
      <Box
        ref={clamped}
        sx={[...(Array.isArray(sx) ? sx : [sx]), !expanded && clampToLines(lines)]}
      >
        {children}
      </Box>
      {(overflows || expanded) && (
        <ShowMoreButton
          color={toggleColor}
          expanded={expanded}
          onToggle={() => setExpanded(!expanded)}
        />
      )}
    </>
  );
};
