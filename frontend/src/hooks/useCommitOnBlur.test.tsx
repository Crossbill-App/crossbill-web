import { useCommitOnBlur, type CommitOnBlurField } from '@/hooks/useCommitOnBlur';
import { aHold } from '@tests/msw/hold';
import { expect, test, vi } from 'vitest';
import { render } from 'vitest-browser-react';
import { userEvent } from 'vitest/browser';

/** A field over a server value, the way the gist and digest answers use it. */
interface ProbeProps {
  saved: string;
  onCommit: (value: string) => Promise<unknown>;
  onEnter?: () => void;
  // Hands each render's field to the test, so it can flush without the field losing focus.
  onRender?: (field: CommitOnBlurField) => void;
}

const Probe = ({ saved, onCommit, onEnter, onRender }: ProbeProps) => {
  const field = useCommitOnBlur({ saved, onCommit, onEnter });
  onRender?.(field);

  return (
    <>
      <input aria-label="field" {...field.inputProps} />
      <button>elsewhere</button>
    </>
  );
};

/** A probe over `saved` whose saves stay in flight until the test settles them. */
const renderProbe = async (saved = '') => {
  const saves: ReturnType<typeof aHold>[] = [];
  const onCommit = vi.fn((_value: string) => {
    const save = aHold();
    saves.push(save);
    return save.released;
  });
  const latest: { field?: CommitOnBlurField } = {};
  const screen = await render(
    <Probe saved={saved} onCommit={onCommit} onRender={(field) => (latest.field = field)} />
  );

  return {
    screen,
    onCommit,
    saves,
    flush: () => latest.field!.flush(),
    field: screen.getByRole('textbox', { name: 'field' }),
    elsewhere: screen.getByRole('button', { name: 'elsewhere' }),
  };
};

/** What `promise` has settled to by now, or `'pending'`. */
const settledYet = <T,>(promise: Promise<T>) =>
  Promise.race([promise, Promise.resolve('pending' as const)]);

test('a value that reaches the server takes over from the local text', async () => {
  const { screen, onCommit, field, elsewhere } = await renderProbe();

  await userEvent.fill(field, 'typed');
  await userEvent.click(elsewhere);
  expect(onCommit).toHaveBeenCalledExactlyOnceWith('typed');

  // The refetch lands: same text, now from the server.
  await screen.rerender(<Probe saved="typed" onCommit={onCommit} />);
  await expect.element(field).toHaveValue('typed');

  // A later change made elsewhere is shown, because no local text is held.
  await screen.rerender(<Probe saved="edited elsewhere" onCommit={onCommit} />);
  await expect.element(field).toHaveValue('edited elsewhere');
});

test('a refetch landing mid-sentence does not overwrite what is being typed', async () => {
  const { screen, onCommit, field } = await renderProbe();

  await userEvent.fill(field, 'half a thou');

  // The #259 race: a response arrives while the reader is still typing.
  await screen.rerender(<Probe saved="from the server" onCommit={onCommit} />);

  await expect.element(field).toHaveValue('half a thou');
  expect(onCommit).not.toHaveBeenCalled();
});

test('leaving the field again before the refetch does not save twice', async () => {
  const { onCommit, field, elsewhere } = await renderProbe();

  await userEvent.fill(field, 'typed');
  await userEvent.click(elsewhere);

  // `saved` is still empty: the request is in flight. Leaving the untouched
  // field again would create a second record.
  await userEvent.click(field);
  await userEvent.click(elsewhere);

  expect(onCommit).toHaveBeenCalledExactlyOnceWith('typed');
});

test('Enter commits once, Escape reverts without committing', async () => {
  const { onCommit, field, elsewhere } = await renderProbe('saved text');

  await userEvent.fill(field, 'changed');
  await userEvent.keyboard('{Enter}');
  expect(onCommit).toHaveBeenCalledExactlyOnceWith('changed');

  await userEvent.fill(field, 'discarded');
  await userEvent.keyboard('{Escape}');
  await expect.element(field).toHaveValue('saved text');

  // The blur that follows Escape must not save the reverted text either.
  await userEvent.click(elsewhere);
  expect(onCommit).toHaveBeenCalledExactlyOnceWith('changed');
});

test('entering the field calls onEnter each time, but focus returning with the window does not', async () => {
  const onEnter = vi.fn();
  const screen = await render(
    <Probe saved="" onCommit={() => Promise.resolve()} onEnter={onEnter} />
  );
  const field = screen.getByRole('textbox', { name: 'field' });

  await userEvent.click(field);
  await userEvent.click(screen.getByRole('button', { name: 'elsewhere' }));
  await userEvent.click(field);
  // Leaving the window blurs the field but keeps it the active element, and
  // coming back focuses it again.
  field.element().dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
  field.element().dispatchEvent(new FocusEvent('focusin', { bubbles: true }));

  expect(onEnter).toHaveBeenCalledTimes(2);
});

test('a failed save lets leaving the field commit the same value again', async () => {
  const { onCommit, saves, field, elsewhere } = await renderProbe();

  await userEvent.fill(field, 'typed');
  await userEvent.click(elsewhere);
  saves[0].fail();
  await saves[0].released.catch(() => {});

  await userEvent.click(field);
  await userEvent.click(elsewhere);

  expect(onCommit.mock.calls).toEqual([['typed'], ['typed']]);
});

test('flush saves the unsaved text and resolves once the save lands', async () => {
  const { onCommit, saves, flush, field } = await renderProbe();

  await userEvent.fill(field, 'typed');
  const flushed = flush();

  expect(onCommit).toHaveBeenCalledExactlyOnceWith('typed');
  expect(await settledYet(flushed)).toBe('pending');

  saves[0].release();
  expect(await flushed).toBe(true);
});

test('flush reports a save that failed', async () => {
  const { saves, flush, field } = await renderProbe();

  await userEvent.fill(field, 'typed');
  const flushed = flush();
  saves[0].fail();

  expect(await flushed).toBe(false);
});

test('flush with nothing unsaved resolves at once without saving', async () => {
  const { onCommit, flush } = await renderProbe('saved text');

  expect(await settledYet(flush())).toBe(true);
  expect(onCommit).not.toHaveBeenCalled();
});

test('flush during a save waits for that save instead of sending the value again', async () => {
  const { onCommit, saves, flush, field, elsewhere } = await renderProbe();

  await userEvent.fill(field, 'typed');
  await userEvent.click(elsewhere);
  const flushed = flush();

  expect(await settledYet(flushed)).toBe('pending');
  saves[0].release();
  expect(await flushed).toBe(true);
  expect(onCommit).toHaveBeenCalledExactlyOnceWith('typed');
});
