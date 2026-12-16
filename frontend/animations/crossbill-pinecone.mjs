import { COLORS, drawCrossbill, HEAD_PIVOT, HIP, SOLE } from './crossbill.mjs';
import { animated, createScene, ellipse, fill, fixed, group, path, stroke } from './lottie.mjs';

const OUTPUT = new URL(
  '../src/components/features/flashcards/review/crossbillPinecone.json',
  import.meta.url
);

const FRAME_RATE = 75;
const LAST_FRAME = 200;
const SIZE = { width: 1200, height: 960 };

const TAP = 24;
const BURST = 54;
const CHEER = 88;

// Seeded, so that a rebuild writes the same file.
let randomState = 7;
const random = () => {
  randomState = (randomState * 16807) % 2147483647;
  return randomState / 2147483647;
};
const between = (low, high) => low + random() * (high - low);

const GROUND = 850;
const CONE = { x: 975, base: 880 };
const CONE_LIFT = CONE.base - GROUND;

const scene = createScene(LAST_FRAME);
const { layer, nullLayer } = scene;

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
    fill(COLORS.cream)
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

drawCrossbill(
  scene,
  { bird, torso, head },
  {
    wing: animated([
      [0, 0],
      [CHEER + 4, 0, 'out'],
      [CHEER + 12, 30],
      [CHEER + 20, -4],
      [CHEER + 28, 26],
      [CHEER + 36, -3],
      [CHEER + 44, 14],
      [CHEER + 54, 0],
    ]),
    beakUpper: animated([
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
    beakLower: animated([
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
    eye: animated([
      [2, [100, 100]],
      [5, [100, 10]],
      [8, [100, 100]],
      [BURST - 3, [100, 100]],
      [BURST, [105, 12]],
      [BURST + 8, [105, 12]],
      [BURST + 13, [112, 112]],
    ]),
    smilesFrom: CHEER,
  }
);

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
scene.moveAll({ at: [-45, 0] });

scene.write(OUTPUT, {
  name: 'Crossbill opens a pine cone',
  frameRate: FRAME_RATE,
  ...SIZE,
});
