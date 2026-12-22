import { useRef, useState, type ChangeEvent, type FocusEvent, type KeyboardEvent } from 'react';
import { useResetOnChange } from './useResetOnChange';

interface UseCommitOnBlurOptions {
  /** The value the server holds. */
  saved: string;
  /** Saves a value the server does not have; rejects when the save fails. */
  onCommit: (value: string) => Promise<unknown>;
  /** Called when the reader enters the field, but not when focus returns with the window. */
  onEnter?: () => void;
  /** Called when the field is left, changed or not. */
  onBlur?: () => void;
  /** Called when Escape reverts the field. */
  onCancel?: () => void;
  /** Enter commits, Shift+Enter inserts a newline. Off for free-form prose. */
  submitOnEnter?: boolean;
}

export interface CommitOnBlurField {
  value: string;
  isDirty: boolean;
  /** Drop the local text and show `saved` again. */
  revert: () => void;
  /**
   * Commit the local text now, as leaving the field would. Resolves once the
   * save settles, with whether the text reached the server.
   */
  flush: () => Promise<boolean>;
  inputProps: {
    value: string;
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => void;
    onFocus: () => void;
    onBlur: (event: FocusEvent<HTMLElement>) => void;
    onKeyDown: (event: KeyboardEvent<HTMLDivElement>) => void;
  };
}

/**
 * A text field whose local text is committed when the reader leaves it.
 *
 * The caller keeps everything domain-shaped — which mutation runs, what an
 * empty value means, how a failure is shown.
 */
export const useCommitOnBlur = ({
  saved,
  onCommit,
  onEnter,
  onBlur,
  onCancel,
  submitOnEnter = true,
}: UseCommitOnBlurOptions): CommitOnBlurField => {
  // The text on screen while a save is in flight; `null` means the server's
  // value is what is shown.
  const [draft, setDraft] = useState<string | null>(null);
  const isFocused = useRef(false);
  // Leaving the window blurs the field but keeps it the active element, and
  // coming back focuses it again: the reader never left it.
  const blurredWithTheWindow = useRef(false);
  // The value last handed to `onCommit` and its save, so leaving the field again before
  // the refetch lands does not save it twice: for a create, two records rather than one.
  const committed = useRef<{ value: string; save: Promise<boolean> } | null>(null);
  // Set by Escape, so the blur it causes does not commit the reverted text.
  const cancelled = useRef(false);

  const revert = () => {
    setDraft(null);
    committed.current = null;
  };

  // While the field has focus the reader's text wins. Once they have left, the
  // refetched value takes over — dropping the draft any earlier would flash the
  // old text back between the save and the refetch.
  useResetOnChange([saved], () => {
    if (!isFocused.current) revert();
  });

  const value = draft ?? saved;

  const flush = (): Promise<boolean> => {
    if (committed.current?.value === value) return committed.current.save;
    if (value === saved) return Promise.resolve(true);
    const save = onCommit(value).then(
      () => true,
      () => {
        // The save never landed, so leaving the field again retries it.
        if (committed.current?.save === save) committed.current = null;
        return false;
      }
    );
    committed.current = { value, save };
    return save;
  };

  return {
    value,
    isDirty: value !== saved,
    revert,
    flush,
    inputProps: {
      value,
      onChange: (event) => {
        cancelled.current = false;
        committed.current = null;
        setDraft(event.target.value);
      },
      onFocus: () => {
        isFocused.current = true;
        if (!blurredWithTheWindow.current) onEnter?.();
        blurredWithTheWindow.current = false;
      },
      onBlur: (event) => {
        isFocused.current = false;
        blurredWithTheWindow.current = document.activeElement === event.currentTarget;
        if (cancelled.current) {
          cancelled.current = false;
        } else {
          void flush();
        }
        onBlur?.();
      },
      onKeyDown: (event) => {
        if (submitOnEnter && event.key === 'Enter' && !event.shiftKey) {
          // Blur rather than commit here, so the value is saved once whether
          // the reader finishes with Enter or by clicking away.
          event.preventDefault();
          (event.target as HTMLElement).blur();
        } else if (event.key === 'Escape') {
          // A dialog hosting the field closes on Escape; reverting the text is
          // what this Escape means.
          event.stopPropagation();
          cancelled.current = true;
          revert();
          onCancel?.();
        }
      },
    },
  };
};
