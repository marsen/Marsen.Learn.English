/**
 * 回傳音檔並支援 HTTP Range（播放器拖曳進度條需要）。
 * 只處理單一範圍 bytes=start-end；其他情況回整個檔案。
 */
export function audioResponse(
  request: Request,
  bytes: Uint8Array,
  /** 工作室（#291）：錄音隨時會重錄，不快取；片段的版本是 wav */
  options: { contentType?: string; noStore?: boolean } = {},
): Response {
  const total = bytes.byteLength;
  const headers = {
    "Content-Type": options.contentType ?? "audio/mpeg",
    "Accept-Ranges": "bytes",
    // 同一套題的錄音不會變（題組編號不能重複上傳）：讓瀏覽器快取 30 天，重聽、拖進度條、重考都不用重新下載
    "Cache-Control": options.noStore ? "private, no-store" : "private, max-age=2592000",
  };
  const match = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get("range") ?? "");
  if (!match || (match[1] === "" && match[2] === "")) {
    return new Response(bytes as BodyInit, {
      headers: { ...headers, "Content-Length": String(total) },
    });
  }
  let start: number;
  let end: number;
  if (match[1] === "") {
    // bytes=-500：最後 500 bytes
    start = Math.max(0, total - Number(match[2]));
    end = total - 1;
  } else {
    start = Number(match[1]);
    end = match[2] === "" ? total - 1 : Math.min(Number(match[2]), total - 1);
  }
  if (start > end || start >= total) {
    return new Response(null, {
      status: 416,
      headers: { "Content-Range": `bytes */${total}` },
    });
  }
  return new Response(bytes.slice(start, end + 1) as BodyInit, {
    status: 206,
    headers: {
      ...headers,
      "Content-Length": String(end - start + 1),
      "Content-Range": `bytes ${start}-${end}/${total}`,
    },
  });
}

/** 把錄音送給瀏覽器：有網址就轉過去（不快取這個轉址），沒有就由網站自己送；拿太多次回 429 */
export function audioSourceResponse(
  request: Request,
  source:
    | { kind: "url"; url: string }
    | { kind: "bytes"; bytes: Uint8Array }
    | { kind: "limited" },
): Response {
  if (source.kind === "limited") {
    return new Response("Too many requests", {
      status: 429,
      headers: { "Retry-After": "600", "Cache-Control": "no-store" },
    });
  }
  if (source.kind === "url") {
    return new Response(null, {
      status: 302,
      headers: { Location: source.url, "Cache-Control": "private, no-store" },
    });
  }
  return audioResponse(request, source.bytes);
}
