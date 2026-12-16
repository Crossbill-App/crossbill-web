import { writeFileSync } from 'node:fs';

const round = (value) => Math.round(value * 100) / 100;
const flat = (value) => (Array.isArray(value) ? value.map(round) : [round(value)]);

const EASES = {
  linear: [0.333, 0.333, 0.667, 0.667],
  inOut: [0.42, 0, 0.58, 1],
  in: [0.6, 0, 0.9, 0.6],
  out: [0.1, 0.6, 0.35, 1],
  overshoot: [0.2, 1.5, 0.4, 1],
};

export const fixed = (value) => ({
  a: 0,
  k: Array.isArray(value) ? value.map(round) : round(value),
});

/** Takes [frame, value, ease], where the ease leads to the next keyframe. */
export const animated = (frames) => ({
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
export const path = (d) => {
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
    ks: {
      a: 0,
      k: {
        c: closed,
        v: points.map((point) => point.at),
        i: points.map((point) => relative(point.in, point.at)),
        o: points.map((point) => relative(point.out, point.at)),
      },
    },
  };
};

export const ellipse = (x, y, width, height) => ({
  ty: 'el',
  p: fixed([x, y]),
  s: fixed([width, height]),
});
export const fill = (hex, opacity = 100) => ({ ty: 'fl', c: color(hex), o: fixed(opacity), r: 1 });
export const stroke = (hex, width) => ({
  ty: 'st',
  c: color(hex),
  o: fixed(100),
  w: fixed(width),
  lc: 2,
  lj: 2,
});
export const group = (...items) => ({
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

/** Collects the layers of one animation, the front one first. */
export const createScene = (lastFrame) => {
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
      op: lastFrame + 1,
      st: 0,
      bm: 0,
      ...rest,
    };
    layers.push(built);
    return built;
  };
  const nullLayer = (options) => layer({ ...options, shapes: [] });

  /** Moves everything drawn so far as one, like a camera. */
  const moveAll = (options) => {
    const unparented = layers.filter((built) => built.parent === undefined);
    const camera = nullLayer(options);
    for (const built of unparented) built.parent = camera.ind;
  };

  const write = (output, { name, frameRate, width, height }) => {
    const animation = {
      v: '5.13.0',
      fr: frameRate,
      ip: 0,
      op: lastFrame + 1,
      w: width,
      h: height,
      nm: name,
      ddd: 0,
      assets: [],
      layers,
    };
    writeFileSync(output, `${JSON.stringify(animation)}\n`);
  };

  return { layer, nullLayer, moveAll, write };
};
