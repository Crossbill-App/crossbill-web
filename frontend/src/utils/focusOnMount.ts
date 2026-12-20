/**
 * A ref that focuses its element once mounted, in place of autoFocus: StrictMode
 * attaches it again before remounting a dialog's focus trap, which then leaves
 * the focus where it is instead of moving it to the dialog.
 */
export const focusOnMount = (element: HTMLElement | null) => {
  element?.focus();
};
