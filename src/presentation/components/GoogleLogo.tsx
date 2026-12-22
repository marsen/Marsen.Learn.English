// 讓 TypeScript 認得 import 圖檔：next-env.d.ts 不進 git，CI 型別檢查時還沒有它
/// <reference types="next/image-types/global" />
import Image from "next/image";
import logo from "./google-g.png";

/**
 * Google 的 G 商標：官方圖檔縮小（原圖 https://developers.google.com/static/identity/images/g-logo.png），
 * 品牌規範不准改顏色或比例。旁邊一定有文字，所以 alt 留空讓讀螢幕軟體跳過。
 */
export function GoogleLogo() {
  return (
    <Image
      src={logo}
      alt=""
      width={20}
      height={21}
      unoptimized
      className="mr-1.5 h-auto w-5 shrink-0"
    />
  );
}
