/** An element on its way out takes no more clicks, keys or focus, and is not read out. */
export const leavingProps = (leaving: boolean) => ({
  inert: leaving,
  'aria-hidden': leaving || undefined,
});
