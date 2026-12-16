import { Box } from '@mui/material';
import lottie from 'lottie-web/build/player/lottie_light';
import { useReducedMotion } from 'motion/react';
import { useEffect, useRef } from 'react';
import animationJson from './crossbillPinecone.json?raw';

const CrossbillPinecone = () => {
  const containerRef = useRef<HTMLDivElement>(null);
  const prefersReducedMotion = useReducedMotion();

  useEffect(() => {
    if (!containerRef.current) return;
    const animation = lottie.loadAnimation({
      container: containerRef.current,
      renderer: 'svg',
      loop: false,
      autoplay: !prefersReducedMotion,
      animationData: JSON.parse(animationJson) as unknown,
    });
    if (prefersReducedMotion) animation.goToAndStop(animation.totalFrames - 1, true);
    return () => animation.destroy();
  }, [prefersReducedMotion]);

  return (
    <Box
      ref={containerRef}
      aria-hidden
      sx={{
        height: '100%',
        '& svg': { overflow: 'visible' },
        '& svg > g': { clipPath: 'none' },
      }}
    />
  );
};

export default CrossbillPinecone;
