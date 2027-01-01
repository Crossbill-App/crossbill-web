// PROTOTYPE - throwaway. Every book, author, highlight and note here is invented.

export type SourceKind = 'text' | 'highlight' | 'note' | 'digest';

export interface Source {
  id: string;
  kind: SourceKind;
  book: string;
  author: string;
  chapter: string;
  /** False for a source from a Book other than the one the chat is about. */
  isCurrentBook: boolean;
  /** A Note's title. */
  title?: string;
  text: string;
  /** A Chunk that overlaps a Highlight. */
  isHighlighted?: boolean;
}

export interface Reply {
  question: string;
  searches: string[];
  text: string;
}

const HERE = { book: 'The Patient Garden', author: 'Ines Halloran', isCurrentBook: true };
const THERE = { book: 'Salt and Timber', author: 'Oskar Venn', isCurrentBook: false };

export const CHAPTER = '4. Soil that remembers';

const ALL: Source[] = [
  {
    ...HERE,
    id: 's2',
    kind: 'text',
    chapter: CHAPTER,
    isHighlighted: true,
    text: 'A bed that is dug every spring never settles. The gardener breaks the threads that fungi have spent a year laying down, and the plants must begin the season as strangers to the ground they stand in. Leave the bed alone for three years and the difference can be felt in the hand: the soil holds together when pressed, and falls apart when touched.\n\nI did not believe this until I had ruined two beds and spared one. The spared bed drained after rain within the hour. The others stood in water until evening.',
  },
  {
    ...HERE,
    id: 's5',
    kind: 'text',
    chapter: '9. What the drought taught',
    text: 'In the dry summer the undug beds went eleven days longer without water than the dug ones. Nothing else divided them. They had the same seed, the same sun and the same neglect. What they had kept was structure, and structure is where a garden stores its water.',
  },
  {
    ...HERE,
    id: 's7',
    kind: 'highlight',
    chapter: '2. Against hurry',
    text: 'Most of what we call work in a garden is impatience with a tool in its hand.',
  },
  {
    ...HERE,
    id: 's8',
    kind: 'note',
    chapter: '2. Against hurry',
    title: 'Doing less as a skill',
    text: 'Halloran is not saying do nothing. She means learning which jobs the garden does without you, and then keeping out of its way.',
  },
  {
    ...THERE,
    id: 's12',
    kind: 'text',
    chapter: '6. Seasoning',
    text: 'Green oak moves. Cut it, stack it, and wait a year for every inch of its thickness, and it will have done its moving before you ask it to hold up a roof. The yards that skipped the waiting built faster, and then built the same roof again.',
  },
  {
    ...THERE,
    id: 's14',
    kind: 'digest',
    chapter: '7. The yard in winter',
    text: 'The chapter argues that idle months were part of the craft. Timber dried, tools were mended and mistakes were talked over, so the slow season set the quality of the fast one.',
  },
];

export const SOURCES: Record<string, Source> = Object.fromEntries(ALL.map((s) => [s.id, s]));

export const REPLIES: Reply[] = [
  {
    question: 'Why does she think digging is harmful? Does she come back to it later?',
    searches: ['harm of digging soil', 'undug beds later in the book'],
    text: 'She argues that digging destroys the structure that soil builds up over years. Fungal threads break, and the bed has to start again each spring [s2].\n\nShe does come back to it. In the drought chapter, the undug beds lasted **eleven days longer** without water, and she puts that down to structure alone [s5].\n\nIt also fits her wider point about hurry, which you highlighted: much garden work is "impatience with a tool in its hand" [s7]. Your own note reads this as a skill of knowing what to leave alone [s8].',
  },
  {
    question: 'Does Salt and Timber say anything similar?',
    searches: ['waiting and patience in craft'],
    text: 'Yes, about wood rather than soil. Venn says oak must dry for a year per inch before it is used, and that yards which skipped this had to build the same roof twice [s12]. He treats the idle winter as part of the craft too [s14].\n\nBoth authors describe **waiting as work that the material does for you** [s2][s12]. Halloran measures it in water kept, and Venn in roofs that stay up.',
  },
  {
    question: 'Does she mention worms anywhere?',
    searches: ['worms', 'earthworms in soil', 'animals living in the soil'],
    text: 'I searched the book and did not find a place where she discusses worms. The closest is her description of fungi in undug beds [s2], which is about soil life but not worms.',
  },
];
