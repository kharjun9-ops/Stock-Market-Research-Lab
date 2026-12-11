import { useEffect, useRef } from 'react';

const DURATION = 960;
const COVER_END = 390;
const SWAP_AT = 414;
const OPEN_AT = 510;
const PIXEL_SIZE = 19;
const EMBER = ['#b33918', '#e65327', '#ff6b3c', '#ff9b62', '#ffd0a0'];
const SHADE = ['#100b09', '#160e0b', '#1b100c'];

const clamp = value => Math.max(0, Math.min(1, value));
const ease = value => {
  const t = clamp(value);
  return t * t * (3 - 2 * t);
};

function noise(column, row) {
  const value = Math.sin(column * 43.63 + row * 27.41) * 43758.5453;
  return value - Math.floor(value);
}

function createGrid(canvas) {
  const columns = Math.ceil(canvas.clientWidth / PIXEL_SIZE);
  const rows = Math.ceil(canvas.clientHeight / PIXEL_SIZE);
  canvas.width = columns;
  canvas.height = rows;
  const tiles = [];
  for (let row = 0; row < rows; row++) {
    const y = row / rows;
    const bend = Math.sin(y * 11) * .047 + Math.sin(y * 27) * .026;
    const seam = Math.round(columns * (.62 - .22 * y + bend));
    for (let column = 0; column < columns; column++) {
      const spread = column < seam ? seam : columns - 1 - seam;
      const distance = Math.abs(column - seam) / Math.max(1, spread);
      const variation = noise(column, row);
      tiles.push({
        column, row,
        arrival: .74 * distance + variation * .1,
        ember: EMBER[Math.floor(variation * EMBER.length)],
        shade: SHADE[Math.floor(variation * SHADE.length)],
        core: column === seam,
      });
    }
  }
  return tiles;
}

export default function PixelRift({ destination, onCover, onFinish }) {
  const canvas = useRef(null);
  useEffect(() => {
    const surface = canvas.current;
    const ctx = surface.getContext('2d');
    if (!ctx) {
      onCover(destination);
      onFinish();
      return;
    }
    let tiles = createGrid(surface);
    let start;
    let frame;
    let swapped = false;
    const resize = () => { tiles = createGrid(surface); };

    function draw(now) {
      if (start === undefined) start = now;
      const elapsed = now - start;
      const opening = elapsed >= OPEN_AT;
      const progress = opening ? ease((elapsed - OPEN_AT) / (DURATION - OPEN_AT)) : ease(elapsed / COVER_END);
      ctx.clearRect(0, 0, surface.width, surface.height);

      for (const tile of tiles) {
        const edge = clamp((progress - tile.arrival) / .16);
        const opacity = opening ? 1 - edge : edge;
        if (opacity <= 0) continue;
        const rim = edge > .03 && edge < .96;
        const seam = tile.core && elapsed > 140 && elapsed < OPEN_AT + 75;
        const glow = seam ? clamp(1 - Math.abs(elapsed - 330) / 200) : 0;
        ctx.globalAlpha = rim ? ease(opacity) : opacity;
        ctx.fillStyle = rim ? tile.ember : tile.shade;
        ctx.fillRect(tile.column, tile.row, 1, 1);
        if (glow > 0) {
          ctx.globalAlpha = glow * opacity * .78;
          ctx.fillStyle = tile.ember;
          ctx.fillRect(tile.column, tile.row, 1, 1);
        }
      }
      ctx.globalAlpha = 1;

      if (!swapped && elapsed >= SWAP_AT) {
        swapped = true;
        onCover(destination);
      }
      if (elapsed < DURATION) frame = requestAnimationFrame(draw);
      else onFinish();
    }

    window.addEventListener('resize', resize);
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('resize', resize);
    };
  }, [destination, onCover, onFinish]);

  return <canvas ref={canvas} className="rift-overlay" aria-hidden="true" />;
}
