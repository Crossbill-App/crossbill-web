import { writeFileSync } from 'node:fs';

const OUTPUT = new URL(
  '../src/components/features/flashcards/review/crossbillPinecone.json',
  import.meta.url
);

const FRAME_RATE = 75;
const LAST_FRAME = 200;
const SIZE = { width: 1200, height: 960 };

const COLORS = {
  outline: '#4f1e08',
  body: '#da9c5c',
  wing: '#a15c22',
  beakLower: '#b56929',
  seedWing: '#ebc592',
  shadow: '#4f1e08',
};

const TAP = 24;
const BURST = 54;
const CHEER = 88;

const round = (value) => Math.round(value * 100) / 100;
const flat = (value) => (Array.isArray(value) ? value.map(round) : [round(value)]);

const EASES = {
  linear: [0.333, 0.333, 0.667, 0.667],
  inOut: [0.42, 0, 0.58, 1],
  in: [0.6, 0, 0.9, 0.6],
  out: [0.1, 0.6, 0.35, 1],
  overshoot: [0.2, 1.5, 0.4, 1],
};

const fixed = (value) => ({ a: 0, k: Array.isArray(value) ? value.map(round) : round(value) });

/** Takes [frame, value, ease], where the ease leads to the next keyframe. */
const animated = (frames) => ({
  a: 1,
  k: frames.map(([t, value, ease = 'inOut'], index) => {
    if (index === frames.length - 1) return { t, s: flat(value) };
    const [ox, oy, ix, iy] = EASES[ease];
    return { t, s: flat(value), o: { x: [ox], y: [oy] }, i: { x: [ix], y: [iy] } };
  }),
});

const color = (hex) => ({
  a: 0,
  k: [1, 3, 5].map((start) => round(parseInt(hex.slice(start, start + 2), 16) / 255)).concat(1),
});

/** Reads an SVG path made of absolute M, L, C and Z commands. */
const path = (d) => {
  const numbers = (text) => (text.match(/-?[\d.]+/g) ?? []).map(Number);
  const points = [];
  for (const [, command, args] of d.matchAll(/([MLC])([^MLCZ]*)/g)) {
    const n = numbers(args);
    if (command === 'C') {
      points.at(-1).out = [n[0], n[1]];
      points.push({ at: [n[4], n[5]], in: [n[2], n[3]] });
    } else {
      points.push({ at: [n[0], n[1]] });
    }
  }
  const closed = d.includes('Z');
  const first = points[0];
  const last = points.at(-1);
  if (closed && points.length > 1 && first.at[0] === last.at[0] && first.at[1] === last.at[1]) {
    first.in = last.in;
    points.pop();
  }
  const relative = (handle, at) =>
    handle ? [round(handle[0] - at[0]), round(handle[1] - at[1])] : [0, 0];
  return {
    ty: 'sh',
    ks: fixedShape({
      c: closed,
      v: points.map((point) => point.at),
      i: points.map((point) => relative(point.in, point.at)),
      o: points.map((point) => relative(point.out, point.at)),
    }),
  };
};
const fixedShape = (k) => ({ a: 0, k });

const ellipse = (x, y, width, height) => ({
  ty: 'el',
  p: fixed([x, y]),
  s: fixed([width, height]),
});
const fill = (hex, opacity = 100) => ({ ty: 'fl', c: color(hex), o: fixed(opacity), r: 1 });
const stroke = (hex, width) => ({
  ty: 'st',
  c: color(hex),
  o: fixed(100),
  w: fixed(width),
  lc: 2,
  lj: 2,
});
const group = (...items) => ({
  ty: 'gr',
  it: [
    ...items,
    {
      ty: 'tr',
      p: fixed([0, 0]),
      a: fixed([0, 0]),
      s: fixed([100, 100]),
      r: fixed(0),
      o: fixed(100),
    },
  ],
});

const layers = [];
const layer = ({ pivot = [0, 0], at = pivot, rotation, scale, opacity, parent, ...rest }) => {
  const built = {
    ddd: 0,
    ind: layers.length + 1,
    ty: 4,
    sr: 1,
    ks: {
      a: fixed(pivot),
      p: Array.isArray(at) ? fixed(at) : at,
      r: rotation ?? fixed(0),
      s: scale ?? fixed([100, 100]),
      o: opacity ?? fixed(100),
    },
    ...(parent ? { parent: parent.ind } : {}),
    ip: 0,
    op: LAST_FRAME + 1,
    st: 0,
    bm: 0,
    ...rest,
  };
  layers.push(built);
  return built;
};
const nullLayer = (options) => layer({ ...options, shapes: [] });

// Seeded, so that a rebuild writes the same file.
let randomState = 7;
const random = () => {
  randomState = (randomState * 16807) % 2147483647;
  return randomState / 2147483647;
};
const between = (low, high) => low + random() * (high - low);

