import { setupWorker } from 'msw/browser';
import { authHandlers } from './auth';
import { unnamedGlobalHighlightLabels } from './globalHighlightLabelApi';

// Settings lists the global labels on every visit, so reading an unnamed set
// is a default alongside the auth bootstrap. Writing one stays opt-in.
export const worker = setupWorker(...authHandlers, unnamedGlobalHighlightLabels);
