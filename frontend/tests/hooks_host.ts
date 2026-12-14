/** 最小 hooks 宿主：只在 Node 里驱动 useLecture 这一个 hook，不替代 React。
 *
 *  前端没有 jsdom / react-test-renderer / vitest，本批次也不新增依赖，
 *  因此这里按 React 的常见语义实现 useState / useRef / useCallback / useEffect：
 *  - 状态更新后立即重渲染（useLecture 依赖 st.current 与 state 同步）；
 *  - 依赖变化时先执行上一次 cleanup 再执行新 effect；
 *  - 卸载时执行全部 cleanup，之后的 setState 不再触发渲染。
 *
 *  局限：不同步于真实 React 的批量更新与调度细节，结论见批次报告。 */

export interface Dispatcher {
  useState<S>(initial: S | (() => S)): [S, (next: S | ((prev: S) => S)) => void];
  useRef<R>(initial: R): { current: R };
  useCallback<F>(fn: F, deps: readonly unknown[]): F;
  useEffect(fn: () => void | (() => void), deps?: readonly unknown[]): void;
}

export interface ReactStub extends Dispatcher {
  __setDispatcher(dispatcher: Dispatcher | null): void;
}

interface StateCell {
  kind: "state";
  value: unknown;
}

interface RefCell {
  kind: "ref";
  ref: { current: unknown };
}

interface CallbackCell {
  kind: "callback";
  fn: unknown;
  deps: readonly unknown[] | undefined;
}

interface EffectCell {
  kind: "effect";
  deps: readonly unknown[] | undefined;
  cleanup: (() => void) | undefined;
  first: boolean;
}

type Cell = StateCell | RefCell | CallbackCell | EffectCell;

export interface Host<T> {
  current(): T;
  render(): void;
  unmount(): void;
  renders: number;
  rendersAfterUnmount: number;
}

let current: Dispatcher | null = null;

function requireDispatcher(): Dispatcher {
  if (!current) throw new Error("hook 只能在渲染期间调用");
  return current;
}

/** 运行时唯一实例：渲染是同步的，同一时刻只会有一个宿主在渲染。 */
export const reactStub: ReactStub = {
  useState<S>(initial: S | (() => S)) {
    return requireDispatcher().useState<S>(initial);
  },
  useRef<R>(initial: R) {
    return requireDispatcher().useRef<R>(initial);
  },
  useCallback<F>(fn: F, deps: readonly unknown[]) {
    return requireDispatcher().useCallback<F>(fn, deps);
  },
  useEffect(fn: () => void | (() => void), deps?: readonly unknown[]) {
    requireDispatcher().useEffect(fn, deps);
  },
  __setDispatcher(dispatcher: Dispatcher | null) {
    current = dispatcher;
  }
};

function depsChanged(prev: readonly unknown[] | undefined, next: readonly unknown[] | undefined): boolean {
  if (!prev || !next) return true;
  if (prev.length !== next.length) return true;
  for (let i = 0; i < prev.length; i += 1) {
    if (!Object.is(prev[i], next[i])) return true;
  }
  return false;
}

export function createHost<T>(hook: () => T, react: ReactStub): Host<T> {
  const cells: Cell[] = [];
  let cursor = 0;
  let pendingEffects: (() => void)[] = [];
  let dirty = false;
  let rendering = false;
  let mounted = true;
  let result!: T;
  const host: Host<T> = {
    current: () => result,
    render,
    unmount,
    renders: 0,
    rendersAfterUnmount: 0
  };

  const dispatcher: Dispatcher = {
    useState<S>(initial: S | (() => S)) {
      const index = cursor;
      cursor += 1;
      let cell = cells[index] as StateCell | undefined;
      if (!cell) {
        cell = { kind: "state", value: typeof initial === "function" ? (initial as () => S)() : initial };
        cells[index] = cell;
      }
      const stateCell = cell;
      const setState = (next: S | ((prev: S) => S)): void => {
        const value = typeof next === "function" ? (next as (prev: S) => S)(stateCell.value as S) : next;
        if (Object.is(value, stateCell.value)) return;
        stateCell.value = value;
        dirty = true;
        if (!rendering) render();
      };
      return [stateCell.value as S, setState];
    },
    useRef<R>(initial: R) {
      const index = cursor;
      cursor += 1;
      let cell = cells[index] as RefCell | undefined;
      if (!cell) {
        cell = { kind: "ref", ref: { current: initial } };
        cells[index] = cell;
      }
      return cell.ref as { current: R };
    },
    useCallback<F>(fn: F, deps: readonly unknown[]) {
      const index = cursor;
      cursor += 1;
      const cell = cells[index] as CallbackCell | undefined;
      if (!cell) {
        cells[index] = { kind: "callback", fn, deps };
        return fn;
      }
      if (depsChanged(cell.deps, deps)) {
        cell.fn = fn;
        cell.deps = deps;
      }
      return cell.fn as F;
    },
    useEffect(fn: () => void | (() => void), deps?: readonly unknown[]) {
      const index = cursor;
      cursor += 1;
      let cell = cells[index] as EffectCell | undefined;
      if (!cell) {
        cell = { kind: "effect", deps, cleanup: undefined, first: true };
        cells[index] = cell;
      }
      const effectCell = cell;
      if (effectCell.first || depsChanged(effectCell.deps, deps)) {
        effectCell.first = false;
        effectCell.deps = deps;
        pendingEffects.push(() => {
          if (effectCell.cleanup) effectCell.cleanup();
          const cleanup = fn();
          effectCell.cleanup = typeof cleanup === "function" ? cleanup : undefined;
        });
      }
    }
  };

  function render(): void {
    if (!mounted) {
      host.rendersAfterUnmount += 1;
      return;
    }
    host.renders += 1;
    cursor = 0;
    dirty = false;
    rendering = true;
    react.__setDispatcher(dispatcher);
    try {
      result = hook();
    } finally {
      react.__setDispatcher(null);
      rendering = false;
    }
    const effects = pendingEffects;
    pendingEffects = [];
    for (const run of effects) run();
    if (dirty && host.renders < 200) render();
  }

  function unmount(): void {
    if (!mounted) return;
    mounted = false;
    for (const cell of cells) {
      if (cell.kind === "effect" && cell.cleanup) {
        cell.cleanup();
        cell.cleanup = undefined;
      }
    }
  }

  render();
  return host;
}
