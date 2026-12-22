import { useEffect, useState } from 'react';

/** Whether the clamped element hides some of `content`; measured only while collapsed. */
export const useOverflows = (
  ref: React.RefObject<HTMLElement | null>,
  content: string | null,
  expanded: boolean
) => {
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
  }, [ref, content, expanded]);

  return overflows;
};
