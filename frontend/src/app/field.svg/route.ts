// A static illustration, drawn from interpolated Bézier curves. No search data.
export const dynamic = "force-static";

const back = [
  195, 135, 181, 139, 109, 255, 136, 370, 166, 397, 16, 486, 53, 565, 86, 552, 164, 700, 108,
];
const front = [
  234, 145, 311, 217, 139, 325, 204, 409, 254, 448, 291, 532, 243, 596, 206, 653, 200, 700, 226,
];

function contour(row: number) {
  const depth = row / 64;
  const values = back.map((value, i) => {
    const bow = i % 2 ? 0 : 76 * Math.sin(i / 2) * Math.sin(depth * Math.PI);
    return (value + depth * (front[i] - value) + bow).toFixed(1);
  });
  const path = `M0 ${values[0]} C${values.slice(1).join(" ")}`;
  const line = row % 8 === 0 ? `<path d="${path}" stroke-width="0.7" opacity=".42"/>` : "";
  return `${line}<path d="${path}" stroke-dasharray=".1 5" stroke-width="1.65"/>`;
}

export function GET() {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 340" fill="none">
    <defs>
      <linearGradient id="ink">
        <stop stop-color="#7064ff" stop-opacity="0"/>
        <stop offset=".27" stop-color="#6650ed"/>
        <stop offset=".62" stop-color="#b4a0ff"/>
        <stop offset=".83" stop-color="#7958f9"/>
        <stop offset="1" stop-color="#6c59ff" stop-opacity="0"/>
      </linearGradient>
      <radialGradient id="fade"><stop offset=".36" stop-color="white"/><stop offset="1" stop-color="white" stop-opacity="0"/></radialGradient>
      <mask id="edges"><ellipse cx="368" cy="170" rx="346" ry="163" fill="url(#fade)"/></mask>
      <pattern id="grid" width="42" height="42" patternUnits="userSpaceOnUse">
        <path d="M42 0H0V42" stroke="#8b88d1" stroke-opacity=".25"/>
        <circle r="1.6" fill="#9895dc" opacity=".55"/>
      </pattern>
      <g id="point">
        <circle r="18" fill="#8976ff" fill-opacity=".12"/>
        <circle r="10" fill="#7563eb" fill-opacity=".35" stroke="#c1b6ff" stroke-opacity=".6"/>
        <circle r="4.4" fill="white" stroke="#b7aaff" stroke-width="2"/>
      </g>
    </defs>
    <rect width="700" height="340" fill="url(#grid)" mask="url(#edges)"/>
    <g stroke="url(#ink)" stroke-linecap="round">${Array.from({ length: 65 }, (_, i) => contour(i)).join("")}</g>
    <path d="M167 164 253 83 352 150 470 70 551 174" stroke="#aa9aff" stroke-width="1.4"/>
    <path d="M167 164 352 150 551 174 M253 83 470 70 M253 83V224 M470 70V246"
      stroke="#c2b5ff" stroke-dasharray="3 5" opacity=".7"/>
    <use href="#point" x="253" y="83"/>
    <use href="#point" x="352" y="150"/>
    <use href="#point" x="470" y="70"/>
    <g fill="#e7e2ff"><circle cx="167" cy="164" r="3"/><circle cx="551" cy="174" r="3"/></g>
  </svg>`;
  return new Response(svg, { headers: { "Content-Type": "image/svg+xml" } });
}
