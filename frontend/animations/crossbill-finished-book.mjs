import { COLORS, drawCrossbill, HEAD_PIVOT, HIP, SOLE } from './crossbill.mjs';
import { animated, createScene, ellipse, fill, group, path, stroke } from './lottie.mjs';

const OUTPUT = new URL(
  '../src/pages/BookPage/BookTitle/finished/crossbillFinishedBook.json',
  import.meta.url
);

const FRAME_RATE = 75;
const LAST_FRAME = 165;
const SIZE = { width: 1200, height: 960 };

const FLICK = 30;
const THUMP = 60;
const LEAP = 80;
const LAND = 106;

const GROUND = 850;
const BOOK = { spine: 1130, width: 340, half: 76, cover: '#a65d21', page: '#fdeed7' };
const BOOK_TOP = GROUND - 2 * BOOK.half - 8;

const scene = createScene(LAST_FRAME);
const { layer, nullLayer } = scene;

const leap = Array.from({ length: 14 }, (_, step) => {
  const way = step / 13;
  const arc = 4 * 190 * way * (1 - way);
  return [
    LEAP + step * 2,
    [HIP[0] + (1288 - HIP[0]) * way, GROUND + (BOOK_TOP - GROUND) * way - arc],
    'linear',
  ];
});

const bird = nullLayer({
  pivot: [HIP[0], SOLE],
  at: animated([
    [THUMP, [HIP[0], GROUND], 'out'],
    [THUMP + 5, [HIP[0], GROUND - 18], 'in'],
    [THUMP + 11, [HIP[0], GROUND]],
    ...leap.slice(0, -1),
    [LAND, [1288, BOOK_TOP], 'out'],
    [LAND + 4, [1288, BOOK_TOP + 13]],
    [LAND + 12, [1288, BOOK_TOP], 'out'],
    [LAND + 23, [1288, BOOK_TOP - 36], 'in'],
    [LAND + 34, [1288, BOOK_TOP]],
  ]),
});

const torso = nullLayer({
  parent: bird,
  pivot: HIP,
  rotation: animated([
    [0, 6],
    [12, 7],
    [25, 28],
    [FLICK, 28, 'out'],
    [FLICK + 11, -10],
    [THUMP, 2, 'out'],
    [THUMP + 5, -5],
    [LEAP - 6, 13, 'out'],
    [LEAP + 5, -12],
    [LAND - 4, -2],
    [LAND + 4, 8],
    [LAND + 16, -4],
    [LAND + 30, 0],
  ]),
});

const head = nullLayer({
  pivot: HEAD_PIVOT,
  parent: torso,
  rotation: animated([
    [0, 24],
    [6, 19],
    [12, 24],
    [25, 60],
    [FLICK, 60, 'out'],
    [FLICK + 11, -16],
    [THUMP, 14, 'out'],
    [THUMP + 5, 2],
    [LEAP - 6, 12],
    [LEAP + 6, -4],
    [LAND, 4],
    [LAND + 14, -12],
    [LAND + 36, 0],
  ]),
});

const squash = nullLayer({
  pivot: [BOOK.spine + BOOK.width / 2, GROUND],
  scale: animated([
    [THUMP, [100, 100], 'out'],
    [THUMP + 3, [104, 86]],
    [THUMP + 9, [99, 105]],
    [THUMP + 15, [100, 100]],
    [LAND, [100, 100], 'out'],
    [LAND + 4, [104, 88]],
    [LAND + 12, [99, 103]],
    [LAND + 18, [100, 100]],
  ]),
});

const flap = (from, height) => [
  [from, 0, 'out'],
  [from + 4, height],
  [from + 9, -8],
];

drawCrossbill(
  scene,
  { bird, torso, head },
  {
    wing: animated([
      [0, 0],
      ...flap(LEAP - 1, 52),
      ...flap(LEAP + 9, 52).slice(1),
      ...flap(LEAP + 19, 44).slice(1),
      [LAND + 8, 0, 'out'],
      [LAND + 15, 32],
      [LAND + 22, -4],
      [LAND + 29, 26],
      [LAND + 40, 0],
    ]),
    beakUpper: animated([
      [16, 0],
      [24, -12],
      [FLICK, -2],
      [LAND + 10, 0],
      [LAND + 16, -7],
      [LAND + 23, 0],
      [LAND + 29, -6],
      [LAND + 37, 0],
    ]),
    beakLower: animated([
      [16, 0],
      [24, 16],
      [FLICK, 2],
      [LAND + 10, 0],
      [LAND + 16, 14],
      [LAND + 23, 0],
      [LAND + 29, 12],
      [LAND + 37, 0],
    ]),
    eye: animated([
      [4, [100, 100]],
      [7, [100, 10]],
      [10, [100, 100]],
      [THUMP - 1, [100, 100]],
      [THUMP + 2, [105, 12]],
      [THUMP + 8, [105, 12]],
      [THUMP + 12, [108, 108]],
    ]),
    smilesFrom: LAND + 2,
  }
);

