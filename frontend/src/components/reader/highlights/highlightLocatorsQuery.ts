/** How a locator derived from xpoints is fetched, by whoever needs one. */
export const LOCATORS_QUERY = {
  // Such a locator never moves, so a focus refetch would read the whole book again for
  // nothing; and a failure leaves the book unmarked, which is still the book.
  retry: false,
  refetchOnWindowFocus: false,
  staleTime: Infinity,
} as const;