const HEAD_PIVOT = [560, 400];
const HIP = [510, 740];
const SOLE = 812;
const GROUND = 850;
const CONE = { x: 975, base: 880 };
const CONE_LIFT = CONE.base - GROUND;

const bird = nullLayer({
  pivot: [HIP[0], SOLE],
  at: animated([
    [CHEER + 4, [HIP[0], GROUND], 'out'],
    [CHEER + 15, [HIP[0], GROUND - 46], 'in'],
    [CHEER + 26, [HIP[0], GROUND], 'out'],
    [CHEER + 36, [HIP[0], GROUND - 24], 'in'],
    [CHEER + 46, [HIP[0], GROUND]],
  ]),
});

const torso = nullLayer({
  parent: bird,
  pivot: HIP,
  rotation: animated([
    [0, 0],
    [12, -5, 'in'],
    [TAP, 11, 'out'],
    [34, 3],
    [42, -8, 'in'],
    [BURST, 15, 'out'],
    [BURST + 12, 13],
    [CHEER + 2, -4],
    [CHEER + 20, 0],
  ]),
});

const head = nullLayer({
  pivot: HEAD_PIVOT,
  parent: torso,
  rotation: animated([
    [0, 0],
    [12, -12, 'in'],
    [TAP, 34, 'out'],
    [34, 10],
    [42, -18, 'in'],
    [BURST, 40, 'out'],
    [BURST + 12, 36],
    [CHEER + 2, -14],
    [CHEER + 20, -4],
    [CHEER + 58, -4],
    [CHEER + 78, 0],
  ]),
});

const cone = nullLayer({
  pivot: [CONE.x, CONE.base],
  at: [CONE.x, GROUND],
  rotation: animated([
    [TAP, 0, 'out'],
    [TAP + 5, 7],
    [TAP + 11, -4],
    [TAP + 17, 0],
    [BURST, 0, 'out'],
    [BURST + 5, 8],
    [BURST + 13, -5],
    [BURST + 21, 2],
    [BURST + 28, 0],
  ]),
  scale: animated([
    [BURST, [100, 100], 'out'],
    [BURST + 4, [110, 88]],
    [BURST + 13, [97, 106]],
    [BURST + 22, [100, 100]],
  ]),
});

const seedShapes = () => [
  group(
    path('M 0 6 C -11 -2 -11 -20 0 -27 C 11 -20 11 -2 0 6 Z'),
    stroke(COLORS.outline, 6),
    fill(COLORS.outline)
  ),
  group(
    path('M -5 -20 C -26 -46 -20 -86 4 -94 C 24 -82 24 -44 6 -20 Z'),
    stroke(COLORS.outline, 12),
    fill(COLORS.seedWing)
  ),
];

const SEED_COUNT = 10;
const SEED_STEP = 5;

// A seed drifting past the raised beak looks stuck to it.
const passesBeak = ([frame, [x, y]]) =>
  frame >= CHEER - 10 && x > 760 && x < 960 && y > 190 && y < 460;

const LANDING = { from: 705, to: 1180 };
const DRAG = 0.96;

const seedFlight = (index) => {
  const launch = BURST + 1 + Math.floor(index / 3);
  const floor = GROUND + between(-6, 24);
  const start = { x: CONE.x + between(-40, 40), y: 660 + between(-50, 30) };
  const slot = ((index * 3) % SEED_COUNT) / (SEED_COUNT - 1);
  const landingX = LANDING.from + slot * (LANDING.to - LANDING.from) + between(-28, 28);

  const heights = [start.y];
  // Seeds bound for the bird's side fly low, under the beak.
  let vy = slot < 0.35 ? -between(10, 18) : -between(21, 31);
  while (heights.at(-1) < floor) {
    vy = Math.min(vy * 0.975 + 0.5, 7);
    heights.push(Math.min(heights.at(-1) + vy, floor));
  }
  const duration = heights.length - 1;
  const sway = between(8, 20);
  const phase = between(0, Math.PI * 2);
  const positions = heights
    .map((y, step) => {
      const travelled = (1 - DRAG ** step) / (1 - DRAG ** duration);
      const flutter = Math.min(1, step / 40, (duration - step) / 20);
      const x = start.x + (landingX - start.x) * travelled;
      return [launch + step, [x + Math.sin(phase + step / 9) * sway * flutter, y], 'linear'];
    })
    .filter((_, step) => step % SEED_STEP === 0 || step === duration);
  if (launch + duration > LAST_FRAME || positions.some(passesBeak)) return seedFlight(index);

  const turns = (random() > 0.5 ? 1 : -1) * 360;
  const lying = (random() > 0.5 ? 90 : -90) + between(-14, 14);
  return {
    ip: launch,
    at: animated(positions),
    rotation: animated([
      [launch, lying - turns - between(40, 160), 'out'],
      [launch + duration, lying],
    ]),
    scale: fixed(Array(2).fill(between(90, 115))),
  };
};

