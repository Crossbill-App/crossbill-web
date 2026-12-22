/** A promise the test settles with `release` or `fail`, for a handler to hold its answer on. */
export const aHold = () => {
  const settle = { release: () => {}, fail: () => {} };
  const released = new Promise<void>((resolve, reject) => {
    settle.release = resolve;
    settle.fail = () => reject(new Error('held answer failed'));
  });
  return { released, ...settle };
};
