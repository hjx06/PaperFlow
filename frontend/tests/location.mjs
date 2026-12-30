import assert from "node:assert/strict";
import { getDocument } from "pdfjs-dist/legacy/build/pdf.mjs";
import { toPdf, project } from "../src/components/reader/location.ts";
// 只需构造一个具有非零裁剪原点的 PDF 页面，不依赖用户样本。
const data = new TextEncoder().encode(
  "%PDF-1.4\n1 0 obj <</Type/Catalog/Pages 2 0 R>> endobj\n2 0 obj <</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n3 0 obj <</Type/Page/Parent 2 0 R/MediaBox[0 0 650 900]/CropBox[24 36 600 800]>>endobj\ntrailer <</Root 1 0 R>>\n%%EOF",
);
const task = getDocument({ data, verbosity: 0 });
const page = await (await task.promise).getPage(1);
assert.deepEqual(page.view, [24, 36, 600, 800]);
let count = 0;
for (const scale of [0.75, 1, 1.5, 2])
  for (const rotation of [0, 90, 180, 270])
    for (const dpr of [1, 1.25, 2]) {
      const v = page.getViewport({ scale, rotation });
      const r = [53.25, 217, 148, 240];
      const css = project(v, r);
      const exact = toPdf(v, css);
      assert.ok(exact.every((x, i) => Math.abs(x - r[i]) < 1e-6));
      // 独立模拟设备光栅量化，每条边最多引入半个设备像素的误差。
      const restored = toPdf(
        v,
        css.map((x) => Math.round(x * dpr) / dpr),
      );
      assert.ok(restored.every((x, i) => Math.abs(x - r[i]) <= 0.5 / dpr / scale + 1e-6));
      count++;
    }
await task.destroy();
console.log(count, "coordinate checks passed");
