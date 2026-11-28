/** A promise the test settles with `release`, for a handler to hold its answer on. */
export const aHold = () => {
  let release = () => {};
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { released, release };
};