layer({
  nm: 'wing',
  parent: torso,
  pivot: [510, 350],
  rotation: animated([
    [0, 0],
    [CHEER + 4, 0, 'out'],
    [CHEER + 12, 30],
    [CHEER + 20, -4],
    [CHEER + 28, 26],
    [CHEER + 36, -3],
    [CHEER + 44, 14],
    [CHEER + 54, 0],
  ]),
  shapes: [
    group(path('M 238 505 C 330 508 410 488 462 452'), stroke(COLORS.outline, 22)),
    group(path('M 208 572 C 270 573 330 562 374 541'), stroke(COLORS.outline, 18)),
    group(
      path(
        'M 190 573 C 270 465 340 365 410 327 C 490 292 567 330 567 398 C 567 490 460 572 325 597 C 290 602 235 590 190 573 Z'
      ),
      stroke(COLORS.outline, 30),
      fill(COLORS.wing)
    ),
  ],
});

layer({
  nm: 'beak upper',
  parent: head,
  pivot: [700, 285],
  rotation: animated([
    [12, 0],
    [20, -7, 'in'],
    [TAP, 0],
    [42, 0],
    [49, -12, 'in'],
    [BURST, 0],
    [CHEER + 6, 0],
    [CHEER + 11, -7],
    [CHEER + 18, 0],
    [CHEER + 24, -6],
    [CHEER + 32, 0],
  ]),
  shapes: [
    group(
      path(
        'M 742 217 C 790 226 815 250 823 281 C 790 262 750 262 710 268 C 715 250 725 232 742 217 Z'
      ),
      fill(COLORS.body)
    ),
    group(
      path(
        'M 716 194 C 730 185 740 186 750 188 C 815 196 862 250 858 316 C 856 324 848 323 840 321 C 800 311 760 300 700 300 C 668 290 680 235 716 194 Z'
      ),
      fill(COLORS.outline)
    ),
  ],
});

layer({
  nm: 'beak lower',
  parent: head,
  pivot: [700, 300],
  rotation: animated([
    [12, 0],
    [20, 10, 'in'],
    [TAP, 0],
    [42, 0],
    [49, 16, 'in'],
    [BURST, 0],
    [CHEER + 6, 0],
    [CHEER + 11, 14],
    [CHEER + 18, 0],
    [CHEER + 24, 12],
    [CHEER + 32, 0],
  ]),
  shapes: [
    group(
      path('M 700 299 C 730 286 770 286 798 294 C 775 316 710 324 700 299 Z'),
      fill(COLORS.beakLower)
    ),
    group(
      path(
        'M 670 285 C 662 330 690 342 704 347 C 760 350 800 332 824 303 C 790 276 720 272 670 285 Z'
      ),
      fill(COLORS.outline)
    ),
  ],
});

layer({
  nm: 'eye',
  parent: head,
  pivot: [631, 222],
  op: CHEER,
  scale: animated([
    [2, [100, 100]],
    [5, [100, 10]],
    [8, [100, 100]],
    [BURST - 3, [100, 100]],
    [BURST, [105, 12]],
    [BURST + 8, [105, 12]],
    [BURST + 13, [112, 112]],
  ]),
  shapes: [
    group(ellipse(631, 222, 60, 60), fill(COLORS.outline)),
    group(
      path('M 545 228 C 560 208 590 206 606 202 L 606 240 C 585 225 560 224 545 228 Z'),
      fill(COLORS.outline)
    ),
  ],
});

layer({
  nm: 'happy eye',
  parent: head,
  ip: CHEER,
  shapes: [group(path('M 594 236 C 606 200 650 200 662 236'), stroke(COLORS.outline, 18))],
});

const HEAD = path(
  'M 430 305 C 450 215 515 148 605 148 C 650 148 692 168 716 196 C 690 230 672 270 684 318 C 720 345 705 395 650 430 C 560 480 460 420 430 305 Z'
);
const BODY = path(
  'M 300 480 C 350 385 420 318 520 300 C 600 288 670 300 690 330 C 745 420 742 560 672 648 C 622 710 545 738 465 734 C 380 730 300 692 264 645 C 236 608 256 550 300 480 Z'
);

layer({ nm: 'head', parent: head, shapes: [group(HEAD, fill(COLORS.body))] });

