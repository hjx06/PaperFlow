import type { PageViewport } from "pdfjs-dist";
import type { Rect } from "../../api/reader";
function sorted([x, y]: number[], [u, v]: number[]): Rect {
  return [Math.min(x, u), Math.min(y, v), Math.max(x, u), Math.max(y, v)];
}
// DOM 是旋转后的 CSS 像素。仅在 Canvas 光栅化时使用设备像素比。
export function toPdf(v: PageViewport, box: Rect): Rect {
  return sorted(v.convertToPdfPoint(box[0], box[1]), v.convertToPdfPoint(box[2], box[3]));
}
export function project(v: PageViewport, box: Rect): Rect {
  const [x, y, u, w] = v.convertToViewportRectangle(box);
  return sorted([x, y], [u, w]);
}
export function selectionRects(range: Range, layer: HTMLElement, v: PageViewport) {
  const b = layer.getBoundingClientRect(),
    out: Rect[] = [];
  for (const r of range.getClientRects()) {
    const x = Math.max(b.left, r.left),
      y = Math.max(b.top, r.top),
      u = Math.min(b.right, r.right),
      w = Math.min(b.bottom, r.bottom);
    if (u - x < 0.25 || w - y < 0.25) continue;
    const box = toPdf(v, [
      ((x - b.left) * v.width) / b.width,
      ((y - b.top) * v.height) / b.height,
      ((u - b.left) * v.width) / b.width,
      ((w - b.top) * v.height) / b.height,
    ]);
    if (!out.some((prev) => prev.every((n, i) => Math.abs(n - box[i]) < 0.01))) out.push(box);
  }
  return out;
}
export function styleBox(v: PageViewport, r: Rect) {
  const [x, y, u, w] = project(v, r);
  return { left: x + "px", top: y + "px", width: u - x + "px", height: w - y + "px" };
}
