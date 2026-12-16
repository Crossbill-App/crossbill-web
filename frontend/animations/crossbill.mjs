import { ellipse, fill, group, path, stroke } from './lottie.mjs';

export const COLORS = {
  outline: '#4f1e08',
  body: '#da9c5c',
  wing: '#a15c22',
  beakLower: '#b56929',
  cream: '#ebc592',
  shadow: '#4f1e08',
};

export const HEAD_PIVOT = [560, 400];
export const HIP = [510, 740];
export const SOLE = 812;

const HEAD = path(
  'M 430 305 C 450 215 515 148 605 148 C 650 148 692 168 716 196 C 690 230 672 270 684 318 C 720 345 705 395 650 430 C 560 480 460 420 430 305 Z'
);
const BODY = path(
  'M 300 480 C 350 385 420 318 520 300 C 600 288 670 300 690 330 C 745 420 742 560 672 648 C 622 710 545 738 465 734 C 380 730 300 692 264 645 C 236 608 256 550 300 480 Z'
);

const legShapes = (x, colors) => {
  const contours = () => [
    path(`M ${x} 720 L ${x + 4} ${SOLE - 28}`),
    path(`M ${x - 32} ${SOLE - 12} L ${x + 4} ${SOLE - 28} L ${x + 58} ${SOLE - 12}`),
  ];
  return [
    group(...contours(), stroke(colors.beakLower, 12)),
    group(...contours(), stroke(colors.outline, 38)),
  ];
};

/** Draws the bird on three null layers: `bird` carries it, `torso` leans and `head` nods. */
export const drawCrossbill = ({ layer }, { bird, torso, head }, motion, colors = COLORS) => {
  layer({
    nm: 'wing',
    parent: torso,
    pivot: [510, 350],
    rotation: motion.wing,
    shapes: [
      group(path('M 238 505 C 330 508 410 488 462 452'), stroke(colors.outline, 22)),
      group(path('M 208 572 C 270 573 330 562 374 541'), stroke(colors.outline, 18)),
      group(
        path(
          'M 190 573 C 270 465 340 365 410 327 C 490 292 567 330 567 398 C 567 490 460 572 325 597 C 290 602 235 590 190 573 Z'
        ),
        stroke(colors.outline, 30),
        fill(colors.wing)
      ),
    ],
  });

  layer({
    nm: 'beak upper',
    parent: head,
    pivot: [700, 285],
    rotation: motion.beakUpper,
    shapes: [
      group(
        path(
          'M 742 217 C 790 226 815 250 823 281 C 790 262 750 262 710 268 C 715 250 725 232 742 217 Z'
        ),
        fill(colors.body)
      ),
      group(
        path(
          'M 716 194 C 730 185 740 186 750 188 C 815 196 862 250 858 316 C 856 324 848 323 840 321 C 800 311 760 300 700 300 C 668 290 680 235 716 194 Z'
        ),
        fill(colors.outline)
      ),
    ],
  });

  layer({
    nm: 'beak lower',
    parent: head,
    pivot: [700, 300],
    rotation: motion.beakLower,
    shapes: [
      group(
        path('M 700 299 C 730 286 770 286 798 294 C 775 316 710 324 700 299 Z'),
        fill(colors.beakLower)
      ),
      group(
        path(
          'M 670 285 C 662 330 690 342 704 347 C 760 350 800 332 824 303 C 790 276 720 272 670 285 Z'
        ),
        fill(colors.outline)
      ),
    ],
  });

  layer({
    nm: 'eye',
    parent: head,
    pivot: [631, 222],
    op: motion.smilesFrom,
    scale: motion.eye,
    shapes: [
      group(ellipse(631, 222, 60, 60), fill(colors.outline)),
      group(
        path('M 545 228 C 560 208 590 206 606 202 L 606 240 C 585 225 560 224 545 228 Z'),
        fill(colors.outline)
      ),
    ],
  });

  layer({
    nm: 'happy eye',
    parent: head,
    ip: motion.smilesFrom,
    shapes: [group(path('M 594 236 C 606 200 650 200 662 236'), stroke(colors.outline, 18))],
  });

  layer({ nm: 'head', parent: head, shapes: [group(HEAD, fill(colors.body))] });

  layer({ nm: 'body', parent: torso, shapes: [group(BODY, fill(colors.body))] });
  layer({ nm: 'head outline', parent: head, shapes: [group(HEAD, stroke(colors.outline, 58))] });
  layer({ nm: 'body outline', parent: torso, shapes: [group(BODY, stroke(colors.outline, 58))] });
  layer({
    nm: 'tail',
    parent: torso,
    shapes: [
      group(
        path('M 235 570 L 103 707 C 88 728 120 735 150 732 C 170 728 180 720 192 704 L 310 590 Z'),
        stroke(colors.outline, 30),
        fill(colors.beakLower)
      ),
    ],
  });
  layer({ nm: 'near leg', parent: bird, shapes: legShapes(555, colors) });
  layer({ nm: 'far leg', parent: bird, shapes: legShapes(437, colors) });
};
