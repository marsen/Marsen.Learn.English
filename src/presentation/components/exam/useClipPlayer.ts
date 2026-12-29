import { useEffect, useRef, useState } from "react";
import type { AudioClip } from "@/application/exam/examResult";
import {
  createClipPlayer,
  type ClipPlayer,
  type ClipState,
} from "@/presentation/lib/clipPlayer";

/** 整頁共用一個播放器（規則在 lib/clipPlayer.ts）：第一次按才建立，離開頁面就停 */
export function useClipPlayer(src: string) {
  const [state, setState] = useState<ClipState>(null);
  const player = useRef<ClipPlayer | null>(null);

  useEffect(
    () => () => {
      player.current?.stop();
      player.current = null;
    },
    [src],
  );

  return {
    state,
    toggle: (key: string, clip: AudioClip) => {
      player.current ??= createClipPlayer({ src, onChange: setState });
      player.current.toggle(key, clip);
    },
    stop: () => player.current?.stop(),
  };
}
