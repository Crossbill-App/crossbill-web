import { LottieScene } from '@/components/animations/LottieScene.tsx';
import { motion, useInView } from 'motion/react';
import { useRef } from 'react';
import animationJson from './crossbillPerched.json?raw';

/** Waits until it is on screen, so that the bird does not look around unseen. */
const CrossbillPerched = () => {
  const ref = useRef<HTMLDivElement>(null);
  const seen = useInView(ref, { once: true, amount: 0.5 });

  return (
    <motion.div
      ref={ref}
      initial={{ opacity: 0 }}
      animate={{ opacity: seen ? 1 : 0 }}
      transition={{ duration: 0.3 }}
      style={{ height: '100%' }}
    >
      {seen && <LottieScene animationJson={animationJson} />}
    </motion.div>
  );
};

export default CrossbillPerched;
