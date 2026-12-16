import { drawCrossbill, HEAD_PIVOT, HIP, SOLE } from './crossbill.mjs';
import { animated, createScene, fill, fixed, group, path, stroke } from './lottie.mjs';

const OUTPUT = new URL('../src/components/emptyPage/crossbillPerched.json', import.meta.url);

const FRAME_RATE = 75;
const LAST_FRAME = 165;
const SIZE = { width: 1000, height: 860 };

// Close to the page's background, so that the bird stays behind the message in weight.
const MUTED = {
  outline: '#b5a393',
  body: '#f0e6da',
  wing: '#ddcebd',
  beakLower: '#d6c4b0',
};

const LOOK_UP = 12;
const LOOK_DOWN = 66;
const SETTLE = 116;

const scene = createScene(LAST_FRAME);
const { layer, nullLayer } = scene;

/** Up, down and back to rest, each a single move with a pause after it. */
const lookAround = (up, down) =>
  animated([
    [LOOK_UP, 0],
    [LOOK_UP + 26, up],
    [LOOK_DOWN, up],
    [LOOK_DOWN + 30, down],
    [SETTLE, down],
    [SETTLE + 34, 0],
  ]);

// Turns around the end of the twig that is off to the left, as if it grew from a tree there.
const perch = nullLayer({ pivot: [60, 850], rotation: lookAround(0, 0.8) });
const bird = nullLayer({ parent: perch, pivot: [HIP[0], SOLE] });
const torso = nullLayer({ parent: bird, pivot: HIP, rotation: lookAround(-3, 6) });
const head = nullLayer({ parent: torso, pivot: HEAD_PIVOT, rotation: lookAround(-14, 17) });

const blink = (from) => [
  [from, [100, 100]],
  [from + 5, [100, 10]],
  [from + 11, [100, 100]],
];
const still = fixed(0);

drawCrossbill(
  scene,
  { bird, torso, head },
  {
    wing: still,
    beakUpper: still,
    beakLower: still,
    eye: animated([48, 138].flatMap(blink)),
    smilesFrom: LAST_FRAME + 1,
  },
  MUTED
);

const twig = () => path('M 60 850 C 260 828 560 826 900 838');
const offshoot = () => path('M 690 832 C 750 820 790 796 826 758');
layer({
  nm: 'twig',
  parent: perch,
  shapes: [
    group(twig(), stroke(MUTED.beakLower, 18)),
    group(offshoot(), stroke(MUTED.beakLower, 10)),
    group(twig(), stroke(MUTED.outline, 46)),
    group(offshoot(), stroke(MUTED.outline, 36)),
  ],
});

const NEEDLES = [
  { at: [900, 838], angle: -38 },
  { at: [900, 838], angle: 4 },
  { at: [900, 838], angle: 44 },
  { at: [826, 758], angle: -92 },
  { at: [826, 758], angle: -50 },
  { at: [826, 758], angle: -10 },
];
for (const { at, angle } of NEEDLES) {
  layer({
    nm: 'needle',
    parent: perch,
    at,
    rotation: fixed(angle),
    shapes: [
      group(
        path('M 0 0 C 22 -18 62 -16 84 0 C 62 16 22 18 0 0 Z'),
        stroke(MUTED.outline, 14),
        fill(MUTED.wing)
      ),
    ],
  });
}

scene.moveAll({ at: [-15, -60] });

scene.write(OUTPUT, { name: 'Crossbill on a twig', frameRate: FRAME_RATE, ...SIZE });
