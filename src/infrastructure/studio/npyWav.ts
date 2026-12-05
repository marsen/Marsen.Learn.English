/**
 * 錄音快取的片段（numpy 的 .npy，float32、單聲道）轉成瀏覽器能播的 wav（16 bit）。
 * 出題工具的語音模型都輸出 24000 Hz（generator/src/takes.py 播第 1 版用的也是這個）。
 */
export const SAMPLE_RATE = 24000;

/** 讀 .npy：只收一維、little-endian float32（'<f4'）；格式不對就丟錯 */
export function readNpyFloat32(bytes: Uint8Array): Float32Array {
  const magic = String.fromCharCode(...bytes.slice(1, 6));
  if (bytes[0] !== 0x93 || magic !== "NUMPY") throw new Error("不是 .npy 檔");
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const major = bytes[6];
  const headerLen = major === 1 ? view.getUint16(8, true) : view.getUint32(8, true);
  const start = (major === 1 ? 10 : 12) + headerLen;
  const header = new TextDecoder().decode(bytes.slice(major === 1 ? 10 : 12, start));
  if (!/'descr':\s*'<f4'/.test(header) || /'fortran_order':\s*True/.test(header))
    throw new Error(`不支援的 .npy 格式：${header.trim()}`);
  const shape = /'shape':\s*\((\d+),?\s*\)/.exec(header);
  if (!shape) throw new Error(`.npy 不是一維：${header.trim()}`);
  const n = Number(shape[1]);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) out[i] = view.getFloat32(start + i * 4, true);
  return out;
}

/** float（-1～1）→ 16 bit PCM 的 wav 檔 */
export function wavFromFloat32(
  samples: Float32Array,
  sampleRate = SAMPLE_RATE,
): Uint8Array {
  const data = samples.length * 2;
  const out = new Uint8Array(44 + data);
  const v = new DataView(out.buffer);
  const ascii = (at: number, s: string) =>
    [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
  ascii(0, "RIFF");
  v.setUint32(4, 36 + data, true);
  ascii(8, "WAVE");
  ascii(12, "fmt ");
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); // PCM
  v.setUint16(22, 1, true); // 單聲道
  v.setUint32(24, sampleRate, true);
  v.setUint32(28, sampleRate * 2, true);
  v.setUint16(32, 2, true);
  v.setUint16(34, 16, true);
  ascii(36, "data");
  v.setUint32(40, data, true);
  samples.forEach((x, i) =>
    v.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, x)) * 32767), true),
  );
  return out;
}