layer({ nm: 'body', parent: torso, shapes: [group(BODY, fill(COLORS.body))] });
layer({ nm: 'head outline', parent: head, shapes: [group(HEAD, stroke(COLORS.outline, 58))] });
layer({ nm: 'body outline', parent: torso, shapes: [group(BODY, stroke(COLORS.outline, 58))] });
layer({
  nm: 'tail',
  parent: torso,
  shapes: [
    group(
      path('M 235 570 L 103 707 C 88 728 120 735 150 732 C 170 728 180 720 192 704 L 310 590 Z'),
      stroke(COLORS.outline, 30),
      fill(COLORS.beakLower)
    ),
  ],
});
const legShapes = (x) => {
  const contours = () => [
    path(`M ${x} 720 L ${x + 4} ${SOLE - 28}`),
    path(`M ${x - 32} ${SOLE - 12} L ${x + 4} ${SOLE - 28} L ${x + 58} ${SOLE - 12}`),
  ];
  return [
    group(...contours(), stroke(COLORS.beakLower, 12)),
    group(...contours(), stroke(COLORS.outline, 38)),
  ];
};
layer({ nm: 'near leg', parent: bird, shapes: legShapes(555) });
layer({ nm: 'far leg', parent: bird, shapes: legShapes(437) });

for (let index = 0; index < SEED_COUNT; index += 1) {
  layer({ nm: `seed ${index}`, pivot: [0, -25], ...seedFlight(index), shapes: seedShapes() });
}

const CONE_ROWS = [
  { y: 652, reach: 0, count: 1 },
  { y: 716, reach: 50, count: 2 },
  { y: 782, reach: 82, count: 3 },
  { y: 834, reach: 46, count: 2 },
  { y: 858, reach: 0, count: 1 },
];
const SCALE_FILLS = ['#c47a36', COLORS.beakLower];

const coneScales = CONE_ROWS.flatMap((row, rowIndex) =>
  Array.from({ length: row.count }, (_, index) => {
    const side = row.count === 1 ? 0 : (index / (row.count - 1)) * 2 - 1;
    const closed = side * 22;
    const from = BURST + (CONE_ROWS.length - rowIndex) * 0.9;
    return {
      name: `${rowIndex}.${index}`,
      fill: SCALE_FILLS[rowIndex % SCALE_FILLS.length],
      motion: {
        at: animated([
          [from, [CONE.x + side * row.reach, row.y], 'overshoot'],
          [from + 20, [CONE.x + side * row.reach * 1.2, row.y - Math.abs(side) * 6]],
        ]),
        rotation: animated([
          [TAP, closed, 'out'],
          [TAP + 4, closed + side * 14],
          [TAP + 14, closed + side * 6],
          [from, closed + side * 6, 'overshoot'],
          [from + 20, side * 64],
        ]),
      },
    };
  })
).reverse();

const coneScaleShape = () =>
  path(
    'M 0 16 C -40 12 -62 -26 -48 -62 C -40 -84 -18 -92 0 -108 C 18 -92 40 -84 48 -62 C 62 -26 40 12 0 16 Z'
  );

for (const { name, fill: scaleFill, motion } of coneScales) {
  layer({
    nm: `cone scale ${name}`,
    parent: cone,
    ...motion,
    shapes: [group(coneScaleShape(), stroke(COLORS.outline, 18), fill(scaleFill))],
  });
}
for (const { name, motion } of coneScales) {
  layer({
    nm: `cone outline ${name}`,
    parent: cone,
    ...motion,
    shapes: [group(coneScaleShape(), stroke(COLORS.outline, 42))],
  });
}

layer({
  nm: 'bird shadow',
  pivot: [490, 862],
  scale: animated([
    [CHEER + 4, [100, 100], 'out'],
    [CHEER + 15, [78, 100], 'in'],
    [CHEER + 26, [100, 100], 'out'],
    [CHEER + 36, [88, 100], 'in'],
    [CHEER + 46, [100, 100]],
  ]),
  shapes: [group(ellipse(490, 862, 460, 38), fill(COLORS.shadow, 10))],
});
layer({
  nm: 'cone shadow',
  shapes: [group(ellipse(CONE.x, 862, 330, 38), fill(COLORS.shadow, 10))],
});

// The opened cone and the seeds weigh the scene to the right.
const CENTERING = -45;
const unparented = layers.filter((built) => built.parent === undefined);
const scene = nullLayer({ at: [CENTERING, 0] });
for (const built of unparented) built.parent = scene.ind;

const animation = {
  v: '5.13.0',
  fr: FRAME_RATE,
  ip: 0,
  op: LAST_FRAME + 1,
  w: SIZE.width,
  h: SIZE.height,
  nm: 'Crossbill opens a pine cone',
  ddd: 0,
  assets: [],
  layers,
};

writeFileSync(OUTPUT, `${JSON.stringify(animation)}\n`);
