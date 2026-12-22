import type { QueryClient } from '@tanstack/react-query';
import { expect } from 'vitest';
import { cleanup } from 'vitest-browser-react';
import { awaitedApiRequests } from './openRequests';

/** `count` animation frames gone by: what a render or a scroll lands on. */
export const afterFrames = async (count = 2) => {
  for (let frame = 0; frame < count; frame++) {
    await new Promise((resolve) => requestAnimationFrame(resolve));
  }
};

/**
 * Every request answered but the held ones, and two frames for the answers to
 * render: every `/api/` request the page sent, on `client` or straight through
 * axios. `held` requests are held on `client`, `heldOffTheClient` ones off it.
 *
 * What a test proving that something did *not* happen waits on: the absence
 * it asserts is then an answer acted on, not one still on its way. A frame
 * goes by first, since a request can start a tick after what asked for it.
 */
export const afterTheAnswersRender = async (
  client: QueryClient,
  { held = 0, heldOffTheClient = 0 } = {}
) => {
  await afterFrames(1);
  await expect
    .poll(() => ({
      onTheClient: client.isFetching() + client.isMutating(),
      awaited: awaitedApiRequests(),
    }))
    .toEqual({ onTheClient: held, awaited: held + heldOffTheClient });
  await afterFrames(2);
};

/**
 * Unmounts, then waits until every `fetch` the unmount sent is answered.
 *
 * A reader leaving a book sends its Page Views with a `keepalive` fetch sent
 * from the unmount itself, outside any query client. Waiting on that request
 * is what lands the Push on the handlers of the test that made it, and what
 * lets a test prove that no such Push went out.
 */
export const unmountAndAwaitItsPushes = async (unmount: () => void = cleanup) => {
  const sent: Promise<Response>[] = [];
  const realFetch = window.fetch;
  window.fetch = (...args) => {
    const request = realFetch(...args);
    sent.push(request);
    return request;
  };
  try {
    unmount();
  } finally {
    window.fetch = realFetch;
  }
  await Promise.allSettled(sent);
};

/** `read` in every frame, until its result has changed and then stayed the same for ten. */
export const framesUntilStill = async <T>(read: () => T): Promise<T[]> => {
  const frames = [read()];
  const isStill = () => {
    const [last, ...before] = frames.map((frame) => JSON.stringify(frame)).reverse();
    const changedAt = before.findIndex((frame) => frame !== last);
    return changedAt >= 10;
  };
  while (!isStill()) {
    await afterFrames(1);
    frames.push(read());
  }
  return frames;
};
