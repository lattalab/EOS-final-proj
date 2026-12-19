// Exact viewports of the supplied 1672 x 941 artwork. The source is never redrawn.
const poster = '/art/poster';
const regions = {
  king: [0, 18, 570, 430],
  laughing: [954, 18, 168, 157],
  smug: [1505, 691, 166, 187],
  sweep: [702, 280, 90, 59],
  empower: [702, 348, 90, 59],
  blink: [702, 416, 90, 59],
  zone: [702, 484, 90, 59],
  disturb: [700, 566, 104, 73],
  summon: [700, 657, 104, 78],
  curse: [651, 771, 88, 88]
};

// Use the existing EOS floor sprite until a separate intern sprite is supplied.
export const replacements = {
  intern: null
};
export function art(name, label = '') {
  const [x, y, w, h] = regions[name];
  const url = replacements[name];
  const style = url ? `background:url(${url}) center/contain no-repeat` :
    `background-image:url(${poster});background-size:${167200/w}% ${94100/h}%;background-position:${100*x/(1672-w)}% ${100*y/(941-h)}%`;
  return `<span class="art ${name}" role="img" aria-label="${label}" style="aspect-ratio:${w}/${h};${style}"></span>`;
}
