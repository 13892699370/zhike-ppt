"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchLecture, fetchTtsBlob, GenerateError } from "./api";
import type { LectureSegment } from "./types";

export type LectureStatus =
  | "idle"
  | "loading"
  | "playing"
  | "paused"
  | "between"
  | "finished"
  | "empty"
  | "error";

export interface LectureState {
  active: boolean;
  status: LectureStatus;
  pageIndex: number;
  segIndex: number;
  segments: LectureSegment[];
  rate: number;
  voiceOn: boolean;
  ttsFallback: boolean;
  error: string | null;
}

const INITIAL: LectureState = {
  active: false,
  status: "idle",
  pageIndex: 0,
  segIndex: 0,
  segments: [],
  rate: 1,
  voiceOn: true,
  ttsFallback: false,
  error: null
};

export function useLecture(
  deckId: string | undefined,
  total: number,
  onPageSync: (i: number) => void
) {
  const [state, setState] = useState<LectureState>(INITIAL);
  const st = useRef(state);
  st.current = state;

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const utterRef = useRef<SpeechSynthesisUtterance | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const blobCache = useRef<Map<string, string>>(new Map());
  const scriptCache = useRef<Map<number, LectureSegment[]>>(new Map());
  const mutedDurRef = useRef<number>(0);
  const mutedLeftRef = useRef<number>(0);
  const mutedStartRef = useRef<number>(0);
  const pendingNextRef = useRef<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const alive = useRef(true);
  const sessionRef = useRef(0);
  // 语音/时长探测仍在请求中时不能直接暂停，先记下意图，等资源就绪后停在起点
  const busyRef = useRef(false);
  const pendingPauseRef = useRef(false);

  const clearTimer = () => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = null;
  };

  const haltAudio = useCallback(() => {
    sessionRef.current++;
    pendingNextRef.current = null;
    pendingPauseRef.current = false;
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    clearTimer();
    if (audioRef.current) {
      audioRef.current.onended = null;
      audioRef.current.onerror = null;
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      if (utterRef.current) {
        utterRef.current.onend = null;
        utterRef.current.onerror = null;
        utterRef.current = null;
      }
      window.speechSynthesis.cancel();
    }
  }, []);

  // 同步更新 ref：缓存命中时 playPage 无 await，渲染尚未刷新 st.current
  const patch = (p: Partial<LectureState>) => {
    st.current = { ...st.current, ...p };
    setState((s) => ({ ...s, ...p }));
  };

  const advanceRef = useRef<() => void>(() => {});

  const playSegmentRef = useRef<(i: number) => void>(() => {});

  const scheduleMuted = useCallback((seconds: number) => {
    clearTimer();
    mutedLeftRef.current = seconds;
    mutedStartRef.current = Date.now();
    const ms = (seconds / st.current.rate) * 1000;
    timerRef.current = setTimeout(() => advanceRef.current(), ms);
  }, []);

  const speakBrowser = useCallback(
    (i: number) => {
      const seg = st.current.segments[i];
      if (!seg || !("speechSynthesis" in window)) {
        patch({ status: "error", error: "当前浏览器不支持语音合成。" });
        return;
      }
      const voices = window.speechSynthesis.getVoices();
      const zh = voices.find((v) => v.lang.toLowerCase().startsWith("zh"));
      if (!zh && voices.length > 0) {
        patch({
          status: "error",
          error: "浏览器没有中文语音，且服务端语音合成不可用。"
        });
        return;
      }
      const u = new SpeechSynthesisUtterance(seg.text);
      u.lang = "zh-CN";
      if (zh) u.voice = zh;
      u.rate = st.current.rate;
      u.onend = () => advanceRef.current();
      u.onerror = () => advanceRef.current();
      utterRef.current = u;
      window.speechSynthesis.speak(u);
      patch({ status: "playing", ttsFallback: true });
    },
    []
  );

  const playSegment = useCallback(
    async (i: number) => {
      const seg = st.current.segments[i];
      if (!seg) {
        // 没有可讲解内容：停下语音与计时、清空下标，回到空讲稿状态，绝不启动 TTS
        haltAudio();
        patch({ segIndex: 0, status: "empty", error: null });
        return;
      }
      haltAudio();
      const token = sessionRef.current;
      patch({ segIndex: i, error: null });
      st.current = { ...st.current, segIndex: i, error: null };
      const s = st.current;

      if (!s.voiceOn) {
        // 静音：用真实音频时长驱动进度（非文字长度估算）
        if (!s.ttsFallback) {
          try {
            let url = blobCache.current.get(seg.text);
            if (!url) {
              busyRef.current = true;
              const blob = await fetchTtsBlob(seg.text);
              url = URL.createObjectURL(blob);
              blobCache.current.set(seg.text, url);
            }
            const probe = new Audio(url);
            await new Promise<void>((res, rej) => {
              probe.onloadedmetadata = () => res();
              probe.onerror = () => rej(new Error("meta"));
            });
            mutedDurRef.current = probe.duration || 3;
          } catch {
            mutedDurRef.current = Math.max(2, seg.text.length / 4.5);
          } finally {
            busyRef.current = false;
          }
        } else {
          mutedDurRef.current = Math.max(2, seg.text.length / 4.5);
        }
        if (token !== sessionRef.current || !st.current.active) return;
        if (pendingPauseRef.current) {
          pendingPauseRef.current = false;
          mutedLeftRef.current = mutedDurRef.current;
          patch({ status: "paused" });
          return;
        }
        patch({ status: "playing" });
        scheduleMuted(mutedDurRef.current);
        return;
      }

      if (s.ttsFallback) {
        speakBrowser(i);
        return;
      }

      try {
        let url = blobCache.current.get(seg.text);
        if (!url) {
          busyRef.current = true;
          const blob = await fetchTtsBlob(seg.text);
          url = URL.createObjectURL(blob);
          blobCache.current.set(seg.text, url);
        }
        busyRef.current = false;
        if (token !== sessionRef.current || !st.current.active) return;
        const audio = new Audio(url);
        audio.playbackRate = st.current.rate;
        audio.onended = () => advanceRef.current();
        audio.onerror = () => {
          patch({ ttsFallback: true });
          speakBrowser(i);
        };
        audioRef.current = audio;
        if (pendingPauseRef.current) {
          // 暂停发生在语音请求期间：音频停在起点，等待用户点「继续讲解」
          pendingPauseRef.current = false;
          patch({ status: "paused" });
          return;
        }
        await audio.play();
        if (token !== sessionRef.current) return;
        patch({ status: "playing" });
      } catch (e) {
        busyRef.current = false;
        if (!alive.current || !st.current.active || token !== sessionRef.current) return;
        patch({ ttsFallback: true });
        speakBrowser(i);
      }
    },
    [haltAudio, scheduleMuted, speakBrowser]
  );
  playSegmentRef.current = playSegment;

  const playPage = useCallback(
    async (i: number) => {
      if (!deckId || i < 0 || i >= total) return;
      haltAudio();
      const token = sessionRef.current;
      onPageSync(i);
      // 换页时先清空上一页的讲稿：加载期间与空讲稿都不会残留旧文本或旧高亮
      patch({ active: true, pageIndex: i, segIndex: 0, segments: [], status: "loading", error: null });
      let segments = scriptCache.current.get(i);
      if (!segments) {
        const ctrl = new AbortController();
        abortRef.current = ctrl;
        try {
          segments = await fetchLecture(deckId, i, ctrl.signal);
          scriptCache.current.set(i, segments);
        } catch (e) {
          if (token !== sessionRef.current || !st.current.active) return;
          patch({
            status: "error",
            error: e instanceof GenerateError ? e.message : "讲稿生成失败。"
          });
          return;
        } finally {
          if (abortRef.current === ctrl) abortRef.current = null;
        }
      }
      if (!alive.current || !st.current.active || token !== sessionRef.current) return;
      if (!segments.length) {
        // 服务端如实返回空讲稿：结束 loading，不启动语音、不生成默认讲稿、不高亮
        patch({ segments: [], segIndex: 0, status: "empty", error: null });
        return;
      }
      patch({ segments, segIndex: 0 });
      st.current = { ...st.current, segments };
      playSegmentRef.current(0);
    },
    [deckId, total, haltAudio, onPageSync]
  );

  const advance = useCallback(() => {
    const s = st.current;
    if (!s.active || !s.segments.length) return;
    if (s.segIndex + 1 < s.segments.length) {
      playSegmentRef.current(s.segIndex + 1);
      return;
    }
    haltAudio();
    if (s.pageIndex + 1 < total) {
      pendingNextRef.current = s.pageIndex + 1;
      patch({ status: "between" });
      clearTimer();
      timerRef.current = setTimeout(() => {
        playPage(s.pageIndex + 1);
      }, 900);
    } else {
      patch({ status: "finished", segIndex: s.segments.length - 1 });
    }
  }, [haltAudio, total, playPage]);
  advanceRef.current = advance;

  const start = useCallback(
    (index?: number) => {
      playPage(index ?? (st.current.active ? st.current.pageIndex : 0));
    },
    [playPage]
  );

  const pause = useCallback(() => {
    const s = st.current;
    if (s.status === "playing") {
      if (busyRef.current) {
        pendingPauseRef.current = true;
        patch({ status: "paused" });
        return;
      }
      if (audioRef.current) audioRef.current.pause();
      else if (utterRef.current) window.speechSynthesis.pause();
      else {
        const elapsed = ((Date.now() - mutedStartRef.current) / 1000) * s.rate;
        mutedLeftRef.current = Math.max(0.2, mutedLeftRef.current - elapsed);
        clearTimer();
      }
      patch({ status: "paused" });
      return;
    }
    if (s.status === "between") {
      // 翻页等待期间也要能暂停，否则按钮看起来失效
      clearTimer();
      patch({ status: "paused" });
    }
  }, []);

  const resume = useCallback(() => {
    const s = st.current;
    if (s.status !== "paused") return;
    if (busyRef.current) {
      // 语音请求还没回来：撤销暂停意图，等它就绪后正常播放
      pendingPauseRef.current = false;
      patch({ status: "playing" });
      return;
    }
    if (audioRef.current) {
      audioRef.current.play();
      patch({ status: "playing" });
    } else if (utterRef.current) {
      window.speechSynthesis.resume();
      patch({ status: "playing" });
    } else if (pendingNextRef.current !== null) {
      const next = pendingNextRef.current;
      patch({ status: "between" });
      clearTimer();
      timerRef.current = setTimeout(() => playPage(next), 900);
    } else {
      patch({ status: "playing" });
      scheduleMuted(mutedLeftRef.current || mutedDurRef.current);
    }
  }, [scheduleMuted, playPage]);

  const replayPage = useCallback(() => {
    playPage(st.current.pageIndex);
  }, [playPage]);

  const stop = useCallback(() => {
    haltAudio();
    const next = { ...INITIAL, rate: st.current.rate, voiceOn: st.current.voiceOn, ttsFallback: st.current.ttsFallback };
    st.current = next;
    setState(next);
  }, [haltAudio]);

  const setRate = useCallback(
    (r: number) => {
      patch({ rate: r });
      st.current = { ...st.current, rate: r };
      const s = st.current;
      if (s.status !== "playing") return;
      if (audioRef.current) audioRef.current.playbackRate = r;
      else if (utterRef.current) {
        window.speechSynthesis.cancel();
        utterRef.current = null;
        playSegmentRef.current(s.segIndex);
      } else scheduleMuted(mutedLeftRef.current || mutedDurRef.current);
    },
    [scheduleMuted]
  );

  const toggleVoice = useCallback(() => {
    const next = !st.current.voiceOn;
    patch({ voiceOn: next });
    st.current = { ...st.current, voiceOn: next };
    if (st.current.status === "playing" || st.current.status === "paused") {
      playSegmentRef.current(st.current.segIndex);
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      haltAudio();
      blobCache.current.forEach((url) => URL.revokeObjectURL(url));
      blobCache.current.clear();
    };
  }, [haltAudio]);

  // 切换课件（如重新生成）时必须停下上一份课件的讲解，并丢弃旧讲稿缓存
  const deckRef = useRef(deckId);
  useEffect(() => {
    if (deckRef.current === deckId) return;
    deckRef.current = deckId;
    stop();
    scriptCache.current.clear();
  }, [deckId, stop]);

  const highlight =
    state.active && (state.status === "playing" || state.status === "paused")
      ? state.segments[state.segIndex]?.target ?? null
      : null;

  const progress =
    total > 0
      ? state.status === "finished"
        ? 100
        : Math.min(
            100,
            Math.round(
              ((state.pageIndex +
                (state.segments.length
                  ? state.segIndex / state.segments.length
                  : 0)) /
                total) *
                100
            )
          )
      : 0;

  return {
    state,
    highlight,
    progress,
    start,
    pause,
    resume,
    replayPage,
    stop,
    setRate,
    toggleVoice,
    playPage
  };
}