/** One side of the open book: -1 for the side by the bird, 1 for the far side. */
const bookHalf = (side) => {
  const x = (distance) => BOOK.spine + side * distance;
  const y = (height) => GROUND - height;
  const cover = () =>
    path(
      `M ${x(0)} ${y(0)} L ${x(BOOK.width)} ${y(0)} L ${x(BOOK.width)} ${y(32)} L ${x(0)} ${y(32)} Z`
    );
  const pages = () =>
    path(
      `M ${x(0)} ${y(32)} L ${x(0)} ${y(62)} C ${x(20)} ${y(76)} ${x(50)} ${y(80)} ${x(90)} ${y(78)} L ${x(BOOK.width - 26)} ${y(74)} L ${x(BOOK.width - 26)} ${y(32)} Z`
    );
  return {
    front: [
      group(path(`M ${x(26)} ${y(55)} L ${x(BOOK.width - 70)} ${y(53)}`), stroke(COLORS.cream, 10)),
      group(cover(), stroke(COLORS.outline, 16), fill(BOOK.cover)),
      group(pages(), stroke(COLORS.outline, 16), fill(BOOK.page)),
    ],
    outline: [group(cover(), pages(), stroke(COLORS.outline, 48))],
  };
};

const swing = {
  parent: squash,
  pivot: [BOOK.spine, GROUND - BOOK.half],
  rotation: animated([
    [FLICK, 0, 'inOut'],
    [FLICK + 15, 88, 'in'],
    [THUMP, 180, 'out'],
    [THUMP + 5, 175, 'in'],
    [THUMP + 10, 180],
  ]),
};
const near = bookHalf(-1);
const far = bookHalf(1);

const spinePath = () =>
  path(
    `M ${BOOK.spine + 4} ${GROUND} C ${BOOK.spine - 34} ${GROUND} ${BOOK.spine - 34} ${GROUND - 2 * BOOK.half} ${BOOK.spine + 4} ${GROUND - 2 * BOOK.half} Z`
  );
const spineRise = {
  parent: squash,
  pivot: [BOOK.spine, GROUND],
  scale: animated([
    [FLICK + 18, [40, 16]],
    [THUMP, [100, 100]],
  ]),
};

layer({ nm: 'book near side', ...swing, shapes: near.front });
layer({
  nm: 'book spine',
  ...spineRise,
  shapes: [group(spinePath(), stroke(COLORS.outline, 16), fill(BOOK.cover))],
});
layer({ nm: 'book far side', parent: squash, shapes: far.front });
layer({ nm: 'book near outline', ...swing, shapes: near.outline });
layer({
  nm: 'book spine outline',
  ...spineRise,
  shapes: [group(spinePath(), stroke(COLORS.outline, 48))],
});
layer({ nm: 'book far outline', parent: squash, shapes: far.outline });

const PUFFS = [
  { side: -1, reach: 130, rise: 34, size: 74 },
  { side: -1, reach: 74, rise: 78, size: 52 },
  { side: 1, reach: 120, rise: 30, size: 74 },
  { side: 1, reach: 66, rise: 74, size: 50 },
];
for (const { side, reach, rise, size } of PUFFS) {
  const start = [side < 0 ? BOOK.spine - 20 : BOOK.spine + BOOK.width, GROUND - 50];
  layer({
    nm: 'dust',
    ip: THUMP,
    pivot: [0, 0],
    at: animated([
      [THUMP, start, 'out'],
      [THUMP + 26, [start[0] + side * reach, start[1] - rise]],
    ]),
    scale: animated([
      [THUMP, [30, 30], 'out'],
      [THUMP + 14, [100, 100]],
      [THUMP + 28, [60, 60]],
    ]),
    opacity: animated([
      [THUMP + 12, 100],
      [THUMP + 28, 0],
    ]),
    shapes: [group(ellipse(0, 0, size, size), fill(COLORS.cream))],
  });
}

const SPARKS = [
  { angle: -160, reach: 470 },
  { angle: -130, reach: 400 },
  { angle: -74, reach: 470 },
  { angle: -14, reach: 450 },
];
for (const { angle, reach } of SPARKS) {
  const radians = (angle * Math.PI) / 180;
  const away = (distance) => [
    1288 + Math.cos(radians) * distance,
    470 + Math.sin(radians) * distance,
  ];
  layer({
    nm: 'spark',
    ip: LAND + 8,
    at: animated([
      [LAND + 8, away(reach - 60), 'out'],
      [LAND + 24, away(reach + 30)],
    ]),
    rotation: { a: 0, k: angle },
    scale: animated([
      [LAND + 8, [0, 100], 'out'],
      [LAND + 15, [100, 100]],
      [LAND + 28, [0, 100]],
    ]),
    shapes: [group(path('M -26 0 L 26 0'), stroke(COLORS.beakLower, 20))],
  });
}

layer({
  nm: 'bird shadow',
  pivot: [490, 862],
  opacity: animated([
    [LEAP, 100],
    [LEAP + 12, 0],
  ]),
  scale: animated([
    [LEAP, [100, 100]],
    [LEAP + 12, [50, 100]],
  ]),
  shapes: [group(ellipse(490, 862, 460, 38), fill(COLORS.shadow, 10))],
});
layer({
  nm: 'book shadow',
  pivot: [BOOK.spine + BOOK.width, 862],
  scale: animated([
    [FLICK, [100, 100]],
    [THUMP, [58, 100]],
  ]),
  shapes: [group(ellipse(BOOK.spine, 862, 780, 38), fill(COLORS.shadow, 10))],
});

const view = (centerX, zoom) => ({
  at: [SIZE.width / 2 - centerX * zoom, 875 - GROUND * zoom],
  scale: [zoom * 100, zoom * 100],
});
const start = view(785, 0.8);
const end = view(1262, 0.92);
scene.moveAll({
  at: animated([
    [LEAP - 6, start.at],
    [LAND + 6, end.at],
  ]),
  scale: animated([
    [LEAP - 6, start.scale],
    [LAND + 6, end.scale],
  ]),
});

scene.write(OUTPUT, { name: 'Crossbill finishes a book', frameRate: FRAME_RATE, ...SIZE });
