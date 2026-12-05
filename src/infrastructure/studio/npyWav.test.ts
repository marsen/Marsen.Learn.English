import { describe, expect, it } from "vitest";
import { readNpyFloat32, wavFromFloat32 } from "./npyWav";

/** 照 numpy 1.0 格式做一個 .npy（header 補空白到 64 的倍數，跟 numpy 一樣） */
function npy(values: number[], descr = "<f4"): Uint8Array {
  let header = `{'descr': '${descr}', 'fortran_order': False, 'shape': (${values.length},), }`;
  header += " ".repeat(64 - ((10 + header.length + 1) % 64)) + "\n";
  const out = new Uint8Array(10 + header.length + values.length * 4);
  out.set([0x93, ..."NUMPY".split("").map((c) => c.charCodeAt(0)), 1, 0], 0);
  new DataView(out.buffer).setUint16(8, header.length, true);
  out.set(new TextEncoder().encode(header), 10);
  values.forEach((x, i) =>
    new DataView(out.buffer).setFloat32(10 + header.length + i * 4, x, true),
  );
  return out;
}

describe("readNpyFloat32", () => {
  it("應該讀出錄音快取的 float32", () => {
    expect([...readNpyFloat32(npy([0, 0.5, -1]))]).toEqual([0, 0.5, -1]);
  });

  it("應該拒絕不是 float32 一維的檔案", () => {
    expect(() => readNpyFloat32(npy([1], "<f8"))).toThrow("不支援");
    expect(() => readNpyFloat32(new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]))).toThrow(
      "不是 .npy",
    );
  });
});

describe("wavFromFloat32", () => {
  it("應該做出 24000 Hz、16 bit 單聲道的 wav，超出範圍的值夾在 ±1", () => {
    const wav = wavFromFloat32(new Float32Array([0, 1, -2]));
    const v = new DataView(wav.buffer);
    expect(new TextDecoder().decode(wav.slice(0, 4))).toBe("RIFF");
    expect(v.getUint32(24, true)).toBe(24000);
    expect(v.getUint32(40, true)).toBe(6);
    expect([0, 1, 2].map((i) => v.getInt16(44 + i * 2, true))).toEqual([
      0, 32767, -32767,
    ]);
  });
});
